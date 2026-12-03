"""End-to-end MCP Marketplace routes with mocked remote servers."""

import asyncio
import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx
from fastapi import FastAPI

from api import integrations_router, mcp_router, tools_router
from auth.device_auth import verify_device_key
from mcp import agent_tools
from mcp.integrations import Integrations
from mcp.public_endpoint import resolve_public_endpoint
from mcp.registry_browser import OFFICIAL_META, RegistryBrowser

AsyncClient = httpx.AsyncClient
TEST_TOKEN = "github-test-secret"


class MCPIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.integrations = Integrations(Path(self.directory.name))
        self.hosts = []
        self.calls = []
        self.custom_token = "test-custom-token"
        self.custom_status = 200
        self.registry_fails = False
        self.schemas = [
            {"name": f"tool_{i}", "description": f"Tool {i}", "inputSchema": {"type": "object"}}
            for i in range(132)
        ]
        self.schemas.append({
            "name": "issue_write", "description": "Create a GitHub issue",
            "inputSchema": {"type": "object", "required": ["title"]},
        })

        for module in (integrations_router, tools_router, agent_tools):
            replacement = patch.object(module, "integrations", self.integrations)
            replacement.start()
            self.addCleanup(replacement.stop)

        registry = patch.object(integrations_router, "registry_browser", RegistryBrowser())
        registry.start()
        self.addCleanup(registry.stop)

        def upstream_client(*args, **kwargs):
            return AsyncClient(*args, **kwargs, transport=httpx.MockTransport(self.upstream))

        replacement = patch("httpx.AsyncClient", side_effect=upstream_client)
        replacement.start()
        self.addCleanup(replacement.stop)

        app = FastAPI()
        app.dependency_overrides[verify_device_key] = lambda: "test-key"
        for module in (integrations_router, tools_router, mcp_router):
            app.include_router(module.router)
        self.client = await self.enterAsyncContext(AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://localhost:8000",
        ))

    async def upstream(self, request):
        self.hosts.append(request.url.host)
        path = request.url.path
        if request.url.host == "registry.modelcontextprotocol.io":
            self.assertEqual(path, "/v0.1/servers")
            self.assertEqual(request.url.params["version"], "latest")
            self.assertNotIn("authorization", request.headers)
            if self.registry_fails:
                return httpx.Response(503)
            if request.url.params.get("cursor"):
                self.assertEqual(request.url.params["cursor"], "opaque:cursor")
                return httpx.Response(200, json={"servers": [], "metadata": {}})
            def record(name, status="active", **fields):
                return {"server": {"name": name, **fields}, "_meta": {OFFICIAL_META: {"status": status}}}
            remote = {"type": "streamable-http", "url": "https://marketplace.example/mcp"}
            return httpx.Response(200, json={"servers": [
                record("marketplace.example/notes", title="Team Wiki", remotes=[
                    remote, {**remote, "url": "https://marketplace.example/mcp/readonly"},
                ]),
                record("marketplace.example/old", status="deprecated", remotes=[remote]),
                record("marketplace.example/local", packages=[{}]),
                record("marketplace.example/setup", remotes=[{
                    **remote, "headers": [{"name": "X-API-Key", "isRequired": True}],
                }]),
                record("marketplace.example/sse", remotes=[{**remote, "type": "sse"}]),
                record("io.github.github/github-mcp-server", remotes=[remote]),
            ], "metadata": {"nextCursor": "opaque:cursor"}})
        if path == "/.well-known/oauth-authorization-server":
            return httpx.Response(200, json={
                f"{operation}_endpoint": f"https://mcp.lucid.app/oauth/{action}"
                for operation, action in (
                    ("authorization", "authorize"), ("registration", "register"), ("token", "token")
                )
            })
        if path == "/oauth/register":
            body = json.loads(request.content)
            self.assertEqual(body["token_endpoint_auth_method"], "none")
            self.assertEqual(body["redirect_uris"], ["http://localhost:8000/auth/mcp/lucid/callback"])
            return httpx.Response(201, json={"client_id": "lucid-client"})
        if path == "/oauth/token":
            body = parse_qs(request.content.decode())
            self.assertTrue(body["code_verifier"][0])
            self.assertEqual(body["resource"], ["https://mcp.lucid.app/mcp"])
            return httpx.Response(200, json={"access_token": "lucid-access", "expires_in": 3600})

        message = json.loads(request.content)
        method = message["method"]
        is_lucid = request.url.host == "mcp.lucid.app"
        is_custom = request.url.host == "8.8.8.8"
        self.assertEqual(path, "/mcp" if is_lucid or is_custom else "/mcp/x/all")
        token = self.custom_token if is_custom else "lucid-access" if is_lucid else TEST_TOKEN
        self.assertEqual(request.headers.get("authorization"), f"Bearer {token}" if token else None)
        if is_custom:
            self.assertEqual(request.headers["host"], "marketplace.example")
            self.assertEqual(request.extensions["sni_hostname"], "marketplace.example")
            if self.custom_status != 200:
                return httpx.Response(self.custom_status, headers={"Location": "https://other.example/mcp"})
        if method == "initialize":
            return httpx.Response(200, headers={"MCP-Session-Id": "test-session"}, json={
                "jsonrpc": "2.0", "id": message["id"], "result": {"protocolVersion": "2025-11-25"},
            })
        self.assertEqual(request.headers["mcp-session-id"], "test-session")
        if method == "notifications/initialized":
            return httpx.Response(202)
        if method == "tools/list":
            if is_custom:
                result = {"tools": [{
                    "name": "issue_write", "description": "Create a project issue",
                    "inputSchema": {"type": "object"},
                }]}
            elif is_lucid:
                result = {"tools": [{
                    "name": "create_diagram", "description": "Create a flowchart",
                    "inputSchema": {"type": "object"},
                }]}
            elif message["params"].get("cursor"):
                result = {"tools": self.schemas[100:]}
            else:
                result = {"tools": self.schemas[:100], "nextCursor": "second"}
        else:
            self.assertEqual(method, "tools/call")
            self.calls.append(message["params"])
            if message["params"]["arguments"].get("title") == "Denied":
                result = {"isError": True, "content": [{"type": "text", "text": "Permission denied"}]}
            elif message["params"]["name"] == "tool_131":
                result = {"content": [{"type": "text", "text": "長" * 3000}]}
            else:
                result = {"content": [{"type": "text", "text": "Created"}]}

        reply = {"jsonrpc": "2.0", "id": message["id"], "result": result}
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              text=f"event: message\ndata: {json.dumps(reply)}\n\n")

    async def tool(self, name, arguments, device="test-device"):
        response = await self.client.post("/api/mcp/execute", headers={"X-Device-Id": device},
                                          json={"tool_name": name, "arguments": arguments})
        self.assertEqual(response.status_code, 200)
        return response.json()

    async def test_full_catalog_read_write_and_disconnect(self):
        connect = await self.client.post("/api/integrations/github/connect", json={"token": TEST_TOKEN})
        self.assertEqual(connect.status_code, 200)
        self.assertEqual(connect.json()["integrations"][0]["tool_count"], 133)
        self.assertNotIn(TEST_TOKEN, connect.text)
        self.assertNotIn(TEST_TOKEN.encode(), (Path(self.directory.name) / "github.enc").read_bytes())

        device = (await self.client.get("/api/tools")).json()["tools"]
        full = (await self.client.get("/api/tools?catalog=true")).json()["tools"]
        self.assertTrue(any(t["name"] == "mcp_find_tools" for t in device))
        self.assertTrue(any(t["name"] == "github__tool_131" for t in full))

        found = await self.tool("mcp_find_tools", {"query": "create github issue"})
        self.assertEqual(found["result"]["tools"][0]["tool_id"], "github__issue_write")
        schema = await self.tool("mcp_get_tool", {"tool_id": "github__issue_write"})
        self.assertEqual(schema["result"]["input_schema"]["required"], ["title"])
        written = await self.tool("mcp_use_tool", {"tool_id": "github__issue_write", "arguments": {"title": "Demo"}})
        self.assertTrue(written["success"])
        self.assertEqual(self.calls[-1], {"name": "issue_write", "arguments": {"title": "Demo"}})
        failed = await self.tool("mcp_use_tool", {"tool_id": "github__issue_write", "arguments": {"title": "Denied"}})
        self.assertEqual(failed["error"], "Permission denied")

        large = (await self.tool("mcp_use_tool", {"tool_id": "github__tool_131"}))["result"]
        arguments = {"result_id": large["result_id"], "offset": large["next_offset"]}
        self.assertIsNotNone(large["next_offset"])
        self.assertFalse((await self.tool("mcp_read_result", arguments, "other-device"))["success"])
        self.assertTrue((await self.tool("mcp_read_result", arguments))["success"])
        self.assertEqual(len([call for call in self.calls if call["name"] == "tool_131"]), 1)
        self.assertEqual((await self.client.delete("/api/integrations/github")).status_code, 200)
        self.assertFalse((await self.tool("mcp_read_result", arguments))["success"])
        self.assertFalse((await self.tool("mcp_use_tool", {"tool_id": "github__issue_write"}))["success"])

    async def test_lucid_oauth_and_write(self):
        start = await self.client.post("/api/integrations/lucid/authorize")
        self.assertEqual(start.status_code, 200)
        authorize = parse_qs(urlsplit(start.json()["url"]).query)
        self.assertEqual(authorize["code_challenge_method"], ["S256"])
        state = authorize["state"][0]
        callback = await self.client.get("/auth/mcp/lucid/callback", params={"state": state, "code": "test"})
        self.assertIn("lucid_mcp=connected", callback.headers["location"])
        replay = await self.client.get("/auth/mcp/lucid/callback", params={"state": state, "code": "test"})
        self.assertIn("lucid_mcp=error", replay.headers["location"])
        created = await self.tool("mcp_use_tool", {"tool_id": "lucid__create_diagram", "arguments": {"title": "ESPET"}})
        self.assertTrue(created["success"])
        self.assertEqual(self.calls[-1]["name"], "create_diagram")
        restored = Integrations(Path(self.directory.name))
        await restored.restore()
        self.assertEqual(restored.catalog()[0]["name"], "lucid__create_diagram")

    async def test_lucid_browse_surfaces_creators_and_preserves_pagination(self):
        names = [f"misc_{i}" for i in range(8)] + [
            "lucid_create_diagram_from_specification", "lucid_create_diagram_from_mermaid", "lucid_get_script_catalog",
        ]
        self.integrations.providers["lucid"].tools = {
            name: {"description": "", "inputSchema": {}} for name in names
        }
        first = (await self.tool("mcp_find_tools", {"server": "lucid"}))["result"]
        second = (await self.tool("mcp_find_tools", {"server": "lucid", "offset": first["next_offset"]}))["result"]
        ids = [item["tool_id"] for item in first["tools"] + second["tools"]]
        self.assertEqual(ids[:3], ["lucid__" + name for name in names[-3:]])
        self.assertCountEqual(ids, ["lucid__" + name for name in names])
        self.assertIn("mcp_get_tool", first["hint"])

    async def test_cloud_relay_expands_documentation_without_consuming_device_turns(self):
        name = "lucid_create_diagram_from_specification"
        description = "Tool instructions. " * 650
        self.integrations.providers["lucid"].tools[name] = {"description": description, "inputSchema": {}}
        schema = (await self.tool("mcp_get_tool", {"tool_id": f"lucid__{name}"}))["result"]
        reference = {"content": [{"type": "text", "text": "Diagram reference. " * 2400}]}
        provider = self.integrations.providers["lucid"]
        provider.session = object()
        with patch.object(self.integrations, "call", return_value=reference) as call:
            first = (await self.tool("mcp_use_tool", {"tool_id": "lucid__get_mcp_resource",
                          "arguments": {"resource_uri": "lucid://skills/diagram-specification"}}))["result"]
            self.assertIsNotNone(first["next_offset"])
            messages = [{"role": "user", "content": "create a diagram"},
                        {"role": "tool", "content": json.dumps(schema)},
                        {"role": "tool", "content": json.dumps(first)}]
            agent_tools.expand_tool_documentation(messages, "another-device")
            self.assertEqual(json.loads(messages[-1]["content"]), first)
            agent_tools.expand_tool_documentation(messages, "test-device")
            self.assertEqual(json.loads(messages[1]["content"])["description"], description)
            self.assertEqual(json.loads(messages[-1]["content"]), reference)
            call.assert_awaited_once()
            agent_tools.clear_results("lucid")

    async def test_slow_diagram_returns_one_device_scoped_result(self):
        finish = asyncio.Event()
        writes = []

        async def slow_write(tool, arguments):
            writes.append(tool)
            await finish.wait()
            return {"content": [{"type": "text", "text": "diagram link"}]}

        with patch.object(self.integrations, "call", side_effect=slow_write), \
             patch.object(agent_tools, "PENDING_WAIT_SECONDS", 0.05):
            result = await self.tool("mcp_use_tool", {"tool_id": "lucid__lucid_create_diagram_from_mermaid"})
            pending = result["result"]
            self.assertEqual(pending["status"], "pending")
            args = {"result_id": pending["result_id"]}
            self.assertFalse((await self.tool("mcp_read_result", args, "other-device"))["success"])
            finish.set()
            for _ in range(2):
                read = await self.tool("mcp_read_result", args)
                self.assertEqual(read["result"]["content"][0]["text"], "diagram link")
            self.assertEqual(len(writes), 1)
            agent_tools.clear_results("lucid")

    async def test_lucid_drawing_query_recovers_from_no_full_match(self):
        self.integrations.providers["lucid"].tools = {
            "lucid_create_diagram_from_specification": {
                "description": "Draw a diagram with a shape and a label.", "inputSchema": {"type": "object"},
            },
        }
        response = await self.tool("mcp_find_tools", {
            "server": "lucid", "query": "draw shape insert node connect line text label",
        })
        result = response["result"]
        self.assertIn("partial matches", result["hint"])
        self.assertEqual(result["tools"][0]["tool_id"], "lucid__lucid_create_diagram_from_specification")

    async def test_lucid_discovery_ranks_diagram_tools_above_description_matches(self):
        lucid = self.integrations.providers["lucid"]
        lucid.tools = {
            f"other_{index}": {
                "description": "See how to create a diagram from Mermaid or get the script catalog.",
                "inputSchema": {"type": "object"},
            }
            for index in range(8)
        }
        for name in ("lucid_create_blank_document", "lucid_create_diagram_from_mermaid", "lucid_get_script_catalog"):
            lucid.tools[name] = {"description": "", "inputSchema": {"type": "object"}}

        for query, expected in (
            ("create diagram from mermaid", "lucid_create_diagram_from_mermaid"),
            ("get script catalog", "lucid_get_script_catalog"),
        ):
            found = await self.tool("mcp_find_tools", {"query": query, "server": "lucid"})
            self.assertEqual(found["result"]["tools"][0]["tool_id"], f"lucid__{expected}")
            self.assertEqual(found["result"]["next_offset"], 8)

    async def test_custom_connect_search_refresh_restore_and_remove(self):
        loop = asyncio.get_running_loop()
        original = loop.getaddrinfo

        async def resolve(host, *args, **kwargs):
            if host == "marketplace.example":
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))]
            return await original(host, *args, **kwargs)

        with patch.object(loop, "getaddrinfo", side_effect=resolve):
            response = await self.client.post("/api/integrations/custom/connect", json={
                "name": "Team Wiki", "endpoint": "https://marketplace.example/mcp?workspace=private",
                "token": self.custom_token, "registry_name": "marketplace.example/notes",
            })
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(self.custom_token, response.text)
            self.assertNotIn("workspace=private", response.text)
            integration = next(item for item in response.json()["integrations"] if item["kind"] == "custom")
            provider = integration["id"]
            self.assertEqual(integration["host"], "marketplace.example")
            self.assertEqual(integration["registry_name"], "marketplace.example/notes")
            self.assertEqual(integration["tool_count"], 1)

            tool_id = f"{provider}__issue_write"
            found = await self.tool("mcp_find_tools", {"query": "issue", "server": "Team Wiki"})
            self.assertEqual(found["result"]["tools"][0]["tool_id"], tool_id)
            written = await self.tool("mcp_use_tool", {"tool_id": tool_id, "arguments": {"title": "Test"}})
            self.assertTrue(written["success"])
            self.assertEqual((await self.client.post(f"/api/integrations/{provider}/refresh")).status_code, 200)

            restored = Integrations(Path(self.directory.name))
            await restored.restore()
            self.assertEqual(restored.catalog()[0]["name"], tool_id)
            self.assertEqual(restored.providers[provider].registry_name, "marketplace.example/notes")
            self.assertEqual((await self.client.delete(f"/api/integrations/{provider}")).status_code, 200)
            self.assertFalse((await self.tool("mcp_use_tool", {"tool_id": tool_id}))["success"])
            self.assertFalse((Path(self.directory.name) / f"{provider}.enc").exists())

    async def test_custom_endpoint_rules_and_optional_bearer(self):
        loop = asyncio.get_running_loop()
        with patch.object(loop, "getaddrinfo", return_value=[
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443)),
        ]):
            with self.assertRaisesRegex(ValueError, "public"):
                await resolve_public_endpoint("https://marketplace.example/mcp")
        blocked = await self.client.post("/api/integrations/custom/connect", json={
            "name": "Invalid", "endpoint": "http://marketplace.example/mcp",
        })
        self.assertEqual(blocked.status_code, 400)
        self.assertFalse(self.hosts)

        self.custom_token = ""
        with patch.object(loop, "getaddrinfo", return_value=[
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
        ]):
            self.custom_status = 302
            blocked = await self.client.post("/api/integrations/custom/connect", json={
                "name": "Public", "endpoint": "https://marketplace.example/mcp",
            })
            self.assertEqual(blocked.status_code, 400)
            self.assertEqual(self.hosts, ["8.8.8.8"])
            self.custom_status = 200
            added = await self.client.post("/api/integrations/custom/connect", json={
                "name": "Public", "endpoint": "https://marketplace.example/mcp",
            })
            self.assertEqual(added.status_code, 200)

    async def test_registry_search_pagination_filtering_and_cache(self):
        response = await self.client.get("/api/integrations/registry", params={"search": " notes "})
        self.assertEqual(response.status_code, 200)
        page = response.json()
        self.assertEqual([item["availability"] for item in page["servers"]],
                         ["remote", "local", "setup", "unsupported"])
        self.assertEqual(page["servers"][0]["title"], "Team Wiki")
        self.assertEqual(len(page["servers"][0]["endpoints"]), 2)
        self.assertEqual([item["endpoints"] for item in page["servers"][1:]], [[], [], []])
        self.assertEqual(page["next_cursor"], "opaque:cursor")
        cached = await self.client.get("/api/integrations/registry", params={"search": "NOTES"})
        self.assertEqual(cached.json(), page)
        self.assertEqual(self.hosts, ["registry.modelcontextprotocol.io"])
        next_page = await self.client.get("/api/integrations/registry", params={
            "search": "notes", "cursor": page["next_cursor"],
        })
        self.assertIsNone(next_page.json()["next_cursor"])
        self.assertEqual((await self.client.get("/api/integrations/registry?search=no")).status_code, 422)

        self.registry_fails = True
        browser = integrations_router.registry_browser
        browser._pages[("notes", "")] = (float("-inf"), page)
        stale = await self.client.get("/api/integrations/registry?search=notes")
        self.assertTrue(stale.json()["stale"])
        unavailable = await self.client.get("/api/integrations/registry?search=other")
        self.assertEqual(unavailable.status_code, 502)

    async def test_universal_mcp_tool_id_resolution_and_catalog_guidance(self):
        from api import cloud_router

        github = self.integrations.providers["github"]
        github.session = object()
        github.tools = {
            "issue_write": {
                "description": "Create or update a GitHub issue",
                "inputSchema": {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"]},
            }
        }
        lucid = self.integrations.providers["lucid"]
        lucid.session = object()
        lucid.tools = {
            "lucid_create_diagram_from_mermaid": {
                "description": "Create a diagram from Mermaid",
                "inputSchema": {"type": "object", "properties": {"mermaid": {"type": "string"}}, "required": ["mermaid"]},
            }
        }

        # Unprefixed exact name resolves automatically without failing a turn
        resolved = await self.tool("mcp_get_tool", {"tool_id": "issue_write"})
        self.assertTrue(resolved["success"])
        self.assertEqual(resolved["result"]["tool_id"], "github__issue_write")

        # Unknown name returns closest matches hint
        miss = await self.tool("mcp_get_tool", {"tool_id": "github__issue_creat"})
        self.assertFalse(miss["success"])
        self.assertIn("github__issue_write", miss["error"])

        # Universal relay guidance injects Top-K OpenAI tool schemas directly into body["tools"]
        for idx in range(25):
            github.tools[f"misc_tool_{idx}"] = {
                "description": "Unrelated misc action",
                "inputSchema": {"type": "object", "properties": {}},
            }
        body = {
            "tools": [
                {"type": "function", "function": {"name": "mcp_get_tool"}},
                {"type": "function", "function": {"name": "mcp_use_tool"}},
            ],
            "messages": [{"role": "system", "content": "Base prompt"}],
        }
        with patch.object(cloud_router, "integrations", self.integrations):
            cloud_router._add_connected_mcp_capabilities(body, "create an issue on github repo")

        injected = {
            t["function"]["name"]: t["function"]
            for t in body["tools"]
            if t["function"]["name"] not in ("mcp_get_tool", "mcp_use_tool")
        }
        self.assertLessEqual(len(injected), cloud_router._MAX_INJECTED_MCP_TOOLS)
        self.assertIn("github__issue_write", injected)
        self.assertEqual(injected["github__issue_write"]["parameters"]["required"], ["title"])
        sys_prompt = body["messages"][0]["content"]
        self.assertIn("github__issue_write", sys_prompt)
        self.assertIn("do NOT call `mcp_find_tools` or `mcp_get_tool`", sys_prompt)

    async def test_direct_mcp_tool_execution_without_meta_wrapper(self):
        connect = await self.client.post("/api/integrations/github/connect", json={"token": TEST_TOKEN})
        self.assertEqual(connect.status_code, 200)

        direct = await self.tool("github__issue_write", {"title": "Direct Call"})
        self.assertTrue(direct["success"])
        self.assertEqual(self.calls[-1], {"name": "issue_write", "arguments": {"title": "Direct Call"}})

        self.assertEqual((await self.client.delete("/api/integrations/github")).status_code, 200)
        disconnected = await self.tool("github__issue_write", {"title": "Direct Call"})
        self.assertFalse(disconnected["success"])
