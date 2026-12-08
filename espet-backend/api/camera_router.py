from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
import threading
import uuid
from typing import AsyncIterator

import httpx
from fastapi import (
    APIRouter,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, StreamingResponse
from pathlib import Path

from auth.device_auth import verify_device_key
from config import settings
import config_store as store
from services.camera_processor import (
    camera_processor,
    camera_watch_policy,
    set_gesture_action_callback,
    set_owner_welcome_callback,
    set_stranger_alert_callback,
)
from services.camera_vision_ai import rotate_jpeg_bytes
from services.gateway_settings import gateway_settings
from services.owner_briefing import build_owner_welcome_briefing
from services.owner_face_service import owner_face_service
from services.quiet_hours import quiet_hours_status
from services.telegram_gateway import get_gateway
from api.cloud_router import _broadcast_to_web_chat, registry, record_new_photo

logger = logging.getLogger("espet-backend.camera")
router = APIRouter(prefix="/api/camera", tags=["camera"])
_owner_watch_task: asyncio.Task | None = None
_stream_task: asyncio.Task | None = None
_watch_wakeup_event: asyncio.Event | None = None
LAST_PHOTO_PATH = Path(__file__).parent.parent / "data" / "last_photo.jpg"
_web_photo_lock = threading.Lock()

# A stream that has produced no frame for this long is treated as wedged and is
# escalated to a forced restart instead of another polite start.
CAMERA_STREAM_STALL_S = 6.0
# Re-sending the same target is pointless before this window; it keeps a dead
# device from being carpet-bombed with start frames every reconcile tick.
CAMERA_STREAM_REQUEST_WINDOW_S = 8.0
# At most one forced restart per window, so a wedged device gets one recovery
# attempt, not a restart loop.
CAMERA_STREAM_FORCE_WINDOW_S = 8.0
# Device socket must deliver bytes this often, else it is closed so the firmware
# reconnects instead of holding a half-dead TLS session open forever.
CAMERA_DEVICE_RX_TIMEOUT_S = 15.0
CAMERA_DEVICE_RX_POLL_S = 2.0


def _clean_oled_line(s: str) -> str:
    """Ensure string is strictly ASCII and at most 16 characters."""
    if not s:
        return ""
    # Normalize and drop non-ASCII (OLED SSD1306 font is ASCII only)
    ascii_str = s.encode("ascii", "ignore").decode("ascii")
    clean = ascii_str.replace("\r", " ").replace("\n", " ").strip()
    return clean[:16].strip()



async def _send_camera_control(device_id: str, frame: dict) -> bool:
    did, ws = registry.get_connection(device_id)
    if not did or did != device_id or not ws:
        return False
    try:
        await ws.send_text(json.dumps(frame))
        return True
    except Exception as exc:
        logger.warning("Camera control push to %s failed: %r", did, exc)
        return False


def _resolve_chat_id(device_id: str) -> str | None:
    chat_id = registry.primary_chat_for_device(device_id) if device_id else None
    if not chat_id and registry.chat_to_device:
        chat_id = next(iter(registry.chat_to_device.keys()))
    return chat_id


async def _send_tts_say(
    device_id: str,
    text: str,
    display_title: str = "Owner Detected",
    display_body: str = "Welcome Back",
) -> bool:
    return await _send_camera_control(device_id, {
        "type": "tts_say",
        "text": text,
        "display_title": _clean_oled_line(display_title),
        "display_body": _clean_oled_line(display_body),
    })


async def _send_owner_welcome(device_id: str, fallback_text: str) -> bool:
    from api.cloud_router import is_device_voice_busy

    if is_device_voice_busy(device_id):
        logger.info("Skipping owner welcome TTS while %s has an active LLM/voice turn", device_id)
        return False
    briefing = await build_owner_welcome_briefing(fallback_text)
    return await _send_tts_say(
        device_id,
        briefing["text"],
        display_title=briefing["display_title"],
        display_body=briefing["display_body"],
    )


def _write_last_photo(jpeg: bytes) -> None:
    """Blocking write, kept off the event loop (called via asyncio.to_thread)."""
    LAST_PHOTO_PATH.parent.mkdir(parents=True, exist_ok=True)
    LAST_PHOTO_PATH.write_bytes(jpeg)


async def _publish_snap_to_telegram(device_id: str, jpeg: bytes, caption: str) -> bool:
    try:
        await asyncio.to_thread(_write_last_photo, jpeg)
        record_new_photo()
    except Exception as exc:
        logger.warning("Failed saving snap: %r", exc)

    gw = get_gateway()
    chat_id = _resolve_chat_id(device_id)
    if gw and chat_id and chat_id != "dashboard":
        try:
            await gw.send_photo(chat_id, jpeg, caption=caption)
            return True
        except Exception as exc:
            logger.warning("Failed sending snap to Telegram: %r", exc)
    return False


async def _handle_gesture_action(device_id: str, gesture: str, jpeg: bytes) -> bool:
    if gesture == "Victory":
        tg_sent = await _publish_snap_to_telegram(
            device_id,
            jpeg,
            "✌️ [Gesture Snap] Say cheese! Captured by ESPET.",
        )
        spoken = "Cheese! Photo sent to Telegram." if tg_sent else "Cheese! Photo captured."
        await _send_tts_say(
            device_id,
            spoken,
            display_title="Gesture: Peace",
            display_body="Photo Sent!" if tg_sent else "Photo Captured!",
        )
        return True

    if gesture == "Thumb_Up":
        return await _send_camera_control(device_id, {"type": "wake_trigger"})

    return False


async def _handle_stranger_alert(device_id: str, jpeg: bytes, unknown_count: int) -> bool:
    from api.cloud_router import is_device_voice_busy

    qh = quiet_hours_status(store.get_device_settings_readonly(device_id))
    if qh["active"] and qh["mode"] == "suppress":
        return False
    who = f"{unknown_count} unknown people" if unknown_count > 1 else "Unknown person"
    tg_sent = await _publish_snap_to_telegram(
        device_id,
        jpeg,
        f"⚠️ [Stranger Alert] {who} detected at your desk!",
    )
    if not qh["active"] and not is_device_voice_busy(device_id):
        await _send_tts_say(
            device_id,
            f"Warning! {who} detected at your desk.",
            display_title="Stranger Alert",
            display_body="Unknown Person" if unknown_count == 1 else f"{unknown_count} Strangers",
        )
    elif is_device_voice_busy(device_id):
        logger.info("Muted stranger alert TTS while %s has an active LLM/voice turn", device_id)
    return tg_sent or True


set_owner_welcome_callback(_send_owner_welcome)
set_gesture_action_callback(_handle_gesture_action)
set_stranger_alert_callback(_handle_stranger_alert)


def _wakeup_owner_watch() -> None:
    if _watch_wakeup_event is not None:
        _watch_wakeup_event.set()


async def _sleep_or_wakeup(seconds: float) -> None:
    global _watch_wakeup_event
    if _watch_wakeup_event is None:
        _watch_wakeup_event = asyncio.Event()
    _watch_wakeup_event.clear()
    try:
        await asyncio.wait_for(_watch_wakeup_event.wait(), timeout=max(0.5, seconds))
    except asyncio.TimeoutError:
        pass


async def _owner_watch_loop() -> None:
    logger.info("Owner camera watch loop started")
    try:
        while True:
            policy = camera_watch_policy.get()
            interval_s = max(5, int(policy["watch_interval_s"]))
            if not policy["watch_enabled"]:
                await _sleep_or_wakeup(interval_s)
                continue

            devices = registry.connected_devices()
            for device_id in devices:
                policy = camera_watch_policy.get()
                qh = quiet_hours_status(store.get_device_settings_readonly(device_id))
                if qh["active"] and (qh["mode"] == "suppress" or not policy["stranger_alert"]):
                    continue
                face_status = owner_face_service.status(device_id)
                if not face_status.get("enrolled") or face_status.get("error"):
                    continue
                st = await camera_processor.state(device_id)
                if st.viewer_count > 0:
                    continue

                fps = max(1, min(int(policy["watch_fps"]), 5))
                sample_s = max(2, min(int(policy["watch_sample_s"]), 15))
                sample_start = time.time()
                st.watch_sampling += 1
                st.sample_fps = fps
                try:
                    pushed = await _sync_stream(device_id)
                    if not pushed:
                        continue
                    logger.info(
                        "Owner watch sampling %s for up to %ds at %d fps (demo=%s)",
                        device_id,
                        sample_s,
                        fps,
                        policy["demo_mode"],
                    )
                    deadline = time.time() + sample_s
                    while time.time() < deadline:
                        st = await camera_processor.state(device_id)
                        if st.viewer_count > 0:
                            break
                        if (
                            st.owner_detected
                            and st.owner_last_seen_ts >= sample_start
                            and st._owner_confirm_count >= policy["confirm_count"]
                        ):
                            break
                        if st.stranger_alert_last_ts >= sample_start:
                            break
                        remaining = max(0.05, min(0.5, deadline - time.time()))
                        async with st.frame_event:
                            try:
                                await asyncio.wait_for(st.frame_event.wait(), timeout=remaining)
                            except asyncio.TimeoutError:
                                pass
                finally:
                    st = await camera_processor.state(device_id)
                    st.watch_sampling -= 1
                    if not st.viewer_count and not st.watch_sampling:
                        st.latest_detections = []
                    await _sync_stream(device_id)

            await _sleep_or_wakeup(interval_s)
    except asyncio.CancelledError:
        logger.info("Owner camera watch loop stopped")
        raise


def start_owner_watch_loop() -> None:
    global _owner_watch_task, _stream_task, _watch_wakeup_event
    if _watch_wakeup_event is None:
        _watch_wakeup_event = asyncio.Event()
    if _owner_watch_task and not _owner_watch_task.done():
        return
    _owner_watch_task = asyncio.create_task(_owner_watch_loop())
    _stream_task = asyncio.create_task(_background_stream_loop())


async def stop_owner_watch_loop() -> None:
    global _owner_watch_task, _stream_task
    tasks = [task for task in (_stream_task, _owner_watch_task) if task]
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    _owner_watch_task = _stream_task = None
    for device_id in registry.connected_devices():
        st = await camera_processor.state(device_id)
        if st.streaming_requested:
            await _send_camera_control(device_id, {"type": "camera_stream_stop"})
            st.streaming_requested = False
            st.target_fps = 0


async def _sync_stream(device_id: str) -> bool:
    """Share one physical stream between viewers, owner samples and gesture detection."""
    st = await camera_processor.state(device_id)
    async with st.stream_lock:
        if not registry.is_connected(device_id):
            return False
        policy = camera_watch_policy.get()
        fps = st.live_fps if st.viewer_count else st.manual_fps
        if not fps and st.watch_sampling:
            fps = st.sample_fps or policy["watch_fps"]
        if not fps and policy["gesture_control"]:
            fps = policy["watch_fps"]

        now = time.time()
        reference = st.frame_ts or st.last_stream_request_ts
        stalled = bool(fps) and bool(st.streaming_requested) and bool(reference) and (
            now - reference >= CAMERA_STREAM_STALL_S
        )
        force = stalled and now - st.last_force_restart_ts >= CAMERA_STREAM_FORCE_WINDOW_S
        stale = fps and now - max(st.frame_ts, st.last_stream_request_ts) >= CAMERA_STREAM_REQUEST_WINDOW_S
        if st.target_fps == fps and not stale and not force:
            return True
        frame = {"type": "camera_stream_start", "fps": fps} if fps else {"type": "camera_stream_stop"}
        if force:
            frame["force"] = True
        if not await _send_camera_control(device_id, frame):
            return False
        st.target_fps = fps
        st.streaming_requested = bool(fps)
        st.last_stream_request_ts = now
        if force:
            st.last_force_restart_ts = now
            logger.warning(
                "Camera stream stalled for %s (%.1fs without frames); forcing restart",
                device_id,
                now - reference,
            )
        if not fps:
            st.clear_detections()
        return True


async def _background_stream_loop() -> None:
    while True:
        for device_id in registry.connected_devices():
            try:
                await _sync_stream(device_id)
            except Exception:
                logger.exception("Camera stream reconciliation failed for %s", device_id)
        await asyncio.sleep(2)


@router.websocket("/ws/device")
async def camera_ws_device(websocket: WebSocket, key: str = Query(""), device_id: str = Query("espet_s3_01")):
    if not settings.device_api_key or key != settings.device_api_key:
        await websocket.accept()
        await websocket.close(code=4401)
        return
    await websocket.accept()
    st = await camera_processor.state(device_id)
    st.last_rx_ts = time.time()
    st.last_force_restart_ts = 0.0
    logger.info("Camera device stream connected: %s", device_id)
    try:
        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive(), timeout=CAMERA_DEVICE_RX_POLL_S)
            except asyncio.TimeoutError:
                if time.time() - st.last_rx_ts >= CAMERA_DEVICE_RX_TIMEOUT_S:
                    logger.warning(
                        "Camera device socket silent for %.0fs (%s); closing it so the device reconnects",
                        CAMERA_DEVICE_RX_TIMEOUT_S,
                        device_id,
                    )
                    await websocket.close(code=1011)
                    break
                continue
            data = msg.get("bytes")
            if data:
                st.last_rx_ts = time.time()
                try:
                    await camera_processor.update_frame(device_id, data)
                except Exception:
                    logger.exception("Camera frame ingest failed for %s", device_id)
            elif msg.get("type") == "websocket.disconnect":
                break
    except WebSocketDisconnect:
        pass
    finally:
        st.last_rx_ts = 0.0
        st.target_fps = 0
        st.streaming_requested = False
        logger.info("Camera device stream disconnected: %s", device_id)


