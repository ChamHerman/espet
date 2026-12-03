"""
Tools Router

GET /api/tools — Returns all available MCP tool schemas.

The ESP32 calls this at boot (or on-demand) to populate the LLM's
available tools list in the system prompt. This is how the LLM knows
what remote tools it can call.
"""

import logging

from fastapi import APIRouter, Depends

from auth.device_auth import verify_device_key
from mcp.client import mcp_client_manager
from api.custom_tools import CUSTOM_TOOLS
from mcp.agent_tools import AGENT_TOOLS
from mcp.integrations import integrations

router = APIRouter(prefix="/api", tags=["tools"])
logger = logging.getLogger("espet-backend.api.tools")

@router.get(
    "/tools",
    summary="List all available MCP tools",
    description=(
        "Returns the full list of discovered MCP tools with their schemas. "
        "The ESP32 uses this to tell the LLM what remote tools are available. "
        "Called at boot or periodically to refresh the tool list."
    ),
)
async def list_tools(
    catalog: bool = False,
    _key: str = Depends(verify_device_key),
):
    """
    Return all tool schemas from all connected MCP servers.

    Response format matches what the ESP32 agent loop expects — the tool
    schemas can be directly injected into the LLM system prompt.
    """
    # 1. Custom tools take precedence over raw MCP tools with identical names
    custom_names = set(CUSTOM_TOOLS.keys())
    raw_mcp_tools = mcp_client_manager.registry.get_all_tools()
    filtered_mcp = [
        t for t in raw_mcp_tools
        if t.get("name") not in custom_names
    ]

    tools = []

    # Add custom backend tools first (these have streamlined schemas tailored for ESPET)
    for name, tool in CUSTOM_TOOLS.items():
        schema = tool.get("input_schema") or {}
        tools.append({
            "name": name,
            "description": tool["description"],
            "input_schema": schema,
            "server": tool["server"]
        })

    for name, (parameters, description) in AGENT_TOOLS.items():
        tools.append({"name": name, "description": description,
                      "input_schema": parameters.model_json_schema(), "server": "mcp"})

    if catalog:
        tools.extend(integrations.catalog())

    # Add discovered MCP tools with cleaned/truncated descriptions
    for t in filtered_mcp:
        desc = (t.get("description") or "").strip()
        # Truncate overly verbose descriptions (e.g. update_doc has 36KB documentation)
        if not catalog and len(desc) > 300:
            cut = desc[:300].rsplit(". ", 1)[0]
            desc = (cut + ".") if len(cut) > 50 else desc[:297] + "..."

        schema = t.get("input_schema") or {}
        tools.append({
            "name": t.get("name"),
            "description": desc,
            "input_schema": schema,
            "server": t.get("server") or "mcp"
        })

    logger.info(f"Returning {len(tools)} tool(s) to ESP32 (custom={len(CUSTOM_TOOLS)}, mcp={len(filtered_mcp)})")

    return {
        "tools": tools,
        "count": len(tools),
        "servers": {
            name: {
                "connected": server.connected,
                "tool_count": len(server.tools),
            }
            for name, server in mcp_client_manager.servers.items()
        },
    }
