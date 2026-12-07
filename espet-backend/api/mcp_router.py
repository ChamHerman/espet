"""
MCP Tool Router — THE Single Endpoint

POST /api/mcp/execute

This is the MOST IMPORTANT endpoint in the entire backend.
The ESP32 agent loop sends ALL remote tool calls here.
The backend automatically routes to the correct MCP server.

No tool-specific logic lives here — it's pure routing.
"""

import logging
import time

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field, ValidationError
import httpx

from mcp.agent_tools import AGENT_TOOLS, UseTool, find_tools, get_tool, read_result, use_tool
from mcp.integrations import integrations

from auth.device_auth import verify_device_key
from mcp.client import mcp_client_manager
from api.custom_tools import CUSTOM_TOOLS
from api.mcp_normalizer import (
    auto_recover_arguments,
    normalize_arguments,
    strip_leaked_value_tags,
)
from api.cloud_router import registry

router = APIRouter(prefix="/api", tags=["mcp"])
logger = logging.getLogger("espet-backend.api.mcp")

# Simple rate limiting state
_request_times: list[float] = []
_RATE_LIMIT = 30  # max requests per minute
_RATE_WINDOW = 60.0  # seconds


# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------

class MCPExecuteRequest(BaseModel):
    """
    Request body for tool execution.

    The ESP32 sends exactly this:
    {
        "tool_name": "gmail_send_email",
        "arguments": {
            "to": "someone@example.com",
            "subject": "Hello",
            "body": "World"
        }
    }
    """

    tool_name: str = Field(
        ...,
        description="Name of the MCP tool to call",
        examples=["gmail_send_email", "calendar_create_event"],
    )
    arguments: dict = Field(
        default_factory=dict,
        description="Tool-specific arguments",
    )


class MCPExecuteResponse(BaseModel):
    """Response from tool execution."""

    success: bool
    result: dict | None = None
    error: str | None = None


# ---------------------------------------------------------------------------
# Rate Limiter
# ---------------------------------------------------------------------------

def _check_rate_limit():
    """Simple sliding-window rate limiter to prevent runaway agent loops."""
    now = time.time()
    # Remove entries outside the window
    while _request_times and _request_times[0] < now - _RATE_WINDOW:
        _request_times.pop(0)

    if len(_request_times) >= _RATE_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: max {_RATE_LIMIT} requests per minute",
        )
    _request_times.append(now)


# ---------------------------------------------------------------------------
# Reconnect (triggered by the dashboard after Google re-auth)
# ---------------------------------------------------------------------------

@router.post(
    "/mcp/reconnect",
    summary="Reconnect all MCP servers",
    description=(
        "Re-runs the MCP startup discovery with the current OAuth token. "
        "The dashboard calls this after a Google login/relink so the "
        "connected servers update without restarting the backend."
    ),
)
async def reconnect_mcp(_key: str = Depends(verify_device_key)):
    await mcp_client_manager.initialize()
    return {
        "ok": True,
        "connected": {
            name: server.connected
            for name, server in mcp_client_manager.servers.items()
        },
        "total_tools": len(mcp_client_manager.registry.get_all_tools()),
    }


# ---------------------------------------------------------------------------
# THE Endpoint
# ---------------------------------------------------------------------------

async def _execute_integration_tool(tool_name: str, raw_arguments: dict, did: str) -> MCPExecuteResponse:
    """Run an AGENT_TOOLS meta-tool or direct provider__tool call with uniform error mapping."""
    try:
        if tool_name in AGENT_TOOLS:
            schema, _ = AGENT_TOOLS[tool_name]
            arguments = schema.model_validate(raw_arguments)
            if tool_name == "mcp_find_tools":
                result = find_tools(arguments)
            elif tool_name == "mcp_get_tool":
                result = get_tool(arguments, did)
            elif tool_name == "mcp_read_result":
                result = await read_result(arguments, did)
            else:
                result = await use_tool(arguments, did)
        else:
            result = await use_tool(UseTool(tool_id=tool_name, arguments=raw_arguments), did)
        return MCPExecuteResponse(success=True, result=result)
    except ValidationError:
        return MCPExecuteResponse(success=False, error="MCP tool arguments do not match the schema.")
    except (TimeoutError, httpx.TimeoutException):
        return MCPExecuteResponse(success=False, error="MCP request timed out. Verify any write before retrying.")
    except httpx.HTTPError:
        return MCPExecuteResponse(success=False, error="Could not reach the MCP service. Verify any write before retrying.")
    except (ValueError, RuntimeError) as exc:
        return MCPExecuteResponse(success=False, error=str(exc)[:400])


