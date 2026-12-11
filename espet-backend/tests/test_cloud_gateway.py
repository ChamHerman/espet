"""
Host E2E tests for ESPET hybrid mode (vault/docs/HYBRID_MODE_PLAN.md §4).

No hardware needed:
  - a mock Telegram HTTP server (records sendMessage / sendPhoto calls)
  - the cloud_router app under a real uvicorn server, with a real Telegram
    Gateway poller running inside it
  - a real WebSocket device client (websockets) playing the ESP32 role

Run:  python tests/test_cloud_gateway.py        (from espet-backend/)
  or: python -m pytest tests/test_cloud_gateway.py -v

Covers: TC-01..TC-08  (TC-09 hardware E2E is deferred to build/flash).
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import httpx
import uvicorn
from fastapi import FastAPI, Request, Response
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.cloud_router import router as cloud_router, registry
from api.config_router import router as config_router
from services.device_registry import DeviceRegistry
from services.gateway_settings import GatewaySettings, gateway_settings
from services.telegram_gateway import get_gateway
from config import Settings, settings

DEVICE_KEY = "test-device-key"
# Self-contained: override whatever the developer's local .env contains
settings.device_api_key = DEVICE_KEY
settings.cloud_gateway_enabled = True

# ---------------------------------------------------------------------------
# Mock Telegram server — records calls, hands out scripted updates
# ---------------------------------------------------------------------------

mock_records: dict[str, list] = {"sendMessage": [], "sendPhoto": [], "chatCompletions": []}
mock_queue: list = []                     # updates waiting to be fetched
mock_lock = threading.Lock()

mock_app = FastAPI()


@mock_app.post("/v1/chat/completions")
async def mock_chat_completions(request: Request):
    auth = request.headers.get("authorization", "")
    body = await request.json()
    with mock_lock:
        mock_records["chatCompletions"].append({"auth": auth, "body": body})
    if body.get("model") == "mock-sse-model":
        sse_content = (
            'data: {"id":"1","choices":[{"delta":{"content":"Hello "}}]}\n\n'
            'data: {"id":"2","choices":[{"delta":{"content":"from SSE!"}}]}\n\n'
            'data: [DONE]\n\n'
        )
        return Response(content=sse_content, media_type="text/event-stream")
    if body.get("model") == "mock-bad-model":
        return Response(content="Gateway Error: Not JSON", media_type="text/plain", status_code=200)
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": body.get("model", "gpt-4o-mini"),
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": "Hello from mock cloud LLM!",
                },
                "finish_reason": "stop",
            }
        ],
    }


@mock_app.get("/bot{token}/getUpdates")
def mock_get_updates(token: str, offset: int = 0, timeout: int = 0,
                     limit: int = 10):
    with mock_lock:
        out = list(mock_queue)
        mock_queue.clear()
    return {"ok": True, "result": out}


@mock_app.post("/bot{token}/sendMessage")
async def mock_send_message(token: str, request: Request):
    body = await request.json()
    if len(body["text"].encode("utf-16-le")) // 2 > 4096:
        return Response(
            content='{"ok":false,"description":"Bad Request: message is too long"}',
            status_code=400,
            media_type="application/json",
        )
    mock_records["sendMessage"].append(body)
    return {"ok": True, "result": {"message_id": 999}}


@mock_app.post("/bot{token}/sendPhoto")
async def mock_send_photo(token: str, request: Request):
    form = await request.form()
    photo = form.get("photo")
    content = await photo.read() if photo is not None else b""
    mock_records["sendPhoto"].append({
        "chat_id": form.get("chat_id"),
        "caption": form.get("caption"),
        "photo_len": len(content),
        "photo_head": content[:4],
    })
    return {"ok": True, "result": {"message_id": 998}}


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _serve_in_thread(app: FastAPI, port: int) -> threading.Thread:
    config = uvicorn.Config(app, host="127.0.0.1", port=port,
                            log_level="error", lifespan="on")
    thread = threading.Thread(target=uvicorn.Server(config).run, daemon=True)
    thread.start()
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
            return thread
        except OSError:
            time.sleep(0.05)
    raise RuntimeError("server did not come up in 5s")


# ---------------------------------------------------------------------------
# Gateway app (production wiring in miniature: registry + gateway + router)
# ---------------------------------------------------------------------------

tmp_dir = tempfile.mkdtemp(prefix="espet-gw-test-")
mock_port = _free_port()
_serve_in_thread(mock_app, mock_port)
MOCK_BASE = f"http://127.0.0.1:{mock_port}"

gw_app = FastAPI()
gw_app.include_router(cloud_router)
gw_app.include_router(config_router)


@gw_app.on_event("startup")
async def _start_gateway():
    from services.telegram_gateway import TelegramGateway, set_gateway
    gw = TelegramGateway(
        registry,
        bot_token="TESTTOKEN",
        api_base=MOCK_BASE,
        poll_interval_s=0.3,
        long_poll_s=0,
        offset_path=str(Path(tmp_dir) / "telegram_offset.txt"),
    )
    from services.telegram_gateway import set_gateway as _sg
    _sg(gw)
    gw.start()


@gw_app.on_event("shutdown")
async def _stop_gateway():
    gw = get_gateway()
    if gw:
        await gw.stop()


gw_port = _free_port()
_serve_in_thread(gw_app, gw_port)
GW_BASE = f"ws://127.0.0.1:{gw_port}/api/cloud/ws/device"

http = httpx.Client(base_url=f"http://127.0.0.1:{gw_port}",
                    headers={"Authorization": f"Bearer {DEVICE_KEY}"},
                    timeout=5)


def _reset_state():
    """Fresh registry + mock state per test. Bindings and settings persist to tmp files."""
    registry.connections.clear()
    registry.chat_to_device.clear()
    registry.persist_path = Path(tmp_dir) / "cloud_bindings.json"
    gateway_settings.persist_path = Path(tmp_dir) / "gateway_config.json"
    (Path(tmp_dir) / "gateway_config.json").write_text("{}")
    gateway_settings._load()
    mock_records["sendMessage"].clear()
    mock_records["sendPhoto"].clear()
    with mock_lock:
        mock_records["chatCompletions"].clear()
        mock_queue.clear()


async def _wait_for(predicate, timeout=5.0, step=0.05):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        await asyncio.sleep(step)
    return False


async def _connect_device(device_id: str):
    """Open a device WS and complete the hello handshake. Returns the ws."""
    ws = await connect(f"{GW_BASE}?key={DEVICE_KEY}")
    await ws.send(json.dumps({"type": "hello", "device_id": device_id,
                              "fw": "test"}))
    reply = json.loads(await asyncio.wait_for(ws.recv(), 5))
    assert reply["type"] == "hello_ack", reply
    return ws


# ---------------------------------------------------------------------------
# Test cases
# ---------------------------------------------------------------------------

async def _tc01_auth_reject():
    # no key at all -> server accepts then closes with 4401
    ws = await connect(GW_BASE)
    try:
        await ws.recv()
        raise AssertionError("expected close, got a frame")
    except ConnectionClosed as e:
        assert e.rcvd is not None and e.rcvd.code == 4401, \
            f"expected 4401, got {e.rcvd}"
    # wrong key
    ws = await connect(GW_BASE + "?key=WRONG")
    try:
        await ws.recv()
        raise AssertionError("expected close, got a frame")
    except ConnectionClosed as e:
        assert e.rcvd is not None and e.rcvd.code == 4401


async def _tc02_hello_handshake():
    async with connect(f"{GW_BASE}?key={DEVICE_KEY}") as ws:
        await ws.send(json.dumps({"type": "hello", "device_id": "ESP-TC02",
                                  "fw": "test"}))
        reply = json.loads(await asyncio.wait_for(ws.recv(), 5))
        assert reply["type"] == "hello_ack", reply
        assert reply["device_id"] == "ESP-TC02"


async def _tc03_inbound_routing():
    _reset_state()
    async with connect(f"{GW_BASE}?key={DEVICE_KEY}") as ws:
        await ws.send(json.dumps({"type": "hello", "device_id": "ESP-TC03"}))
        await ws.recv()  # hello_ack

        # queued AFTER connect so the poller routes it to this device
        with mock_lock:
            mock_queue.append({
                "update_id": 101,
                "message": {"message_id": 815, "text": "hi",
                            "chat": {"id": -100, "title": "ESPET FYP"},
                            "from": {"first_name": "J"}}})
        frame = json.loads(await asyncio.wait_for(ws.recv(), 5))
        assert frame["type"] == "message_in", frame
        assert frame["chat_id"] == "-100"
        assert frame["text"] == "hi"
        assert frame["message_id"] == 815
        assert frame["from_name"] == "J"
        assert registry.device_for_chat("-100") == "ESP-TC03"


async def _tc04_outbound_send():
    _reset_state()
    async with connect(f"{GW_BASE}?key={DEVICE_KEY}") as ws:
        await ws.send(json.dumps({"type": "hello", "device_id": "ESP-TC04"}))
        await ws.recv()  # hello_ack
        await ws.send(json.dumps({"type": "message_out",
                                  "chat_id": "-100", "text": "yo"}))
        ok = await _wait_for(
            lambda: any(m.get("chat_id") == "-100" and m.get("text") == "yo"
                        for m in mock_records["sendMessage"]))
        assert ok, f"sendMessage not recorded: {mock_records['sendMessage']}"
        assert len(mock_records["sendMessage"]) == 1


async def _tc04_long_outbound_send():
    _reset_state()
    story = "Once upon a time. " + "\n".join(
        f"{number}: 森林里的小猫 🐈 wandered along the trail."
        for number in range(180)
    )
    async with connect(f"{GW_BASE}?key={DEVICE_KEY}") as ws:
        await ws.send(json.dumps({"type": "hello", "device_id": "ESP-TC04-LONG"}))
        await ws.recv()
        await ws.send(json.dumps({"type": "message_out", "chat_id": "-100", "text": story}))
        messages = mock_records["sendMessage"]
        assert await _wait_for(lambda: sum(len(m["text"]) for m in messages) >= len(story)), (
            "Telegram did not receive the full story"
        )
        assert len(messages) >= 2
        assert all(m["chat_id"] == "-100" for m in messages)
        assert "".join(m["text"] for m in messages) == story


async def _tc05_auto_bind():
    _reset_state()
    async with connect(f"{GW_BASE}?key={DEVICE_KEY}") as ws:
        await ws.send(json.dumps({"type": "hello", "device_id": "ESP-TC05"}))
        await ws.recv()  # hello_ack

        with mock_lock:
            mock_queue.append({
                "update_id": 201,
                "message": {"message_id": 900, "text": "bind me",
                            "chat": {"id": -200}, "from": {"first_name": "X"}}})
        frame = json.loads(await asyncio.wait_for(ws.recv(), 5))
        assert frame["type"] == "message_in" and frame["chat_id"] == "-200"
        bindings = http.get("/api/cloud/bindings").json()["bindings"]
        assert bindings.get("-200") == "ESP-TC05", bindings


async def _tc06_binding_persistence():
    # self-contained: write a binding, then load it in a fresh instance
    path = Path(tmp_dir) / "bindings_persist_test.json"
    if path.exists():
        path.unlink()
    r1 = DeviceRegistry(persist_path=path)
    r1.bind("-200", "ESP-TC05")
    r2 = DeviceRegistry(persist_path=path)
    assert r2.device_for_chat("-200") == "ESP-TC05", r2.bindings()


async def _tc07_disconnect_safety():
    _reset_state()
    ws = await connect(f"{GW_BASE}?key={DEVICE_KEY}")
    await ws.send(json.dumps({"type": "hello", "device_id": "ESP-TC07"}))
    await ws.recv()  # hello_ack
    await ws.close()
    assert await _wait_for(
        lambda: "ESP-TC07" not in registry.connected_devices()), \
        "connection not cleaned up after close"

    # an update for a chat with no online device must be dropped gracefully
    with mock_lock:
        mock_queue.append({
            "update_id": 301,
            "message": {"message_id": 901, "text": "nobody home",
                        "chat": {"id": -300}, "from": {"first_name": "Y"}}})
    await asyncio.sleep(1.0)
    gw = get_gateway()
    assert gw is not None and gw._task and not gw._task.done(), \
        "gateway poller died after handling an undeliverable message"

    # reconnect: device registers again and receives the next update
    ws2 = await _connect_device("ESP-TC07")
    try:
        with mock_lock:
            mock_queue.append({
                "update_id": 302,
                "message": {"message_id": 902, "text": "back again",
                            "chat": {"id": -300}, "from": {"first_name": "Y"}}})
        frame = json.loads(await asyncio.wait_for(ws2.recv(), 5))
        assert frame["type"] == "message_in" and frame["text"] == "back again"
    finally:
        await ws2.close()


async def _tc08_photo_out():
    _reset_state()
    fake_jpeg = b"\xff\xd8\xff\xe0" + b"FAKEJPEGDATA" * 4
    async with connect(f"{GW_BASE}?key={DEVICE_KEY}") as ws:
        await ws.send(json.dumps({"type": "hello", "device_id": "ESP-TC08"}))
        await ws.recv()  # hello_ack
        await ws.send(json.dumps({
            "type": "photo_out", "chat_id": "-100",
            "image_b64": base64.b64encode(fake_jpeg).decode(),
            "caption": "snap",
        }))
        ok = await _wait_for(lambda: bool(mock_records["sendPhoto"]))
        assert ok, "sendPhoto not recorded"
        rec = mock_records["sendPhoto"][0]
        assert rec["chat_id"] == "-100"
        assert rec["caption"] == "snap"
        assert rec["photo_head"] == b"\xff\xd8\xff\xe0"
        assert rec["photo_len"] == len(fake_jpeg)


async def _tc09_gateway_config():
    _reset_state()
    env = {
        "CLOUD_GATEWAY_ENABLED": "true",
        "TELEGRAM_BOT_TOKEN": "test-env-token",
        "LLM_API_KEY": "test-env-key",
        "LLM_BASE_URL": f"{MOCK_BASE}/v1",
        "LLM_MODEL": "",
    }
    with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, env):
        path = Path(directory) / "gateway_config.json"
        with patch("services.gateway_settings.settings", Settings(_env_file=None)):
            env_gateway = GatewaySettings(path)
        with patch("api.cloud_router.gateway_settings", env_gateway):
            status_url = "/api/cloud/gateway-status"
            resp = http.get(status_url)
            assert resp.status_code == 200, resp.text
            assert resp.json() == {"configured": True}
            assert http.get(status_url, headers={"Authorization": "Bearer invalid"}).status_code == 401

            env_gateway.update({"cloud_gateway_enabled": False})
            assert http.get(status_url).json() == {"configured": False}

            env_gateway.update({"cloud_gateway_enabled": True, "llm_api_key": " "})
            assert http.get(status_url).json() == {"configured": False}

    # Read current gateway configuration
    resp = http.get("/api/cloud/gateway-config")
    assert resp.status_code == 200, f"get gateway-config failed: {resp.text}"
    data = resp.json()
    assert "telegram_bot_token" in data
    assert "cloud_gateway_enabled" in data
    assert "llm_base_url" in data

    # Update runtime gateway configuration (poll interval + model override)
    put_resp = http.put(
        "/api/cloud/gateway-config",
        json={
            "telegram_poll_interval_s": 1.5,
            "llm_model": "mock-test-model-v1",
        },
    )
    assert put_resp.status_code == 200, f"put gateway-config failed: {put_resp.text}"
    put_data = put_resp.json()
    assert put_data.get("ok") is True
    assert put_data["config"]["telegram_poll_interval_s"] == 1.5
    assert put_data["config"]["llm_model"] == "mock-test-model-v1"

    # Confirm snapshot reflects persisted values
    fresh = http.get("/api/cloud/gateway-config").json()
    assert fresh["telegram_poll_interval_s"] == 1.5
    assert fresh["llm_model"] == "mock-test-model-v1"


async def _tc10_llm_relay():
    _reset_state()
    # Configure backend gateway settings to point to the mock LLM server
    gateway_settings.update({
        "llm_base_url": f"{MOCK_BASE}/v1",
        "llm_api_key": "sk-mock-key-12345",
        "llm_model": "mock-relay-model",
    })

    async with connect(f"{GW_BASE}?key={DEVICE_KEY}") as ws:
        await ws.send(json.dumps({"type": "hello", "device_id": "ESP-TC10"}))
        await ws.recv()  # hello_ack

        # Send llm.request frame as the device agent loop would
        req_id = "req-10-abc"
        req_body = json.dumps({
            "model": "client-requested-model",
            "messages": [{"role": "user", "content": "Ping mock LLM"}],
        })
        await ws.send(json.dumps({
            "type": "llm.request",
            "request_id": req_id,
            "body": req_body,
        }))

        # Receive llm.response frame
        raw = await asyncio.wait_for(ws.recv(), 5.0)
        resp_frame = json.loads(raw)
        assert resp_frame.get("type") == "llm.response", f"Unexpected frame: {resp_frame}"
        assert resp_frame.get("request_id") == req_id
        assert resp_frame.get("ok") is True
        assert resp_frame.get("status") == 200

        # Verify body inside response contains the mock LLM reply
        resp_body = json.loads(resp_frame.get("body", "{}"))
        assert "choices" in resp_body
        assert resp_body["choices"][0]["message"]["content"] == "Hello from mock cloud LLM!"

        # Verify mock LLM server received the injected server key and model override
        assert len(mock_records["chatCompletions"]) == 1
        recorded = mock_records["chatCompletions"][0]
        assert recorded["auth"] == "Bearer sk-mock-key-12345"
        assert recorded["body"]["model"] == "mock-relay-model"
        assert recorded["body"]["messages"][-1] == {"role": "user", "content": "Ping mock LLM"}
        assert recorded["body"]["stream"] is False


async def _tc11_test_llm_diagnostics():
    _reset_state()
    # 1. Standard JSON completion
    res = http.post("/api/cloud/test-llm", json={
        "base_url": f"{MOCK_BASE}/v1",
        "api_key": "sk-test-diag-key",
        "model": "mock-json-model",
    }).json()
    assert res.get("ok") is True
    assert res.get("reply") == "Hello from mock cloud LLM!"

    # 2. SSE streaming response fallback
    res_sse = http.post("/api/cloud/test-llm", json={
        "base_url": f"{MOCK_BASE}/v1",
        "api_key": "sk-test-diag-key",
        "model": "mock-sse-model",
    }).json()
    assert res_sse.get("ok") is True
    assert res_sse.get("reply") == "Hello from SSE!"

    # 3. Non-JSON 200 response returns clean error without unhandled JSONDecodeError
    res_bad = http.post("/api/cloud/test-llm", json={
        "base_url": f"{MOCK_BASE}/v1",
        "api_key": "sk-test-diag-key",
        "model": "mock-bad-model",
    }).json()
    assert res_bad.get("ok") is False
    assert "Invalid response: Gateway Error: Not JSON" in res_bad.get("error", "")


async def _tc12_hello_ack_includes_bound_chat():
    _reset_state()
    registry.bind("-5358", "ESP-TC12")
    async with connect(f"{GW_BASE}?key={DEVICE_KEY}") as ws:
        await ws.send(json.dumps({"type": "hello", "device_id": "ESP-TC12"}))
        reply = json.loads(await asyncio.wait_for(ws.recv(), 5))
        assert reply["type"] == "hello_ack"
        assert reply["device_id"] == "ESP-TC12"
        assert reply.get("chat_id") == "-5358"

        # Test live push when /bind endpoint is called
        resp = http.post("/api/cloud/bind", json={"chat_id": "-9999", "device_id": "ESP-TC12"})
        assert resp.json().get("ok") is True
        sync_frame = json.loads(await asyncio.wait_for(ws.recv(), 5))
        assert sync_frame["type"] == "bind_sync"
        assert sync_frame["chat_id"] == "-9999"
        assert sync_frame["device_id"] == "ESP-TC12"
async def _tc13_device_registry_and_sync():
    _reset_state()
    # 1. Device list before connection
    devs_resp = http.get("/api/devices")
    assert devs_resp.status_code == 200
    data = devs_resp.json()
    assert "devices" in data
    assert "latest_device_id" in data

    # 2. Connect device
    async with connect(f"{GW_BASE}?key={DEVICE_KEY}") as ws:
        await ws.send(json.dumps({"type": "hello", "device_id": "ESP-SYNC01", "fw": "v5.5.4"}))
        await ws.recv()  # hello_ack

        # Verify device list reflects online status
        devs = http.get("/api/devices").json()["devices"]
        target = next((d for d in devs if d["device_id"] == "ESP-SYNC01"), None)
        assert target is not None
        assert target["online"] is True

        # 3. Device reports on-device state
        report_memory = "# Device Memory\n- Reported from physical device\n"
        report_jobs = [{"id": "devj01", "name": "Physical Job", "kind": "every", "interval_s": 300, "message": "ping"}]
        await ws.send(json.dumps({
            "type": "device_sync_report",
            "device_id": "ESP-SYNC01",
            "memory_md": report_memory,
            "jobs": report_jobs,
        }))
        await asyncio.sleep(0.1)

        # Verify config bundle reflects reported memory and keeps jobs backend-only,
        # while /api/ui/jobs stores the reported jobs.
        cfg = http.get("/api/config?device_id=ESP-SYNC01").json()
        assert cfg["memory_md"] == report_memory
        assert cfg["jobs"] == []
        ui_jobs = http.get("/api/ui/jobs?device_id=ESP-SYNC01").json()["jobs"]
        assert any(j["id"] == "devj01" for j in ui_jobs)

        # 4. Trigger sync-now from backend
        sync_resp = http.post("/api/config/sync-now", json={"device_id": "ESP-SYNC01"}).json()
        assert sync_resp["ok"] is True
        assert sync_resp["pushed"] is True
        frame = json.loads(await asyncio.wait_for(ws.recv(), 5))
        assert frame["type"] == "sync_now"
        assert frame["device_id"] == "ESP-SYNC01"

    # 5. Offline after disconnect
    await asyncio.sleep(0.3)
    devs_after = http.get("/api/devices").json()["devices"]
    target_after = next((d for d in devs_after if d["device_id"] == "ESP-SYNC01"), None)
    assert target_after is not None
    assert target_after["online"] is False

async def _tc14_time_sync_and_cron_pruning():
    _reset_state()
    # 1. GET /api/config includes server_epoch
    res = http.get("/api/config")
    assert res.status_code == 200
    cfg_data = res.json()
    assert "server_epoch" in cfg_data
    assert abs(cfg_data["server_epoch"] - time.time()) < 5

    # 2. hello_ack includes server_epoch and tz
    async with connect(f"{GW_BASE}?key={DEVICE_KEY}") as ws:
        await ws.send(json.dumps({"type": "hello", "device_id": "ESP-TIME01", "fw": "v5.5.4"}))
        ack = json.loads(await asyncio.wait_for(ws.recv(), 5))
        assert ack["type"] == "hello_ack"
        assert "server_epoch" in ack
        assert abs(ack["server_epoch"] - time.time()) < 5
        assert "tz" in ack

# ---------------------------------------------------------------------------
# pytest-compatible wrappers + standalone runner
# ---------------------------------------------------------------------------

CASES = [
    ("TC-01 auth_reject", _tc01_auth_reject),
    ("TC-02 hello_handshake", _tc02_hello_handshake),
    ("TC-03 inbound_routing", _tc03_inbound_routing),
    ("TC-04 outbound_send", _tc04_outbound_send),
    ("TC-04 long_outbound_send", _tc04_long_outbound_send),
    ("TC-05 auto_bind", _tc05_auto_bind),
    ("TC-06 binding_persistence", _tc06_binding_persistence),
    ("TC-07 disconnect_safety", _tc07_disconnect_safety),
    ("TC-08 photo_out", _tc08_photo_out),
    ("TC-09 gateway_config", _tc09_gateway_config),
    ("TC-10 llm_relay", _tc10_llm_relay),
    ("TC-11 test_llm_diagnostics", _tc11_test_llm_diagnostics),
    ("TC-12 bound_chat_sync", _tc12_hello_ack_includes_bound_chat),
    ("TC-13 device_registry_and_sync", _tc13_device_registry_and_sync),
    ("TC-14 time_sync_and_cron_pruning", _tc14_time_sync_and_cron_pruning),
]


def test_tc01_auth_reject():
    asyncio.run(_tc01_auth_reject())


def test_tc02_hello_handshake():
    asyncio.run(_tc02_hello_handshake())


def test_tc03_inbound_routing():
    asyncio.run(_tc03_inbound_routing())


def test_tc04_outbound_send():
    asyncio.run(_tc04_outbound_send())


def test_tc04_long_outbound_send():
    asyncio.run(_tc04_long_outbound_send())


def test_tc05_auto_bind():
    asyncio.run(_tc05_auto_bind())


def test_tc06_binding_persistence():
    asyncio.run(_tc06_binding_persistence())


def test_tc07_disconnect_safety():
    asyncio.run(_tc07_disconnect_safety())


def test_tc08_photo_out():
    asyncio.run(_tc08_photo_out())


def test_tc09_gateway_config():
    asyncio.run(_tc09_gateway_config())


def test_tc10_llm_relay():
    asyncio.run(_tc10_llm_relay())


def test_tc11_test_llm_diagnostics():
    asyncio.run(_tc11_test_llm_diagnostics())

def test_tc12_hello_ack_includes_bound_chat():
    asyncio.run(_tc12_hello_ack_includes_bound_chat())
def test_tc13_device_registry_and_sync():
    asyncio.run(_tc13_device_registry_and_sync())
def test_tc14_time_sync_and_cron_pruning():
    asyncio.run(_tc14_time_sync_and_cron_pruning())


if __name__ == "__main__":
    failures = 0
    print(f"Gateway: {GW_BASE}\nMock Telegram: {MOCK_BASE}\n" + "-" * 50)
    for name, fn in CASES:
        try:
            asyncio.run(fn())
            print(f"  PASS  {name}")
        except Exception as e:
            failures += 1
            print(f"  FAIL  {name}: {type(e).__name__}: {e}")
    print("-" * 50)
    total = len(CASES)
    print(f"{total - failures}/{total} test cases passed")
    raise SystemExit(1 if failures else 0)
