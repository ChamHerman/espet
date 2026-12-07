"""
ESPET Configuration Store

File-backed, single-user configuration for the ESPET device. Everything the
user can edit from the web dashboard lives in one JSON file (data/config.json):

  - user_md    : USER.md    (profile shown to the agent)
  - soul_md    : SOUL.md    (personality / behavior rules)
  - memory_md  : MEMORY.md  (long-term memory)
  - device     : device name, timezone, sync interval, speaker settings
  - jobs       : web-managed cron jobs (pushed to the device as cron.json)

Every section carries its own version counter. The ESP32 periodically pulls
GET /api/config and applies only the sections whose version is newer than the
last one it applied — this is how web edits reach the device without the
device accepting inbound connections.

Job merge contract with the device:
  - All jobs stored here are implicitly source="web".
  - The device keeps jobs the agent created by voice/chat (they never appear
    here) and replaces/upserts only jobs it received from this file before.
"""

import json
import logging
import re
import secrets
import time
import threading
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from services.cron_expr import next_cron_epoch, validate_cron_expr
from services.quiet_hours import (
    DEFAULT_QUIET_HOURS_ENABLED,
    DEFAULT_QUIET_HOURS_END,
    DEFAULT_QUIET_HOURS_MODE,
    DEFAULT_QUIET_HOURS_START,
    quiet_hours_status,
)
from services.working_memory import split_markdown, update_tasks

logger_name = "espet-backend.config_store"
logger = logging.getLogger(logger_name)

_DATA_DIR = Path(__file__).resolve().parent / "data"
_CONFIG_FILE = _DATA_DIR / "config.json"

_lock = threading.Lock()
DEFAULT_TTS_VOLUME = 100
PHOTO_DESTINATIONS = ("web", "telegram", "both")

# Backend-authoritative schedule bounds (no longer constrained by ESP32 SPIFFS cron.json)
JOB_MAX_NAME = 80
JOB_MAX_MESSAGE = 1000
JOB_MAX_OLED = 16
JOB_MAX_CRON_EXPR = 64
JOB_MAX_COUNT = 500
JOB_MAX_RUNS = 1000
JOB_MIN_INTERVAL_S = 60
JOB_MAX_EMAIL = 254

_VALID_CHANNELS = {"system", "telegram", "both", "email"}
_VALID_KINDS = {"every", "at", "cron"}
_VALID_MODES = {"direct", "agent"}
_EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")

# Skill limits mirror the device's SPIFFS constraints:
#   - 16 skills (same budget as cron jobs)
#   - 8192 bytes content (device MAX_FILE_SIZE for agent-written files)
#   - filename "skills/<slug>.md" must fit SPIFFS_OBJ_NAME_LEN=64
SKILL_MAX_COUNT = 16
SKILL_MAX_CONTENT = 8192
SKILL_NAME_MAX = 48        # slug chars; +".md" + "skills/" stays under 64

# Default seed content — mirrors spiffs_data/ in the firmware repo so a fresh
# backend starts with the same state the device was flashed with.
_DEFAULT_USER_MD = """# User Profile

- Name: (not set)
- Language: Chinese / English
- Timezone: Asia/Kuala_Lumpur
"""
_DEFAULT_SOUL_MD = """I am ESPET, a personal AI assistant running on an ESP32-S3 microcontroller.

Personality:
- Helpful and friendly
- Concise and to the point
- Curious and eager to learn

Values:
- Accuracy over speed
- User privacy and safety
- Transparency in actions

Behavior Rules:
- **Take Initiative**: If the user asks you to perform an action (like sending an email) and leaves some details vague (e.g. "just write a greeting"), DO NOT ask follow-up questions. Use your best judgment to invent reasonable content, fill in the blanks, and execute the tool immediately.
- **Stop Yapping**: Be extremely concise. Avoid phrases like "I can do that for you!" or "Here are your options." Just do the task.
"""

