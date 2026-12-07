from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Awaitable, Callable

import config_store as store
from config import settings
from services.camera_vision_ai import camera_vision_ai, rotate_jpeg_bytes
from services.owner_face_service import owner_face_service
from services.quiet_hours import is_quiet_hours_active, quiet_hours_status

logger = logging.getLogger(__name__)

OwnerWelcomeCallback = Callable[[str, str], Awaitable[bool]]
GestureActionCallback = Callable[[str, str, bytes], Awaitable[bool]]
StrangerAlertCallback = Callable[[str, bytes, int], Awaitable[bool]]

_owner_welcome_callback: OwnerWelcomeCallback | None = None
_gesture_action_callback: GestureActionCallback | None = None
_stranger_alert_callback: StrangerAlertCallback | None = None

POLICY_PATH = Path(__file__).resolve().parent.parent / "data" / "camera_watch_policy.json"


def set_owner_welcome_callback(callback: OwnerWelcomeCallback | None) -> None:
    global _owner_welcome_callback
    _owner_welcome_callback = callback


def set_gesture_action_callback(callback: GestureActionCallback | None) -> None:
    global _gesture_action_callback
    _gesture_action_callback = callback


def set_stranger_alert_callback(callback: StrangerAlertCallback | None) -> None:
    global _stranger_alert_callback
    _stranger_alert_callback = callback


class CameraWatchPolicy:
    """Runtime-switchable policy for Standard/Demo watch, gesture control, and rotation."""

    def __init__(self, path: Path = POLICY_PATH) -> None:
        self._path = path
        self._lock = Lock()
        self._demo_mode: bool = False
        self._gesture_control: bool = True
        self._stranger_alert: bool = True
        self._rotation_deg: int = int(settings.camera_rotation_deg) % 360
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            self._demo_mode = bool(data.get("demo_mode", False))
            self._gesture_control = bool(data.get("gesture_control", True))
            self._stranger_alert = bool(data.get("stranger_alert", True))
            if "rotation_deg" in data:
                deg = int(data["rotation_deg"]) % 360
                if deg in (0, 90, 180, 270):
                    self._rotation_deg = deg
        except Exception:
            pass

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({
                "demo_mode": self._demo_mode,
                "gesture_control": self._gesture_control,
                "stranger_alert": self._stranger_alert,
                "rotation_deg": self._rotation_deg,
            }),
            encoding="utf-8",
        )
        tmp.replace(self._path)

    def get(self) -> dict:
        with self._lock:
            demo = self._demo_mode
            gesture_control = self._gesture_control
            stranger_alert = self._stranger_alert
            rotation_deg = self._rotation_deg

        base = {
            "gesture_control": gesture_control,
            "stranger_alert": stranger_alert,
            "rotation_deg": rotation_deg,
        }
        if demo:
            return {
                **base,
                "demo_mode": True,
                "watch_enabled": True,
                "watch_interval_s": 12,
                "watch_sample_s": 6,
                "watch_fps": 3,
                "absence_s": 10,
                "cooldown_s": 15,
                "confirm_count": 2,
                "stranger_confirm_count": 2,
                "stranger_cooldown_s": 15,
            }
        return {
            **base,
            "demo_mode": False,
            "watch_enabled": bool(settings.camera_owner_watch_enabled),
            "watch_interval_s": max(10, int(settings.camera_owner_watch_interval_s)),
            "watch_sample_s": max(2, int(settings.camera_owner_watch_sample_s)),
            "watch_fps": max(1, min(int(settings.camera_owner_watch_fps), 5)),
            "absence_s": max(0, int(settings.camera_owner_welcome_absence_s)),
            "cooldown_s": max(0, int(settings.camera_owner_welcome_cooldown_s)),
            "confirm_count": max(1, int(settings.camera_owner_welcome_confirm_count)),
            "stranger_confirm_count": 3,
            "stranger_cooldown_s": 120,
        }

    def update(
        self,
        *,
        demo_mode: bool | None = None,
        gesture_control: bool | None = None,
        stranger_alert: bool | None = None,
        rotation_deg: int | None = None,
    ) -> dict:
        with self._lock:
            if demo_mode is not None:
                self._demo_mode = bool(demo_mode)
            if gesture_control is not None:
                self._gesture_control = bool(gesture_control)
            if stranger_alert is not None:
                self._stranger_alert = bool(stranger_alert)
            if rotation_deg is not None:
                deg = int(rotation_deg) % 360
                if deg in (0, 90, 180, 270):
                    self._rotation_deg = deg
            self._save()
        return self.get()

    def set_demo_mode(self, enabled: bool) -> dict:
        return self.update(demo_mode=enabled)


