"""Streamable HTTP sessions for the Dashboard's managed MCP providers."""

import json

from mcp.public_endpoint import resolve_public_endpoint

import httpx


class SessionExpired(RuntimeError):
    pass


class AuthorizationRequired(RuntimeError):
    pass


class StreamableMCP:
    def __init__(self, url: str, token: str, *, public_only: bool = False):
        self.url = url
        self.token = token
        self.public_only = public_only
        self.session_id: str | None = None
        self.protocol = "2025-11-25"
        self.request_id = 0

    async def request(self, method: str, params: dict | None = None, *, read_timeout: float = 10) -> dict:
        headers = {
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": self.protocol,
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if self.session_id:
            headers["MCP-Session-Id"] = self.session_id
        self.request_id += 1
        message = {"jsonrpc": "2.0", "method": method}
        notification = method == "notifications/initialized"
        if not notification:
            message["id"] = self.request_id
        if params is not None:
            message["params"] = params

        url = self.url
        extensions = None
        if self.public_only:
            url, headers["Host"], server_name = await resolve_public_endpoint(url)
            extensions = {"sni_hostname": server_name}

        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, read=read_timeout), trust_env=not self.public_only) as client:
            async with client.stream("POST", url, headers=headers, json=message,
                                     extensions=extensions, follow_redirects=False) as response:
                if response.status_code in (401, 403):
                    raise AuthorizationRequired(
                        f"MCP authorization failed (HTTP {response.status_code}). Check account permissions."
                    )
                if response.status_code == 404 and self.session_id:
                    raise SessionExpired("The MCP session expired. Refresh the connection.")
                if not response.is_success:
                    raise RuntimeError(f"MCP server returned HTTP {response.status_code}.")
                if method == "initialize":
                    self.session_id = response.headers.get("MCP-Session-Id")
                if notification:
                    return {}
                if response.headers.get("content-type", "").startswith("text/event-stream"):
                    reply = await self._read_event(response, message["id"])
                else:
                    data = bytearray()
                    async for chunk in self._bounded_response(response):
                        data.extend(chunk)
                    reply = json.loads(data)

        if not isinstance(reply, dict) or reply.get("id") != message["id"]:
            raise RuntimeError("MCP server returned an unexpected response.")
        if isinstance(reply.get("error"), dict):
            raise RuntimeError(str(reply["error"].get("message") or "MCP request failed."))
        if not isinstance(reply.get("result"), dict):
            raise RuntimeError("MCP server returned an invalid result.")
        return reply["result"]

    @staticmethod
    async def _bounded_response(response: httpx.Response):
        total = 0
        async for chunk in response.aiter_bytes():
            total += len(chunk)
            if total > 4 * 1024 * 1024:
                raise RuntimeError("MCP response exceeds 4 MiB.")
            yield chunk

    @classmethod
    async def _read_event(cls, response: httpx.Response, request_id: int) -> dict:
        buffer = bytearray()
        data: list[bytes] = []
        # Read network chunks immediately so an open SSE stream can deliver a
        # short event without waiting to fill a large buffer.
        async for chunk in cls._bounded_response(response):
            buffer.extend(chunk)
            lines = buffer.split(b"\n")
            buffer = lines.pop()
            for line in lines:
                line = line.rstrip(b"\r")
                if line.startswith(b"data:"):
                    data.append(line[5:].removeprefix(b" "))
                elif not line and data:
                    message = json.loads(b"\n".join(data))
                    data.clear()
                    if isinstance(message, dict) and message.get("id") == request_id:
                        return message
        raise RuntimeError("MCP event stream ended before the response arrived.")

    async def discover(self) -> list[dict]:
        result = await self.request("initialize", {
            "protocolVersion": self.protocol,
            "capabilities": {},
            "clientInfo": {"name": "ESPET", "version": "1.0"},
        })
        if isinstance(result.get("protocolVersion"), str):
            self.protocol = result["protocolVersion"]
        await self.request("notifications/initialized")

        tools: dict[str, dict] = {}
        cursor = None
        seen_cursors = set()
        while True:
            page = await self.request("tools/list", {"cursor": cursor} if cursor else {})
            entries = page.get("tools")
            if not isinstance(entries, list):
                raise RuntimeError("MCP server returned an invalid tool list.")
            for tool in entries:
                if (not isinstance(tool, dict) or not isinstance(tool.get("name"), str)
                        or not tool["name"] or not isinstance(tool.get("inputSchema"), dict)
                        or not isinstance(tool.get("description") or "", str)):
                    raise RuntimeError("MCP server returned an invalid tool definition.")
                tools[tool["name"]] = tool
            cursor = page.get("nextCursor")
            if not cursor:
                return list(tools.values())
            if not isinstance(cursor, str) or cursor in seen_cursors:
                raise RuntimeError("MCP tool discovery returned a repeated cursor.")
            seen_cursors.add(cursor)