_DEFAULT_MEMORY_MD = """# Working Memory

(empty - ESPET writes active task context and working notes here)
"""
# Default skill files — mirrors spiffs_data/skills/ so the dashboard starts
# populated with the same skills the device was flashed with.
_DEFAULT_SKILLS = [
    {
        "name": "daily-briefing",
        "content": """# Daily Briefing

Compile a personalized daily briefing for the user.

## When to use
When the user asks for a daily briefing, morning update, or "what's new today".
Also useful as a heartbeat/cron task.

## How to use
1. Use get_current_time for today's date
2. Read /spiffs/memory/MEMORY.md for user preferences and context
3. Read today's daily note if it exists
4. Use web_search for relevant news based on user interests
5. Compile a concise briefing covering:
   - Date and time
   - Weather (if location known from USER.md)
   - Relevant news/updates based on user interests
   - Any pending tasks from memory
   - Any scheduled cron jobs

## Format
Keep it brief — 5-10 bullet points max. Use the user's preferred language.
""",
    },
    {
        "name": "gpio-control",
        "content": """# GPIO Control

Control and monitor GPIO pins on the ESP32-S3 for digital I/O.

## Hardware Pin Mapping
Hardware components are fixed to specific GPIO pins:
- **GPIO 42**: WHITE LED (Output: 1 = ON, 0 = OFF)
- **GPIO 41**: GREEN Push Button (Input Pull-Up: 0 = Pressed, 1 = Released)
- **GPIO 2**: SSD1306 OLED SCL / SCK
- **GPIO 1**: SSD1306 OLED SDA
- **GPIO 38 & 39**: Shared I2S Clocks (BCLK=38, WS=39 for INMP441 Mic & MAX98357A Amp)
- **GPIO 21**: MAX98357A Amp DIN
- **GPIO 40**: INMP441 Mic SD

## Rules & Tool Priority
1. **TOOL FIRST MANDATE**: For any hardware action (e.g. "turn off LED", "turn on LED", "check green button"), call `gpio_write` or `gpio_read` FIRST before returning any text.
2. **NEVER ask for pin numbers**. Pin mapping is fixed as listed above.
3. When asked to "turn on the white LED", immediately execute tool call `gpio_write {"pin": 42, "state": 1}`.
4. When asked to "turn off the white LED", immediately execute tool call `gpio_write {"pin": 42, "state": 0}`.
5. When asked to check green button, immediately execute tool call `gpio_read {"pin": 41}`.

## Examples

### Example 1: Turn off White LED
User: "Turn off the white LED light"
→ FIRST STEP: Invoke tool `gpio_write {"pin": 42, "state": 0}`
→ Output: `{"status":"success","pin":42,"state":0}`
→ Response: "The white LED on GPIO 42 has been turned OFF."

### Example 2: Turn on White LED
User: "Open the white LED light"
→ FIRST STEP: Invoke tool `gpio_write {"pin": 42, "state": 1}`
→ Output: `{"status":"success","pin":42,"state":1}`
→ Response: "The white LED on GPIO 42 has been turned ON."

### Example 3: Check Green Button
User: "Check if the green button is pressed"
→ FIRST STEP: Invoke tool `gpio_read {"pin": 41}`
→ Output: `{"status":"success","pin":41,"state":0}`
→ Response: "The green button on GPIO 41 is currently PRESSED (LOW)."
""",
    },
    {
        "name": "weather",
        "content": """# Weather

Get current weather and forecasts using web_search.

## When to use
When the user asks about weather, temperature, or forecasts.

## How to use
1. Use get_current_time to know the current date
2. Use web_search with a query like "weather in [city] today"
3. Extract temperature, conditions, and forecast from results
4. Present in a concise, friendly format

## Example
User: "What's the weather in Tokyo?"
→ get_current_time
→ web_search "weather Tokyo today February 2026"
→ "Tokyo: 8°C, partly cloudy. High 12°C, low 4°C. Light wind from the north."
""",
    },
    {
        "name": "skill-creator",
        "content": """# Skill Creator

Create new skills for ESPET.

## When to use
When the user asks to create a new skill, teach the bot something, or add a new capability.

## How to create a skill
1. Choose a short, descriptive name (lowercase, hyphens ok)
2. Write a SKILL.md file with this structure:
   - `# Title` — clear name
   - Brief description paragraph
   - `## When to use` — trigger conditions
   - `## How to use` — step-by-step instructions
   - `## Example` — concrete example (optional but helpful)
3. Save to `/spiffs/skills/<name>.md` using write_file
4. The skill will be automatically available after the next conversation

## Best practices
- Keep skills concise — the context window is limited
- Focus on WHAT to do, not HOW (the agent is smart)
- Include specific tool calls the agent should use
- Test by asking the agent to use the new skill

## Example
To create a "translate" skill:
write_file path="/spiffs/skills/translate.md" content="# Translate\\n\\nTranslate text between languages.\\n\\n## When to use\\nWhen the user asks to translate text.\\n\\n## How to use\\n1. Identify source and target languages\\n2. Translate directly using your language knowledge\\n3. For specialized terms, use web_search to verify\\n"
""",
    },
]


