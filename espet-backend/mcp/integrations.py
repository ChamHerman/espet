"""Connections and tool discovery for the ESPET MCP Marketplace."""

import asyncio
import base64
import hashlib
import json
import os
import re
import secrets
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken

from config import settings
from mcp.public_endpoint import public_https_url
from mcp.streamable import AuthorizationRequired, SessionExpired, StreamableMCP

LUCID_DIAGRAM_CREATORS = {
    "lucid__lucid_create_diagram_from_mermaid",
    "lucid__lucid_create_diagram_from_specification",
}
LUCID_ORIGIN = "https://mcp.lucid.app"
LUCID_URL = f"{LUCID_ORIGIN}/mcp"
GITHUB_URL = "https://api.githubcopilot.com/mcp/x/all"
CUSTOM_ID = re.compile(r"custom-[0-9a-f]{16}")
LUCID_METADATA = f"{LUCID_ORIGIN}/.well-known/oauth-authorization-server"


def _atomic_private_write(path: Path, data: bytes) -> None:
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


class CredentialStore:
    def __init__(self, directory: Path):
        self.directory = directory
        self.key_lock = threading.Lock()

    def _cipher(self) -> Fernet:
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        key_path = self.directory / "credential.key"
        with self.key_lock:
            if not key_path.exists():
                _atomic_private_write(key_path, Fernet.generate_key())
        return Fernet(key_path.read_bytes())

    def load(self, provider: str) -> dict | None:
        path = self.directory / f"{provider}.enc"
        if not path.exists():
            return None
        return json.loads(self._cipher().decrypt(path.read_bytes()))

    def save(self, provider: str, credentials: dict) -> None:
        data = self._cipher().encrypt(json.dumps(credentials).encode())
        _atomic_private_write(self.directory / f"{provider}.enc", data)

    def custom_ids(self) -> list[str]:
        return sorted(path.stem for path in self.directory.glob("custom-*.enc")
                      if CUSTOM_ID.fullmatch(path.stem))

    def delete(self, provider: str) -> None:
        (self.directory / f"{provider}.enc").unlink(missing_ok=True)


@dataclass
class Integration:
    name: str
    url: str
    label: str
    custom: bool = False
    registry_name: str | None = None
    session: StreamableMCP | None = None
    tools: dict[str, dict] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    error: str | None = None