@router.post(
    "/mcp/execute",
    response_model=MCPExecuteResponse,
    summary="Execute any MCP tool",
    description=(
        "The single generic endpoint for ALL remote tool calls from the ESP32. "
        "Receives a tool name and arguments, routes to the correct MCP server, "
        "and returns the result. No tool-specific logic — pure routing."
    ),
)
async def execute_tool(
    request: MCPExecuteRequest,
    x_device_id: str | None = Header(None, alias="X-Device-Id"),
    _key: str = Depends(verify_device_key),
) -> MCPExecuteResponse:
    """
    Execute a tool via the MCP routing engine.

    Flow:
      1. ESP32 sends { tool_name, arguments }
      2. Registry looks up which MCP server owns the tool
      3. Request forwarded to that MCP server
      4. Result returned to ESP32

    No if/else, no switch statement, no hardcoded tool names.
    """
    _check_rate_limit()

    request.arguments = strip_leaked_value_tags(request.arguments)
    did = x_device_id or request.arguments.get("device_id") or registry.get_latest_device_id()

    logger.info(
        f"Tool execution request for {did}: {request.tool_name} "
        f"(args: {list(request.arguments.keys())})"
    )

    if request.tool_name in AGENT_TOOLS:
        return await _execute_integration_tool(request.tool_name, request.arguments, did)

    provider_id, sep, _ = request.tool_name.partition("__")
    if sep and provider_id in integrations.providers and request.tool_name not in CUSTOM_TOOLS:
        return await _execute_integration_tool(request.tool_name, request.arguments, did)

    request.arguments["device_id"] = did
    try:
        if request.tool_name in CUSTOM_TOOLS:
            logger.info(f"Executing custom backend tool: {request.tool_name}")
            result = await CUSTOM_TOOLS[request.tool_name]["executor"](request.arguments)
            if isinstance(result, dict) and result.get("error"):
                return MCPExecuteResponse(success=False, error=str(result["error"])[:400])
            return MCPExecuteResponse(success=True, result=result)

        # 1. Preprocess & Normalize
        normalized_args = normalize_arguments(request.tool_name, request.arguments, mcp_client_manager.registry)

        try:
            # 2. Try clean execution
            result = await mcp_client_manager.call_tool(
                request.tool_name, normalized_args
            )
            return MCPExecuteResponse(success=True, result=result)
        except RuntimeError as e:
            logger.warning(f"MCP tool '{request.tool_name}' failed. Attempting auto-recovery. Error: {e}")
            # 3. Auto-Recovery Loop
            recovered_args = auto_recover_arguments(normalized_args, str(e), request.tool_name, mcp_client_manager.registry)
            if recovered_args:
                logger.info(f"Auto-recovery successful, retrying tool '{request.tool_name}' with args {list(recovered_args.keys())}")
                result = await mcp_client_manager.call_tool(
                    request.tool_name, recovered_args
                )
                return MCPExecuteResponse(success=True, result=result)
            else:
                # If we couldn't recover, raise the original error
                raise e

    except ValueError as e:
        # Tool not found in registry
        logger.warning(f"Tool not found: {e}")
        return MCPExecuteResponse(success=False, error=str(e))

    except RuntimeError as e:
        # Server not connected or MCP error
        logger.error(f"Tool execution failed: {e}")
        return MCPExecuteResponse(success=False, error=str(e))

    except Exception as e:
        # Unexpected error
        logger.exception(f"Unexpected error executing tool '{request.tool_name}'")
        return MCPExecuteResponse(
            success=False,
            error=f"Internal error: {type(e).__name__}: {e}",
        )
