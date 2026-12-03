from __future__ import annotations

import logging
import os
import urllib.request
from pathlib import Path
from threading import Lock
from typing import Any

logger = logging.getLogger("espet-backend.vision-ai")

MODELS_DIR = Path(__file__).resolve().parent.parent / "data" / "models"
GESTURE_MODEL_PATH = MODELS_DIR / "gesture_recognizer.task"
GESTURE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task"
)


def rotate_bgr_image(img: Any, rotation_deg: int) -> Any:
    """Rotate a decoded OpenCV BGR frame clockwise by 0/90/180/270 degrees."""
    deg = int(rotation_deg or 0) % 360
    if deg == 0:
        return img
    import cv2

    if deg == 90:
        return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    if deg == 180:
        return cv2.rotate(img, cv2.ROTATE_180)
    if deg == 270:
        return cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return img


def rotate_jpeg_bytes(image_bytes: bytes, rotation_deg: int, quality: int = 85) -> bytes:
    """Rotate raw JPEG bytes clockwise by 0/90/180/270 degrees.

    Returns the original bytes unchanged when rotation is 0 or decoding fails.
    """
    deg = int(rotation_deg or 0) % 360
    if deg == 0 or not image_bytes:
        return image_bytes
    try:
        import cv2
        import numpy as np

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            return image_bytes
        rotated = rotate_bgr_image(img, deg)
        ok, buf = cv2.imencode(".jpg", rotated, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
        if not ok:
            return image_bytes
        return buf.tobytes()
    except Exception as exc:
        logger.debug("JPEG rotation skipped: %r", exc)
        return image_bytes


class CameraVisionAI:
    """Optional local MediaPipe hand-gesture recognition."""

    def __init__(self) -> None:
        self._gesture_rec = None
        self._gesture_error: str | None = None
        self._gesture_lock = Lock()

    def status(self) -> dict[str, Any]:
        return {
            "gesture_model_present": GESTURE_MODEL_PATH.exists(),
            "gesture_ready": self._gesture_rec is not None or (GESTURE_MODEL_PATH.exists() and self._gesture_error is None),
            "gesture_error": self._gesture_error,
        }

    def _download_gesture_model(self) -> None:
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        tmp_path = GESTURE_MODEL_PATH.with_suffix(".task.tmp")
        logger.info("Downloading MediaPipe gesture model to %s ...", GESTURE_MODEL_PATH)
        with urllib.request.urlopen(GESTURE_MODEL_URL, timeout=60) as resp:
            data = resp.read()
        if not data:
            raise RuntimeError("Downloaded gesture_recognizer.task was empty")
        tmp_path.write_bytes(data)
        os.replace(tmp_path, GESTURE_MODEL_PATH)
        logger.info("Downloaded gesture_recognizer.task (%d bytes)", len(data))

    def _ensure_gesture(self) -> bool:
        if self._gesture_rec is not None:
            return True
        if self._gesture_error:
            return False
        with self._gesture_lock:
            if self._gesture_rec is not None:
                return True
            try:
                if not GESTURE_MODEL_PATH.exists():
                    self._download_gesture_model()
                from mediapipe.tasks import python as mp_python
                from mediapipe.tasks.python import vision as mp_vision

                opts = mp_vision.GestureRecognizerOptions(
                    base_options=mp_python.BaseOptions(model_asset_path=str(GESTURE_MODEL_PATH)),
                    running_mode=mp_vision.RunningMode.IMAGE,
                    num_hands=2,
                    min_hand_detection_confidence=0.32,
                    min_hand_presence_confidence=0.32,
                    min_tracking_confidence=0.32,
                )
                self._gesture_rec = mp_vision.GestureRecognizer.create_from_options(opts)
                logger.info("Loaded MediaPipe GestureRecognizer: %s", GESTURE_MODEL_PATH.name)
                return True
            except Exception as exc:
                self._gesture_error = f"{type(exc).__name__}: {exc}"
                logger.warning("Failed to load MediaPipe GestureRecognizer: %s", self._gesture_error)
                return False

    def detect_gestures_jpeg(self, jpeg: bytes) -> list[dict[str, Any]] | None:
        if not self._ensure_gesture():
            return None
        import cv2
        import numpy as np

        img = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
        return self.detect_gestures(img) if img is not None else None

    def detect_gestures(self, bgr_img: Any) -> list[dict[str, Any]] | None:
        if not self._ensure_gesture():
            return None
        try:
            import cv2
            import mediapipe as mp

            rgb = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2RGB)
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            with self._gesture_lock:
                res = self._gesture_rec.recognize(mp_img)

            out: list[dict[str, Any]] = []
            gestures_list = getattr(res, "gestures", None) or []
            landmarks_list = getattr(res, "hand_landmarks", None) or []
            for idx, hand_gestures in enumerate(gestures_list):
                if not hand_gestures:
                    continue
                top = hand_gestures[0]
                name = str(getattr(top, "category_name", "") or "")
                score = float(getattr(top, "score", 0.0) or 0.0)
                if not name or name == "None" or score < 0.48:
                    continue
                bbox_norm = [0.0, 0.0, 0.0, 0.0]
                if idx < len(landmarks_list) and landmarks_list[idx]:
                    xs = [float(lm.x) for lm in landmarks_list[idx]]
                    ys = [float(lm.y) for lm in landmarks_list[idx]]
                    pad = 0.03
                    bbox_norm = [
                        round(max(0.0, min(xs) - pad), 4),
                        round(max(0.0, min(ys) - pad), 4),
                        round(min(1.0, max(xs) + pad), 4),
                        round(min(1.0, max(ys) + pad), 4),
                    ]
                out.append({
                    "gesture": name,
                    "confidence": round(score, 3),
                    "bbox_norm": bbox_norm,
                })
            return out
        except Exception as exc:
            logger.debug("Gesture inference skipped: %r", exc)
            return None


camera_vision_ai = CameraVisionAI()