class Integrations:
    def __init__(self, directory: Path):
        self.providers = {
            "github": Integration("github", GITHUB_URL, "GitHub"),
            "lucid": Integration("lucid", LUCID_URL, "Lucidchart"),
        }
        self.store = CredentialStore(directory)
        self.pending: dict[str, tuple[float, dict]] = {}

    def status(self) -> list[dict]:
        return [{
            "id": p.name, "name": p.label, "connected": p.session is not None,
            "tool_count": len(p.tools), "error": p.error,
            "kind": "custom" if p.custom else "featured",
            "host": public_https_url(p.url).host if p.custom else None,
            "registry_name": p.registry_name,
        } for p in self.providers.values()]

    def catalog(self) -> list[dict]:
        return [
            {
                "name": f"{p.name}__{name}", "server": p.name,
                "description": tool.get("description") or "", "server_label": p.label,
                "input_schema": tool["inputSchema"],
            }
            for p in self.providers.values() for name, tool in p.tools.items()
        ]

    def lookup(self, qualified_name: str) -> tuple[Integration, str]:
        provider, _, name = qualified_name.partition("__")
        if provider not in self.providers or not name:
            raise ValueError("Choose a tool ID returned by mcp_find_tools.")
        return self.providers[provider], name

    def resolve(self, tool_id: str) -> tuple[Integration, str, str]:
        """Resolve an exact or unprefixed/normalized tool_id across connected MCPs."""
        candidate = (tool_id or "").strip()
        provider_id, sep, raw_name = candidate.partition("__")
        if sep and provider_id in self.providers and raw_name:
            provider = self.providers[provider_id]
            if raw_name in provider.tools or not provider.session:
                return provider, raw_name, candidate

        # Auto-resolve unprefixed or case/separator-varied names when unique.
        target = (raw_name if sep else candidate).casefold().replace("-", "_")
        exact_matches: list[tuple[Integration, str, str]] = []
        norm_matches: list[tuple[Integration, str, str]] = []
        all_candidates: list[str] = []
        for provider in self.providers.values():
            if not provider.session or not provider.tools:
                continue
            for name in provider.tools:
                qid = f"{provider.name}__{name}"
                all_candidates.append(qid)
                if name == (raw_name if sep else candidate):
                    exact_matches.append((provider, name, qid))
                elif name.casefold().replace("-", "_") == target:
                    norm_matches.append((provider, name, qid))

        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(norm_matches) == 1:
            return norm_matches[0]

        if not all_candidates:
            raise ValueError("Choose a tool ID returned by mcp_find_tools.")

        words = [w for w in target.replace("_", " ").split() if len(w) > 1]
        scored = []
        for qid in all_candidates:
            qnorm = qid.casefold().replace("-", "_")
            score = sum(w in qnorm for w in words)
            if score > 0:
                scored.append((score, qid))
        scored.sort(key=lambda item: item[0], reverse=True)
        suggestions = [qid for _, qid in scored[:3]]
        if suggestions:
            raise ValueError(
                f"Unknown tool_id '{candidate}'. Closest matches: {', '.join(suggestions)}"
            )
        raise ValueError("Choose a tool ID returned by mcp_find_tools.")

    async def _connect(self, p: Integration, credentials: dict) -> None:
        session = StreamableMCP(p.url, credentials["access_token"], public_only=p.custom)
        async with asyncio.timeout(20):
            tools = await session.discover()
        await asyncio.to_thread(self.store.save, p.name, credentials)
        p.tools = {tool["name"]: tool for tool in tools}
        p.session = session
        p.error = None

    async def connect_github(self, token: str) -> None:
        p = self.providers["github"]
        async with p.lock:
            await self._connect(p, {"access_token": token})

    async def add_custom(
        self, label: str, endpoint: str, token: str, *, registry_name: str | None = None,
    ) -> None:
        endpoint = str(public_https_url(endpoint))
        identifier = f"custom-{secrets.token_hex(8)}"
        provider = Integration(identifier, endpoint, label, custom=True, registry_name=registry_name)
        await self._connect(provider, {"access_token": token, "url": endpoint, "label": label,
                                       "registry_name": registry_name})
        self.providers[identifier] = provider

    async def refresh(self, provider: str) -> None:
        p = self.providers[provider]
        async with p.lock:
            credentials = await asyncio.to_thread(self.store.load, provider)
            if not credentials:
                raise ValueError("Connect this integration first.")
            try:
                if provider == "lucid":
                    credentials = await self._refresh_lucid(credentials)
                await self._connect(p, credentials)
            except AuthorizationRequired:
                p.session = None
                p.tools = {}
                p.error = "Authorization failed. Reconnect this integration."
                raise

    async def restore(self) -> None:
        for identifier in await asyncio.to_thread(self.store.custom_ids):
            try:
                credentials = await asyncio.to_thread(self.store.load, identifier)
                if credentials:
                    url = str(public_https_url(credentials["url"]))
                    self.providers[identifier] = Integration(
                        identifier, url, credentials["label"], custom=True,
                        registry_name=credentials.get("registry_name"),
                    )
            except (KeyError, ValueError, TypeError, OSError, InvalidToken):
                continue

        connections = asyncio.Semaphore(4)

        async def load(p: Integration) -> None:
            try:
                async with connections:
                    if await asyncio.to_thread(self.store.load, p.name):
                        await self.refresh(p.name)
            except Exception:
                p.error = "Connection could not be restored. Refresh or reconnect."

        await asyncio.gather(*(load(p) for p in self.providers.values()))

    async def disconnect(self, provider: str) -> None:
        p = self.providers[provider]
        async with p.lock:
            await asyncio.to_thread(self.store.delete, provider)
            p.session = None
            p.tools = {}
            p.error = None
            if p.custom:
                self.providers.pop(provider, None)
            if provider == "lucid":
                self.pending.clear()

    async def call(self, qualified_name: str, arguments: dict) -> dict:
        p, name = self.lookup(qualified_name)
        timeout = 90 if qualified_name in LUCID_DIAGRAM_CREATORS else 30
        async with asyncio.timeout(timeout), p.lock:
            if not p.session or name not in p.tools:
                raise ValueError("This MCP tool is unavailable. Check the connection or refresh its tools.")
            try:
                if p.name == "lucid":
                    credentials = await asyncio.to_thread(self.store.load, p.name)
                    updated = await self._refresh_lucid(credentials)
                    if updated["access_token"] != p.session.token:
                        await self._connect(p, updated)
                return await p.session.request("tools/call", {"name": name, "arguments": arguments}, read_timeout=timeout)
            except SessionExpired:
                # A failed write may already have reached the service. Refresh
                # discovery for subsequent requests without replaying the call.
                p.session = None
                p.tools = {}
                p.error = "MCP session expired. Refresh the connection."
                raise


    async def begin_lucid(self, redirect_uri: str) -> str:
        async with self.providers["lucid"].lock:
            return await self._register_lucid(redirect_uri)

    async def _register_lucid(self, redirect_uri: str) -> str:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(LUCID_METADATA)
            response.raise_for_status()
            metadata = response.json()
            endpoints = {key: metadata[key] for key in (
                "authorization_endpoint", "registration_endpoint", "token_endpoint"
            )}
            for url in endpoints.values():
                if urlsplit(url).scheme != "https" or urlsplit(url).netloc != "mcp.lucid.app":
                    raise RuntimeError("Unexpected Lucid OAuth endpoint.")
            response = await client.post(endpoints["registration_endpoint"], json={
                "client_name": "ESPET",
                "redirect_uris": [redirect_uri],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            })
            response.raise_for_status()
            client_id = response.json()["client_id"]

        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        state = secrets.token_urlsafe(32)
        context = {"client_id": client_id, "redirect_uri": redirect_uri,
                   "verifier": verifier, "token_endpoint": endpoints["token_endpoint"]}
        now = time.monotonic()
        self.pending = {key: value for key, value in self.pending.items() if value[0] > now}
        self.pending[state] = (now + 600, context)
        return endpoints["authorization_endpoint"] + "?" + urlencode({
            "response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri,
            "code_challenge": challenge, "code_challenge_method": "S256",
            "state": state, "resource": LUCID_URL, "scope": "offline_access",
        })

    async def complete_lucid(self, state: str, code: str) -> None:
        p = self.providers["lucid"]
        async with p.lock:
            pending = self.pending.pop(state, None)
            if not pending or pending[0] <= time.monotonic():
                raise ValueError("The Lucid authorization expired. Connect again.")
            _, context = pending
            credentials = await self._lucid_token(context, {
                "grant_type": "authorization_code", "code": code,
                "redirect_uri": context["redirect_uri"], "code_verifier": context["verifier"],
            })
            await self._connect(p, credentials)

    async def _refresh_lucid(self, credentials: dict) -> dict:
        if not credentials:
            raise AuthorizationRequired("Connect Lucidchart again.")
        if credentials["expires_at"] > time.time() + 30:
            return credentials
        if not credentials.get("refresh_token"):
            raise AuthorizationRequired("Lucidchart authorization expired. Connect again.")
        updated = await self._lucid_token(credentials, {
            "grant_type": "refresh_token", "refresh_token": credentials["refresh_token"],
        })
        # A refresh may rotate the token even when later discovery fails.
        await asyncio.to_thread(self.store.save, "lucid", updated)
        return updated

    @staticmethod
    async def _lucid_token(context: dict, fields: dict) -> dict:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.post(context["token_endpoint"], data={
                **fields, "client_id": context["client_id"], "resource": LUCID_URL,
            })
        if response.status_code in (400, 401, 403):
            raise AuthorizationRequired("Lucidchart authorization failed. Connect again.")
        response.raise_for_status()
        token = response.json()
        return {
            "client_id": context["client_id"], "token_endpoint": context["token_endpoint"],
            "access_token": token["access_token"],
            "refresh_token": token.get("refresh_token") or context.get("refresh_token"),
            "expires_at": time.time() + float(token.get("expires_in", 3600)),
        }


integrations = Integrations(Path(settings.db_path).with_name("mcp-integrations"))
