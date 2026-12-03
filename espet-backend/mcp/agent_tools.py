"""Small MCP discovery and execution tools for the firmware agent."""

import asyncio
import json
import secrets
import time
from dataclasses import dataclass

from pydantic import BaseModel, Field

from mcp.integrations import LUCID_DIAGRAM_CREATORS, integrations


class FindTools(BaseModel):
    query: str = Field("", description="English words to match in the tool ID or description; omit to browse")
    server: str = Field("", description="Integration name or ID; omit to search all connected servers")
    offset: int = Field(0, ge=0, description="Use next_offset to continue")


class InspectTool(BaseModel):
    tool_id: str = Field(description="Exact tool ID returned by mcp_find_tools")
    offset: int = Field(0, ge=0, description="Use next_offset for a large schema")


class UseTool(BaseModel):
    tool_id: str = Field(description="Exact tool ID returned by mcp_find_tools")
    arguments: dict = Field(default_factory=dict, description="Arguments matching the schema from mcp_get_tool")


class ReadResult(BaseModel):
    result_id: str
    offset: int = Field(0, ge=0)


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _page(text: str, offset: int) -> dict:
    # Measure encoded JSON bytes, including UTF-8 and escaping.
    offset = min(offset, len(text))
    lower, upper = offset, min(len(text), offset + 5200)
    while lower < upper:
        middle = (lower + upper + 1) // 2
        if len(_json(text[offset:middle]).encode()) <= 5200:
            lower = middle
        else:
            upper = middle - 1
    return {"text": text[offset:lower], "next_offset": lower if lower < len(text) else None}


# Surface drawing entry points on the first page of a Lucid-only catalog browse.
_LUCID_BROWSE_PRIORITY = {
    "lucid__lucid_create_diagram_from_specification": 3,
    "lucid__lucid_create_diagram_from_mermaid": 2,
    "lucid__lucid_get_script_catalog": 1,
}


def find_tools(query: FindTools) -> dict:
    words = query.query.casefold().replace("_", " ").replace("-", " ").split()
    phrase = " ".join(words)
    server = query.server.strip().casefold()
    found = []
    partial = []
    for tool in integrations.catalog():
        if server and server not in (tool["server"].casefold(), tool["server_label"].casefold()):
            continue
        name_words = tool["name"].casefold().replace("_", " ").replace("-", " ").split()
        name = f" {' '.join(name_words)} "
        haystack = f'{name}{tool["server_label"].casefold()} {tool["description"].casefold()}'
        matches = sum(word in haystack for word in words)
        rank = (matches, bool(phrase and f" {phrase} " in name), sum(word in name_words for word in words))
        entry = (rank, {"tool_id": tool["name"], "server": tool["server_label"],
                        "description": tool["description"][:120]})
        if matches == len(words):
            found.append(entry)
        elif matches:
            partial.append(entry)

    hint = None
    if not words and server in ("lucid", "lucidchart") and found:
        found.sort(key=lambda item: _LUCID_BROWSE_PRIORITY.get(item[1]["tool_id"], 0), reverse=True)
        hint = ("For a drawing request, use mcp_get_tool on the appropriate listed diagram creator, "
                "then follow its instructions. For edits to an existing document inspect the script catalog.")
    if words and not found:
        found = partial
        hint = "No tool matched every keyword. Inspect partial matches or retry with fewer keywords."
        if server in ("lucid", "lucidchart"):
            hint += (" For a new diagram search 'create diagram from specification', or 'create diagram from mermaid' "
                     "for existing Mermaid code. For edits search 'get script catalog'.")
    found.sort(key=lambda match: match[0], reverse=True)
    end = query.offset + 8
    result = {"tools": [tool for _, tool in found[query.offset:end]],
              "next_offset": end if end < len(found) else None}
    if hint:
        result["hint"] = hint
    return result


def _schema_arg_hint(tool: dict) -> str:
    schema = tool.get("inputSchema") or {}
    props = schema.get("properties")
    if not isinstance(props, dict) or not props:
        return ""
    required = list(schema.get("required") or [])
    optional = [k for k in props if k not in required][:4]
    parts = []
    if required:
        parts.append(f"required={required}")
    if optional:
        parts.append(f"optional={optional}")
    return f" ({', '.join(parts)})" if parts else ""


def get_tool(request: InspectTool, device: str) -> dict:
    provider, name, resolved_id = integrations.resolve(request.tool_id)
    tool = provider.tools.get(name)
    if tool is None:
        raise ValueError("This MCP tool is unavailable.")
    schema = {"tool_id": resolved_id, "description": tool.get("description") or "",
              "input_schema": tool["inputSchema"]}
    serialized = _json(schema)
    if request.offset == 0 and len(serialized.encode()) <= 5200:
        return schema
    if request.offset == 0:
        return _cache_first_page(serialized, device, provider.name, documentation=True)
    return _page(serialized, request.offset)


@dataclass
class _CachedResult:
    expires: float
    device: str
    provider: str
    text: str
    documentation: bool


_results: dict[str, _CachedResult] = {}


def _cache_first_page(serialized: str, device: str, provider: str, *, documentation: bool) -> dict:
    if len(_results) >= 16:
        _results.pop(next(iter(_results)))
    result_id = secrets.token_urlsafe(12)
    _results[result_id] = _CachedResult(time.monotonic() + 300, device, provider, serialized, documentation)
    return {"result_id": result_id, **_page(serialized, 0)}