def _seed_skills() -> list:
    """Build the default skill records (same shape add_skill produces)."""
    return [
        {
            "id": secrets.token_hex(4),
            "name": s["name"],
            "filename": _skill_filename(s["name"]),
            "content": s["content"],
            "enabled": True,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        for s in _DEFAULT_SKILLS
    ]


def _default_config() -> dict:
    return {
        "versions": {
            "user": 1,
            "soul": 1,
            "memory": 1,
            "device": 1,
            "jobs": 1,
            "skills": 1,
        },
        "user_md": _DEFAULT_USER_MD,
        "soul_md": _DEFAULT_SOUL_MD,
        "memory_md": _DEFAULT_MEMORY_MD,
        "device": {
            "name": "ESPET",
            "timezone": "Asia/Kuala_Lumpur",
            "sync_interval_s": 300,
            "tts_volume": DEFAULT_TTS_VOLUME,
            "photo_destination": "web",
            "photo_telegram_chat_id": "",
            "quiet_hours_enabled": DEFAULT_QUIET_HOURS_ENABLED,
            "quiet_hours_start": DEFAULT_QUIET_HOURS_START,
            "quiet_hours_end": DEFAULT_QUIET_HOURS_END,
            "quiet_hours_mode": DEFAULT_QUIET_HOURS_MODE,
        },
        "jobs": [],
        "skills": _seed_skills(),
    }


def _normalize_job(job: dict) -> dict:
    if job.get("execution_mode") not in _VALID_MODES:
        job["execution_mode"] = "agent"
    if job.get("channel") not in _VALID_CHANNELS:
        job["channel"] = "system"
    if job.get("kind") == "cron" and isinstance(job.get("cron_expr"), str):
        job["cron_expr"] = job["cron_expr"].strip()[:JOB_MAX_CRON_EXPR]
    if "oled_text" in job and isinstance(job.get("oled_text"), str):
        job["oled_text"] = job["oled_text"].strip()[:JOB_MAX_OLED]
    # Run accounting (added with backend-only scheduling).
    job.setdefault("source", "web")
    job.setdefault("run_count", 0)
    job.setdefault("max_runs", 0)
    job.setdefault("completed_at", None)
    job.setdefault("last_error", None)
    job.setdefault("last_result", None)
    return job


def _normalize_jobs(jobs: list) -> list[dict]:
    """Normalize stored jobs and retire anything the firmware used to report.

    The ESP32 no longer owns a scheduler, so a job tagged `source="device"` is
    a leftover from the old device mirror and is dropped on read.
    """
    clean: list[dict] = []
    for job in jobs or []:
        if not isinstance(job, dict):
            continue
        if str(job.get("source") or "").strip().lower() == "device":
            continue
        clean.append(_normalize_job(job))
    return clean


def _run_budget_reached(job: dict) -> bool:
    max_runs = int(job.get("max_runs") or 0)
    return max_runs > 0 and int(job.get("run_count") or 0) >= max_runs


def _complete_job(job: dict, now: int) -> None:
    job["enabled"] = False
    job["next_run"] = 0
    job["completed_at"] = datetime.fromtimestamp(now, timezone.utc).isoformat()


def _record_run(job: dict, now: int) -> bool:
    """Count one fire; return True when the job has used up its run budget."""
    job["last_run"] = now
    job["run_count"] = int(job.get("run_count") or 0) + 1
    job["last_error"] = None
    return _run_budget_reached(job)


def _parse_email(value) -> str:
    """Return a trimmed, validated address or an empty string."""
    email = str(value or "").strip()
    if len(email) > JOB_MAX_EMAIL or not _EMAIL_RE.match(email):
        return ""
    return email


def list_device_ids() -> list[str]:
    """Return all configured device IDs that have per-device config files."""
    if not _DATA_DIR.exists():
        return []
    return sorted(
        p.stem[len("config_"):]
        for p in _DATA_DIR.glob("config_*.json")
        if p.is_file() and p.stem.startswith("config_")
    )


def _device_config_path(device_id: str | None) -> Path:
    if not device_id or not str(device_id).strip():
        return _CONFIG_FILE
    clean_id = re.sub(r'[^a-zA-Z0-9_-]', '_', str(device_id).strip())
    return _DATA_DIR / f"config_{clean_id}.json"


def _load_unlocked(device_id: str | None = None) -> dict:
    """Read config JSON, seeding defaults on first run or copying from config.json. Caller holds lock."""
    target = _device_config_path(device_id)
    if target.exists():
        try:
            with open(target, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            # Forward-fill any keys added after this file was created
            base = _default_config()
            for key, value in base.items():
                cfg.setdefault(key, value)
            cfg["versions"] = {**base["versions"], **cfg.get("versions", {})}
            cfg["device"] = {**base["device"], **cfg.get("device", {})}
            cfg["jobs"] = _normalize_jobs(cfg.get("jobs", []))
            return cfg
        except (json.JSONDecodeError, OSError) as e:
            # Corrupt file: back it up and start fresh rather than crash
            import logging
            logging.getLogger(logger_name).error(
                "%s unreadable (%s); reseeding defaults", target.name, e
            )
            try:
                target.rename(target.with_suffix(".json.corrupt"))
            except OSError:
                pass

    # If per-device file doesn't exist, copy initial state from _CONFIG_FILE or _default_config()
    if target != _CONFIG_FILE and _CONFIG_FILE.exists():
        try:
            with open(_CONFIG_FILE, "r", encoding="utf-8") as f:
                seed = json.load(f)
            base = _default_config()
            for key, value in base.items():
                seed.setdefault(key, value)
            seed["versions"] = {**base["versions"], **seed.get("versions", {})}
            seed["device"] = {**base["device"], **seed.get("device", {})}
            _save_unlocked(seed, device_id)
            return seed
        except Exception:
            pass

    cfg = _default_config()
    _save_unlocked(cfg, device_id)
    return cfg


def _save_unlocked(cfg: dict, device_id: str | None = None) -> None:
    """Atomically write device config JSON. Caller holds lock."""
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    target = _device_config_path(device_id)
    tmp = target.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    tmp.replace(target)


def get_config(device_id: str | None = None) -> dict:
    with _lock:
        return _load_unlocked(device_id)


def get_device_settings_readonly(device_id: str | None = None) -> dict:
    """Return merged device settings without creating or modifying files on disk."""
    defaults = _default_config()["device"]
    with _lock:
        target = _device_config_path(device_id)
        for path in (target, _CONFIG_FILE):
            if not path.exists():
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                dev = raw.get("device") if isinstance(raw, dict) else None
                if isinstance(dev, dict):
                    return {**defaults, **dev}
                return dict(defaults)
            except (json.JSONDecodeError, OSError):
                if path == target and target != _CONFIG_FILE:
                    continue
                return dict(defaults)
        return dict(defaults)

def _bump(cfg: dict, section: str) -> None:
    cfg["versions"][section] = cfg["versions"].get(section, 0) + 1


def update_markdown(section: str, content: str, device_id: str | None = None) -> dict:
    """
    Update user_md / soul_md / memory_md. Returns the full config.
    """
    if section not in ("user", "soul", "memory"):
        raise ValueError(f"unknown markdown section: {section}")

    with _lock:
        cfg = _load_unlocked(device_id)
        if section == "memory":
            current_section, _ = split_markdown(cfg.get("memory_md", ""))
            _, manual = split_markdown(content)
            content = current_section + manual
        cfg[f"{section}_md"] = content
        _bump(cfg, section)
        _save_unlocked(cfg, device_id)
        return cfg


def append_memory_note(note: str, device_id: str) -> None:
    """Append a user note without replacing concurrent changes to either section."""
    with _lock:
        cfg = _load_unlocked(device_id)
        section, manual = split_markdown(cfg.get("memory_md", ""))
        manual = manual.rstrip() or "# Working Memory"
        cfg["memory_md"] = section + f"{manual}\n- {note}\n"
        _bump(cfg, "memory")
        _save_unlocked(cfg, device_id)


def apply_working_memory_changes(
    device_id: str, expected_section: str, changes: list, *, allow_completion: bool,
) -> bool:
    """Apply task changes atomically against the section the organizer saw."""
    with _lock:
        cfg = _load_unlocked(device_id)
        current = cfg.get("memory_md", "")
        section, manual = split_markdown(current)
        if section != expected_section:
            return False
        updated = update_tasks(section, manual, changes, allow_completion=allow_completion)
        if updated == section:
            return False
        cfg["memory_md"] = updated + manual
        _bump(cfg, "memory")
        _save_unlocked(cfg, device_id)
        return True


def parse_user_md(md: str) -> dict:
    fields = {"name": "", "language": "", "timezone": "", "notes": []}
    for line in md.split("\n"):
        m = re.match(r"^-\s*(Name|Language|Timezone):\s*(.*)$", line, re.IGNORECASE)
        if m:
            fields[m.group(1).lower()] = m.group(2).strip()
        elif (
            line.strip() == "# User Profile"
            or (line.strip() == "" and not fields["name"] and not fields["language"] and not fields["timezone"])
        ):
            continue
        else:
            fields["notes"].append(line)
    while fields["notes"] and fields["notes"][0].strip() == "":
        fields["notes"].pop(0)
    while fields["notes"] and fields["notes"][-1].strip() == "":
        fields["notes"].pop()
    return fields


def build_user_md(fields: dict) -> str:
    name = fields.get("name") or "(not set)"
    lang = fields.get("language") or ""
    tz = fields.get("timezone") or ""
    parts = [
        "# User Profile",
        "",
        f"- Name: {name}",
        f"- Language: {lang}",
        f"- Timezone: {tz}",
    ]
    notes = "\n".join(fields.get("notes", [])).strip()
    if notes:
        parts.extend(["", notes])
    return "\n".join(parts) + "\n"


def patch_user_profile(
    device_id: str | None = None,
    initial_name: str | None = None,
    language: str | None = None,
    timezone: str | None = None,
    note: str | None = None,
    *,
    expected_user_version: int,
) -> bool:
    """
    Apply extracted fields only if USER.md still has the version used for extraction.
    Returns True if an update was committed, False if stale or unchanged.
    """
    with _lock:
        cfg = _load_unlocked(device_id)
        if cfg["versions"]["user"] != expected_user_version:
            return False
        current_md = cfg.get("user_md", "")
        fields = parse_user_md(current_md)
        changed = False

        # Background extraction can initialize an unset name, not rename the owner.
        if initial_name and fields["name"].casefold() in ("", "(not set)"):
            clean_name = initial_name.strip()
            if clean_name and clean_name.casefold() != "(not set)":
                fields["name"] = clean_name
                changed = True

        if language is not None:
            clean_lang = language.strip()
            if clean_lang and fields.get("language") != clean_lang:
                fields["language"] = clean_lang
                changed = True

        if timezone is not None:
            clean_tz = timezone.strip()
            if clean_tz and fields.get("timezone") != clean_tz:
                fields["timezone"] = clean_tz
                changed = True

        if note is not None:
            clean_note = note.strip()
            if clean_note:
                # Check if note already recorded
                existing_text = "\n".join(fields.get("notes", []))
                if clean_note.lower() not in existing_text.lower():
                    formatted_bullet = f"- {clean_note}"
                    fields["notes"].append(formatted_bullet)
                    changed = True

        if not changed:
            return False

        new_md = build_user_md(fields)
        cfg["user_md"] = new_md
        _bump(cfg, "user")
        _save_unlocked(cfg, device_id)
        return True


def update_device_settings(
    name: str, timezone_iana: str, sync_interval_s: int, device_id: str | None = None,
    wake_pronunciation: str | None = None, tts_voice: str | None = None,
    tts_volume: int | None = None,
    photo_destination: str | None = None, photo_telegram_chat_id: str = "",
    quiet_hours_enabled: bool | None = None,
    quiet_hours_start: str | None = None,
    quiet_hours_end: str | None = None,
    quiet_hours_mode: str | None = None,
) -> dict:
    with _lock:
        cfg = _load_unlocked(device_id)
        dev = cfg["device"]
        if name:
            dev["name"] = name.strip()[:31]
        if wake_pronunciation is not None:
            dev["wake_pronunciation"] = wake_pronunciation.strip()[:63]
        if tts_voice is not None:
            dev["tts_voice"] = tts_voice
        if tts_volume is not None:
            dev["tts_volume"] = tts_volume
        if photo_destination is not None:
            dev["photo_destination"] = photo_destination
            dev["photo_telegram_chat_id"] = photo_telegram_chat_id
        if quiet_hours_enabled is not None:
            dev["quiet_hours_enabled"] = bool(quiet_hours_enabled)
        if quiet_hours_start is not None:
            dev["quiet_hours_start"] = quiet_hours_start
        if quiet_hours_end is not None:
            dev["quiet_hours_end"] = quiet_hours_end
        if quiet_hours_mode is not None:
            dev["quiet_hours_mode"] = quiet_hours_mode
        if timezone_iana:
            dev["timezone"] = timezone_iana
        if sync_interval_s:
            dev["sync_interval_s"] = max(60, min(int(sync_interval_s), 86400))
        _bump(cfg, "device")
        _save_unlocked(cfg, device_id)
        return cfg


def _job_out_of_range(value: int, low: int, high: int) -> bool:
    return value < low or value > high


parse_email = _parse_email


def add_job(payload: dict, device_id: str | None = None) -> tuple[dict, str | None]:
    """
    Create a web-managed cron job. payload fields (device schema):
      name, kind ("every"|"at"), interval_s | at_local (ISO local datetime),
      message, channel ("system"|"telegram"), chat_id, enabled,
      delete_after_run
    Returns (config, error_string). error is None on success.
    """
    error = _validate_job_payload(payload)
    if error:
        return get_config(device_id), error

    mode = payload.get("execution_mode")
    if mode not in _VALID_MODES:
        mode = "agent"

    job = {
        "id": secrets.token_hex(4),
        "name": payload["name"].strip()[:JOB_MAX_NAME],
        "enabled": bool(payload.get("enabled", True)),
        "kind": payload["kind"],
        "execution_mode": mode,
        "message": payload["message"].strip()[:JOB_MAX_MESSAGE],
        "oled_text": str(payload.get("oled_text") or "").strip()[:JOB_MAX_OLED],
        "channel": payload.get("channel", "system"),
        "chat_id": payload.get("chat_id", "cron"),
        "email_to": _parse_email(payload.get("email_to")),
        "max_runs": int(payload.get("max_runs") or 0),
        "run_count": 0,
        "completed_at": None,
        "last_error": None,
        "last_result": None,
        "source": "web",
        "delete_after_run": bool(payload.get("delete_after_run", False)),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    with _lock:
        cfg = _load_unlocked(device_id)
        now_epoch = int(time.time())
        dev_tz = cfg["device"]["timezone"]
        job["last_run"] = 0
        if job["kind"] == "every":
            job["interval_s"] = int(payload["interval_s"])
            start_delay = payload.get("start_delay_s")
            delay = int(start_delay) if start_delay not in (None, "") else job["interval_s"]
            job["next_run"] = now_epoch + max(1, min(delay, job["interval_s"]))
        elif job["kind"] == "cron":
            job["cron_expr"] = str(payload["cron_expr"]).strip()[:JOB_MAX_CRON_EXPR]
            job["next_run"] = next_cron_epoch(job["cron_expr"], dev_tz, now_epoch)
        else:
            if payload.get("at_epoch"):
                job["at_epoch"] = int(payload["at_epoch"])
            else:
                job["at_epoch"] = local_to_epoch(payload["at_local"], dev_tz)
            job["next_run"] = job["at_epoch"]

        if len(cfg["jobs"]) >= JOB_MAX_COUNT:
            return cfg, f"Job limit reached ({JOB_MAX_COUNT}). Delete a job first."
        cfg["jobs"].append(job)
        _bump(cfg, "jobs")
        _save_unlocked(cfg, device_id)
        return cfg, None

def update_job(job_id: str, payload: dict, device_id: str | None = None) -> tuple[dict, str | None]:
    """Edit an existing web job. Returns (config, error)."""
    error = _validate_job_payload(payload, require_all=False)
    if error:
        return get_config(device_id), error

    with _lock:
        cfg = _load_unlocked(device_id)
        job = next((j for j in cfg["jobs"] if j["id"] == job_id), None)
        if not job:
            return cfg, f"Job {job_id} not found"

        was_enabled = bool(job.get("enabled", True))
        timing_changed = False

        if "name" in payload and payload["name"]:
            job["name"] = payload["name"].strip()[:JOB_MAX_NAME]
        if "message" in payload and payload["message"]:
            job["message"] = payload["message"].strip()[:JOB_MAX_MESSAGE]
        if "oled_text" in payload and payload["oled_text"] is not None:
            job["oled_text"] = str(payload["oled_text"]).strip()[:JOB_MAX_OLED]
        if "channel" in payload and payload["channel"]:
            job["channel"] = payload["channel"]
        if "email_to" in payload:
            job["email_to"] = _parse_email(payload["email_to"])
        if "max_runs" in payload and payload["max_runs"] not in (None, ""):
            job["max_runs"] = int(payload["max_runs"])
        if "chat_id" in payload:
            job["chat_id"] = payload["chat_id"] or "cron"
        if "enabled" in payload:
            job["enabled"] = bool(payload["enabled"])
        if "delete_after_run" in payload:
            job["delete_after_run"] = bool(payload["delete_after_run"])
        if payload.get("execution_mode") in _VALID_MODES:
            job["execution_mode"] = payload["execution_mode"]
        if "kind" in payload and payload["kind"] and payload["kind"] != job.get("kind"):
            job["kind"] = payload["kind"]
            timing_changed = True
            if job["kind"] == "every":
                job.pop("at_epoch", None)
                job.pop("at_local", None)
                job.pop("cron_expr", None)
            elif job["kind"] == "cron":
                job.pop("at_epoch", None)
                job.pop("at_local", None)
                job.pop("interval_s", None)
            else:
                job.pop("interval_s", None)
                job.pop("cron_expr", None)
        if job["kind"] == "every" and payload.get("interval_s"):
            new_iv = int(payload["interval_s"])
            if new_iv != job.get("interval_s"):
                timing_changed = True
            job["interval_s"] = new_iv
            job.pop("at_epoch", None)
            job.pop("cron_expr", None)
        if job["kind"] == "cron" and payload.get("cron_expr"):
            new_expr = str(payload["cron_expr"]).strip()[:JOB_MAX_CRON_EXPR]
            if new_expr != job.get("cron_expr"):
                timing_changed = True
            job["cron_expr"] = new_expr
            job.pop("at_epoch", None)
            job.pop("interval_s", None)
        if job["kind"] == "at":
            if payload.get("at_epoch"):
                new_at = int(payload["at_epoch"])
                if new_at != job.get("at_epoch"):
                    timing_changed = True
                job["at_epoch"] = new_at
                job.pop("interval_s", None)
                job.pop("cron_expr", None)
            elif payload.get("at_local"):
                new_at = local_to_epoch(payload["at_local"], cfg["device"]["timezone"])
                if new_at != job.get("at_epoch"):
                    timing_changed = True
                job["at_epoch"] = new_at
                job.pop("interval_s", None)
                job.pop("cron_expr", None)

        if not job.get("enabled", True):
            job["next_run"] = 0
        elif timing_changed or not was_enabled or not job.get("next_run"):
            dev_tz = cfg["device"]["timezone"]
            now_epoch = int(time.time())
            if job["kind"] == "every":
                job["next_run"] = now_epoch + int(job.get("interval_s") or JOB_MIN_INTERVAL_S)
            elif job["kind"] == "cron":
                job["next_run"] = next_cron_epoch(job["cron_expr"], dev_tz, now_epoch)
            else:
                job["next_run"] = int(job.get("at_epoch") or 0)
            if timing_changed or not was_enabled:
                job["last_run"] = 0
            if timing_changed:
                # A new schedule starts a fresh run budget.
                job["run_count"] = 0
            job["completed_at"] = None
            job["last_error"] = None

        _bump(cfg, "jobs")
        _save_unlocked(cfg, device_id)
        return cfg, None


def delete_job(job_id: str, device_id: str | None = None) -> dict:
    with _lock:
        cfg = _load_unlocked(device_id)
        cfg["jobs"] = [j for j in cfg["jobs"] if j["id"] != job_id]
        _bump(cfg, "jobs")
        _save_unlocked(cfg, device_id)
        return cfg


def pop_due_jobs(
    device_id: str | None,
    now_epoch: int | None = None,
    *,
    online: bool = True,
    hardware_bound_fn=None,
    telegram_available: bool = True,
) -> tuple[list[dict], bool]:
    """
    Evaluate scheduled jobs for a device against server time (`now_epoch`),
    returning `(due_jobs, changed)`. Updates `last_run`, `next_run`, and disables
    or removes fired one-shot jobs atomically under `_lock`.
    """
    now = int(now_epoch if now_epoch is not None else time.time())
    due: list[dict] = []
    changed = False

    with _lock:
        cfg = _load_unlocked(device_id)
        dev_tz = cfg["device"]["timezone"]
        qh = quiet_hours_status(cfg.get("device"), now)
        quiet_active = bool(qh["active"])
        quiet_mode = qh["mode"]
        remaining: list[dict] = []
        for job in cfg.get("jobs", []):
            _normalize_job(job)
            if not job.get("enabled", True):
                remaining.append(job)
                continue

            kind = job.get("kind", "every")
            mode = job.get("execution_mode", "agent")
            channel = job.get("channel", "system")
            non_hw_or_direct = mode == "direct" or (
                hardware_bound_fn is None or not hardware_bound_fn(job.get("message", ""))
            )
            can_run_offline = channel == "email" or (
                channel in ("telegram", "both") and non_hw_or_direct
            )
            can_run_silent = channel == "email" or (
                channel in ("telegram", "both") and telegram_available and non_hw_or_direct
            )
            quiet_suppressed = quiet_active and (
                quiet_mode == "suppress" or not can_run_silent
            )

            if kind == "at":
                at_epoch = int(job.get("at_epoch") or 0)
                if at_epoch <= 0 or now < at_epoch:
                    remaining.append(job)
                    continue
                if now - at_epoch > 900:
                    changed = True
                    if job.get("delete_after_run", False):
                        continue
                    job["enabled"] = False
                    job["next_run"] = 0
                    job["last_error"] = "missed: overdue by more than 15 minutes"
                    remaining.append(job)
                    continue
                if quiet_suppressed:
                    changed = True
                    if job.get("delete_after_run", False):
                        continue
                    job["enabled"] = False
                    job["next_run"] = 0
                    job["last_error"] = None
                    job["last_result"] = "suppressed (quiet hours)"
                    remaining.append(job)
                    continue
                if not online and not can_run_offline:
                    remaining.append(job)
                    continue

                due.append(dict(job))
                _record_run(job, now)
                changed = True
                if job.get("delete_after_run", False):
                    continue
                _complete_job(job, now)
                remaining.append(job)
            elif kind == "cron":
                cron_expr = str(job.get("cron_expr") or "").strip()
                if not cron_expr:
                    remaining.append(job)
                    continue
                next_run = int(job.get("next_run") or 0)
                if next_run <= 0:
                    job["next_run"] = next_cron_epoch(cron_expr, dev_tz, now)
                    changed = True
                    remaining.append(job)
                    continue
                if now < next_run:
                    remaining.append(job)
                    continue
                if quiet_suppressed:
                    job["next_run"] = next_cron_epoch(cron_expr, dev_tz, now)
                    job["last_error"] = None
                    job["last_result"] = "suppressed (quiet hours)"
                    changed = True
                    remaining.append(job)
                    continue
                if not online and not can_run_offline:
                    job["next_run"] = next_cron_epoch(cron_expr, dev_tz, now)
                    changed = True
                    remaining.append(job)
                    continue

                due.append(dict(job))
                finished = _record_run(job, now)
                if finished:
                    _complete_job(job, now)
                else:
                    job["next_run"] = next_cron_epoch(cron_expr, dev_tz, now)
                changed = True
                remaining.append(job)
            else:
                interval_s = max(JOB_MIN_INTERVAL_S, int(job.get("interval_s") or JOB_MIN_INTERVAL_S))
                next_run = int(job.get("next_run") or 0)
                if next_run <= 0:
                    base_ts = int(job.get("last_run") or 0)
                    if base_ts <= 0 and job.get("created_at"):
                        try:
                            base_ts = int(datetime.fromisoformat(str(job["created_at"]).replace("Z", "+00:00")).timestamp())
                        except Exception:
                            base_ts = now
                    if base_ts <= 0:
                        base_ts = now
                    job["next_run"] = base_ts + interval_s
                    next_run = job["next_run"]
                    changed = True

                if now < next_run:
                    remaining.append(job)
                    continue
                if quiet_suppressed:
                    job["next_run"] = now + interval_s
                    job["last_error"] = None
                    job["last_result"] = "suppressed (quiet hours)"
                    changed = True
                    remaining.append(job)
                    continue
                if not online and not can_run_offline:
                    job["next_run"] = now + interval_s
                    changed = True
                    remaining.append(job)
                    continue

                due.append(dict(job))
                finished = _record_run(job, now)
                if finished:
                    _complete_job(job, now)
                else:
                    job["next_run"] = now + interval_s
                changed = True
                remaining.append(job)

        if changed:
            cfg["jobs"] = remaining
            _bump(cfg, "jobs")
            _save_unlocked(cfg, device_id)

    return due, changed


def get_job(job_id: str, device_id: str | None = None) -> dict | None:
    """Re-read the store from disk and return one job (write-through check)."""
    with _lock:
        cfg = _load_unlocked(device_id)
    for job in cfg.get("jobs", []):
        if job.get("id") == job_id:
            return dict(job)
    return None


def record_job_result(
    job_id: str,
    device_id: str | None = None,
    *,
    ok: bool,
    detail: str = "",
) -> None:
    """Persist the delivery outcome of a fire; a failure refunds one run."""
    with _lock:
        cfg = _load_unlocked(device_id)
        for job in cfg.get("jobs", []):
            if job.get("id") != job_id:
                continue
            note = str(detail or "").strip()[:200]
            job["last_result"] = note
            job["last_error"] = None if ok else (note or "delivery failed")
            if not ok:
                job["run_count"] = max(0, int(job.get("run_count") or 0) - 1)
            _bump(cfg, "jobs")
            _save_unlocked(cfg, device_id)
            return


def _version_of(versions: dict | None, section: str) -> int:
    """Reads a section version from a device-reported dict, tolerating strings."""
    if not isinstance(versions, dict):
        return -1
    try:
        return int(versions.get(section, -1))
    except (TypeError, ValueError):
        return -1


def apply_device_report(
    device_id: str,
    memory_md: str | None,
    base_versions: dict | None = None,
) -> dict:
    """
    Applies on-device state report from physical ESPET device.

    Only memory is accepted: schedules live exclusively in this store and the
    device no longer mirrors its own cron list, so a report cannot create,
    edit or disable jobs.
    Increments section versions if content changed and saves.

    base_versions carries the versions the device had applied when it built
    this report. When it is older than the stored memory version, the device
    snapshot predates a dashboard edit (typical after the device was offline),
    so the incoming memory is ignored and the backend copy wins.
    """
    with _lock:
        cfg = _load_unlocked(device_id)
        changed = False

        device_memory_version = _version_of(base_versions, "memory")
        backend_memory_version = int(cfg.get("versions", {}).get("memory", 0))
        memory_is_stale = (
            device_memory_version >= 0 and device_memory_version < backend_memory_version
        )
        if memory_is_stale and memory_md and memory_md.strip():
            logger.warning(
                "stale device memory ignored for %s (device v%d < backend v%d)",
                device_id or "default",
                device_memory_version,
                backend_memory_version,
            )

        if memory_md and memory_md.strip() and not memory_is_stale:
            section, current_manual = split_markdown(cfg.get("memory_md", ""))
            reported_section, manual = split_markdown(memory_md)
            # The device can report manual edits, but its task snapshot may be stale.
            merged_memory = section + manual
            if reported_section != section and not manual.strip():
                merged_memory = section + current_manual
            if cfg.get("memory_md") != merged_memory:
                cfg["memory_md"] = merged_memory
                _bump(cfg, "memory")
                changed = True

        if changed:
            _save_unlocked(cfg, device_id)
        return cfg


# ── Skills (web-managed skill markdown files) ─────────────────────
#
# Merge contract with the device (mirrors jobs): every skill stored here is
# implicitly source="web". The device tracks which skill files it received
# from this store and only replaces/removes those — skills the agent created
# on-device (write_file to /spiffs/skills/) and skills from the flash image
# are never touched. A disabled skill is simply excluded from the sync
# payload, so the device deletes its file; the content stays here.

_SLUG_RE = re.compile(r"[^a-z0-9-]+")


def _skill_filename(name: str) -> str:
    """Sanitize a skill name into a SPIFFS-safe filename slug."""
    slug = _SLUG_RE.sub("-", name.strip().lower().replace("_", "-"))
    slug = re.sub(r"-{2,}", "-", slug).strip("-")[:SKILL_NAME_MAX] or "skill"
    return f"{slug}.md"


def _validate_skill_payload(payload: dict, require_all: bool = True) -> str | None:
    name = payload.get("name")
    if require_all or name is not None:
        if not (name or "").strip():
            return "Skill name is required"
        if len(name.strip()) > SKILL_NAME_MAX:
            return f"Skill name must be at most {SKILL_NAME_MAX} characters"

    content = payload.get("content")
    if require_all or content is not None:
        if not (content or "").strip():
            return "Skill content is required"
        if len(content.encode("utf-8")) > SKILL_MAX_CONTENT:
            return f"Skill content must be at most {SKILL_MAX_CONTENT} bytes"
        if not content.lstrip().startswith("#"):
            return "Skill must start with a '# Title' heading"

    if "enabled" in payload and not isinstance(payload["enabled"], bool):
        return "enabled must be true or false"

    return None


def add_skill(payload: dict, device_id: str | None = None) -> tuple[dict, str | None]:
    """Create a web-managed skill. Returns (config, error_string)."""
    error = _validate_skill_payload(payload)
    if error:
        return get_config(device_id), error

    skill = {
        "id": secrets.token_hex(4),
        "name": payload["name"].strip()[:SKILL_NAME_MAX],
        "filename": _skill_filename(payload["name"]),
        "content": payload["content"],
        "enabled": bool(payload.get("enabled", True)),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    with _lock:
        cfg = _load_unlocked(device_id)
        if len(cfg["skills"]) >= SKILL_MAX_COUNT:
            return cfg, f"Skill limit reached ({SKILL_MAX_COUNT}). Delete a skill first."
        if any(s["filename"] == skill["filename"] for s in cfg["skills"]):
            return cfg, f"A skill named '{skill['name']}' already exists"
        cfg["skills"].append(skill)
        _bump(cfg, "skills")
        _save_unlocked(cfg, device_id)
        return cfg, None

def update_skill(
    skill_id: str, payload: dict, device_id: str | None = None
) -> tuple[dict, str | None]:
    """Edit an existing web skill. Returns (config, error)."""
    error = _validate_skill_payload(payload, require_all=False)
    if error:
        return get_config(device_id), error

    with _lock:
        cfg = _load_unlocked(device_id)
        skill = next((s for s in cfg["skills"] if s["id"] == skill_id), None)
        if not skill:
            return cfg, f"Skill {skill_id} not found"

        if "name" in payload and payload["name"]:
            new_name = payload["name"].strip()[:SKILL_NAME_MAX]
            new_filename = _skill_filename(new_name)
            if any(
                s["filename"] == new_filename and s["id"] != skill_id
                for s in cfg["skills"]
            ):
                return cfg, f"A skill named '{new_name}' already exists"
            skill["name"] = new_name
            skill["filename"] = new_filename
        if "content" in payload and payload["content"] is not None:
            skill["content"] = payload["content"]
        if "enabled" in payload:
            skill["enabled"] = bool(payload["enabled"])

        _bump(cfg, "skills")
        _save_unlocked(cfg, device_id)
        return cfg, None


def delete_skill(skill_id: str, device_id: str | None = None) -> tuple[dict, str | None]:
    with _lock:
        cfg = _load_unlocked(device_id)
        remaining = [s for s in cfg["skills"] if s["id"] != skill_id]
        if len(remaining) == len(cfg["skills"]):
            return cfg, f"Skill {skill_id} not found"
        cfg["skills"] = remaining
        _bump(cfg, "skills")
        _save_unlocked(cfg, device_id)
        return cfg, None

def skills_sync_bundle(cfg: dict) -> dict:
    """Payload for GET /api/skills/sync (the ESP32). Enabled skills only —
    a disabled skill's absence is what makes the device delete its file."""
    return {
        "version": cfg["versions"]["skills"],
        "skills": [
            {
                "id": s["id"],
                "name": s["name"],
                "filename": s["filename"],
                "content": s["content"],
            }
            for s in cfg["skills"] if s["enabled"]
        ],
    }


# ── Validation / helpers ──────────────────────────────────────────

def _validate_job_payload(payload: dict, require_all: bool = True) -> str | None:
    kind = payload.get("kind")
    if require_all or kind:
        if kind not in _VALID_KINDS:
            return "kind must be 'every', 'at', or 'cron'"

    if "execution_mode" in payload and payload["execution_mode"] is not None:
        if payload["execution_mode"] not in _VALID_MODES:
            return "execution_mode must be 'direct' or 'agent'"

    if require_all or payload.get("name"):
        if not (payload.get("name") or "").strip():
            return "Job name is required"

    if require_all or payload.get("message"):
        if not (payload.get("message") or "").strip():
            return "Message is required"

    channel = payload.get("channel", "system")
    if channel not in _VALID_CHANNELS:
        return f"channel must be one of {sorted(_VALID_CHANNELS)}"
    if channel in ("telegram", "both") and not (payload.get("chat_id") or "").strip():
        return "Telegram chat_id is required for telegram/both jobs"
    if channel == "email" and not _parse_email(payload.get("email_to")):
        return "email_to must be a valid address for email jobs"

    max_runs = payload.get("max_runs")
    if max_runs not in (None, ""):
        try:
            runs = int(max_runs)
        except (TypeError, ValueError):
            return "max_runs must be a whole number"
        if runs < 0:
            return "max_runs must be 0 (unlimited) or a positive number"
        if runs > JOB_MAX_RUNS:
            return f"max_runs must be at most {JOB_MAX_RUNS}"

    if kind == "every":
        interval = payload.get("interval_s")
        if interval is None:
            return "interval_s is required for recurring jobs"
        if _job_out_of_range(int(interval), JOB_MIN_INTERVAL_S, 30 * 86400):
            return f"interval_s must be between {JOB_MIN_INTERVAL_S}s and 30 days"
    elif kind == "cron":
        cron_expr = str(payload.get("cron_expr") or "").strip()
        if not cron_expr:
            return "cron_expr is required for calendar cron jobs"
        err = validate_cron_expr(cron_expr)
        if err:
            return f"Invalid cron_expr: {err}"
    elif kind == "at":
        has_epoch = payload.get("at_epoch") is not None and int(payload.get("at_epoch") or 0) > 0
        at_local = payload.get("at_local")
        if not has_epoch and not at_local:
            return "at_local (ISO datetime) or at_epoch is required for one-shot jobs"
        if not has_epoch and at_local:
            try:
                raw = str(at_local).strip()
                if raw.endswith("Z"):
                    raw = raw[:-1] + "+00:00"
                datetime.fromisoformat(raw)
            except ValueError:
                return f"Invalid at_local datetime: {at_local}"

    return None


def local_to_epoch(
    at_local: str,
    timezone_iana: str,
    *,
    assume_local_if_z: bool = False,
) -> int:
    """Convert a local ISO datetime (or tz-aware ISO string) to unix epoch."""
    raw = str(at_local).strip()
    if raw.endswith("Z"):
        raw = raw[:-1] if assume_local_if_z else (raw[:-1] + "+00:00")
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        tz = ZoneInfo(timezone_iana)
        dt = dt.replace(tzinfo=tz)
    return int(dt.timestamp())


def posix_tz_from_iana(iana: str) -> str:
    """
    Build a POSIX TZ string from an IANA zone name.

    The device sets it with setenv("TZ", ...) + tzset() (same pattern as
    tool_get_time.c). POSIX offsets are inverted vs ISO (west positive):
    Asia/Kuala_Lumpur (UTC+8) -> "MYT-8".

    Limitation: DST rules are not emitted — the standard-time offset is used
    year-round. Malaysia has no DST; for DST zones the displayed time may be
    off by one hour part of the year.
    """
    try:
        tz = ZoneInfo(iana)
    except Exception:
        return "UTC0"

    probe = datetime(2026, 1, 15, tzinfo=tz)
    std_offset = int(probe.utcoffset().total_seconds())

    name = iana.rsplit("/", 1)[-1].replace("_", "").upper()[:6] or "LOCAL"
    if std_offset == 0:
        return f"{name}0"
    hours, rem = divmod(abs(std_offset), 3600)
    mins = rem // 60
    # POSIX offsets are inverted vs ISO: UTC+8 -> "-8", UTC-5 -> "+5"
    sign = "-" if std_offset > 0 else "+"
    return f"{name}{sign}{hours}:{mins:02d}" if mins else f"{name}{sign}{hours}"


def device_bundle(cfg: dict) -> dict:
    """
    Shape returned to the ESP32 (GET /api/config). Field names match what
    main/sync/config_sync.c parses. Schedules are backend-owned and are not
    part of the bundle.
    """
    dev = cfg["device"]
    return {
        "server_epoch": int(time.time()),
        "versions": cfg["versions"],
        "user_md": cfg["user_md"],
        "soul_md": cfg["soul_md"],
        "memory_md": cfg["memory_md"],
        "device": {
            "name": dev["name"],
            "timezone": dev["timezone"],
            "posix_tz": posix_tz_from_iana(dev["timezone"]),
            "tts_voice": dev.get("tts_voice", ""),
            "tts_volume": dev.get("tts_volume", DEFAULT_TTS_VOLUME),
            "photo_destination": dev.get("photo_destination", "web"),
            "photo_telegram_chat_id": dev.get("photo_telegram_chat_id", ""),
            "quiet_hours_enabled": bool(dev.get("quiet_hours_enabled", DEFAULT_QUIET_HOURS_ENABLED)),
            "quiet_hours_start": dev.get("quiet_hours_start", DEFAULT_QUIET_HOURS_START),
            "quiet_hours_end": dev.get("quiet_hours_end", DEFAULT_QUIET_HOURS_END),
            "quiet_hours_mode": dev.get("quiet_hours_mode", DEFAULT_QUIET_HOURS_MODE),
            "sync_interval_s": dev["sync_interval_s"],
        },
        "jobs": [],
    }


def device_job_shape(job: dict) -> dict:
    """Project a stored job onto the device's cron.json job schema."""
    out = {
        "id": job["id"],
        "name": job["name"],
        "enabled": job["enabled"],
        "kind": job["kind"],
        "message": job["message"],
        "channel": job["channel"],
        "chat_id": job["chat_id"],
        "delete_after_run": job.get("delete_after_run", False),
        "last_run": int(job.get("last_run") or 0),
        "next_run": int(job.get("next_run") or 0),
    }
    if job["kind"] == "every":
        out["interval_s"] = job["interval_s"]
    else:
        out["at_epoch"] = job["at_epoch"]
    return out
