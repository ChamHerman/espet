"""
Configuration Router

Web dashboard + device config sync endpoints.

  GET    /api/config            — full config bundle (device pull + UI load)
  GET    /api/config/version    — per-section versions only (cheap poll)
  PUT    /api/ui/profile        — USER.md content
  PUT    /api/ui/soul           — SOUL.md content
  PUT    /api/ui/memory         — MEMORY.md content
  PUT    /api/ui/device         — device identity, sync interval, speaker settings
  GET    /api/ui/jobs           — list web-managed cron jobs
  POST   /api/ui/jobs           — create a cron job
  PUT    /api/ui/jobs/{job_id}  — edit a cron job
  DELETE /api/ui/jobs/{job_id}  — delete a cron job
  GET    /api/ui/skills         — list web-managed skill files
  POST   /api/ui/skills         — create a skill
  PUT    /api/ui/skills/{id}    — edit a skill
  DELETE /api/ui/skills/{id}    — delete a skill
  GET    /api/skills/sync       — skill bundle the ESP32 pulls (enabled only)

All endpoints require the shared device API key (Bearer), the same key the
ESP32 already uses for /api/mcp/execute. Single-user scope by design.
"""

import logging

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query

from auth.device_auth import verify_device_key
import config_store as store
from api.cloud_router import broadcast_config_updated, notify_device_sync, registry
from services.quiet_hours import QUIET_HOURS_MODES, normalize_quiet_hours, validate_hhmm

router = APIRouter(prefix="/api", tags=["config"])
logger = logging.getLogger("espet-backend.api.config")


@router.get("/devices", summary="List known devices and latest active device")
async def list_devices(_key: str = Depends(verify_device_key)):
    return {
        "devices": registry.list_devices(),
        "latest_device_id": registry.get_latest_device_id(),
    }


