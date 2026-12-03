"""Dashboard connection management for managed MCP servers."""

import asyncio
import logging
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, SecretStr

from auth.device_auth import verify_device_key
from config import settings
from mcp.integrations import integrations
from mcp.agent_tools import clear_results
from mcp.registry_browser import registry_browser

router = APIRouter(tags=["integrations"])
logger = logging.getLogger(__name__)


class GitHubConnection(BaseModel):
    token: SecretStr


class CustomConnection(BaseModel):
    name: str = Field(max_length=80)
    endpoint: SecretStr = Field(max_length=2048)
    token: SecretStr = Field(default=SecretStr(""), max_length=4096)
    registry_name: str | None = Field(default=None, max_length=200)


def _check_provider(provider: str) -> None:
    if provider not in integrations.providers:
        raise HTTPException(404, "MCP integration not found.")


def _connection_error(error: Exception) -> HTTPException:
    if isinstance(error, (ValueError, RuntimeError)):
        return HTTPException(400, str(error)[:400])
    logger.warning("MCP connection failed (%s)", type(error).__name__)
    return HTTPException(502, "Could not reach or authenticate with the MCP provider.")


@router.get("/api/integrations", dependencies=[Depends(verify_device_key)])
async def list_integrations():
    return {"integrations": integrations.status()}


@router.get("/api/integrations/registry", dependencies=[Depends(verify_device_key)])
async def browse_registry(
    search: str = Query("", max_length=100),
    cursor: str = Query("", max_length=512),
):
    search = search.strip()
    if search and len(search) < 3:
        raise HTTPException(422, "Enter at least 3 characters to search the registry.")
    try:
        return await registry_browser.browse(search, cursor)
    except RuntimeError as error:
        raise HTTPException(502, str(error)) from error


@router.post("/api/integrations/github/connect", dependencies=[Depends(verify_device_key)])
async def connect_github(body: GitHubConnection):
    token = body.token.get_secret_value().strip()
    if not token or not token.isascii() or any(c.isspace() for c in token):
        raise HTTPException(400, "Enter a valid GitHub personal access token.")
    try:
        await integrations.connect_github(token)
    except (ValueError, RuntimeError, httpx.HTTPError, TimeoutError) as error:
        raise _connection_error(error) from error
    return await list_integrations()


@router.post("/api/integrations/{provider}/refresh", dependencies=[Depends(verify_device_key)])
async def refresh_integration(provider: str):
    _check_provider(provider)
    try:
        async with asyncio.timeout(30):
            await integrations.refresh(provider)
    except (ValueError, RuntimeError, httpx.HTTPError, TimeoutError) as error:
        raise _connection_error(error) from error
    return await list_integrations()


@router.delete("/api/integrations/{provider}", dependencies=[Depends(verify_device_key)])
async def disconnect_integration(provider: str):
    _check_provider(provider)
    await integrations.disconnect(provider)
    clear_results(provider)
    return await list_integrations()


@router.post("/api/integrations/custom/connect", dependencies=[Depends(verify_device_key)])
async def connect_custom(body: CustomConnection):
    name = body.name.strip()
    endpoint = body.endpoint.get_secret_value().strip()
    token = body.token.get_secret_value().strip()
    if not name:
        raise HTTPException(400, "Enter a name for this MCP server.")
    if any(not 33 <= ord(character) <= 126 for character in token):
        raise HTTPException(400, "Enter a valid bearer token or leave it blank.")
    try:
        await integrations.add_custom(name, endpoint, token, registry_name=body.registry_name)
    except (ValueError, RuntimeError, httpx.HTTPError, TimeoutError) as error:
        raise _connection_error(error) from error
    return await list_integrations()


@router.post("/api/integrations/lucid/authorize", dependencies=[Depends(verify_device_key)])
async def authorize_lucid(request: Request):
    url = settings.lucid_mcp_redirect_uri or str(request.url_for("lucid_mcp_callback"))
    parts = urlsplit(url)
    if parts.scheme != "https" and not (
        parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        raise HTTPException(400, "Open ESPET using localhost or configure an HTTPS Lucid callback.")
    try:
        async with asyncio.timeout(18):
            return {"url": await integrations.begin_lucid(url)}
    except (ValueError, RuntimeError, httpx.HTTPError, TimeoutError) as error:
        raise _connection_error(error) from error


@router.get("/auth/mcp/lucid/callback", name="lucid_mcp_callback")
async def lucid_mcp_callback(state: str = "", code: str = "", error: str = ""):
    status = "error"
    try:
        if error or not code:
            integrations.pending.pop(state, None)
        else:
            async with asyncio.timeout(30):
                await integrations.complete_lucid(state, code)
            status = "connected"
    except (ValueError, RuntimeError, httpx.HTTPError, TimeoutError) as exc:
        logger.warning("Lucid MCP authorization failed (%s)", type(exc).__name__)
    return RedirectResponse(f"/?lucid_mcp={status}#system/integrations", status_code=303)
