import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch, MagicMock

import httpx
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

import config_store
from api.camera_router import _clean_oled_line, router as camera_router, vision_query
from api.cloud_router import _broadcast_to_web_chat
from api.config_router import router as config_router
from auth.dashboard_auth import DashboardAuthMiddleware
from config import settings


class TestCameraVision(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("api.camera_router.LAST_PHOTO_PATH", Path(directory) / "last-photo.jpg"))

    def test_button_defaults_to_web_even_with_a_telegram_binding(self):
        async def exercise():
            request = MagicMock(spec=Request)
            request.body = AsyncMock(return_value=b"photo")
            request.headers = {"x-photo-origin": "button"}
            gateway = MagicMock()
            gateway.send_photo = AsyncMock(return_value=True)
            with (
                patch("api.camera_router.get_gateway", return_value=gateway),
                patch("api.camera_router.registry.primary_chat_for_device", return_value="-100"),
                patch("config_store.get_config", return_value={"device": {}}),
                patch("api.camera_router._broadcast_to_web_chat", new_callable=AsyncMock, return_value=True) as web,
            ):
                result = await vision_query(request, query="", device_id="ESP-1")
                self.assertEqual(result["oled_l2"], "Web Chat")
                gateway.send_photo.assert_not_awaited()
                web.assert_awaited_once()

        asyncio.run(exercise())

    def test_routed_photo_api_persists_web_photos_without_open_tabs(self):
        app = FastAPI()
        app.add_middleware(DashboardAuthMiddleware)
        app.include_router(camera_router)
        client = TestClient(app)
        headers = {
            "Authorization": "Bearer photo-test-key",
            "X-Device-Id": "ESP-1",
            "X-Photo-Origin": "button",
        }
        history = []
        with (
            patch.object(settings, "device_api_key", "photo-test-key"),
            patch("config_store.get_config", return_value={"device": {}}),
            patch("api.cloud_router._web_chat_clients", set()),
            patch("api.cloud_router._web_chat_history", history),
            patch("api.cloud_router._save_chat_history", return_value=True),
        ):
            for body in (b"first", b"second"):
                response = client.post("/api/camera/routed-vision-query", content=body, headers=headers)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["delivered"], {"web": True, "telegram": False})
            self.assertNotEqual(history[0]["image"], history[1]["image"])
            self.assertEqual(client.get(history[0]["image"], headers=headers).status_code, 401)

    def test_button_delivery_and_original_telegram_chat(self):
        async def exercise():
            request = MagicMock(spec=Request)
            request.body = AsyncMock(return_value=b"photo")
            gateway = MagicMock()
            gateway.send_photo = AsyncMock(return_value=True)
            config = {"device": {"photo_destination": "both", "photo_telegram_chat_id": "-200"}}
            chats = ["-100", "-200"]
            with (
                patch("config_store.get_config", return_value=config),
                patch("api.camera_router.get_gateway", return_value=gateway),
                patch("api.camera_router.registry.chats_for_device", return_value=chats),
                patch("api.camera_router._broadcast_to_web_chat", new_callable=AsyncMock, return_value=True) as web,
            ):
                request.headers = {"x-photo-origin": "button"}
                result = await vision_query(request, query="", device_id="ESP-1")
                self.assertEqual(result["oled_l2"], "Web + Telegram")
                self.assertEqual(gateway.send_photo.await_args.args[0], "-200")
                gateway.send_photo.reset_mock()
                web.reset_mock()

                request.headers = {"x-photo-origin": "telegram", "x-photo-chat-id": "-100"}
                result = await vision_query(request, query="", device_id="ESP-1")
                self.assertEqual(result["delivered"], {"web": False, "telegram": True})
                self.assertIsNone(result["image_url"])
                web.assert_not_awaited()
                self.assertEqual(gateway.send_photo.await_args.args[0], "-100")
                gateway.send_photo.reset_mock()

                chats.remove("-200")
                request.headers = {"x-photo-origin": "button"}
                result = await vision_query(request, query="", device_id="ESP-1")
                self.assertEqual(result["oled_l2"], "Web Chat")
                gateway.send_photo.assert_not_awaited()

        asyncio.run(exercise())

    def test_device_settings_validate_and_persist_photo_destination(self):
        app = FastAPI()
        app.include_router(config_router)
        client = TestClient(app)
        headers = {"Authorization": "Bearer photo-test-key"}
        path = "/api/ui/device?device_id=ESP-1"
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(settings, "device_api_key", "photo-test-key"),
            patch.object(config_store, "_DATA_DIR", Path(directory)),
            patch.object(config_store, "_CONFIG_FILE", Path(directory) / "config.json"),
            patch("api.config_router.registry.chats_for_device", return_value=["-100"]),
            patch("api.config_router.notify_device_sync", new_callable=AsyncMock),
        ):
            initial = client.get("/api/config?device_id=ESP-1", headers=headers)
            self.assertEqual(initial.json()["device"]["photo_destination"], "web")
            invalid = client.put(path, json={"photo_destination": "both", "photo_telegram_chat_id": "-200"}, headers=headers)
            self.assertEqual(invalid.status_code, 422)
            valid = client.put(path, json={"photo_destination": "both", "photo_telegram_chat_id": "-100"}, headers=headers)
            self.assertEqual(valid.status_code, 200, valid.text)
            saved = client.get("/api/config?device_id=ESP-1", headers=headers)
            self.assertEqual(saved.json()["device"]["photo_telegram_chat_id"], "-100")

    def test_web_keeps_vision_answer_and_skips_only_its_camera_acknowledgement(self):
        async def exercise():
            ws = MagicMock()
            ws.send_text = AsyncMock()
            history = []
            ack = "I've taken a photo! Please check the chat to see what I captured."
            image = "/api/camera/last-photo?t=1"
            with (
                patch("api.cloud_router._web_chat_clients", {ws}),
                patch("api.cloud_router._web_chat_history", history),
                patch("api.cloud_router._save_chat_history"),
            ):
                await _broadcast_to_web_chat("dashboard", "I see a pale wall.", image, device_id="ESP-1")
                await _broadcast_to_web_chat("dashboard", ack, device_id="ESP-1")
                self.assertEqual(len(history), 1)
                ws.send_text.assert_awaited_once()
                message = json.loads(ws.send_text.await_args.args[0])["message"]
                self.assertEqual(message["image"], image)
                self.assertEqual(message["text"], "I see a pale wall.")

                extra = "I've taken a photo! I also set a timer for five minutes."
                await _broadcast_to_web_chat("dashboard", extra, device_id="ESP-1")
                self.assertEqual(history[-1]["text"], extra)

                await _broadcast_to_web_chat("dashboard", "", image, device_id="ESP-1")
                await _broadcast_to_web_chat("dashboard", ack, device_id="ESP-2")
                self.assertEqual(history[-1]["text"], ack)

        asyncio.run(exercise())

    def test_web_snapshot_contains_photo_without_stock_confirmation(self):
        async def exercise():
            request = MagicMock(spec=Request)
            request.body = AsyncMock(return_value=b"snapshot")
            request.headers = {}
            with (
                patch("api.camera_router.rotate_jpeg_bytes", return_value=b"snapshot"),
                patch("api.camera_router.get_gateway", return_value=None),
                patch("api.camera_router._broadcast_to_web_chat", new_callable=AsyncMock) as broadcast,
            ):
                result = await vision_query(request, query="", device_id="ESP-1")
                self.assertTrue(result["rule_based"])
                self.assertTrue(result["image_url"].startswith("/api/camera/chat-photo/"))
                broadcast.assert_awaited_once_with("dashboard", "", result["image_url"], device_id="ESP-1")

        asyncio.run(exercise())

    def test_clean_oled_line(self):
        self.assertEqual(_clean_oled_line(""), "")
        self.assertEqual(_clean_oled_line("Hello World!"), "Hello World!")
        self.assertEqual(_clean_oled_line("This line is way too long for sixteen chars"), "This line is way")
        self.assertEqual(_clean_oled_line("你好世界 Hello"), "Hello")
        self.assertEqual(_clean_oled_line("Line 1\nwith newline"), "Line 1 with newl")

    async def _run_vision_query_json(self):
        fake_jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 20
        mock_request = MagicMock(spec=Request)
        mock_request.body = AsyncMock(return_value=fake_jpeg)
        mock_request.headers = {}

        mock_gw = MagicMock()
        mock_gw.send_photo = AsyncMock(return_value=True)
        mock_gw.send_text = AsyncMock(return_value=True)

        json_payload = {
            "choices": [
                {
                    "message": {
                        "content": '{"oled": ["Seeing pale wall", "Hand in front"], "reply": "I see a pale wall."}'
                    }
                }
            ]
        }
        mock_http_resp = httpx.Response(
            200,
            json=json_payload,
            request=httpx.Request("POST", "https://api.test.com/v1/chat/completions"),
        )

        with patch("api.camera_router.get_gateway", return_value=mock_gw):
            with patch("api.camera_router.registry.primary_chat_for_device", return_value="123456"):
                with (
                    patch("httpx.AsyncClient.post", return_value=mock_http_resp),
                    patch("api.camera_router._broadcast_to_web_chat", new_callable=AsyncMock) as broadcast,
                ):
                    res = await vision_query(mock_request, query="What is this?", device_id="ESP-112233")
                    self.assertTrue(res["ok"])
                    self.assertEqual(res["reply"], "I see a pale wall.")
                    self.assertEqual(res["oled_l1"], "Seeing pale wall")
                    self.assertEqual(res["oled_l2"], "Hand in front")

                    # Verify Telegram gateway calls
                    mock_gw.send_photo.assert_awaited_once()
                    mock_gw.send_text.assert_awaited_once_with("123456", "🤖 ESPET: I see a pale wall.")
                    args, kwargs = broadcast.await_args
                    self.assertEqual(args[:2], ("dashboard", "🤖 ESPET: I see a pale wall."))
                    self.assertTrue(args[2].startswith("/api/camera/chat-photo/"))
                    self.assertEqual(kwargs["device_id"], "ESP-112233")

    def test_vision_query_json(self):
        asyncio.run(self._run_vision_query_json())

    async def _run_vision_query_markdown_codeblock(self):
        fake_jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 20
        mock_request = MagicMock(spec=Request)
        mock_request.body = AsyncMock(return_value=fake_jpeg)
        mock_request.headers = {}

        mock_gw = MagicMock()
        mock_gw.send_photo = AsyncMock(return_value=True)
        mock_gw.send_text = AsyncMock(return_value=True)

        md_content = '```json\n{"oled": ["Pale Surface", "Sticker Centered"], "reply": "I see a pale surface with a sticker."}\n```'
        json_payload = {
            "choices": [
                {
                    "message": {
                        "content": md_content
                    }
                }
            ]
        }
        mock_http_resp = httpx.Response(
            200,
            json=json_payload,
            request=httpx.Request("POST", "https://api.test.com/v1/chat/completions"),
        )

        with patch("api.camera_router.get_gateway", return_value=mock_gw):
            with patch("api.camera_router.registry.primary_chat_for_device", return_value="123456"):
                with patch("httpx.AsyncClient.post", return_value=mock_http_resp):
                    res = await vision_query(mock_request, query="What is this?", device_id="ESP-112233")
                    self.assertTrue(res["ok"])
                    self.assertEqual(res["reply"], "I see a pale surface with a sticker.")
                    self.assertEqual(res["oled_l1"], "Pale Surface")
                    self.assertEqual(res["oled_l2"], "Sticker Centered")
                    mock_gw.send_text.assert_awaited_once_with("123456", "🤖 ESPET: I see a pale surface with a sticker.")

    def test_vision_query_markdown_codeblock(self):
        asyncio.run(self._run_vision_query_markdown_codeblock())


if __name__ == "__main__":
    unittest.main()
