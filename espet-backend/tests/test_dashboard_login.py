"""Dashboard authentication and firmware compatibility."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from config import settings
from main import app


class DashboardLoginTest(TestCase):
    @patch.object(settings, "dashboard_master_password", "test-password")
    @patch.object(settings, "device_api_key", "test-device-key")
    def test_dashboard_login(self):
        client = TestClient(app, base_url="https://testserver", follow_redirects=False)
        device = {"Authorization": "Bearer test-device-key"}

        assert client.get("/").headers["location"] == "/login"
        assert client.get("/static/index.html").status_code == 401
        assert client.get("/login").status_code == 200
        assert client.get("/static/vendor/app/%2e%2e/%2e%2e/stt.html").status_code == 401
        with self.assertRaises(WebSocketDisconnect):
            with client.websocket_connect("wss://testserver/api/cloud/ws/chat"):
                self.fail("Anonymous browser WebSocket was accepted")
        assert client.get("/api/camera/last-photo", headers=device).status_code == 401
        assert client.get("/api/cloud/gateway-config", headers=device).status_code == 401
        assert client.get("/api/tools", headers=device).status_code == 200
        assert client.get("/health").status_code == 200

        denied = client.post("/login", data={"password": "wrong"})
        assert denied.headers["location"] == "/login?error=password"
        response = client.post("/login", data={"password": "test-password"})
        assert response.headers["location"] == "/"
        assert "HttpOnly" in response.headers["set-cookie"]
        assert "Secure" in response.headers["set-cookie"]
        assert client.get("/").status_code == 200
        assert client.get("/api/tools").status_code == 200
        assert client.get("/api/cloud/gateway-config").status_code == 200
        with client.websocket_connect("wss://testserver/api/cloud/ws/chat", headers={"Origin": "https://testserver"}) as socket:
            assert socket.receive_json()["type"] == "init"
        with self.assertRaises(WebSocketDisconnect):
            with client.websocket_connect("wss://testserver/api/cloud/ws/chat", headers={"Origin": "https://other.example"}):
                self.fail("Cross-origin browser WebSocket was accepted")
        token = client.cookies.get("espet_dashboard_session")
        assert client.post("/logout", headers={"Origin": "https://other.example"}).status_code == 403
        assert client.post("/logout").headers["location"] == "/login"
        assert client.get("/api/tools").status_code == 401
        assert client.get("/api/tools", headers={"Cookie": f"espet_dashboard_session={token}"}).status_code == 401

    @patch.object(settings, "dashboard_master_password", "")
    def test_missing_password_fails_closed(self):
        client = TestClient(app, follow_redirects=False)
        assert client.post("/login", data={"password": ""}).headers["location"] == "/login?error=setup"
        assert client.get("/").headers["location"] == "/login"


class SectionRailHitTestTest(TestCase):
    """The rail's fixed-position box must not capture clicks meant for cards."""

    def _rule(self, src: str, name: str) -> str:
        head, tail = src.split(f"  {name}: css`", 1)
        return tail.split("  `,", 1)[0]

    def test_rail_container_is_click_through(self):
        root = Path(__file__).resolve().parents[1]
        src = (root / "src/components/SectionRail.tsx").read_text(encoding="utf-8")

        rail = self._rule(src, "rail")
        assert "position: fixed" in rail
        assert "pointer-events: none;" in rail, "rail nav box would swallow clicks on card buttons"
        assert "pointer-events: auto;" in self._rule(src, "dot"), "dots must stay clickable"

        chunks = list((root / "static/vendor/app/chunks").glob("AssistantPage-*.js"))
        assert chunks, "AssistantPage bundle is missing"
        assert any(
            "only the dots are hit targets" in chunk.read_text(encoding="utf-8", errors="ignore")
            for chunk in chunks
        ), "committed dashboard bundle is stale — rerun npm run build:app"