async def _mjpeg_frames(device_id: str, mode: str, fps: int) -> AsyncIterator[bytes]:
    st = await camera_processor.state(device_id)
    first_viewer = st.viewer_count == 0
    st.viewer_count += 1
    last_count = -1
    try:
        if first_viewer:
            st.live_fps = fps
            st.manual_fps = 0
            await _sync_stream(device_id)
        while True:
            timed_out = False
            async with st.frame_event:
                try:
                    await asyncio.wait_for(
                        st.frame_event.wait_for(lambda: st.frame_count != last_count),
                        timeout=3.0,
                    )
                    last_count = st.frame_count
                except asyncio.TimeoutError:
                    timed_out = True
            if timed_out:
                logger.warning("Camera stream stale for %s; nudging device start", device_id)
                await _sync_stream(device_id)
                continue
            frame = st.snapshot(mode)
            if not frame:
                continue
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                + f"Content-Length: {len(frame)}\r\n\r\n".encode("ascii")
                + frame
                + b"\r\n"
            )
    finally:
        st.viewer_count = max(0, st.viewer_count - 1)
        if st.viewer_count == 0:
            st.live_fps = 0
            await _sync_stream(device_id)


@router.get("/stream")
async def stream_camera(
    device_id: str = Query("espet_s3_01"),
    mode: str = Query("processed"),
    fps: int = Query(settings.camera_default_fps),
):
    fps = max(1, min(int(fps), 15))
    mode = "raw" if mode == "raw" else "processed"
    return StreamingResponse(
        _mjpeg_frames(device_id, mode, fps),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@router.get("/snapshot")
async def snapshot(device_id: str = Query("espet_s3_01"), mode: str = Query("processed")):
    st = await camera_processor.state(device_id)
    frame = st.snapshot("raw" if mode == "raw" else "processed")
    if not frame:
        raise HTTPException(status_code=404, detail="No camera frame available")
    return Response(content=frame, media_type="image/jpeg")


@router.get("/last-photo")
async def get_last_photo(t: str = Query("")):
    """Return the most recently captured photo (JPEG)."""
    if not await asyncio.to_thread(LAST_PHOTO_PATH.exists):
        raise HTTPException(status_code=404, detail="No photo captured yet")
    return Response(
        content=await asyncio.to_thread(LAST_PHOTO_PATH.read_bytes),
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


def _save_web_photo(image_bytes: bytes) -> str:
    """Give saved Web Chat photos distinct URLs across consecutive captures."""
    directory = LAST_PHOTO_PATH.parent / "chat_photos"
    filename = f"{uuid.uuid4().hex}.jpg"
    with _web_photo_lock:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / filename).write_bytes(image_bytes)
        LAST_PHOTO_PATH.write_bytes(image_bytes)
        photos = sorted(directory.glob("*.jpg"), key=lambda path: path.stat().st_mtime_ns, reverse=True)
        for old in photos[80:]:
            old.unlink(missing_ok=True)
    return f"/api/camera/chat-photo/{filename}"


@router.get("/chat-photo/{filename}", dependencies=[Depends(verify_device_key)])
async def chat_photo(filename: str):
    if not re.fullmatch(r"[0-9a-f]{32}\.jpg", filename):
        raise HTTPException(404, "Photo not found")
    path = LAST_PHOTO_PATH.parent / "chat_photos" / filename
    if not await asyncio.to_thread(path.is_file):
        raise HTTPException(404, "Photo not found")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private"})


@router.get("/status")
async def status(device_id: str = Query("espet_s3_01"), _key: str = Depends(verify_device_key)):
    st = await camera_processor.state(device_id)
    return st.status()


@router.get("/status/all")
async def status_all(_key: str = Depends(verify_device_key)):
    return {"devices": await camera_processor.all_status()}


@router.post("/stream/start")
async def start_stream(payload: dict | None = None, device_id: str | None = Query(None), _key: str = Depends(verify_device_key)):
    data = payload or {}
    did = str(data.get("device_id") or device_id or "espet_s3_01")
    fps = max(1, min(int(data.get("fps") or settings.camera_default_fps), 15))
    st = await camera_processor.state(did)
    if st.viewer_count:
        st.live_fps = fps
    else:
        st.manual_fps = fps
    pushed = await _sync_stream(did)
    return {"ok": pushed, "device_id": did, "fps": fps, "pushed": pushed}


@router.post("/stream/stop")
async def stop_stream(payload: dict | None = None, device_id: str | None = Query(None), _key: str = Depends(verify_device_key)):
    data = payload or {}
    did = str(data.get("device_id") or device_id or "espet_s3_01")
    st = await camera_processor.state(did)
    st.manual_fps = 0
    pushed = await _sync_stream(did)
    return {"ok": pushed, "device_id": did, "pushed": pushed}


@router.put("/config")
async def camera_config(payload: dict, _key: str = Depends(verify_device_key)):
    did = str(payload.get("device_id") or "espet_s3_01")
    st = await camera_processor.state(did)
    if payload.get("mode") in ("raw", "processed"):
        st.mode = payload["mode"]
        if st.mode == "raw":
            st.clear_detections()
    if payload.get("cv_backend") in ("none", "opencv", "mediapipe", "yolo"):
        st.cv_backend = payload["cv_backend"]
    return {"ok": True, **st.status()}


async def _merged_owner_face_status(device_id: str) -> dict:
    base = owner_face_service.status(device_id)
    policy = camera_watch_policy.get()
    st = await camera_processor.state(device_id)
    st_snap = st.status()
    return {
        **base,
        "demo_mode": policy["demo_mode"],
        "gesture_control": policy["gesture_control"],
        "stranger_alert": policy["stranger_alert"],
        "rotation_deg": policy["rotation_deg"],
        "watch_enabled": policy["watch_enabled"],
        "watch_interval_s": policy["watch_interval_s"],
        "watch_sample_s": policy["watch_sample_s"],
        "watch_fps": policy["watch_fps"],
        "absence_s": policy["absence_s"],
        "cooldown_s": policy["cooldown_s"],
        "stranger_cooldown_s": policy["stranger_cooldown_s"],
        "confirm_count": policy["confirm_count"],
        "welcome_ready": st_snap["welcome_ready"],
        "welcome_cooldown_remaining_s": st_snap["welcome_cooldown_remaining_s"],
        "absence_remaining_s": st_snap["absence_remaining_s"],
        "stranger_cooldown_remaining_s": st_snap["stranger_cooldown_remaining_s"],
        "quiet_hours_active": st_snap["quiet_hours_active"],
        "quiet_hours_enabled": st_snap["quiet_hours_enabled"],
        "quiet_hours_start": st_snap["quiet_hours_start"],
        "quiet_hours_end": st_snap["quiet_hours_end"],
        "quiet_hours_mode": st_snap["quiet_hours_mode"],
    }


@router.get("/owner-face/status")
async def owner_face_status(device_id: str = Query("espet_s3_01"), _key: str = Depends(verify_device_key)):
    return await _merged_owner_face_status(device_id)


@router.post("/owner-face/policy")
async def set_owner_face_policy(payload: dict, _key: str = Depends(verify_device_key)):
    did = str(payload.get("device_id") or "espet_s3_01")
    kwargs: dict = {}
    if "demo_mode" in payload:
        kwargs["demo_mode"] = bool(payload["demo_mode"])
    if "gesture_control" in payload:
        kwargs["gesture_control"] = bool(payload["gesture_control"])
    if "stranger_alert" in payload:
        kwargs["stranger_alert"] = bool(payload["stranger_alert"])
    if "rotation_deg" in payload:
        kwargs["rotation_deg"] = int(payload["rotation_deg"])
    if kwargs:
        camera_watch_policy.update(**kwargs)
        if "gesture_control" in kwargs or "demo_mode" in kwargs:
            for connected_id in registry.connected_devices():
                await _sync_stream(connected_id)
        if "demo_mode" in kwargs:
            _wakeup_owner_watch()
    if payload.get("scan_now"):
        _wakeup_owner_watch()
    return {"ok": True, **(await _merged_owner_face_status(did))}


@router.post("/owner-face/rearm")
async def rearm_owner_welcome(payload: dict | None = None, device_id: str | None = Query(None), _key: str = Depends(verify_device_key)):
    data = payload or {}
    did = str(data.get("device_id") or device_id or "espet_s3_01")
    st = await camera_processor.state(did)
    st.rearm_welcome()
    if data.get("scan_now", True):
        _wakeup_owner_watch()
    return {"ok": True, **(await _merged_owner_face_status(did))}


@router.post("/owner-face")
async def enroll_owner_face(
    device_id: str = Query("espet_s3_01"),
    file: UploadFile = File(...),
    _key: str = Depends(verify_device_key),
):
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Owner photo is empty")
    try:
        owner_face_service.enroll(device_id, data, file.content_type or "image/jpeg")
        return {"ok": True, **(await _merged_owner_face_status(device_id))}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.delete("/owner-face")
async def delete_owner_face(device_id: str = Query("espet_s3_01"), _key: str = Depends(verify_device_key)):
    deleted = owner_face_service.delete(device_id)
    st = await camera_processor.state(device_id)
    st.rearm_welcome()
    st.owner_similarity = 0.0
    st.owner_face_enrolled = False
    st.latest_detections = []
    return {"ok": True, "deleted": deleted, **(await _merged_owner_face_status(device_id))}


@router.post("/owner-face/test-welcome")
async def test_owner_welcome(payload: dict | None = None, device_id: str | None = Query(None), _key: str = Depends(verify_device_key)):
    data = payload or {}
    did = str(data.get("device_id") or device_id or "espet_s3_01")
    return {
        "ok": False,
        "device_id": did,
        "pushed": False,
        "error": "direct_welcome_test_disabled_use_test_detect",
    }


@router.post("/owner-face/test-detect")
async def test_owner_detection(payload: dict | None = None, device_id: str | None = Query(None), _key: str = Depends(verify_device_key)):
    data = payload or {}
    did = str(data.get("device_id") or device_id or "espet_s3_01")
    face_status = owner_face_service.status(did)
    if not face_status.get("enrolled"):
        return {"ok": False, "device_id": did, "detected": False, "action_sent": False, "error": "owner_face_not_enrolled"}
    if face_status.get("error"):
        return {"ok": False, "device_id": did, "detected": False, "action_sent": False, "error": face_status.get("error")}

    policy = camera_watch_policy.get()
    sample_s = max(2, min(int(data.get("sample_s") or policy["watch_sample_s"]), 15))
    fps = max(1, min(int(data.get("fps") or policy["watch_fps"]), 5))
    start_ts = time.time()
    st = await camera_processor.state(did)
    st.watch_sampling += 1
    st.sample_fps = fps
    try:
        pushed = await _sync_stream(did)
        if not pushed:
            return {"ok": False, "device_id": did, "detected": False, "action_sent": False, "error": "device_offline"}

        detected = False
        deadline = time.time() + sample_s
        while time.time() < deadline:
            st = await camera_processor.state(did)
            if st.owner_detected and st.owner_last_seen_ts >= start_ts:
                detected = True
                break
            async with st.frame_event:
                try:
                    await asyncio.wait_for(st.frame_event.wait(), timeout=0.4)
                except asyncio.TimeoutError:
                    pass

        action_sent = False
        if detected:
            if st.owner_welcome_last_ts >= start_ts:
                action_sent = True
            else:
                custom_text = str(data.get("text") or "").strip()
                action_sent = (
                    await _send_tts_say(did, custom_text)
                    if custom_text
                    else await _send_owner_welcome(did, settings.camera_owner_welcome_text or "Hi owner, welcome back.")
                )
                if action_sent:
                    st.owner_welcome_last_ts = time.time()
    finally:
        st = await camera_processor.state(did)
        st.watch_sampling -= 1
        await _sync_stream(did)

    return {
        "ok": detected and action_sent,
        "device_id": did,
        "detected": detected,
        "action_sent": action_sent,
        "sample_s": sample_s,
        "fps": fps,
        "owner_similarity": st.owner_similarity,
        "owner_last_seen_ts": st.owner_last_seen_ts,
    }


@router.get("/owner-face/preview")
async def owner_face_preview(device_id: str = Query("espet_s3_01")):
    preview = owner_face_service.preview(device_id)
    if not preview:
        raise HTTPException(status_code=404, detail="Owner face preview not found")
    data, content_type = preview
    return Response(content=data, media_type=content_type)


def _extract_vision_response_text(resp: httpx.Response) -> str:
    """Extract assistant text from a JSON or SSE chat completion response."""
    try:
        data = resp.json()
        choices = data.get("choices") or []
        if choices and isinstance(choices[0], dict):
            message = choices[0].get("message") or {}
            content = message.get("content")
            if isinstance(content, str):
                return content.strip()
            if isinstance(content, list):
                parts = [
                    part["text"]
                    for part in content
                    if isinstance(part, dict) and isinstance(part.get("text"), str)
                ]
                return "".join(parts).strip()
        return ""
    except (json.JSONDecodeError, ValueError):
        pass

    chunks: list[str] = []
    for line in resp.text.splitlines():
        sline = line.strip()
        if sline.startswith("data:") and not sline.startswith("data: [DONE]"):
            try:
                chunk = json.loads(sline[5:].strip())
                delta = ((chunk.get("choices") or [{}])[0].get("delta") or {}).get("content")
                if isinstance(delta, str) and delta:
                    chunks.append(delta)
            except Exception:
                pass
    return "".join(chunks).strip()


@router.post("/routed-vision-query")
async def routed_vision_query(
    request: Request,
    query: str = Query(""),
    device_id: str = Header("", alias="X-Device-Id"),
    _key: str = Depends(verify_device_key),
):
    """Fail closed on older backends and require an explicit camera origin."""
    if not request.headers.get("x-photo-origin"):
        raise HTTPException(422, "Photo origin is required")
    return await vision_query(request, query, device_id, _key)


@router.post("/vision-query")
async def vision_query(
    request: Request,
    query: str = Query(""),
    device_id: str = Header("", alias="X-Device-Id"),
    _key: str = Depends(verify_device_key),
):
    """
    Multimodal Vision Query from ESP32:
    - Body: raw binary JPEG captured by OV2640 camera
    - Query: optional voice transcription text (or passed via X-Query-B64 header)
    - Device ID: ESP32 hardware device identifier
    """
    image_bytes = await request.body()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Empty image body")

    rot = int(camera_watch_policy.get().get("rotation_deg", 0))
    if rot:
        image_bytes = await asyncio.to_thread(rotate_jpeg_bytes, image_bytes, rot)

    origin = request.headers.get("x-photo-origin", "")
    if origin not in ("", "button", "web", "telegram"):
        raise HTTPException(422, "Unknown photo origin")
    if origin and not device_id:
        raise HTTPException(422, "Device ID is required for photo routing")

    # Legacy firmware sends no origin. Routed requests use a saved button
    # destination or the explicit conversation from which the tool ran.
    web = origin in ("", "web")
    chat_id = None
    if origin == "button":
        device = store.get_config(device_id)["device"]
        destination = device.get("photo_destination", "web")
        web = destination != "telegram"
        if destination in ("telegram", "both"):
            saved_chat = device.get("photo_telegram_chat_id", "")
            if saved_chat in registry.chats_for_device(device_id):
                chat_id = saved_chat
    elif origin == "telegram":
        target = request.headers.get("x-photo-chat-id", "")
        if target not in registry.chats_for_device(device_id):
            raise HTTPException(403, "Telegram chat is not bound to this device")
        chat_id = target
    elif not origin and device_id:
        chat_id = registry.primary_chat_for_device(device_id)

    image_url = None
    if web:
        try:
            image_url = await asyncio.to_thread(_save_web_photo, image_bytes)
        except OSError as error:
            logger.warning("Failed to save Web Chat photo: %r", error)

    gw = get_gateway() if chat_id else None

    async def send_photo_to_telegram(caption: str) -> bool:
        if not gw or not chat_id:
            return False
        try:
            return bool(await gw.send_photo(chat_id, image_bytes, caption=caption))
        except Exception as error:
            logger.warning("Failed to send Telegram photo: %r", error)
            return False

    async def send_photo_to_web(text: str) -> bool:
        if not web or not image_url:
            return False
        return await _broadcast_to_web_chat("dashboard", text, image_url, device_id=device_id)

    def delivery_label(web_sent: bool, telegram_sent: bool) -> str:
        if web_sent and telegram_sent:
            return "Web + Telegram"
        if web_sent:
            return "Web Chat"
        if telegram_sent:
            return "Telegram"
        return "Delivery failed"

    # Check X-Query-B64 header if query parameter is empty
    b64_query = request.headers.get("x-query-b64", "").strip()
    if b64_query and not query:
        try:
            query = base64.b64decode(b64_query).decode("utf-8", errors="ignore").strip()
        except Exception:
            pass

    clean_query = (query or "").strip()

    if not clean_query or clean_query.startswith("📸") or "snapshot" in clean_query.lower():
        web_sent, telegram_sent = await asyncio.gather(
            send_photo_to_web(""),
            send_photo_to_telegram(""),
        )
        sent = web_sent or telegram_sent
        return {
            "ok": sent,
            "rule_based": True,
            "reply": "Photo captured successfully." if sent else "Photo captured, but delivery failed.",
            "oled_l1": "Photo Captured",
            "oled_l2": delivery_label(web_sent, telegram_sent),
            "image_url": image_url,
            "delivered": {"web": web_sent, "telegram": telegram_sent},
        }

    # Upload the question photo while the Vision LLM analyzes it.
    user_caption = f'👤 You asked:\n"{clean_query}"'
    photo_task = asyncio.create_task(send_photo_to_telegram(user_caption))

    # Call Vision LLM using the backend's configured provider & model
    cfg = gateway_settings.llm_config()
    vision_model = (cfg.get("model") or "").strip() or "gpt-4o-mini"
    api_key = (cfg.get("api_key") or "").strip()
    base_url = (cfg.get("base_url") or "https://api.openai.com/v1").strip().rstrip("/")

    img_b64 = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "model": vision_model,
        "stream": False,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are ESPET, a helpful and friendly embodied personal AI companion equipped with a camera and a 128x64 physical OLED screen. "
                    "Analyze the user's camera image and question, then return a valid JSON object with EXACTLY two fields:\n"
                    "1. \"oled\": an array of EXACTLY two short strings (strictly <= 16 ASCII characters per line) summarizing what you see/answer. "
                    "IMPORTANT: The OLED screen font is ASCII-only (no Chinese font), so the OLED strings must ALWAYS be in English or Romanized Pinyin.\n"
                    "2. \"reply\": your full conversational answer (1 to 3 concise sentences) in the user's spoken language, suitable for text-to-speech speaker and Telegram chat.\n\n"
                    "Example JSON:\n"
                    "{\"oled\": [\"Seeing pale wall\", \"Hand in front\"], \"reply\": \"I see a pale wall with what looks like your hand or phone in the foreground.\"} \n\n"
                    "Output ONLY valid raw JSON without markdown code fences."
                ),
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": clean_query},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}},
                ],
            },
        ],
        "max_tokens": 1024,
    }

    ai_reply = "I'm sorry, I could not analyze the image right now."
    oled_l1 = ""
    oled_l2 = ""

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                json=payload,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": "ESPET-Backend/1.0",
                },
            )
            if resp.status_code == 200:
                raw_content = _extract_vision_response_text(resp)
                if raw_content:
                    logger.info("Vision LLM (%s) raw content: %s", vision_model, raw_content)

                    # Strip reasoning blocks and markdown codeblocks if model included them
                    cleaned_json = re.sub(r"<think>.*?</think>", "", raw_content, flags=re.DOTALL).strip()
                    if cleaned_json.startswith("```"):
                        lines = cleaned_json.splitlines()
                        if len(lines) >= 2 and lines[0].startswith("```"):
                            cleaned_json = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
                        cleaned_json = cleaned_json.strip()

                    parsed = None
                    try:
                        parsed = json.loads(cleaned_json)
                    except Exception:
                        # Try finding { ... } substring
                        match = re.search(r"\{.*\}", cleaned_json, re.DOTALL)
                        if match:
                            try:
                                parsed = json.loads(match.group(0))
                            except Exception:
                                pass

                    if isinstance(parsed, dict):
                        if "reply" in parsed and str(parsed["reply"]).strip():
                            ai_reply = str(parsed["reply"]).strip()
                        oled_items = parsed.get("oled")
                        if isinstance(oled_items, list):
                            if len(oled_items) > 0:
                                oled_l1 = _clean_oled_line(str(oled_items[0]))
                            if len(oled_items) > 1:
                                oled_l2 = _clean_oled_line(str(oled_items[1]))
                    elif cleaned_json:
                        ai_reply = cleaned_json
                else:
                    logger.warning("Vision LLM (%s @ %s) returned empty content: %.300s", vision_model, base_url, resp.text)
            else:
                logger.error("Vision LLM failed (%s @ %s): HTTP %d %.500s", vision_model, base_url, resp.status_code, resp.text)
    except Exception as exc:
        logger.error("Vision LLM call exception (%s @ %s): %r", vision_model, base_url, exc)

    # Fallback for OLED lines if model did not supply valid ones
    if not oled_l1 and not oled_l2:
        oled_l1 = _clean_oled_line(clean_query or "Vision Query")
        oled_l2 = _clean_oled_line(ai_reply)

    async def send_telegram_answer() -> bool:
        if not await photo_task:
            return False
        try:
            await gw.send_text(chat_id, f"🤖 ESPET: {ai_reply}")
        except Exception as error:
            logger.warning("Failed to send Telegram vision answer: %r", error)
        return True

    web_sent, telegram_sent = await asyncio.gather(
        send_photo_to_web(f"🤖 ESPET: {ai_reply}"),
        send_telegram_answer(),
    )
    return {
        "ok": web_sent or telegram_sent,
        "rule_based": False,
        "reply": ai_reply,
        "oled_l1": oled_l1,
        "oled_l2": delivery_label(web_sent, telegram_sent) if origin == "button" else oled_l2,
        "delivered": {"web": web_sent, "telegram": telegram_sent},
    }
