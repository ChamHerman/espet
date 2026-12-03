"""Read-only browsing of the official MCP Registry."""

import time
from collections import OrderedDict
from urllib.parse import urlsplit

import httpx

from mcp.public_endpoint import public_https_url

REGISTRY_URL = "https://registry.modelcontextprotocol.io/v0.1/servers"
OFFICIAL_META = "io.modelcontextprotocol.registry/official"
FEATURED = {"io.github.github/github-mcp-server", "app.lucid.mcp/lucid"}
CACHE_SECONDS = 300


def _is_compatible_remote(remote: dict) -> str | None:
    url = remote.get("url")
    if (remote.get("type") != "streamable-http" or not isinstance(url, str)
            or len(url) > 2048 or any(character in url for character in "{}")):
        return None
    try:
        endpoint = str(public_https_url(url))
    except ValueError:
        return None
    for header in remote.get("headers") or []:
        if header.get("isRequired") is not True:
            continue
        value = header.get("value") or ""
        if (header.get("name", "").lower() != "authorization"
                or (value and not value.lower().startswith("bearer "))):
            return None
    return endpoint


def _details_url(server: dict) -> str | None:
    for value in (server.get("websiteUrl"), (server.get("repository") or {}).get("url")):
        if not isinstance(value, str):
            continue
        try:
            parts = urlsplit(value)
            if parts.scheme == "https" and parts.hostname and parts.username is None:
                return value
        except ValueError:
            continue
    return None


def _normalize(record: dict) -> dict | None:
    official = (record.get("_meta") or {}).get(OFFICIAL_META) or {}
    if official.get("status") != "active":
        return None
    server = record.get("server") or {}
    name = server.get("name")
    if not isinstance(name, str) or name in FEATURED:
        return None
    remotes = server.get("remotes") or []
    endpoints = list(dict.fromkeys(
        endpoint for remote in remotes if (endpoint := _is_compatible_remote(remote))
    ))
    if endpoints:
        availability = "remote"
    elif not remotes and server.get("packages"):
        availability = "local"
    elif any(remote.get("type") == "streamable-http" for remote in remotes):
        availability = "setup"
    else:
        availability = "unsupported"
    return {
        "name": name,
        "title": (server.get("title") or name.rsplit("/", 1)[-1])[:80],
        "description": (server.get("description") or "")[:500],
        "availability": availability,
        "endpoints": endpoints,
        "details_url": _details_url(server),
    }


class RegistryBrowser:
    def __init__(self):
        self._pages: OrderedDict[tuple[str, str], tuple[float, dict]] = OrderedDict()

    async def browse(self, search: str, cursor: str) -> dict:
        key = (search.casefold(), cursor)
        cached = self._pages.get(key)
        if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
            self._pages.move_to_end(key)
            return cached[1]

        params = {"version": "latest", "limit": 12}
        if search:
            params["search"] = search
        if cursor:
            params["cursor"] = cursor
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                response = await client.get(REGISTRY_URL, params=params)
                response.raise_for_status()
                body = response.json()
            servers = [entry for record in body["servers"] if (entry := _normalize(record))]
            next_cursor = (body.get("metadata") or {}).get("nextCursor")
            page = {"servers": servers, "next_cursor": next_cursor if next_cursor != cursor else None,
                    "stale": False}
        except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
            if cached:
                return {**cached[1], "stale": True}
            raise RuntimeError("The MCP Registry is unavailable. Try again later.") from None

        self._pages[key] = (time.monotonic(), page)
        self._pages.move_to_end(key)
        if len(self._pages) > 64:
            self._pages.popitem(last=False)
        return page


registry_browser = RegistryBrowser()