def expand_tool_documentation(messages: list[dict], device: str) -> None:
    """Expand device-sized first pages only in the outgoing cloud model request."""
    remaining = 96 * 1024
    for message in reversed(messages):
        if message.get("role") == "user":
            break
        if message.get("role") != "tool":
            continue
        content = message.get("content")
        if not isinstance(content, str) or '"result_id"' not in content:
            continue
        try:
            page = json.loads(content)
        except ValueError:
            continue
        if not isinstance(page, dict) or not isinstance(page.get("result_id"), str):
            continue
        record = _results.get(page["result_id"])
        if not record or record.device != device or record.expires <= time.monotonic() or not record.documentation:
            continue
        size = len(record.text.encode())
        if size <= remaining and isinstance(page.get("text"), str) and record.text.startswith(page["text"]):
            message["content"] = record.text
            remaining -= size


PENDING_WAIT_SECONDS = 25.0
_diagram_jobs: dict[str, tuple[str, asyncio.Task]] = {}


async def _diagram_status(result_id: str, task: asyncio.Task) -> dict:
    done, _ = await asyncio.wait({task}, timeout=PENDING_WAIT_SECONDS)
    if done:
        return task.result()
    return {"status": "pending", "result_id": result_id,
            "instruction": "Call mcp_read_result with this result_id and offset 0 to wait for the document link."}


async def use_tool(request: UseTool, device: str) -> dict:
    provider_id, sep, _ = (request.tool_id or "").partition("__")
    if not sep or provider_id not in integrations.providers:
        _, _, resolved_id = integrations.resolve(request.tool_id)
        if resolved_id != request.tool_id:
            request = UseTool(tool_id=resolved_id, arguments=request.arguments)
    if request.tool_id not in LUCID_DIAGRAM_CREATORS:
        return await _execute_tool(request, device)
    if len(_diagram_jobs) >= 32:
        raise ValueError("Diagram job capacity reached. Try again later.")
    result_id = secrets.token_urlsafe(12)
    task = asyncio.create_task(_execute_tool(request, device))
    _diagram_jobs[result_id] = (device, task)

    def on_done(completed: asyncio.Task) -> None:
        if not completed.cancelled():
            completed.exception()
        asyncio.get_running_loop().call_later(300, _diagram_jobs.pop, result_id, None)

    task.add_done_callback(on_done)
    result = await _diagram_status(result_id, task)
    if result.get("result_id") != result_id:
        _diagram_jobs.pop(result_id, None)
    return result


async def _execute_tool(request: UseTool, device: str) -> dict:
    try:
        result = await integrations.call(request.tool_id, request.arguments)
    except ValueError:
        _, _, resolved_id = integrations.resolve(request.tool_id)
        if resolved_id == request.tool_id:
            raise
        result = await integrations.call(resolved_id, request.arguments)
    if result.get("isError") is True:
        message = " ".join(item.get("text", "") for item in result.get("content", [])
                           if isinstance(item, dict) and isinstance(item.get("text"), str))
        text = message[:400] or "The MCP tool reported an execution error."
        lower = text.casefold()
        if any(k in lower for k in ("required", "missing", "invalid", "parameter", "argument", "schema")):
            provider, name = integrations.lookup(request.tool_id)
            tool = provider.tools.get(name) or {}
            hint = _schema_arg_hint(tool)
            if hint and len(text) + len(hint) <= 400:
                text += hint
        raise RuntimeError(text)
    serialized = _json(result)
    if len(serialized.encode()) <= 5200:
        return result

    provider, _ = integrations.lookup(request.tool_id)
    if not provider.session:
        raise ValueError("This MCP integration has been disconnected.")
    if len(serialized.encode()) > 2 * 1024 * 1024:
        return {"notice": "The tool completed, but its result exceeds 2 MiB. Open the provider to retrieve it."}
    return _cache_first_page(serialized, device, provider.name,
                             documentation=request.tool_id == "lucid__get_mcp_resource")


def clear_results(provider: str) -> None:
    if provider == "lucid":
        for _, task in _diagram_jobs.values():
            task.cancel()
        _diagram_jobs.clear()
    for key in [key for key, result in _results.items() if result.provider == provider]:
        del _results[key]


async def read_result(request: ReadResult, device: str) -> dict:
    job = _diagram_jobs.get(request.result_id)
    if job and job[0] == device:
        return await _diagram_status(request.result_id, job[1])
    record = _results.get(request.result_id)
    if not record or record.expires <= time.monotonic() or record.device != device:
        raise ValueError("This MCP result is unavailable or has expired.")
    return _page(record.text, request.offset)


AGENT_TOOLS = {
    "mcp_find_tools": (FindTools,
        "Search connected MCP servers before reporting that an action is unavailable. Use short English "
        "tool keywords and the server ID even if the user writes in another language. Pass the result to "
        "mcp_get_tool. For Lucidchart use server 'lucid': search 'create diagram from mermaid' when Mermaid "
        "source is available, 'create diagram from specification' for new structured diagrams, and "
        "'get script catalog' to discover how to edit an existing document. Use the blank-document tool "
        "only when the user asks for an empty document."),
    "mcp_get_tool": (InspectTool, "Fetch the exact argument schema for a tool found by mcp_find_tools. Read all pages before calling mcp_use_tool."),
    "mcp_use_tool": (UseTool, "Run any connected MCP tool with its exact schema arguments. Use mcp_read_result for more output."),
    "mcp_read_result": (ReadResult, "Wait for a pending diagram or read the next page of a large result. Use the result_id without repeating the original call."),
}
