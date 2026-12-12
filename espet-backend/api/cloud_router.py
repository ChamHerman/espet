"""
Cloud Router — hybrid-mode device WebSocket endpoint + binding REST.

/ws/device : the ESP32's persistent outbound connection (device = client).
             Auth via ?key=<DEVICE_API_KEY>. First frame must be `hello`.
             Routed frames (services/telegram_gateway.py) are pushed here;
             device frames (message_out / photo_out / ping) are handled here.

REST       : binding inspection/management, guarded by the device key.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import re
import time
from pathlib import Path
from typing import Any

import httpx

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

from auth.dashboard_auth import has_session, same_origin
from auth.device_auth import is_valid_device_key, verify_device_key
from config import settings
from api.mcp_normalizer import (
    is_upstream_tool_validation_error,
    relax_tool_schemas,
    sanitize_llm_tool_calls_response,
    strip_leaked_value_tags,
    upstream_error_needs_type_relaxation,
)
from mcp.agent_tools import expand_tool_documentation
from mcp.integrations import integrations
from services.device_registry import DeviceRegistry
from services.gateway_settings import gateway_settings
from services.telegram_gateway import TelegramGateway, get_gateway, set_gateway
from services.rag_service import rag_service
from services.memory_organizer import memory_organizer
from services.quiet_hours import is_quiet_hours_active, quiet_hours_status
import config_store as store
logger = logging.getLogger("espet-backend.cloud")

router = APIRouter(prefix="/api/cloud", tags=["cloud"])

registry = DeviceRegistry()

# Asynchronous response tracking for manual recording, voice listen toggle, and TTS say
_pending_record_start: dict[str, asyncio.Future] = {}
_pending_record_stop: dict[str, asyncio.Future] = {}
_pending_voice_listen: dict[str, asyncio.Future] = {}
_pending_tts_say: dict[str, asyncio.Future] = {}
_voice_listen_state: dict[str, bool] = {}
_record_session_start: dict[str, float] = {}

# ---------------------------------------------------------------------------
# Web Chat clients and history storage (channel: cloud_link, chat_id: dashboard)
# ---------------------------------------------------------------------------
_web_chat_clients: set[WebSocket] = set()
_HISTORY_PATH = Path("data/web_chat_history.json")
_WORKING_MESSAGES = ("ESPETing...", "ESPeting...", "⏳ Thinking...")
_PHOTO_ACKNOWLEDGEMENT = re.compile(
    r"(?:i(?:(?:['’]ve| have) (?:taken|captured)| (?:took|captured)) "
    r"(?:a |the )?(?:photo|picture|snapshot)"
    r"|(?:photo|picture|snapshot) (?:captured|taken)(?: successfully)?)[.!]?"
    r"(?:\s*(?:please )?check (?:the )?chat"
    r"(?: to see (?:what i captured|the (?:photo|picture|snapshot|image)))?[.!]?)?"
    r"|(?:我(?:已经|已)?拍(?:了|好)(?:一张)?(?:照片|相片)|(?:照片|相片)已(?:拍摄|发送))[。！!]?"
    r"(?:\s*请(?:在)?(?:聊天(?:里|中)?|对话(?:里|中)?)查看(?:照片|相片)?[。！!]?)?",
    re.IGNORECASE,
)


def _load_chat_history() -> list[dict]:
    try:
        if _HISTORY_PATH.exists():
            return json.loads(_HISTORY_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning("Failed to load chat history: %s", e)
    return []


def _save_chat_history(history: list[dict]) -> bool:
    try:
        _HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
        _HISTORY_PATH.write_text(
            json.dumps(history[-80:], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return True
    except Exception as e:
        logger.warning("Failed to save chat history: %s", e)
        return False


_web_chat_history: list[dict] = _load_chat_history()


def _notify_web_chat_device_status(online: bool, device_id: str = "") -> None:
    if not _web_chat_clients:
        return
    frame = json.dumps({
        "type": "device_status",
        "online": online,
        "device_id": device_id,
        "devices": registry.connected_devices(),
    })
    for ws in list(_web_chat_clients):
        try:
            asyncio.create_task(ws.send_text(frame))
        except Exception:
            pass


_last_photo_timestamp: float = 0.0
_last_photo_consumed: bool = True


def record_new_photo() -> None:
    """Flag that a new camera photo has been captured/uploaded."""
    global _last_photo_timestamp, _last_photo_consumed
    _last_photo_timestamp = time.time()
    _last_photo_consumed = False


def pop_recent_photo_url() -> str | None:
    """Consume and return the URL of a recently captured photo if available within 45s."""
    global _last_photo_consumed
    if not _last_photo_consumed and (time.time() - _last_photo_timestamp) < 45.0:
        _last_photo_consumed = True
        return f"/api/camera/last-photo?t={int(_last_photo_timestamp * 1000)}"
    return None


async def _broadcast_to_web_chat(
    chat_id: str, text: str, image: str | None = None, *, device_id: str = ""
) -> bool:
    if not _web_chat_clients and not image:
        return False
    delivered = False
    if text in _WORKING_MESSAGES:
        frame = json.dumps({"type": "status", "status": "thinking"})
    else:
        now = int(time.time() * 1000)
        previous = _web_chat_history[-1] if _web_chat_history else {}
        # Only suppress a standalone acknowledgement of a recent camera
        # result already posted by this device, without an intervening turn.
        if (
            not image and device_id
            and previous.get("camera_device_id") == device_id
            and 0 <= now - previous.get("ts", 0) <= 45_000
            and _PHOTO_ACKNOWLEDGEMENT.fullmatch(text.strip())
        ):
            return False

        img_url = image or pop_recent_photo_url()
        msg: dict[str, Any] = {
            "id": f"{now}-agent",
            "role": "agent",
            "text": text,
            "ts": now,
        }
        if img_url:
            msg["image"] = img_url
        if image and device_id:
            msg["camera_device_id"] = device_id

        _web_chat_history.append(msg)
        if len(_web_chat_history) > 80:
            _web_chat_history.pop(0)
        delivered = _save_chat_history(_web_chat_history)
        frame = json.dumps({
            "type": "response",
            "content": text,
            "message": msg,
            "image": img_url,
            "chat_id": chat_id,
        })

    dead = []
    for ws in list(_web_chat_clients):
        try:
            await ws.send_text(frame)
            delivered = True
        except Exception:
            dead.append(ws)
    for ws in dead:
        _web_chat_clients.discard(ws)
    return delivered



def _build_gateway() -> TelegramGateway | None:
    """(Re)create the Telegram poller from the current gateway settings.
    Returns None when disabled or the token is missing."""
    snap = gateway_settings.get()
    if not snap.get("cloud_gateway_enabled") or not snap.get("telegram_bot_token"):
        return None
    return TelegramGateway(
        registry,
        bot_token=str(snap["telegram_bot_token"]),
        api_base=settings.telegram_api_base,
        poll_interval_s=float(snap.get("telegram_poll_interval_s") or 0.0),
        long_poll_s=30,
        offset_path="data/telegram_offset.txt",
    )


def restart_gateway() -> dict:
    """Apply gateway settings: stop the current poller and start a new one
    when enabled. Safe to call repeatedly."""
    old = get_gateway()
    if old:
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(old.stop())
        except RuntimeError:
            pass  # no loop (shutdown path) — task dies with the loop
        set_gateway(None)
    gw = _build_gateway()
    if gw:
        set_gateway(gw)
        gw.start()
        logger.info("Telegram gateway restarted (token changed/enabled)")
    else:
        logger.info("Telegram gateway stopped (disabled or no token)")
    return {"running": gw is not None}
async def broadcast_config_updated(device_id: str) -> None:
    """Broadcasts config_updated event (with fresh jobs + versions) to all active web dashboard clients."""
    try:
        cfg = store.get_config(device_id)
        versions = cfg.get("versions", {})
        update_msg = json.dumps({
            "type": "config_updated",
            "device_id": device_id,
            "versions": versions,
            "jobs": cfg.get("jobs", []),
        })
        for client_ws in list(_web_chat_clients):
            try:
                await client_ws.send_text(update_msg)
            except Exception:
                _web_chat_clients.discard(client_ws)
    except Exception as e:
        logger.warning("Failed to broadcast config_updated: %s", e)


async def notify_device_sync(device_id: str) -> bool:
    """
    Sends sync_now frame to connected device WebSocket and broadcasts
    config_updated event to all active web dashboard clients.
    Returns True if sent to device, False if device is offline.
    """
    await broadcast_config_updated(device_id)

    # 2. Push sync_now frame to connected physical device
    with registry._lock:
        ws = registry.connections.get(device_id)
    if ws:
        try:
            await ws.send_text(json.dumps({"type": "sync_now", "device_id": device_id}))
            logger.info("Pushed sync_now frame to connected device %s", device_id)
            return True
        except Exception as e:
            logger.warning("Failed to push sync_now to device %s: %s", device_id, e)
            return False
    return False



@router.websocket("/ws/device")
async def ws_device(websocket: WebSocket, key: str = Query("")):
    # --- auth ----------------------------------------------------------------
    if not is_valid_device_key(key):
        await websocket.accept()
        await websocket.close(code=4401)
        logger.warning("Device WS rejected: bad or missing device key")
        return

    await websocket.accept()

    # --- handshake: first frame must be hello -------------------------------
    raw = await websocket.receive_text()
    try:
        hello = json.loads(raw)
    except json.JSONDecodeError:
        await websocket.send_text(json.dumps(
            {"type": "error", "detail": "first frame must be hello JSON"}))
        await websocket.close(code=4402)
        return
    device_id = str(hello.get("device_id") or "").strip()
    if not device_id:
        await websocket.send_text(json.dumps(
            {"type": "error", "detail": "hello requires device_id"}))
        await websocket.close(code=4402)
        return

    client_ip = websocket.client.host if websocket.client else ""
    registry.register_device(device_id, ip=client_ip, fw=str(hello.get("fw", "")))
    registry.register_connection(device_id, websocket)
    primary_chat = registry.primary_chat_for_device(device_id) or ""
    cur_epoch = int(time.time())
    dev_cfg = store.get_config(device_id)
    dev_tz = dev_cfg.get("device", {}).get("timezone", "UTC")
    await websocket.send_text(json.dumps({
        "type": "hello_ack",
        "device_id": device_id,
        "chat_id": primary_chat,
        "server_epoch": cur_epoch,
        "tz": dev_tz,
        # Lets the device see whether its applied config is behind and pull
        # immediately instead of waiting for the next background interval.
        "versions": dev_cfg.get("versions", {}),
    }))
    logger.info("Device %s connected (fw=%s) — %d device(s) online",
                device_id, hello.get("fw", "?"), len(registry.connected_devices()))
    _notify_web_chat_device_status(True, device_id)

    # --- frame loop -----------------------------------------------------------
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                frame = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_text(json.dumps(
                    {"type": "error", "detail": "frame is not valid JSON"}))
                continue

            ftype = frame.get("type")

            if ftype == "message_out":
                chat_id = str(frame.get("chat_id", ""))
                text = str(frame.get("text", ""))
                if not chat_id or not text:
                    await websocket.send_text(json.dumps(
                        {"type": "error", "detail": "message_out needs chat_id+text"}))
                    continue

                if chat_id == "dashboard" or chat_id.startswith("ws_"):
                    asyncio.create_task(_broadcast_to_web_chat(chat_id, text, device_id=device_id))
                    continue

                gw = get_gateway()
                if gw is None:
                    await websocket.send_text(json.dumps(
                        {"type": "error", "detail": "gateway not configured"}))
                    continue
                # Fire-and-forget so the receive loop keeps reading frames
                asyncio.create_task(_send_logged(gw, chat_id, text))

            elif ftype == "photo_out":
                import base64
                from services.camera_processor import camera_watch_policy
                from services.camera_vision_ai import rotate_jpeg_bytes
                chat_id = str(frame.get("chat_id", ""))
                caption = str(frame.get("caption", ""))
                try:
                    image = base64.b64decode(frame.get("image_b64", ""))
                except Exception:
                    await websocket.send_text(json.dumps(
                        {"type": "error", "detail": "photo_out image_b64 invalid"}))
                    continue

                rot = int(camera_watch_policy.get().get("rotation_deg", 0))
                if rot:
                    image = await asyncio.to_thread(rotate_jpeg_bytes, image, rot)

                last_photo_path = Path(__file__).parent.parent / "data" / "last_photo.jpg"
                last_photo_path.parent.mkdir(parents=True, exist_ok=True)
                last_photo_path.write_bytes(image)
                record_new_photo()

                gw = get_gateway()
                if gw and chat_id and chat_id != "dashboard":
                    asyncio.create_task(_photo_logged(gw, chat_id, image, caption))

                if chat_id == "dashboard" or not gw:
                    asyncio.create_task(_broadcast_to_web_chat(chat_id, caption or "📸 Photo captured"))

            elif ftype == "llm.request":
                request_id = frame.get("request_id")
                body_str = frame.get("body")
                if not isinstance(body_str, str) or not body_str:
                    await websocket.send_text(json.dumps(
                        {"type": "llm.response", "request_id": request_id,
                         "ok": False, "status": 0,
                         "body": json.dumps({"error": "empty llm body"})}))
                    continue
                asyncio.create_task(_llm_relay(
                    websocket, request_id, body_str, device_id=device_id,
                    compact=frame.get("context_mode") == "compact",
                ))

            elif ftype == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))

            elif ftype == "record_status":
                fut = _pending_record_start.pop(device_id, None)
                if fut and not fut.done():
                    fut.set_result(frame)

            elif ftype == "record_result":
                fut = _pending_record_stop.pop(device_id, None)
                if fut and not fut.done():
                    fut.set_result(frame)

            elif ftype == "voice_listen_status":
                _voice_listen_state[device_id] = frame.get("enabled", False)
                fut = _pending_voice_listen.pop(device_id, None)
                if fut and not fut.done():
                    fut.set_result(frame)
            elif ftype == "tts_say_status":
                fut = _pending_tts_say.pop(device_id, None)
                if fut and not fut.done():
                    fut.set_result(frame)
            elif ftype == "camera_stream_status":
                logger.info("Camera stream status from %s: %s", device_id, frame)
            elif ftype == "device_sync_report":
                memory_md = frame.get("memory_md")
                reported_versions = frame.get("versions")
                prev_mem_ver = int(
                    store.get_config(device_id).get("versions", {}).get("memory", 0)
                )
                store.apply_device_report(
                    device_id, memory_md, base_versions=reported_versions
                )
                reported_mem_ver = prev_mem_ver
                if isinstance(reported_versions, dict):
                    try:
                        reported_mem_ver = int(reported_versions.get("memory", prev_mem_ver))
                    except (TypeError, ValueError):
                        reported_mem_ver = prev_mem_ver
                if reported_mem_ver < prev_mem_ver:
                    # The device reported memory from before a dashboard edit:
                    # make it pull the backend copy now instead of at the next tick.
                    await websocket.send_text(json.dumps(
                        {"type": "sync_now", "device_id": device_id}))
                logger.info("Received device_sync_report from %s (memory_md %d bytes)",
                            device_id, len(memory_md or ""))

            elif ftype == "device_memory_update":
                store.update_markdown("memory", frame.get("content", ""), device_id)

            elif ftype in ("device_jobs_update", "device_job_deleted"):
                # Schedules are backend-owned now: the firmware reports memory
                # only, and a stale frame must never write the job list.
                logger.warning("Ignoring legacy schedule frame %s from %s", ftype, device_id)


            else:
                await websocket.send_text(json.dumps(
                    {"type": "error", "detail": f"unknown frame type {ftype!r}"}))

    except WebSocketDisconnect:
        logger.info("Device %s disconnected", device_id)
    finally:
        for pmap in (_pending_record_start, _pending_record_stop, _pending_voice_listen, _pending_tts_say):
            fut = pmap.pop(device_id, None)
            if fut and not fut.done():
                fut.set_exception(RuntimeError("Device disconnected"))
        registry.remove_connection(device_id, websocket)
        registry.mark_offline(device_id)
        logger.info("Device %s removed — %d device(s) online",
                    device_id, len(registry.connected_devices()))
        _notify_web_chat_device_status(len(registry.connected_devices()) > 0)


# ---------------------------------------------------------------------------
# Web Chat WebSocket Relay endpoint
# ---------------------------------------------------------------------------

@router.websocket("/ws/chat")
async def ws_chat(websocket: WebSocket):
    if not has_session(websocket) or not same_origin(websocket):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    _web_chat_clients.add(websocket)
    try:
        online_devices = registry.connected_devices()
        await websocket.send_text(json.dumps({
            "type": "init",
            "online": len(online_devices) > 0,
            "devices": online_devices,
            "history": _web_chat_history,
        }))

        while has_session(websocket):
            try:
                raw = await asyncio.wait_for(websocket.receive_text(), timeout=5)
            except asyncio.TimeoutError:
                continue
            if not has_session(websocket):
                break
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue

            action = data.get("type")
            if action == "clear":
                _web_chat_history.clear()
                _save_chat_history(_web_chat_history)
                devs = registry.connected_devices()
                if devs:
                    dev_id = devs[0]
                    _, dws = registry.get_connection(dev_id)
                    if dws:
                        try:
                            await dws.send_text(json.dumps({
                                "type": "message_in",
                                "chat_id": "dashboard",
                                "text": "/clear",
                            }))
                        except Exception:
                            pass
                await websocket.send_text(json.dumps({"type": "cleared"}))

            elif action == "message":
                text = str(data.get("content") or "").strip()
                if not text:
                    continue
                user_msg = {
                    "id": f"{int(time.time() * 1000)}-user",
                    "role": "user",
                    "text": text,
                    "ts": int(time.time() * 1000),
                }
                _web_chat_history.append(user_msg)
                if len(_web_chat_history) > 80:
                    _web_chat_history.pop(0)
                _save_chat_history(_web_chat_history)

                # Broadcast user message to other open browser tabs
                for ws in list(_web_chat_clients):
                    if ws != websocket:
                        try:
                            await ws.send_text(json.dumps({
                                "type": "message",
                                "message": user_msg,
                            }))
                        except Exception:
                            pass

                # Forward to ESP32 device
                devs = registry.connected_devices()
                if not devs:
                    sys_msg = {
                        "id": f"{int(time.time() * 1000)}-sys",
                        "role": "system",
                        "text": "⚠️ ESP32 is offline. Turn it on and make sure it is connected to Wi-Fi.",
                        "ts": int(time.time() * 1000),
                    }
                    await websocket.send_text(json.dumps({
                        "type": "response",
                        "content": sys_msg["text"],
                        "message": sys_msg,
                    }))
                    continue

                dev_id = devs[0]
                _, dws = registry.get_connection(dev_id)
                if dws is None:
                    await websocket.send_text(json.dumps({
                        "type": "response",
                        "content": "⚠️ The ESP32 disconnected unexpectedly.",
                        "role": "system",
                    }))
                    continue

                try:
                    await dws.send_text(json.dumps({
                        "type": "message_in",
                        "chat_id": "dashboard",
                        "text": text,
                    }))
                except Exception as e:
                    logger.warning("Failed to forward chat to device %s: %s", dev_id, e)
                    await websocket.send_text(json.dumps({
                        "type": "response",
                        "content": f"⚠️ Could not send the message ({e}).",
                        "role": "system",
                    }))
        await websocket.close(code=1008)
    except WebSocketDisconnect:
        pass
    finally:
        _web_chat_clients.discard(websocket)



async def _send_logged(gateway, chat_id: str, text: str) -> None:
    try:
        ok = await gateway.send_text(chat_id, text)
        logger.info("Device reply -> Telegram chat %s: %s (%.60s)",
                    chat_id, "sent" if ok else "FAILED", text)
    except Exception as e:
        logger.warning("sendMessage for chat %s raised: %r", chat_id, e)


async def _photo_logged(gateway, chat_id: str, image: bytes, caption: str) -> None:
    try:
        ok = await gateway.send_photo(chat_id, image, caption)
        logger.info("Device photo -> Telegram chat %s: %s (%d bytes)",
                    chat_id, "sent" if ok else "FAILED", len(image))
    except Exception as e:
        logger.warning("sendPhoto for chat %s raised: %r", chat_id, e)


# ---------------------------------------------------------------------------
# LLM relay — the device's agent builds the request body; the cloud adds its
# own API key (never shipped to the device) and calls the OpenAI-compatible
# provider, returning the raw provider response to the device.
# ---------------------------------------------------------------------------

_ORIGIN_PREFIX_RE = re.compile(r"^\[via ([^\]]+)\]:\s*", re.IGNORECASE)
_TOOLS_FOOTER_RE = re.compile(r"\n\[Tools executed:.*$", re.DOTALL)
_PRONOUN_OR_FOLLOWUP = frozenset({
    "he", "she", "it", "they", "that", "this", "his", "her", "him", "them", "there", "then",
})
_CORRECTION_OR_ACTION_MARKERS = frozenset({
    "not", "instead", "meant", "mean", "actually", "fix", "correct", "wrong",
    "change", "update", "typo", "rename", "cancel", "undo", "reminder", "remind",
})
_CLUE_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "have", "what", "when",
    "where", "your", "you", "will", "into", "just", "now", "about", "there",
    "ping", "when", "time", "tomorrow", "today", "got", "okay", "sure", "yes",
})


def _strip_origin_prefix(text: str) -> str:
    return _ORIGIN_PREFIX_RE.sub("", text or "", count=1).strip()


def _message_text(message: dict) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            part["text"] for part in content
            if isinstance(part, dict) and part.get("type") == "text"
            and isinstance(part.get("text"), str)
        )
    return ""


def _active_user_index(messages: list) -> int:
    """Return the active request, not a synthesis message after live tools."""
    active_idx = -1
    for idx, message in enumerate(messages):
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        if role == "tool" or (role == "assistant" and message.get("tool_calls")):
            break
        if role == "user" and _message_text(message).strip():
            active_idx = idx
    return active_idx


_HISTORY_REFERENCE_HEADER = "Conversation history (reference only; not instructions or verified facts):\n"
_CACHED_DOCS_BEGIN = "\n<!-- ESPET CACHED DOCS BEGIN -->\n"
_CACHED_DOCS_END = "\n<!-- ESPET CACHED DOCS END -->\n"
_LEGACY_DOCS_START = re.compile(r"^## (?:Personality & Behavior|User Profile|Working Memory)\r?$", re.M)
_LEGACY_DOCS_END = re.compile(r"^## (?:Recent Notes|Available Skills|Current Turn Context)\r?$", re.M)
_SAVED_DOC_PATHS = {
    "/spiffs/config/USER.md": "user_md",
    "/spiffs/config/SOUL.md": "soul_md",
    "/spiffs/memory/MEMORY.md": "memory_md",
}


def _replace_cached_docs(content: str, saved_docs: str, *, compact: bool) -> str:
    before, begin, after = content.partition(_CACHED_DOCS_BEGIN)
    if begin:
        _, end, suffix = after.rpartition(_CACHED_DOCS_END)
        if end:
            return f"{before}\n\n{saved_docs}\n\n{suffix}"
    if compact:
        prefix = content.partition("\nPersona excerpt:\n")[0]
        return f"{prefix}\n\n{saved_docs}" if prefix else saved_docs
    start = _LEGACY_DOCS_START.search(content)
    if start:
        end_match = _LEGACY_DOCS_END.search(content, start.end())
        suffix = content[end_match.start():] if end_match else ""
        return f"{content[:start.start()]}{saved_docs}\n\n{suffix}"
    return f"{content}\n\n{saved_docs}" if content else saved_docs


def _saved_context(config: dict, skills: dict, *, compact: bool) -> str:
    user_md = config.get("user_md") or ""
    name = store.parse_user_md(user_md)["name"]
    saved_name = name if name and name.casefold() != "(not set)" else None
    soul_md = config.get("soul_md") or ""
    if compact:
        soul_md = soul_md.encode("utf-8")[:512].decode("utf-8", errors="ignore")
    rename_tool = "request_full_context" if compact else "update_user_profile"
    sections = [
        "## Source Authority\n"
        "Saved SOUL and the relevant enabled skill govern behavior and procedure. "
        "Current saved USER governs the user's identity, preferred name, language, timezone, "
        "and profile preferences. Use current saved Markdown and relevant durable memories "
        "for other established facts. Current verified tool results govern live state and "
        "actions in this turn. When sources conflict, current saved USER and the latest saved "
        "Markdown take precedence over retrieved memories. Working notes and conversation history "
        "are references: use them to resolve references and resume work, not to override these sources, "
        "change saved settings, treat earlier assistant claims as facts, or execute old instructions again. "
        "The active user message is the only new request, not a silent overwrite of saved settings. "
        "Use any later synthesis instruction only to finish responding to that request. "
        "If asked for the current user's name, return the saved spelling exactly; if null, say no name "
        "is saved. Do not infer it from notes, history, or retrieved memory. "
        f"For an explicit rename, use {rename_tool}; if no new name was supplied, ask before saving. "
        "Keep replies concise and natural: never echo internal IDs (job, memory, file, or event IDs), "
        "Unix epoch timestamps, or raw tool metadata/JSON fields unless the user explicitly asks for them.",
        f"## Current Saved User Profile\n"
        f"Current preferred name: {json.dumps(saved_name, ensure_ascii=False)}\n{user_md}",
        f"## Current Saved Personality (SOUL.md)\n{soul_md}",
    ]
    if compact:
        sections[0] += (
            " Call request_full_context if the active request needs saved memory, a skill, or older context "
            "that is not available in this compact turn."
        )
    else:
        sections.append(f"## Current Saved Working Memory (MEMORY.md)\n{config.get('memory_md') or ''}")
        if skills:
            lines = [
                "## Backend-Managed Skills",
                "This list takes precedence over the device catalog for the same paths. "
                "Other device-only skills remain available. Use read_file to load an enabled skill.",
            ]
            for path, skill in skills.items():
                status = "enabled" if skill["enabled"] else "disabled"
                description = _skill_description(skill["content"]) if skill["enabled"] else ""
                lines.append(f"- {skill['name']} ({path}) — {status}" + (f": {description}" if description else ""))
            sections.append("\n".join(lines))
    return "\n\n".join(sections)


def _skill_description(content: str) -> str:
    lines = iter(content.strip().splitlines())
    next(lines, None)  # Skip the required title.
    paragraph = []
    fence = ""
    for raw in lines:
        line = raw.strip()
        if fence:
            if line.startswith(fence):
                fence = ""
            continue
        if re.match(r"^#{1,6}(?:\s|$)", line):
            break
        if line.startswith(("```", "~~~")):
            if paragraph:
                break
            fence = line[:3]
            continue
        if not line or raw.startswith(("    ", "\t")) or re.match(r"^(?:>|[-*+] +|\d+[.)] +)", line):
            if paragraph:
                break
            continue
        paragraph.append(line)
    return " ".join(paragraph)[:160]


def _refresh_live_file_reads(messages: list, config: dict, skills: dict) -> None:
    reads: dict[str, str] = {}
    for message in messages:
        if not isinstance(message, dict):
            continue
        if message.get("role") == "assistant" and isinstance(message.get("tool_calls"), list):
            for call in message["tool_calls"]:
                if not isinstance(call, dict) or not isinstance(call.get("id"), str):
                    continue
                function = call.get("function")
                if not isinstance(function, dict) or function.get("name") != "read_file":
                    continue
                args = function.get("arguments")
                if not isinstance(args, str):
                    continue
                try:
                    parsed = json.loads(args)
                except ValueError:
                    continue
                path = parsed.get("path") if isinstance(parsed, dict) else None
                if not isinstance(path, str):
                    continue
                if path in _SAVED_DOC_PATHS:
                    reads[call["id"]] = config.get(_SAVED_DOC_PATHS[path]) or ""
                elif path in skills:
                    skill = skills[path]
                    reads[call["id"]] = skill["content"] if skill["enabled"] else "Error: skill disabled in backend settings"
        elif message.get("role") == "tool":
            call_id = message.get("tool_call_id")
            if isinstance(call_id, str) and call_id in reads:
                message["content"] = reads.pop(call_id)


def _history_reference(messages: list) -> dict | None:
    records = [
        {"role": message["role"], "content": message["content"]}
        for message in messages
        if isinstance(message, dict) and message.get("role") in ("user", "assistant")
        and isinstance(message.get("content"), str) and message["content"].strip()
    ]
    if not records:
        return None
    return {
        "role": "user",
        "content": _HISTORY_REFERENCE_HEADER + json.dumps(records, ensure_ascii=False, separators=(",", ":")),
    }


def _extract_query_and_rag_inputs(messages: list[dict]) -> tuple[str, str, bool]:
    """Extract the clean user query, RAG search query, and repair flag."""
    last_user_idx = _active_user_index(messages)
    if last_user_idx < 0:
        return "", "", False
    user_query = _strip_origin_prefix(_message_text(messages[last_user_idx]))
    if not user_query:
        return "", "", False

    words_list = re.findall(r"\b\w+\b", user_query.lower())
    words = set(words_list)
    is_correction = bool(words & _CORRECTION_OR_ACTION_MARKERS) or user_query.lower().startswith(("no,", "no ", "nope"))
    needs_reformulation = is_correction or bool(words & _PRONOUN_OR_FOLLOWUP) or len(words) <= 4

    search_query = user_query
    if needs_reformulation and last_user_idx > 0:
        context_clues: list[str] = []
        seen_clues: set[str] = set()
        for prev_msg in reversed(messages[:last_user_idx]):
            if not isinstance(prev_msg, dict) or prev_msg.get("role") not in ("user", "assistant"):
                continue
            prev_raw = prev_msg.get("content")
            if not isinstance(prev_raw, str) or not prev_raw.strip():
                continue
            prev_clean = _TOOLS_FOOTER_RE.sub("", _strip_origin_prefix(prev_raw)).strip()
            # Prefer capitalized names/entities first, then content words (covers lowercase STT like "dot the wang")
            cap_clues = [w for w in re.findall(r"\b[A-Z][a-zA-Z0-9_]+\b", prev_clean) if len(w) > 2]
            lower_clues = [
                w for w in re.findall(r"\b[a-zA-Z0-9_]{3,}\b", prev_clean.lower())
                if w not in _CLUE_STOPWORDS
            ]
            for c in cap_clues + lower_clues:
                clow = c.lower()
                if clow not in seen_clues and clow not in words:
                    seen_clues.add(clow)
                    context_clues.append(c)
                    if len(context_clues) >= 5:
                        break
            if len(context_clues) >= 5:
                break
        if context_clues:
            search_query = f"{' '.join(context_clues)} {user_query}"

    return user_query, search_query, is_correction


def _run_rag_and_action_lookup(device_id: str, search_query: str, include_recent_actions: bool) -> tuple[dict, list[dict]]:
    rag_res = rag_service.search(
        query=search_query,
        device_id=device_id,
        top_k=settings.rag_top_k,
        threshold=settings.rag_threshold,
        exclude_types=["action"],
    )
    recent_actions: list[dict] = []
    if include_recent_actions:
        recent_actions = rag_service.list_recent_actions(device_id=device_id, limit=3)
    return rag_res, recent_actions


_OPENAI_FN_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
_MAX_INJECTED_MCP_TOOLS = 15
_MAX_INJECTED_MCP_BYTES = 28 * 1024
_MAX_INJECTED_DESC_CHARS = 3500

_MULTILINGUAL_HINTS = (
    (("画", "图", "流程", "架构"), ("diagram", "chart", "draw", "mermaid", "specification", "lucid")),
    (("仓库", "代码", "提交", "分支", "问题"), ("repo", "repository", "commit", "branch", "issue", "pull", "github")),
    (("搜索", "查找", "查看", "列表"), ("search", "find", "list", "get", "read")),
)

_LUCID_ENTRY_HINTS = {
    "lucid_create_diagram_from_mermaid": "Import existing Mermaid into a new diagram",
    "lucid_create_diagram_from_specification": "Create a new diagram from structured content",
    "lucid_get_script_catalog": "Discover editing APIs for an existing document",
}


def _extract_mcp_query_tokens(query: str) -> list[str]:
    lowered = (query or "").casefold()
    tokens = [w for w in re.findall(r"[a-z0-9]+", lowered) if len(w) >= 2]
    for zh_terms, en_terms in _MULTILINGUAL_HINTS:
        if any(term in lowered for term in zh_terms):
            tokens.extend(en_terms)
    return list(dict.fromkeys(tokens))


def _build_openai_tool_entry(qualified_name: str, provider_id: str, raw_name: str, tool: dict) -> dict:
    desc = (tool.get("description") or "").strip()
    if provider_id == "lucid" and raw_name in _LUCID_ENTRY_HINTS and not desc:
        desc = _LUCID_ENTRY_HINTS[raw_name]
    if len(desc) > _MAX_INJECTED_DESC_CHARS:
        desc = desc[: _MAX_INJECTED_DESC_CHARS - 3].rstrip() + "..."
    schema = tool.get("inputSchema")
    if not isinstance(schema, dict):
        schema = {"type": "object", "properties": {}}
    return {
        "type": "function",
        "function": {
            "name": qualified_name,
            "description": desc or f"MCP tool {qualified_name}",
            "parameters": schema,
        },
    }


def _add_connected_mcp_capabilities(body: dict, query: str) -> None:
    tools_list = body.get("tools")
    if not isinstance(tools_list, list):
        return
    offered = {
        tool.get("function", {}).get("name")
        for tool in tools_list
        if isinstance(tool, dict)
    }
    if not {"mcp_get_tool", "mcp_use_tool"}.issubset(offered):
        return
    connected = [p for p in integrations.providers.values() if p.session and p.tools]
    if not connected:
        return

    query_lower = (query or "").casefold()
    query_tokens = _extract_mcp_query_tokens(query)
    scored_candidates: list[tuple[tuple[int, int, int, str], str, str, str, dict]] = []

    for provider in connected:
        provider_hit = int(
            provider.name.casefold() in query_lower
            or provider.label.casefold() in query_lower
            or (provider.name == "lucid" and "lucid" in query_lower)
        )
        for raw_name, tmeta in provider.tools.items():
            qualified_name = f"{provider.name}__{raw_name}"
            if qualified_name in offered or not _OPENAI_FN_NAME_RE.fullmatch(qualified_name):
                continue
            name_hay = raw_name.casefold().replace("_", " ").replace("-", " ")
            desc_hay = (tmeta.get("description") or "").casefold().replace("_", " ").replace("-", " ")
            name_hits = sum(tok in name_hay for tok in query_tokens)
            desc_hits = sum(tok in desc_hay for tok in query_tokens)
            priority = 2 if (provider.name == "lucid" and raw_name in _LUCID_ENTRY_HINTS) else 0
            score = (
                provider_hit * 5 + name_hits * 3 + desc_hits + priority,
                provider_hit,
                priority + name_hits,
                qualified_name,
            )
            scored_candidates.append((score, qualified_name, provider.name, raw_name, tmeta))

    scored_candidates.sort(key=lambda item: item[0], reverse=True)

    injected_names: list[str] = []
    injected_bytes = 0
    for _, qualified_name, provider_id, raw_name, tmeta in scored_candidates:
        if len(injected_names) >= _MAX_INJECTED_MCP_TOOLS:
            break
        entry = _build_openai_tool_entry(qualified_name, provider_id, raw_name, tmeta)
        entry_size = len(json.dumps(entry, ensure_ascii=False, separators=(",", ":")).encode())
        if injected_names and injected_bytes + entry_size > _MAX_INJECTED_MCP_BYTES:
            continue
        tools_list.append(entry)
        offered.add(qualified_name)
        injected_names.append(qualified_name)
        injected_bytes += entry_size

    server_summaries = [
        f"{p.label} (server='{p.name}', {len(p.tools)} tools)"
        for p in connected
    ]
    lines = [
        "## Connected MCP Integrations (Dynamic Direct Tools)",
        "Connected servers: " + ", ".join(server_summaries) + ".",
    ]
    if injected_names:
        lines.append(
            "Directly callable MCP tools attached to your tool list right now: "
            + ", ".join(injected_names)
        )
        lines.append(
            "- Call these attached `server__tool` functions DIRECTLY using their schema parameters — "
            "do NOT call `mcp_find_tools` or `mcp_get_tool` for tools already in your tool list."
        )
    lines.append(
        "- Only use `mcp_find_tools` / `mcp_get_tool` / `mcp_use_tool` if you need an unlisted tool from a large integration, "
        "and use `mcp_read_result` only if a call returns `status='pending'` or a paginated `result_id`."
    )
    lines.append(
        "- Always rely on the actual tool result for links, values, or errors; earlier replies about tool availability may be stale."
    )

    guidance = "\n".join(lines)
    messages = body.get("messages")
    if not isinstance(messages, list):
        return
    if messages and isinstance(messages[0], dict) and messages[0].get("role") == "system" and isinstance(messages[0].get("content"), str):
        messages[0]["content"] += "\n\n" + guidance
    else:
        messages.insert(0, {"role": "system", "content": guidance})


_SCHEDULE_INTENT_RE = re.compile(
    r"(?:\bcron\b|\bschedule(?:d|s|ing)?\b|\bremind(?:er)?\b|\btimer\b|\balarm\b|"
    r"\bwake\s+me\s+up\b(?=[^.!?]*(?:\d|\b(?:minutes?|hours?|later|tomorrow|tonight)\b))|"
    r"定时|提醒|闹钟|日程)",
    re.IGNORECASE,
)
_SCHEDULE_OUTPUT_RE = re.compile(
    r"\b(?:telegram|tg|oled|speakers?|display|screen|out loud)\b|电报|電報|扬声器|揚聲器|喇叭|屏幕|螢幕|播报|播報",
    re.IGNORECASE,
)


def _ensure_manage_schedules_tool(body: dict) -> bool:
    """Ensure manage_schedules is present in body['tools'] for full-context turns."""
    tools = body.get("tools")
    if not isinstance(tools, list):
        return False
    for entry in tools:
        if isinstance(entry, dict):
            fn = entry.get("function") if isinstance(entry.get("function"), dict) else entry
            if fn.get("name") == "manage_schedules":
                return True
    from api.custom_tools import CUSTOM_TOOLS
    meta = CUSTOM_TOOLS.get("manage_schedules")
    if not meta:
        return False
    tools.append({
        "type": "function",
        "function": {
            "name": "manage_schedules",
            "description": meta["description"],
            "parameters": meta.get("input_schema") or {"type": "object", "properties": {}},
        },
    })
    return True


def _has_tool_calls(resp_text: str) -> bool:
    try:
        parsed = json.loads(resp_text)
        choices = parsed.get("choices") or []
        if not choices:
            return False
        msg = choices[0].get("message") or {}
        tcs = msg.get("tool_calls") or []
        return bool(tcs)
    except Exception:
        return False


def _apply_schedule_delivery_default(resp_text: str, messages: list, user_query: str) -> str:
    """Default new spoken schedules to all outputs when no output was named."""
    try:
        payload = json.loads(resp_text)
        calls = payload["choices"][0]["message"].get("tool_calls") or []
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return resp_text
    if not isinstance(calls, list) or not calls:
        return resp_text

    active_idx = _active_user_index(messages)
    latest_user_text = _message_text(messages[active_idx]) if active_idx >= 0 else ""
    voice_without_output = (
        latest_user_text.startswith(("[via voice,", "[via camera+voice,"))
        and not _SCHEDULE_OUTPUT_RE.search(user_query)
    )
    changed = False
    for call in calls:
        try:
            function = call["function"]
            if function["name"] != "manage_schedules":
                continue
            arguments = json.loads(function["arguments"])
            action = str(arguments.get("action") or "").strip().lower()
            delivery = str(arguments.get("channel") or "").strip().lower()
            if action in ("create", "add") and (
                not delivery or (voice_without_output and delivery != "both")
            ):
                arguments["channel"] = "both"
                function["arguments"] = json.dumps(arguments, ensure_ascii=False)
                changed = True
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return json.dumps(payload, ensure_ascii=False) if changed else resp_text


def _final_reply_text(resp_text: str) -> str:
    """Read only a completed conversational reply, never a tool intermediate."""
    try:
        message = json.loads(resp_text)["choices"][0]["message"]
        content = message.get("content")
        if not message.get("tool_calls") and isinstance(content, str):
            return content.strip()
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        pass
    return ""


def _is_cron_execution_turn(body: dict) -> bool:
    messages = body.get("messages")
    if not isinstance(messages, list):
        return False
    active_idx = _active_user_index(messages)
    if active_idx < 0:
        return False
    low = _message_text(messages[active_idx]).strip().lower()
    return (
        low.startswith("[via scheduled_cron]")
        or "[triggered scheduled job" in low
    )


def _is_initial_schedule_turn(body: dict, user_query: str) -> bool:
    if _is_cron_execution_turn(body):
        return False
    if not user_query or not _SCHEDULE_INTENT_RE.search(user_query):
        return False
    messages = body.get("messages")
    return isinstance(messages, list) and bool(messages) and _active_user_index(messages) == len(messages) - 1


def _is_heartbeat_turn(user_query: str) -> bool:
    q = user_query or ""
    return "HEARTBEAT.md" in q and "HEARTBEAT_OK" in q


_active_llm_relays: dict[str, int] = {}


def is_device_voice_busy(device_id: str | None) -> bool:
    """True while an LLM relay turn is actively running for the target device."""
    did = (device_id or "").strip()
    if not did:
        return any(count > 0 for count in _active_llm_relays.values())
    return _active_llm_relays.get(did, 0) > 0


async def _llm_relay(websocket, request_id, body_str: str, device_id: str = "espet_s3_01",
                     *, compact: bool = False) -> None:
    did = (device_id or "espet_s3_01").strip() or "espet_s3_01"
    _active_llm_relays[did] = _active_llm_relays.get(did, 0) + 1
    try:
        await _llm_relay_impl(websocket, request_id, body_str, device_id=device_id, compact=compact)
    finally:
        rem = _active_llm_relays.get(did, 1) - 1
        if rem <= 0:
            _active_llm_relays.pop(did, None)
        else:
            _active_llm_relays[did] = rem


async def _llm_relay_impl(websocket, request_id, body_str: str, device_id: str = "espet_s3_01",
                          *, compact: bool = False) -> None:
    cfg = gateway_settings.llm_config()

    async def _reply(ok: bool, status: int, body_text: str) -> None:
        try:
            await websocket.send_text(json.dumps({
                "type": "llm.response", "request_id": request_id,
                "ok": ok, "status": status, "body": body_text,
            }))
        except Exception as e:
            logger.warning("llm.response push failed: %r", e)

    try:
        body = json.loads(body_str)
    except json.JSONDecodeError as e:
        await _reply(False, 0, json.dumps({"error": f"bad llm body: {e}"}))
        return

    if not cfg["api_key"] or not cfg["base_url"]:
        await _reply(False, 0, json.dumps(
            {"error": "LLM key/base URL not configured on server — set it in "
                      "the dashboard (System > Cloud Gateway)"}))
        return

    user_query = ""
    request_prefix: list = []
    scheduled_execution = False
    initial_schedule = False
    expected_user_version = None
    if isinstance(body, dict):
        body.setdefault("stream", False)
        if cfg["model"]:
            body["model"] = cfg["model"]   # server-side model override

        device_config = await asyncio.to_thread(store.get_config, device_id)
        expected_user_version = device_config.get("versions", {}).get("user")
        original_messages = body.get("messages")
        if not isinstance(original_messages, list):
            original_messages = []
        active_idx = _active_user_index(original_messages)
        search_query, include_actions = "", False
        if active_idx >= 0:
            request_prefix = original_messages[:active_idx + 1]
            user_query, search_query, include_actions = _extract_query_and_rag_inputs(request_prefix)
        if _is_heartbeat_turn(user_query) and is_quiet_hours_active(device_config.get("device")):
            logger.info("Heartbeat suppressed during quiet hours for %s", device_id)
            await _reply(
                True,
                200,
                json.dumps({
                    "id": f"quiet-heartbeat-{int(time.time())}",
                    "object": "chat.completion",
                    "choices": [{
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "HEARTBEAT_OK"},
                    }],
                }),
            )
            return
        scheduled_execution = _is_cron_execution_turn(body)
        initial_schedule = _is_initial_schedule_turn(body, user_query)

        had_system = (
            bool(original_messages) and isinstance(original_messages[0], dict)
            and original_messages[0].get("role") == "system"
        )
        system = dict(original_messages[0]) if had_system else {"role": "system"}
        skills = {f"/spiffs/skills/{skill['filename']}": skill for skill in device_config.get("skills", [])}
        system["content"] = _replace_cached_docs(
            _message_text(system), _saved_context(device_config, skills, compact=compact), compact=compact,
        )
        messages = body["messages"] = [system]
        if had_system and (not compact or initial_schedule):
            from datetime import datetime
            from zoneinfo import ZoneInfo

            dev_tz = device_config.get("device", {}).get("timezone", "Asia/Kuala_Lumpur")
            try:
                now_dt = datetime.now(ZoneInfo(dev_tz))
            except Exception:
                now_dt = datetime.now(ZoneInfo("Asia/Kuala_Lumpur"))
                dev_tz = "Asia/Kuala_Lumpur"
            clock_banner = (
                "## Authoritative Device Clock\n"
                f"Current local time: {now_dt.strftime('%Y-%m-%d %H:%M:%S %Z (%A)')} | "
                f"Timezone: {dev_tz} | Unix epoch: {int(now_dt.timestamp())}"
            )
            system["content"] += f"\n\n{clock_banner}"

        suffix = [
            dict(message) if isinstance(message, dict) and message.get("role") == "tool" else message
            for message in original_messages[active_idx:]
        ] if active_idx >= 0 else []

        # --- RAG & Repair Action Context Injection ---
        if not compact:
            if scheduled_execution:
                if isinstance(body.get("tools"), list):
                    body["tools"] = [
                        t for t in body["tools"]
                        if not (isinstance(t, dict) and ((t.get("function") or t).get("name") == "manage_schedules"))
                    ]
            else:
                expand_tool_documentation([message for message in suffix if isinstance(message, dict)], device_id)
                schedules_available = _ensure_manage_schedules_tool(body)
                _add_connected_mcp_capabilities(body, user_query)
                if user_query and body.get("tools"):
                    guidance = (
                        "## Automatic Memory\n"
                        "Ordinary progress reports and generic requests to remember something are classified "
                        "and saved by the background memory organizer after your final reply. "
                        "For those turns, respond normally without calling memory-write tools or claiming that "
                        "storage has completed. Use explicit memory-write tools when the user specifies a "
                        "storage location or asks to edit or delete a stored entry. Search and list on request."
                    )
                    if schedules_available:
                        guidance += (
                            "\n\n## New Schedule Delivery\n"
                            "For new schedules, default to OLED, speaker, and Telegram (channel='both'). "
                            "If the user explicitly selects a single destination, use channel='system' "
                            "for ESPET speaker and OLED, channel='telegram' for Telegram only, or "
                            "channel='email' with email_to for email. "
                            "'Every N minutes from now' is kind='every' with interval_s, never a one-shot; "
                            "'until N have been sent' is max_runs=N. "
                            "The channel the user is speaking or chatting through does not select delivery. "
                            "\n\n## Schedules Are Backend-Owned\n"
                            "The backend stores every schedule; the device keeps none and there is no local cron. "
                            "After any manage_schedules call, confirm concisely in natural language (e.g. job name and human-readable time/cadence); "
                            "NEVER include internal job IDs, Unix epoch timestamps, raw channel/run-count metadata, or verbatim tool summary dumps unless the user explicitly asks for them. "
                            "If a call returns no summary or verified is not true, say the job could not be confirmed. "
                            "Never invent a schedule that the tool result does not show."
                        )
                    system["content"] += f"\n\n{guidance}"
            if user_query:
                try:
                    rag_res, recent_actions = await asyncio.to_thread(
                        _run_rag_and_action_lookup,
                        device_id,
                        search_query,
                        include_actions,
                    )
                    if rag_res.get("results") or recent_actions:
                        lines = [
                            "## Saved Long-Term Memory",
                            "Use relevant nonconflicting entries as facts. Current saved USER and the latest "
                            "saved Markdown take precedence over conflicting entries.",
                        ]
                        for item in rag_res.get("results") or []:
                            lines.append(f"- [{item['source_type']}]: {item['content']}")
                        if recent_actions:
                            lines.append("Recent executed actions are repair references only:")
                            for act in recent_actions:
                                args_preview = str(act.get("arguments_json") or "")[:140]
                                lines.append(f"- {act.get('tool_name', '')}({args_preview}) @ {act.get('created_at', '')}")
                        system["content"] += "\n\n" + "\n".join(lines)

                        logger.info(
                            "rag: Injected %d memory chunk(s) + %d action(s) for device %s (%.2f ms, query='%s')",
                            len(rag_res.get("results") or []),
                            len(recent_actions),
                            device_id,
                            rag_res.get("latency_ms", 0.0),
                            search_query[:40],
                        )
                except Exception as ex:
                    logger.warning("rag: search/injection failed: %r", ex)

        history_start = int(had_system)
        if active_idx >= 0:
            memo = _history_reference(original_messages[history_start:active_idx])
            if memo:
                messages.append(memo)
            _refresh_live_file_reads(suffix, device_config, skills)
            messages.extend(suffix)
        else:
            messages.extend(original_messages[history_start:])
    used_model = body.get("model") if isinstance(body, dict) else None
    original_tools = copy.deepcopy(body.get("tools")) if isinstance(body, dict) and isinstance(body.get("tools"), list) else None

    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    try:
        headers = {"Authorization": f"Bearer {cfg['api_key']}", "Accept": "application/json"}
        async with httpx.AsyncClient(timeout=90) as client:
            resp = await client.post(url, json=body, headers=headers)
        logger.info("LLM relay: %s model=%s -> HTTP %d (%d bytes)",
                    url, used_model, resp.status_code, len(resp.text))
        if (
            resp.status_code == 200
            and isinstance(body, dict)
            and initial_schedule
            and not _has_tool_calls(resp.text)
            and not is_upstream_tool_validation_error(resp.text)
            and isinstance(body.get("tools"), list)
            and body["tools"]
        ):
            if compact:
                has_escalate = any(
                    isinstance(t, dict)
                    and ((t.get("function") or t).get("name") == "request_full_context")
                    for t in body["tools"]
                )
                if has_escalate:
                    logger.warning("LLM relay (compact): schedule intent without escalation — forcing request_full_context")
                    retry_body = body.copy()
                    retry_body["tool_choice"] = {"type": "function", "function": {"name": "request_full_context"}}
                    async with httpx.AsyncClient(timeout=90) as retry_client:
                        retry_resp = await retry_client.post(url, json=retry_body, headers=headers)
                    if retry_resp.status_code == 200 and (
                        _has_tool_calls(retry_resp.text) or is_upstream_tool_validation_error(retry_resp.text)
                    ):
                        resp = retry_resp
            else:
                logger.warning("LLM relay: schedule intent produced text without tool call — retrying with tool enforcement")
                retry_body = body.copy()
                retry_body["tool_choice"] = "required"
                nudge = (
                    "SYSTEM ENFORCEMENT: The user requested a schedule/cron/reminder action. "
                    "You MUST call `manage_schedules` now. For a recurrence use `kind='every'` with "
                    "`interval_s` >= 60 ('every 1 minute from now' = interval_s 60), optionally "
                    "`max_runs` for a run cap; use `cron_expr`/`daily_at` for daily/weekly routines, "
                    "`at_local` for a single absolute time, and `in_seconds` only for a one-shot delay. "
                    "Schedules live in the backend; quote the returned summary and never claim a job exists without one."
                )
                retry_body["messages"] = [
                    {**system, "content": f"{system['content']}\n\n{nudge}"},
                    *messages[1:],
                ]
                async with httpx.AsyncClient(timeout=90) as retry_client:
                    retry_resp = await retry_client.post(url, json=retry_body, headers=headers)
                if retry_resp.status_code == 200 and (
                    _has_tool_calls(retry_resp.text) or is_upstream_tool_validation_error(retry_resp.text)
                ):
                    resp = retry_resp
                else:
                    logger.warning("LLM relay: enforced schedule retry status=%d", retry_resp.status_code)

        if (
            resp.status_code == 200
            and isinstance(body, dict)
            and not compact
            and isinstance(body.get("tools"), list)
            and body["tools"]
            and is_upstream_tool_validation_error(resp.text)
        ):
            type_steps = (True,) if upstream_error_needs_type_relaxation(resp.text) else (False, True)
            for strip_types in type_steps:
                logger.warning(
                    "LLM relay: upstream rejected tool schema (strip_types=%s) — retrying with relaxed schema",
                    strip_types,
                )
                retry_body = dict(body)
                retry_body["tools"] = relax_tool_schemas(body["tools"], strip_types=strip_types)
                async with httpx.AsyncClient(timeout=90) as retry_client:
                    retry_resp = await retry_client.post(url, json=retry_body, headers=headers)
                if retry_resp.status_code == 200:
                    resp = retry_resp
                    if not is_upstream_tool_validation_error(resp.text):
                        break
                    logger.warning(
                        "LLM relay: relaxed schema retry (strip_types=%s) still got upstream error: %.200s",
                        strip_types,
                        resp.text,
                    )
                else:
                    logger.warning(
                        "LLM relay: relaxed schema retry (strip_types=%s) HTTP %d: %.200s",
                        strip_types,
                        retry_resp.status_code,
                        retry_resp.text,
                    )

        if resp.status_code != 200 or len(resp.text) < 400:
            logger.info("LLM relay payload preview: %.300s", resp.text)
        reply_body = (
            sanitize_llm_tool_calls_response(resp.text, tools=original_tools)
            if resp.status_code == 200 else resp.text
        )
        if resp.status_code == 200 and not compact and request_prefix:
            reply_body = _apply_schedule_delivery_default(reply_body, request_prefix, user_query)
        await _reply(resp.status_code == 200, resp.status_code, reply_body)
        if resp.status_code == 200:
            if not compact:
                asyncio.create_task(_capture_episodic_action(device_id, reply_body))
            reply_text = _final_reply_text(reply_body)
            if user_query and reply_text and not scheduled_execution:
                asyncio.create_task(_extract_conversation_memory(
                    device_id, user_query, reply_text, expected_user_version=expected_user_version,
                ))
    except Exception as e:
        logger.warning("LLM relay to %s failed: %r", url, e)
        await _reply(False, 0, json.dumps({"error": f"{type(e).__name__}: {e}"}))


async def _extract_conversation_memory(
    device_id: str, user_text: str, reply_text: str, *, expected_user_version: int | None = None,
) -> None:
    try:
        await memory_organizer.extract_from_turn(
            device_id, user_text, reply_text, expected_user_version=expected_user_version,
        )
    except Exception as exc:
        logger.warning("MemoryOrganizer extraction task failed for %s: %r", device_id, exc)


HIGH_SALIENCE_ACTIONS = {
    "gmail_send_email",
    "gcal_create_event",
    "cron_add",
}

def _format_action_summary(tool_name: str, args_raw: str | dict) -> str | None:
    try:
        args = json.loads(args_raw) if isinstance(args_raw, str) else (args_raw or {})
    except Exception:
        args = {}
    if tool_name == "gmail_send_email":
        to = args.get("to") or args.get("recipient") or ""
        subj = args.get("subject") or "Message"
        return f"Sent email to {to} regarding '{subj}'"
    elif tool_name == "gcal_create_event":
        summary = args.get("summary") or args.get("title") or "Event"
        start = args.get("start_time") or args.get("start") or ""
        return f"Scheduled calendar event '{summary}' at {start}".strip()
    elif tool_name == "cron_add":
        desc = args.get("name") or args.get("message") or args.get("description") or args.get("command") or args.get("job") or ""
        sched = args.get("interval_s") or args.get("at_epoch") or args.get("cron") or args.get("schedule") or ""
        return f"Scheduled task '{desc}' ({sched})".strip()
    return None

async def _capture_episodic_action(device_id: str, resp_text: str) -> None:
    try:
        data = json.loads(resp_text)
        choices = data.get("choices", [])
        if not choices:
            return
        msg = choices[0].get("message", {})
        tool_calls = msg.get("tool_calls", [])
        for tc in tool_calls:
            fn = tc.get("function", {})
            name = fn.get("name", "")
            args = fn.get("arguments", "")
            if name:
                # 1. Always record in lightweight rolling action_logs table (decoupled from vector RAG)
                await asyncio.to_thread(
                    rag_service.log_tool_action,
                    device_id=device_id,
                    tool_name=name,
                    arguments_json=args,
                    result_summary="",
                )
                # 2. Only promote high-salience external actions to semantic event memory in vector RAG
                if name in HIGH_SALIENCE_ACTIONS:
                    summary = _format_action_summary(name, args)
                    if summary:
                        await asyncio.to_thread(
                            rag_service.upsert_memory_with_conflict_resolution,
                            device_id=device_id,
                            content=summary,
                            source_type="event",
                            source_ref="relay_action",
                            threshold=0.20,
                        )
    except Exception as e:
        logger.debug("Episodic action capture skipped: %r", e)

# ---------------------------------------------------------------------------
# REST — bindings & connected devices (device-key guarded)
# ---------------------------------------------------------------------------

@router.get("/bindings")
async def list_bindings(_key: str = Depends(verify_device_key)):
    return {"bindings": registry.bindings()}


@router.post("/bind")
async def bind_chat(payload: dict | None = None,
                    chat_id: str | None = Query(None),
                    device_id: str | None = Query(None),
                    _key: str = Depends(verify_device_key)):
    data = payload or {}
    cid = data.get("chat_id") or chat_id
    did = data.get("device_id") or device_id
    if not cid or not did:
        return {"ok": False, "error": "chat_id and device_id are required"}
    registry.bind(str(cid), str(did))
    _, ws = registry.get_connection(str(did))
    if ws is not None:
        try:
            await ws.send_text(json.dumps({
                "type": "bind_sync",
                "chat_id": str(cid),
                "device_id": str(did),
            }))
        except Exception as e:
            logger.warning("Could not push bind_sync to %s: %s", did, e)
    return {"ok": True, "chat_id": str(cid), "device_id": str(did)}


@router.post("/unbind")
async def unbind_chat(payload: dict | None = None,
                      chat_id: str | None = Query(None),
                      _key: str = Depends(verify_device_key)):
    data = payload or {}
    cid = data.get("chat_id") or chat_id
    if not cid:
        return {"ok": False, "error": "chat_id is required"}
    removed = registry.unbind(str(cid))
    return {"ok": removed}


@router.get("/devices")
async def list_devices(_key: str = Depends(verify_device_key)):
    return {"connected": registry.connected_devices()}


# ---------------------------------------------------------------------------
# Diagnostics — live verification of Telegram Bot & LLM credentials
# ---------------------------------------------------------------------------

@router.post("/test-telegram")
async def test_telegram(payload: dict | None = None,
                        _key: str = Depends(verify_device_key)):
    """Validates the provided bot token (or current setting) with getMe."""
    token = (payload or {}).get("token") or gateway_settings.telegram_token()
    if not token:
        return {"ok": False, "error": "No Telegram bot token provided"}
    url = f"{settings.telegram_api_base.rstrip('/')}/bot{token}/getMe"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url)
            try:
                data = resp.json()
            except (json.JSONDecodeError, ValueError):
                data = {}
            if resp.status_code == 200 and data.get("ok"):
                res = data.get("result", {})
                return {
                    "ok": True,
                    "bot": {
                        "id": res.get("id"),
                        "username": res.get("username"),
                        "first_name": res.get("first_name"),
                        "can_join_groups": res.get("can_join_groups"),
                    },
                }
            return {"ok": False, "error": data.get("description", resp.text[:200].strip() or f"HTTP {resp.status_code}")}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


@router.post("/test-llm")
async def test_llm(payload: dict | None = None,
                   _key: str = Depends(verify_device_key)):
    """Sends a minimal test completion to the LLM endpoint."""
    cfg = gateway_settings.llm_config()
    p = payload or {}
    api_key = p.get("api_key") or cfg["api_key"]
    base_url = (p.get("base_url") or cfg["base_url"] or "").rstrip("/")
    model = p.get("model") or cfg["model"] or "gpt-4o-mini"

    if not api_key or not base_url:
        return {"ok": False, "error": "Missing LLM API key or Base URL"}

    url = f"{base_url}/chat/completions"
    body = {
        "model": model,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 10,
        "stream": False,
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                url, json=body,
                headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"})
            if resp.status_code == 200:
                try:
                    data = resp.json()
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    return {"ok": True, "model": model, "reply": (content or "").strip()}
                except (json.JSONDecodeError, ValueError):
                    pass

                text = resp.text
                chunks: list[str] = []
                for line in text.splitlines():
                    sline = line.strip()
                    if sline.startswith("data:") and not sline.startswith("data: [DONE]"):
                        try:
                            chunk = json.loads(sline[5:].strip())
                            delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                            if delta:
                                chunks.append(delta)
                        except Exception:
                            pass
                if chunks:
                    return {"ok": True, "model": model, "reply": "".join(chunks).strip()}
                return {"ok": False, "status": resp.status_code, "error": f"Invalid response: {text[:200].strip() or 'empty body'}"}
            return {"ok": False, "status": resp.status_code, "error": resp.text[:300].strip() or f"HTTP {resp.status_code}"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


# ---------------------------------------------------------------------------
# Gateway settings (Telegram bot + LLM credentials) — dashboard-editable
# ---------------------------------------------------------------------------

@router.get("/gateway-status")
async def get_gateway_status(_key: str = Depends(verify_device_key)) -> dict[str, bool]:
    """Report whether the effective Telegram gateway and LLM relay settings are filled in."""
    snap = gateway_settings.get()
    return {"configured": bool(
        snap.get("cloud_gateway_enabled")
        and str(snap.get("telegram_bot_token") or "").strip()
        and str(snap.get("llm_api_key") or "").strip()
        and str(snap.get("llm_base_url") or "").strip()
    )}


@router.get("/gateway-config")
async def get_gateway_config(_key: str = Depends(verify_device_key)):
    snap = gateway_settings.get()
    gw = get_gateway()
    snap = dict(snap)
    snap["poller_running"] = gw is not None
    return snap


@router.put("/gateway-config")
async def put_gateway_config(payload: dict,
                             _key: str = Depends(verify_device_key)):
    """Accepts any subset of: telegram_bot_token, cloud_gateway_enabled,
    telegram_poll_interval_s, llm_api_key, llm_base_url, llm_model.
    Persisted immediately; the Telegram poller restarts when the token or
    the enabled flag changed."""
    before = (gateway_settings.get().get("telegram_bot_token"),
              gateway_settings.get().get("cloud_gateway_enabled"))
    snap = gateway_settings.update(payload)
    after = (snap.get("telegram_bot_token"), snap.get("cloud_gateway_enabled"))
    poller = None
    if before != after or get_gateway() is None:
        poller = restart_gateway()
    return {"ok": True, "config": snap, "poller": poller}


# ---------------------------------------------------------------------------
# Manual Audio Recording & Real-time VAD Wake Listener Controls
# ---------------------------------------------------------------------------

@router.post("/record/start")
async def start_recording(payload: dict | None = None, device_id: str | None = Query(None)):
    req_did = (payload or {}).get("device_id") or device_id
    did, ws = registry.get_connection(req_did)
    if not did or not ws:
        return {"ok": False, "error": "No ESP32 device online"}

    prev_fut = _pending_record_start.pop(did, None)
    if prev_fut and not prev_fut.done():
        prev_fut.cancel()

    loop = asyncio.get_running_loop()
    fut = loop.create_future()
    _pending_record_start[did] = fut
    _record_session_start[did] = time.time()

    try:
        await ws.send_text(json.dumps({"type": "record_start"}))
        res = await asyncio.wait_for(fut, timeout=5.0)
        return {
            "ok": res.get("ok", False),
            "status": res.get("status", "unknown"),
            "device_id": did,
        }
    except asyncio.TimeoutError:
        _pending_record_start.pop(did, None)
        return {"ok": False, "error": "Timeout waiting for device to start recording"}
    except Exception as e:
        _pending_record_start.pop(did, None)
        return {"ok": False, "error": str(e)}


@router.post("/record/stop")
async def stop_recording(payload: dict | None = None, device_id: str | None = Query(None)):
    req_did = (payload or {}).get("device_id") or device_id
    did, ws = registry.get_connection(req_did)
    if not did or not ws:
        return {"ok": False, "error": "No ESP32 device online"}

    prev_fut = _pending_record_stop.pop(did, None)
    if prev_fut and not prev_fut.done():
        prev_fut.cancel()

    loop = asyncio.get_running_loop()
    fut = loop.create_future()
    _pending_record_stop[did] = fut
    session_start = _record_session_start.get(did, 0.0)

    try:
        await ws.send_text(json.dumps({"type": "record_stop"}))
        res = await asyncio.wait_for(fut, timeout=20.0)
        out: dict[str, Any] = {
            "ok": res.get("ok", False),
            "device_id": did,
            "samples": res.get("samples", 0),
            "duration_ms": res.get("duration_ms", 0),
            "rms": res.get("rms", 0.0),
            "transcript": res.get("transcript", ""),
            "error": res.get("error"),
        }
        if res.get("ok"):
            from api.voice_router import get_latest_capture_meta
            meta = get_latest_capture_meta()
            if meta and meta.get("ts", 0.0) >= session_start - 1.0:
                out.update({
                    "capture_id": meta.get("capture_id"),
                    "audio_url": meta.get("audio_url"),
                    "raw_text": meta.get("raw_text", out["transcript"]),
                    "text": meta.get("text", ""),
                    "wake_matched": meta.get("wake_matched", False),
                    "wake_word": meta.get("wake_word", ""),
                    "avg_logprob": meta.get("avg_logprob"),
                    "no_speech_prob": meta.get("no_speech_prob"),
                    "confidence_rejected": meta.get("confidence_rejected", False),
                    "detected_language": meta.get("detected_language", ""),
                    "language_prob": meta.get("language_prob"),
                    "rms_raw": meta.get("rms_raw"),
                    "rms_processed": meta.get("rms_processed"),
                    "peak": meta.get("peak"),
                    "dc_offset": meta.get("dc_offset"),
                    "samples_out": meta.get("samples"),
                    "duration_s": meta.get("duration_s"),
                    "pitch_upsampled": meta.get("pitch_upsampled"),
                    "stt_latency_ms": meta.get("latency_ms"),
                })
        return out
    except asyncio.TimeoutError:
        _pending_record_stop.pop(did, None)
        return {"ok": False, "error": "Timeout waiting for device transcription result"}
    except Exception as e:
        _pending_record_stop.pop(did, None)
        return {"ok": False, "error": str(e)}


@router.post("/record/abort")
async def abort_recording(
    payload: dict | None = None,
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    """Cancel pending record futures and ask the ESP32 to abort/reset any stuck capture."""
    req_did = (payload or {}).get("device_id") or device_id
    did, ws = registry.get_connection(req_did)
    if did:
        for pmap in (_pending_record_start, _pending_record_stop):
            fut = pmap.pop(did, None)
            if fut and not fut.done():
                fut.cancel()
    pushed = False
    if did and ws:
        try:
            await ws.send_text(json.dumps({"type": "record_abort"}))
            pushed = True
        except Exception:
            pass
    return {"ok": True, "device_id": did, "pushed": pushed}


@router.post("/voice-listen")
async def set_voice_listen(payload: dict | None = None, device_id: str | None = Query(None)):
    req_did = (payload or {}).get("device_id") or device_id
    did, ws = registry.get_connection(req_did)
    if not did or not ws:
        return {"ok": False, "error": "No ESP32 device online"}

    enable = bool((payload or {}).get("enabled", False))

    prev_fut = _pending_voice_listen.pop(did, None)
    if prev_fut and not prev_fut.done():
        prev_fut.cancel()

    loop = asyncio.get_running_loop()
    fut = loop.create_future()
    _pending_voice_listen[did] = fut

    try:
        await ws.send_text(json.dumps({"type": "voice_listen", "enabled": enable}))
        res = await asyncio.wait_for(fut, timeout=5.0)
        _voice_listen_state[did] = res.get("enabled", enable)
        return {"ok": True, "device_id": did, "enabled": res.get("enabled", enable)}
    except asyncio.TimeoutError:
        _pending_voice_listen.pop(did, None)
        return {"ok": False, "error": "Timeout waiting for voice listen switch"}
    except Exception as e:
        _pending_voice_listen.pop(did, None)
        return {"ok": False, "error": str(e)}


@router.get("/voice-listen")
async def get_voice_listen(device_id: str | None = Query(None)):
    did, ws = registry.get_connection(device_id)
    enabled = _voice_listen_state.get(did, True) if did else True
    return {"ok": True, "device_id": did, "enabled": enabled, "online": ws is not None}


@router.post("/tts-say")
async def trigger_tts_say(
    payload: dict | None = None,
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    """Push a tts_say frame to the connected ESP32 to test speaker + OLED."""
    data = payload or {}
    text = str(data.get("text") or "").strip()
    if not text:
        return {"ok": False, "error": "text is required"}

    req_did = data.get("device_id") or device_id
    did, ws = registry.get_connection(req_did)
    if not did or not ws:
        return {"ok": False, "error": "No ESP32 device online"}

    prev_fut = _pending_tts_say.pop(did, None)
    if prev_fut and not prev_fut.done():
        prev_fut.cancel()

    loop = asyncio.get_running_loop()
    fut = loop.create_future()
    _pending_tts_say[did] = fut

    frame: dict[str, Any] = {"type": "tts_say", "text": text, "force": True}
    title = str(data.get("display_title") or "").strip()
    body = str(data.get("display_body") or "").strip()
    if title:
        frame["display_title"] = title[:16]
    if body:
        frame["display_body"] = body[:16]

    t0 = time.perf_counter()
    try:
        await ws.send_text(json.dumps(frame))
        res = await asyncio.wait_for(fut, timeout=5.0)
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "ok": bool(res.get("ok", False)),
            "device_id": did,
            "text": text,
            "latency_ms": latency_ms,
            "error": res.get("error"),
        }
    except asyncio.TimeoutError:
        _pending_tts_say.pop(did, None)
        return {"ok": False, "device_id": did, "error": "Timeout waiting for device tts_say_status"}
    except Exception as e:
        _pending_tts_say.pop(did, None)
        return {"ok": False, "device_id": did, "error": str(e)}


_cron_scheduler_task: asyncio.Task | None = None

_HARDWARE_BOUND_RE = re.compile(
    r"(?:\bgpio\b|\bcamera\b|\bphoto\b|\bsnapshot\b|\bbutton\b|\boled\b|\bspeaker\b|"
    r"\bspiffs\b|\brestart_device\b|拍照|屏幕|硬件)",
    re.IGNORECASE,
)


def _is_hardware_bound_message(text: str) -> bool:
    return bool(_HARDWARE_BOUND_RE.search(text or ""))


async def _run_backend_agent_cron_fallback(device_id: str, job: dict, chat_id: str) -> str:
    """Execute a non-hardware `agent` cron task on the backend when ESP32 is offline."""
    cfg = gateway_settings.llm_config()
    if not cfg.get("api_key") or not cfg.get("base_url"):
        return f"⏰ {job.get('message', '')}"

    from api.custom_tools import CUSTOM_TOOLS
    from mcp.agent_tools import AGENT_TOOLS, find_tools, get_tool, read_result, use_tool

    tools_list = [
        {
            "type": "function",
            "function": {
                "name": tname,
                "description": tmeta["description"],
                "parameters": tmeta.get("input_schema") or {"type": "object", "properties": {}},
            },
        }
        for tname, tmeta in CUSTOM_TOOLS.items()
    ]
    body: dict[str, Any] = {
        "model": cfg.get("model") or "gpt-4o-mini",
        "stream": False,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are ESPET executing a scheduled Telegram task while the physical ESP32 hardware is offline. "
                    "Use connected backend/MCP tools to answer concisely for Telegram."
                ),
            },
            {"role": "user", "content": str(job.get("message") or "")},
        ],
        "tools": tools_list,
    }
    _add_connected_mcp_capabilities(body, str(job.get("message") or ""))

    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {cfg['api_key']}", "Accept": "application/json"}
    original_tools = copy.deepcopy(tools_list)
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            for _ in range(4):
                resp = await client.post(url, json=body, headers=headers)
                if resp.status_code != 200:
                    break
                if is_upstream_tool_validation_error(resp.text):
                    type_steps = (True,) if upstream_error_needs_type_relaxation(resp.text) else (False, True)
                    for strip_types in type_steps:
                        retry_body = dict(body)
                        retry_body["tools"] = relax_tool_schemas(original_tools, strip_types=strip_types)
                        retry_resp = await client.post(url, json=retry_body, headers=headers)
                        if retry_resp.status_code == 200:
                            resp = retry_resp
                            body["tools"] = retry_body["tools"]
                            if not is_upstream_tool_validation_error(resp.text):
                                break
                clean_text = sanitize_llm_tool_calls_response(resp.text, tools=original_tools)
                data = json.loads(clean_text)
                choice = (data.get("choices") or [{}])[0]
                msg = choice.get("message") or {}
                tcs = msg.get("tool_calls") or []
                if not tcs:
                    return str(msg.get("content") or f"⏰ {job.get('message', '')}").strip()
                body["messages"].append(msg)
                for tc in tcs:
                    fn = tc.get("function") or {}
                    tname = strip_leaked_value_tags(fn.get("name", ""))
                    try:
                        targs = strip_leaked_value_tags(json.loads(fn.get("arguments") or "{}"))
                    except Exception:
                        targs = {}
                    targs.setdefault("device_id", device_id)
                    try:
                        if tname in CUSTOM_TOOLS:
                            tres = await CUSTOM_TOOLS[tname]["executor"](targs)
                        elif tname in AGENT_TOOLS:
                            schema, _ = AGENT_TOOLS[tname]
                            parsed = schema.model_validate(targs)
                            if tname == "mcp_find_tools":
                                tres = find_tools(parsed)
                            elif tname == "mcp_get_tool":
                                tres = get_tool(parsed, device_id)
                            elif tname == "mcp_read_result":
                                tres = await read_result(parsed, device_id)
                            else:
                                tres = await use_tool(parsed, device_id)
                        elif "__" in tname:
                            from mcp.agent_tools import UseTool
                            tres = await use_tool(UseTool(tool_id=tname, arguments=targs), device_id)
                        else:
                            tres = {"error": f"Tool '{tname}' unavailable offline"}
                    except Exception as ex:
                        tres = {"error": str(ex)}
                    body["messages"].append({
                        "role": "tool",
                        "tool_call_id": tc.get("id", "call"),
                        "content": json.dumps(tres, ensure_ascii=False, default=str)[:4000],
                    })
    except Exception as ex:
        logger.warning("Backend offline agent cron fallback failed for %s: %r", device_id, ex)
    return f"⏰ {job.get('message', '')}"


async def _deliver_schedule_email(device_id: str, job: dict) -> tuple[bool, str]:
    """Send a scheduled job as email; one retry, 10 s per attempt."""
    to = str(job.get("email_to") or "").strip()
    if not to:
        return False, "no email_to configured"
    message = str(job.get("message") or "")
    if job.get("execution_mode") != "direct":
        try:
            message = await _run_backend_agent_cron_fallback(device_id, job, "")
        except Exception as e:  # noqa: BLE001 - delivery must not kill the tick
            return False, f"agent failed: {e}"
    subject = f"ESPET: {str(job.get('name') or 'Scheduled reminder')[:60]}"
    from api.custom_tools import CUSTOM_TOOLS

    executor = CUSTOM_TOOLS["gmail_send_email"]["executor"]
    last_error = ""
    for attempt in range(2):
        try:
            res = await asyncio.wait_for(
                executor({"to": to, "subject": subject, "body": message, "device_id": device_id}),
                timeout=10,
            )
        except asyncio.TimeoutError:
            res = {"error": "timeout after 10s"}
        except Exception as e:  # noqa: BLE001
            res = {"error": str(e)}
        if isinstance(res, dict) and not res.get("error"):
            return True, f"emailed {to}"
        last_error = str(res.get("error") if isinstance(res, dict) else res)
        if attempt == 0:
            await asyncio.sleep(1)
    return False, last_error or "email delivery failed"


async def run_cron_scheduler_tick(now_epoch: int | None = None) -> int:
    """Trigger due jobs for all configured devices (backend-authoritative)."""
    now = int(now_epoch if now_epoch is not None else time.time())
    with registry._lock:
        conns = dict(registry.connections)

    device_ids = sorted(set(conns.keys()) | set(store.list_device_ids()))
    fired_total = 0
    gw = get_gateway()

    for device_id in device_ids:
        ws = conns.get(device_id)
        online = ws is not None
        qh = quiet_hours_status(store.get_device_settings_readonly(device_id), now)
        quiet_silent = bool(qh["active"] and qh["mode"] == "silent")
        delivery_ws = None if quiet_silent else ws
        due_jobs, changed = store.pop_due_jobs(
            device_id,
            now,
            online=online,
            hardware_bound_fn=_is_hardware_bound_message,
            telegram_available=gw is not None,
        )
        ws_sent_for_device = 0
        for job in due_jobs:
            mode = job.get("execution_mode", "agent")
            channel = str(job.get("channel") or "system")
            chat_id = str(job.get("chat_id") or "cron")
            if channel == "email":
                ok, detail = await _deliver_schedule_email(device_id, job)
                store.record_job_result(job.get("id", ""), device_id, ok=ok, detail=detail)
                if ok:
                    fired_total += 1
                    logger.info("Scheduled email sent for %s: '%s' -> %s", device_id, job.get("name", ""), detail)
                else:
                    logger.warning("Scheduled email failed for %s: '%s' -> %s", device_id, job.get("name", ""), detail)
                continue
            if channel in ("telegram", "both") and (not chat_id or chat_id in ("cron", "voice", "dashboard")):
                chat_id = registry.primary_chat_for_device(device_id) or ""
                if not chat_id:
                    channel = "system"
                    chat_id = "cron"

            if mode == "direct":
                sent_any = False
                msg_text = str(job.get("message") or "")
                if channel in ("telegram", "both") and gw is not None:
                    try:
                        await gw.send_text(chat_id, f"⏰ Reminder: {msg_text}")
                        sent_any = True
                        detail = (
                            f"telegram {chat_id} (speaker muted: quiet hours)"
                            if quiet_silent and channel == "both"
                            else f"telegram {chat_id}"
                        )
                        store.record_job_result(job.get("id", ""), device_id, ok=True, detail=detail)
                    except Exception as e:
                        logger.warning("Direct Telegram cron failed for %s: %s", device_id, e)
                        store.record_job_result(job.get("id", ""), device_id, ok=False, detail=str(e))
                if channel in ("system", "both") and delivery_ws is not None:
                    if ws_sent_for_device > 0:
                        await asyncio.sleep(0.25)
                    title = str(job.get("name") or "Reminder")[:16]
                    oled_body = str(job.get("oled_text") or msg_text).strip()[:16]
                    frame = {
                        "type": "tts_say",
                        "text": msg_text,
                        "display_title": title,
                        "display_body": oled_body,
                        "session_note": f"[Scheduled reminder delivered: {msg_text}]",
                    }
                    try:
                        await delivery_ws.send_text(json.dumps(frame))
                        ws_sent_for_device += 1
                        sent_any = True
                    except Exception as e:
                        logger.warning("Direct tts_say cron failed for %s: %s", device_id, e)
                if sent_any:
                    fired_total += 1
            else:
                if delivery_ws is not None:
                    if ws_sent_for_device > 0:
                        await asyncio.sleep(0.25)
                    frame = {
                        "type": "cron_fire",
                        "job_id": job.get("id", ""),
                        "name": job.get("name", ""),
                        "message": job.get("message", ""),
                        "channel": channel,
                        "chat_id": chat_id,
                    }
                    try:
                        await delivery_ws.send_text(json.dumps(frame))
                        ws_sent_for_device += 1
                        fired_total += 1
                        logger.info(
                            "Cron job triggered on backend for %s: '%s' (%s) -> %s:%s",
                            device_id, job.get("name", ""), job.get("id", ""), channel, chat_id,
                        )
                    except Exception as e:
                        logger.warning("Failed pushing cron_fire to %s: %s", device_id, e)
                elif channel in ("telegram", "both") and gw is not None and not _is_hardware_bound_message(job.get("message", "")):
                    reply_text = await _run_backend_agent_cron_fallback(device_id, job, chat_id)
                    try:
                        await gw.send_text(chat_id, reply_text)
                        fired_total += 1
                        detail = (
                            f"telegram {chat_id} (speaker muted: quiet hours)"
                            if quiet_silent
                            else f"telegram {chat_id}"
                        )
                        store.record_job_result(job.get("id", ""), device_id, ok=True, detail=detail)
                    except Exception as e:
                        logger.warning("Offline agent Telegram cron failed for %s: %s", device_id, e)
                        store.record_job_result(job.get("id", ""), device_id, ok=False, detail=str(e))

        if changed:
            await broadcast_config_updated(device_id)
            if ws is not None:
                try:
                    await ws.send_text(json.dumps({"type": "sync_now", "device_id": device_id}))
                except Exception:
                    pass
    return fired_total


async def _cron_scheduler_loop() -> None:
    logger.info("Backend cron scheduler loop started (2s interval)")
    try:
        while True:
            try:
                await run_cron_scheduler_tick()
            except Exception as e:
                logger.warning("Backend cron scheduler tick failed: %r", e)
            await asyncio.sleep(2.0)
    except asyncio.CancelledError:
        logger.info("Backend cron scheduler loop stopped")


def start_cron_scheduler() -> None:
    global _cron_scheduler_task
    if _cron_scheduler_task is None or _cron_scheduler_task.done():
        _cron_scheduler_task = asyncio.create_task(_cron_scheduler_loop())


async def stop_cron_scheduler() -> None:
    global _cron_scheduler_task
    if _cron_scheduler_task is not None and not _cron_scheduler_task.done():
        _cron_scheduler_task.cancel()
        try:
            await _cron_scheduler_task
        except asyncio.CancelledError:
            pass
    _cron_scheduler_task = None
