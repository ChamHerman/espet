"""
ESPET Web Dashboard UI Router

Serves the control dashboard at GET /. The actual page lives in
static/ (index.html, style.css, app.js) so it can be edited without
touching Python.
"""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, RedirectResponse

from auth.dashboard_auth import has_session, sign_in, sign_out

router = APIRouter(tags=["dashboard"])

_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@router.get(
    "/",
    response_class=FileResponse,
    summary="ESPET AI Agent Web Dashboard",
    description="Control dashboard: device status, profile, personality, memory, schedules, and MCP tools.",
)
async def dashboard():
    return FileResponse(_STATIC_DIR / "index.html")


@router.get(
    "/cloud",
    response_class=FileResponse,
    summary="Hybrid Cloud Gateway & LLM Config",
    description="Dedicated configuration page for Telegram bot token, server-side LLM relay, and chat bindings.",
)
async def cloud_dashboard():
    return FileResponse(_STATIC_DIR / "cloud.html")


@router.get(
    "/stt",
    response_class=FileResponse,
    summary="Hardware Microphone & STT Tester",
    description="Dedicated testing page for ESP32 INMP441 microphone capture, real-time Whisper transcription, and VAD controls.",
)
async def stt_dashboard():
    return FileResponse(_STATIC_DIR / "stt.html")


@router.get("/login", include_in_schema=False, response_model=None)
async def login_page(request: Request):
    if has_session(request):
        return RedirectResponse("/", status_code=303, headers={"Cache-Control": "no-store"})
    return FileResponse(_STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


router.add_api_route("/login", sign_in, methods=["POST"], include_in_schema=False)
router.add_api_route("/logout", sign_out, methods=["POST"], include_in_schema=False)