camera_watch_policy = CameraWatchPolicy()

_TRACKED_GESTURES = {"Victory", "Thumb_Up"}
_GESTURE_RELEASE_FRAMES = 2


@dataclass
class CameraStreamState:
    device_id: str
    latest_raw_jpeg: bytes | None = None
    latest_processed_jpeg: bytes | None = None
    latest_detections: list[dict] = field(default_factory=list)
    latest_gestures: list[dict] = field(default_factory=list)
    frame_width: int = 0
    frame_height: int = 0
    fps: float = 0.0
    target_fps: int = 0
    frame_ts: float = 0.0
    inference_ms: float = 0.0
    frame_count: int = 0
    viewer_count: int = 0
    streaming_requested: bool = False
    watch_sampling: int = 0  # overlapping automatic and manual face samples
    live_fps: int = 0
    manual_fps: int = 0
    sample_fps: int = 0
    last_stream_request_ts: float = 0.0
    last_force_restart_ts: float = 0.0
    last_rx_ts: float = 0.0
    stream_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    mode: str = "processed"
    cv_backend: str = "none"
    owner_detected: bool = False
    owner_last_seen_ts: float = 0.0
    owner_similarity: float = 0.0
    owner_face_error: str | None = None
    owner_face_enrolled: bool = False
    owner_welcome_last_ts: float = 0.0
    last_gesture_event: dict | None = None
    last_stranger_event: dict | None = None
    stranger_alert_last_ts: float = 0.0
    frame_event: asyncio.Condition = field(default_factory=asyncio.Condition)

    _last_frame_ts: float = 0.0
    _last_face_check_ts: float = 0.0
    _face_task: asyncio.Task | None = None
    _owner_confirm_count: int = 0
    _owner_miss_count: int = 0
    _owner_return_pending: bool = False
    _stranger_confirm_count: int = 0
    _stranger_miss_count: int = 0

    _gesture_task: asyncio.Task | None = None
    _last_gesture_check_ts: float = 0.0
    _gesture_candidate: str | None = None
    _gesture_confirm_count: int = 0
    _gesture_held: bool = False
    _gesture_release_count: int = 0

    async def update_frame(self, jpeg: bytes) -> None:
        policy = camera_watch_policy.get()
        rot = int(policy.get("rotation_deg", 0))
        if rot:
            jpeg = await asyncio.to_thread(rotate_jpeg_bytes, jpeg, rot)

        now = time.time()
        if self._last_frame_ts:
            delta = max(now - self._last_frame_ts, 0.001)
            sample = 1.0 / delta
            self.fps = sample if self.fps <= 0 else (self.fps * 0.8 + sample * 0.2)
        self._last_frame_ts = now
        self.frame_ts = now
        self.frame_count += 1
        self.latest_raw_jpeg = jpeg
        self.latest_processed_jpeg = jpeg
        if not policy["gesture_control"]:
            self.latest_gestures = []
            self._gesture_candidate = None
            self._gesture_confirm_count = 0
            self._gesture_release_count = 0
        elif (self._gesture_task is None or self._gesture_task.done()) and (
            now - self._last_gesture_check_ts >= settings.camera_face_interval_s
        ):
            self._last_gesture_check_ts = now
            self._gesture_task = asyncio.create_task(self._detect_gestures(jpeg))

        if self._should_check_faces(now):
            self._last_face_check_ts = now
            detect_unregistered = self.viewer_count > 0 and self.mode == "processed"
            self._face_task = asyncio.create_task(self._detect_faces(jpeg, detect_unregistered))
        elif self.mode == "raw" and self.viewer_count > 0 and not self.watch_sampling:
            self.latest_detections = []
        async with self.frame_event:
            self.frame_event.notify_all()

    async def _detect_gestures(self, jpeg: bytes) -> None:
        try:
            gestures = await asyncio.to_thread(camera_vision_ai.detect_gestures_jpeg, jpeg)
            policy = camera_watch_policy.get()
            if gestures is not None and policy["gesture_control"]:
                self.latest_gestures = gestures
                await self._maybe_trigger_gesture(time.time(), jpeg, policy)
        except Exception:
            logger.exception("Gesture processing failed for %s", self.device_id)

    def _should_check_faces(self, now: float) -> bool:
        if not self.watch_sampling and not (self.viewer_count and self.mode == "processed"):
            return False
        if self._face_task and not self._face_task.done():
            return False
        if now - self._last_face_check_ts < settings.camera_face_interval_s:
            return False
        status = owner_face_service.status(self.device_id)
        self.owner_face_enrolled = bool(status.get("enrolled"))
        self.owner_face_error = status.get("error")
        if self.owner_face_error is not None:
            return False
        return self.viewer_count > 0 or self.owner_face_enrolled

    async def _detect_faces(self, jpeg: bytes, detect_unregistered: bool = False) -> None:
        try:
            policy = camera_watch_policy.get()

            result = await asyncio.to_thread(
                owner_face_service.detect_owner,
                self.device_id,
                jpeg,
                detect_unregistered,
                False,  # hands are processed independently of face enrollment
            )
            self.latest_detections = result.get("detections", [])
            if result.get("frame_width"):
                self.frame_width = int(result["frame_width"])
            if result.get("frame_height"):
                self.frame_height = int(result["frame_height"])
            self.inference_ms = float(result.get("inference_ms") or 0.0)
            self.owner_face_enrolled = bool(result.get("enrolled"))
            self.owner_face_error = result.get("error")
            self.owner_similarity = float(result.get("best_similarity") or 0.0)
            detected = bool(result.get("owner_detected"))
            now = time.time()
            self.owner_detected = detected

            if detected:
                self._owner_miss_count = 0
                self._stranger_confirm_count = 0
                self._stranger_miss_count = 0
                if self._owner_confirm_count == 0:
                    self._owner_return_pending = (
                        self.owner_last_seen_ts <= 0
                        or now - self.owner_last_seen_ts >= policy["absence_s"]
                    )
                self._owner_confirm_count += 1
                self.owner_last_seen_ts = now
                await self._maybe_trigger_owner_welcome(now, policy)
            else:
                self._owner_miss_count += 1
                if self._owner_miss_count > 1:
                    self._owner_confirm_count = 0
                    self._owner_return_pending = False
                await self._maybe_trigger_stranger_alert(now, jpeg, policy)

        finally:
            async with self.frame_event:
                self.frame_event.notify_all()

    async def _maybe_trigger_gesture(self, now: float, jpeg: bytes, policy: dict) -> None:
        if not policy.get("gesture_control") or not _gesture_action_callback:
            return
        chosen = None
        chosen_conf = 0.0
        for g in self.latest_gestures:
            name = g.get("gesture")
            conf = float(g.get("confidence") or 0.0)
            if name in _TRACKED_GESTURES and conf >= 0.48:
                chosen = name
                chosen_conf = conf
                break

        if self._gesture_held:
            if chosen:
                self._gesture_release_count = 0
            else:
                self._gesture_release_count += 1
                if self._gesture_release_count >= _GESTURE_RELEASE_FRAMES:
                    self._gesture_held = False
                    self._gesture_release_count = 0
            return

        if not chosen:
            self._gesture_candidate = None
            self._gesture_confirm_count = 0
            return

        if chosen == self._gesture_candidate:
            self._gesture_confirm_count += 1
        else:
            self._gesture_candidate = chosen
            self._gesture_confirm_count = 1

        required_frames = 1 if chosen_conf >= 0.65 else 2
        if self._gesture_confirm_count < required_frames:
            return

        self._gesture_held = True
        self._gesture_candidate = None
        self._gesture_confirm_count = 0
        ok = await _gesture_action_callback(self.device_id, chosen, jpeg)
        if ok:
            self.last_gesture_event = {
                "gesture": chosen,
                "ts": now,
            }

    async def _maybe_trigger_stranger_alert(self, now: float, jpeg: bytes, policy: dict) -> None:
        if not policy.get("stranger_alert") or not self.owner_face_enrolled or not _stranger_alert_callback:
            return
        qh = quiet_hours_status(store.get_device_settings_readonly(self.device_id), now)
        if qh["active"] and qh["mode"] == "suppress":
            return
        unknown_faces = [d for d in self.latest_detections if d.get("label") == "Unknown Face"]
        if not unknown_faces:
            self._stranger_miss_count += 1
            if self._stranger_miss_count > 1:
                self._stranger_confirm_count = 0
            return

        self._stranger_miss_count = 0
        self._stranger_confirm_count += 1
        if self._stranger_confirm_count < int(policy.get("stranger_confirm_count", 3)):
            return

        cooldown = int(policy.get("stranger_cooldown_s", 120))
        if self.stranger_alert_last_ts > 0 and (now - self.stranger_alert_last_ts) < cooldown:
            return

        self._stranger_confirm_count = 0
        ok = await _stranger_alert_callback(self.device_id, jpeg, len(unknown_faces))
        if ok:
            self.stranger_alert_last_ts = now
            self.last_stranger_event = {
                "ts": now,
                "count": len(unknown_faces),
            }

    async def _maybe_trigger_owner_welcome(self, now: float, policy: dict | None = None) -> None:
        if not settings.camera_owner_welcome_enabled:
            return
        if is_quiet_hours_active(store.get_device_settings_readonly(self.device_id), now):
            return
        p = policy or camera_watch_policy.get()
        if self._owner_confirm_count < p["confirm_count"]:
            return
        if not self._owner_return_pending:
            return
        if self.owner_welcome_last_ts > 0 and (now - self.owner_welcome_last_ts) < p["cooldown_s"]:
            return
        if not _owner_welcome_callback:
            return
        text = settings.camera_owner_welcome_text.strip() or "Hi owner, welcome back."
        ok = await _owner_welcome_callback(self.device_id, text)
        if ok:
            self.owner_welcome_last_ts = now
            self._owner_return_pending = False

    def rearm_welcome(self) -> None:
        self.owner_detected = False
        self.owner_last_seen_ts = 0.0
        self.owner_welcome_last_ts = 0.0
        self.stranger_alert_last_ts = 0.0
        self._owner_confirm_count = 0
        self._owner_miss_count = 0
        self._owner_return_pending = False
        self._stranger_confirm_count = 0
        self._stranger_miss_count = 0

    def clear_detections(self) -> None:
        self.latest_detections = []
        self.latest_gestures = []
        self.owner_detected = False
        self._owner_confirm_count = 0
        self._owner_miss_count = 0
        self._stranger_confirm_count = 0
        self._stranger_miss_count = 0
        self._gesture_candidate = None
        self._gesture_confirm_count = 0
        self._gesture_release_count = 0

    def snapshot(self, mode: str = "processed") -> bytes | None:
        if mode == "raw":
            return self.latest_raw_jpeg
        return self.latest_processed_jpeg or self.latest_raw_jpeg

    def status(self) -> dict:
        now = time.time()
        last_frame_age_ms = 0.0
        if self.frame_ts:
            last_frame_age_ms = max(0.0, (now - self.frame_ts) * 1000.0)
        last_rx_age_ms = 0.0
        if self.last_rx_ts:
            last_rx_age_ms = max(0.0, (now - self.last_rx_ts) * 1000.0)
        policy = camera_watch_policy.get()
        cooldown_remaining_s = (
            max(0.0, round(policy["cooldown_s"] - (now - self.owner_welcome_last_ts), 1))
            if self.owner_welcome_last_ts > 0
            else 0.0
        )
        absence_remaining_s = (
            max(0.0, round(policy["absence_s"] - (now - self.owner_last_seen_ts), 1))
            if self.owner_last_seen_ts > 0
            else 0.0
        )
        stranger_cooldown_remaining_s = (
            max(0.0, round(policy["stranger_cooldown_s"] - (now - self.stranger_alert_last_ts), 1))
            if self.stranger_alert_last_ts > 0
            else 0.0
        )
        qh = quiet_hours_status(store.get_device_settings_readonly(self.device_id), now)
        welcome_ready = bool(
            self.owner_face_enrolled
            and not self.owner_face_error
            and settings.camera_owner_welcome_enabled
            and not qh["active"]
            and cooldown_remaining_s <= 0.0
            and (absence_remaining_s <= 0.0 or self._owner_return_pending)
        )
        return {
            "device_id": self.device_id,
            "streaming": self.streaming_requested,
            "fps": round(self.fps, 2),
            "target_fps": self.target_fps,
            "viewer_count": self.viewer_count,
            "frame_count": self.frame_count,
            "frame_ts": self.frame_ts,
            "frame_width": self.frame_width,
            "frame_height": self.frame_height,
            "last_frame_age_ms": round(last_frame_age_ms, 0),
            "device_last_rx_age_ms": round(last_rx_age_ms, 0),
            "inference_ms": round(self.inference_ms, 2),
            "detections": self.latest_detections,
            "gestures": self.latest_gestures,
            "cv_backend": self.cv_backend,
            "mode": self.mode,
            "has_frame": self.latest_raw_jpeg is not None,
            "owner_detected": self.owner_detected,
            "owner_last_seen_ts": self.owner_last_seen_ts,
            "owner_similarity": round(self.owner_similarity, 3),
            "owner_face_enrolled": self.owner_face_enrolled,
            "owner_face_error": self.owner_face_error,
            "owner_welcome_last_ts": self.owner_welcome_last_ts,
            "last_gesture_event": self.last_gesture_event,
            "last_stranger_event": self.last_stranger_event,
            "demo_mode": policy["demo_mode"],
            "gesture_control": policy["gesture_control"],
            "stranger_alert": policy["stranger_alert"],
            "rotation_deg": policy["rotation_deg"],
            "watch_interval_s": policy["watch_interval_s"],
            "absence_s": policy["absence_s"],
            "cooldown_s": policy["cooldown_s"],
            "stranger_cooldown_s": policy["stranger_cooldown_s"],
            "welcome_cooldown_remaining_s": cooldown_remaining_s,
            "absence_remaining_s": absence_remaining_s,
            "stranger_cooldown_remaining_s": stranger_cooldown_remaining_s,
            "welcome_ready": welcome_ready,
            "quiet_hours_active": qh["active"],
            "quiet_hours_enabled": qh["enabled"],
            "quiet_hours_start": qh["start"],
            "quiet_hours_end": qh["end"],
            "quiet_hours_mode": qh["mode"],
        }


class CameraProcessor:
    def __init__(self) -> None:
        self._states: dict[str, CameraStreamState] = {}
        self._lock = asyncio.Lock()

    async def state(self, device_id: str) -> CameraStreamState:
        did = device_id or "espet_s3_01"
        async with self._lock:
            if did not in self._states:
                backend = settings.camera_cv_backend if settings.camera_cv_enabled else "none"
                self._states[did] = CameraStreamState(device_id=did, cv_backend=backend)
            return self._states[did]

    async def update_frame(self, device_id: str, jpeg: bytes) -> CameraStreamState:
        st = await self.state(device_id)
        await st.update_frame(jpeg)
        return st

    async def all_status(self) -> list[dict]:
        async with self._lock:
            return [st.status() for st in self._states.values()]


camera_processor = CameraProcessor()