@router.post("/config/sync-now", summary="Trigger immediate device config sync")
async def post_sync_now(
    body: dict = Body(default={}),
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or body.get("device_id") or registry.get_latest_device_id()
    pushed = await notify_device_sync(did)
    return {"ok": True, "device_id": did, "pushed": bool(pushed)}


@router.post("/config/report", summary="Receive on-device state report over HTTP")
async def post_config_report(
    body: dict = Body(...),
    device_id: str | None = Query(None),
    x_device_id: str | None = Header(None, alias="X-Device-Id"),
    _key: str = Depends(verify_device_key),
):
    did = device_id or x_device_id or body.get("device_id") or registry.get_latest_device_id()
    if body.get("jobs"):
        # Schedules are backend-owned; a device snapshot must never write them.
        raise HTTPException(
            status_code=400,
            detail="Device reports cannot carry schedules: jobs are managed by the backend only.",
        )
    cfg = store.apply_device_report(did, body.get("memory_md"))
    return {"ok": True, "device_id": did, "versions": cfg["versions"], "jobs": cfg["jobs"]}


@router.get(
    "/config",
    summary="Full configuration bundle",
    description=(
        "Everything the device pulls: profile/personality/memory markdown, "
        "device settings (with POSIX TZ for the ESP32), and web-managed cron "
        "jobs. Per-section versions let the device apply only what changed."
    ),
)
async def get_config(
    device_id: str | None = Query(None),
    x_device_id: str | None = Header(None, alias="X-Device-Id"),
    _key: str = Depends(verify_device_key),
):
    did = device_id or x_device_id or registry.get_latest_device_id()
    return store.device_bundle(store.get_config(did))


@router.get("/config/version", summary="Per-section config versions")
async def get_config_version(
    device_id: str | None = Query(None),
    x_device_id: str | None = Header(None, alias="X-Device-Id"),
    _key: str = Depends(verify_device_key),
):
    did = device_id or x_device_id or registry.get_latest_device_id()
    cfg = store.get_config(did)
    return {"versions": cfg["versions"], "device": cfg["device"]}


@router.put("/ui/profile", summary="Update USER.md (profile)")
async def put_profile(
    body: dict = Body(...),
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or body.get("device_id") or registry.get_latest_device_id()
    content = body.get("user_md")
    if content is None or not content.strip():
        raise HTTPException(422, "user_md is required")
    cfg = store.update_markdown("user", content, did)
    await notify_device_sync(did)
    return {"ok": True, "versions": cfg["versions"]}


@router.put("/ui/soul", summary="Update SOUL.md (personality)")
async def put_soul(
    body: dict = Body(...),
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or body.get("device_id") or registry.get_latest_device_id()
    content = body.get("soul_md")
    if content is None or not content.strip():
        raise HTTPException(422, "soul_md is required")
    cfg = store.update_markdown("soul", content, did)
    await notify_device_sync(did)
    return {"ok": True, "versions": cfg["versions"]}


@router.put("/ui/memory", summary="Update manual notes in working memory")
async def put_memory(
    body: dict = Body(...),
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or body.get("device_id") or registry.get_latest_device_id()
    content = body.get("memory_md")
    if content is None:
        raise HTTPException(422, "memory_md is required")
    cfg = store.update_markdown("memory", content, did)
    await notify_device_sync(did)
    return {"ok": True, "versions": cfg["versions"], "memory_md": cfg["memory_md"]}


@router.get("/ui/device/wake-name")
async def check_wake_name(name: str = Query(max_length=31), _key: str = Depends(verify_device_key)):
    from difflib import get_close_matches
    import re
    import cmudict

    words = re.findall(r"[a-zA-Z]+(?:'[a-zA-Z]+)?", name)
    dictionary = cmudict.dict()
    known = bool(words) and bool(re.fullmatch(r"[a-zA-Z' -]+", name)) and all(
        word.lower() in dictionary for word in words
    )
    if known:
        return {"known": True, "suggestions": []}

    combined = "".join(words)
    suggestions = get_close_matches(combined.lower(), dictionary, n=4, cutoff=0.65)
    if 2 <= len(combined) <= 8:
        suggestions.insert(0, " ".join(combined.upper()))
    return {"known": False, "suggestions": suggestions[:4] or ["milo", "nova", "echo"]}


@router.put("/ui/device", summary="Update device settings")
async def put_device(
    body: dict = Body(...),
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or body.get("device_id") or registry.get_latest_device_id()
    tts_voice = body.get("tts_voice")
    tts_volume = body.get("tts_volume")
    photo_destination = body.get("photo_destination")
    photo_chat = ""
    if photo_destination is not None:
        if photo_destination not in store.PHOTO_DESTINATIONS:
            raise HTTPException(422, "Unknown camera-button destination")
        if photo_destination != "web":
            photo_chat = body.get("photo_telegram_chat_id")
            if not isinstance(photo_chat, str) or photo_chat not in registry.chats_for_device(did):
                raise HTTPException(422, "Choose a Telegram chat bound to this device")
    if tts_volume is not None and (type(tts_volume) is not int or not 0 <= tts_volume <= 200):
        raise HTTPException(422, "Speaker volume must be an integer from 0 to 200")
    if tts_voice is not None:
        from api.voice_router import DEBUG_VOICE_PRESETS

        if tts_voice != "" and not any(preset["id"] == tts_voice for preset in DEBUG_VOICE_PRESETS):
            raise HTTPException(422, "Unknown speaker voice")

    quiet_hours_enabled = None
    if "quiet_hours_enabled" in body and body["quiet_hours_enabled"] is not None:
        if type(body["quiet_hours_enabled"]) is not bool:
            raise HTTPException(422, "quiet_hours_enabled must be true or false")
        quiet_hours_enabled = body["quiet_hours_enabled"]

    quiet_hours_start = None
    if "quiet_hours_start" in body and body["quiet_hours_start"] is not None:
        quiet_hours_start = validate_hhmm(body["quiet_hours_start"])
        if quiet_hours_start is None:
            raise HTTPException(422, "Quiet hours start time must be HH:MM (00:00–23:59)")

    quiet_hours_end = None
    if "quiet_hours_end" in body and body["quiet_hours_end"] is not None:
        quiet_hours_end = validate_hhmm(body["quiet_hours_end"])
        if quiet_hours_end is None:
            raise HTTPException(422, "Quiet hours end time must be HH:MM (00:00–23:59)")

    quiet_hours_mode = None
    if "quiet_hours_mode" in body and body["quiet_hours_mode"] is not None:
        if body["quiet_hours_mode"] not in QUIET_HOURS_MODES:
            raise HTTPException(422, "Unknown quiet hours mode")
        quiet_hours_mode = body["quiet_hours_mode"]

    if any(v is not None for v in (quiet_hours_enabled, quiet_hours_start, quiet_hours_end, quiet_hours_mode)):
        existing_qh = normalize_quiet_hours(store.get_device_settings_readonly(did))
        eff_start = quiet_hours_start if quiet_hours_start is not None else existing_qh["start"]
        eff_end = quiet_hours_end if quiet_hours_end is not None else existing_qh["end"]
        if eff_start == eff_end:
            raise HTTPException(422, "Quiet hours start and end times must be different")

    cfg = store.update_device_settings(
        tts_voice=tts_voice,
        tts_volume=tts_volume,
        photo_destination=photo_destination,
        photo_telegram_chat_id=photo_chat,
        quiet_hours_enabled=quiet_hours_enabled,
        quiet_hours_start=quiet_hours_start,
        quiet_hours_end=quiet_hours_end,
        quiet_hours_mode=quiet_hours_mode,
        name=body.get("name", ""),
        wake_pronunciation=body.get("wake_pronunciation"),
        timezone_iana=body.get("timezone", ""),
        sync_interval_s=body.get("sync_interval_s", 0),
        device_id=did,
    )
    await notify_device_sync(did)
    return {"ok": True, "versions": cfg["versions"], "device": cfg["device"]}


# ── Cron jobs ─────────────────────────────────────────────────────

@router.get("/ui/jobs", summary="List web-managed cron jobs")
async def list_jobs(
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or registry.get_latest_device_id()
    return {"jobs": store.get_config(did)["jobs"]}


@router.post("/ui/jobs", summary="Create a cron job")
async def create_job(
    body: dict = Body(...),
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or body.get("device_id") or registry.get_latest_device_id()
    payload = dict(body)
    if not payload.get("channel"):
        payload["channel"] = "both"
    if payload["channel"] in ("both", "telegram") and not str(payload.get("chat_id") or "").strip():
        bound_chat = registry.primary_chat_for_device(did) or ""
        if not bound_chat:
            raise HTTPException(
                422,
                "No Telegram chat is bound to this ESPET device. Send a message to the Telegram bot first to pair, or disable Telegram to use OLED + Voice only.",
            )
        payload["chat_id"] = bound_chat
    cfg, error = store.add_job(payload, did)
    if error:
        raise HTTPException(422, error)
    await notify_device_sync(did)
    return {"ok": True, "versions": cfg["versions"], "jobs": cfg["jobs"]}


@router.put("/ui/jobs/{job_id}", summary="Edit a cron job")
async def edit_job(
    job_id: str,
    body: dict = Body(...),
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or body.get("device_id") or registry.get_latest_device_id()
    payload = dict(body)
    if payload.get("channel") in ("both", "telegram") and not str(payload.get("chat_id") or "").strip():
        bound_chat = registry.primary_chat_for_device(did) or ""
        if not bound_chat:
            raise HTTPException(
                422,
                "No Telegram chat is bound to this ESPET device. Send a message to the Telegram bot first to pair, or disable Telegram to use OLED + Voice only.",
            )
        payload["chat_id"] = bound_chat
    cfg, error = store.update_job(job_id, payload, did)
    if error:
        status = 404 if "not found" in error else 422
        raise HTTPException(status, error)
    await notify_device_sync(did)
    return {"ok": True, "versions": cfg["versions"], "jobs": cfg["jobs"]}


@router.delete("/ui/jobs/{job_id}", summary="Delete a cron job")
async def remove_job(
    job_id: str,
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or registry.get_latest_device_id()
    cfg = store.delete_job(job_id, did)
    await notify_device_sync(did)
    return {"ok": True, "versions": cfg["versions"], "jobs": cfg["jobs"]}

# ── Skills (web-managed skill markdown files) ─────────────────────

@router.get("/ui/skills", summary="List web-managed skills")
async def list_skills(
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or registry.get_latest_device_id()
    return {"skills": store.get_config(did)["skills"]}


@router.post("/ui/skills", summary="Create a skill")
async def create_skill(
    body: dict = Body(...),
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or body.get("device_id") or registry.get_latest_device_id()
    cfg, error = store.add_skill(body, did)
    if error:
        raise HTTPException(422, error)
    await notify_device_sync(did)
    return {"ok": True, "versions": cfg["versions"], "skills": cfg["skills"]}


@router.put("/ui/skills/{skill_id}", summary="Edit a skill")
async def edit_skill(
    skill_id: str,
    body: dict = Body(...),
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or body.get("device_id") or registry.get_latest_device_id()
    cfg, error = store.update_skill(skill_id, body, did)
    if error:
        status = 404 if "not found" in error else 422
        raise HTTPException(status, error)
    await notify_device_sync(did)
    return {"ok": True, "versions": cfg["versions"], "skills": cfg["skills"]}


@router.delete("/ui/skills/{skill_id}", summary="Delete a skill")
async def remove_skill(
    skill_id: str,
    device_id: str | None = Query(None),
    _key: str = Depends(verify_device_key),
):
    did = device_id or registry.get_latest_device_id()
    cfg, error = store.delete_skill(skill_id, did)
    if error:
        raise HTTPException(404, error)
    await notify_device_sync(did)
    return {"ok": True, "versions": cfg["versions"], "skills": cfg["skills"]}


@router.get(
    "/skills/sync",
    summary="Skill bundle for the device",
    description=(
        "Full markdown content of every enabled skill. The ESP32 pulls this "
        "only when versions.skills in GET /api/config is newer than the last "
        "applied version, then writes each file into /spiffs/skills/."
    ),
)
async def skills_sync(
    device_id: str | None = Query(None),
    x_device_id: str | None = Header(None, alias="X-Device-Id"),
    _key: str = Depends(verify_device_key),
):
    did = device_id or x_device_id or registry.get_latest_device_id()
    return store.skills_sync_bundle(store.get_config(did))
