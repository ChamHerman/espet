# ESPET Backend-Authoritative Cron Architecture & Decisions (`1A`–`9A`)

> Reference specification: [GitHub Issue #23](https://github.com/ChamHerman/espet/issues/23)  
> Date finalized: `2026-12-04`

This document records the nine architectural decisions (`1A`–`9A`) agreed upon to migrate ESPET's scheduled jobs (cron) **100% to the FastAPI backend**, resolve `Asia/Kuala_Lumpur` (`+08:00`) vs. `UTC` drift, lift ESP32 flash limits, and separate instant zero-LLM reminders from full AI tool tasks.

---

## Summary Table

| ID | Decision Area | Chosen Option | Key Implementation |
|---|---|---|---|
| **1A** | Timezone Source of Truth | Container `TZ=Asia/Kuala_Lumpur` + Live Clock Prompt Injection | `Dockerfile`, `docker-compose.yml`, `cloud_router.py`, `config_store.py` |
| **2A** | Scheduler Ownership & Offline Policy | 100% Backend-Owned (`500` jobs max); Retire ESP32 `cron_*` & SPIFFS `cron.json` | `config_store.py`, `tool_registry.c`, `config_sync.c`, `cron_service.c` |
| **3A** | Direct Reminder vs. AI Loop | Explicit `execution_mode` (`"direct"` vs. `"agent"`) | `config_store.py`, `cloud_router.py`, `custom_tools.py`, `Schedule.tsx` |
| **4A** | Calendar Schedule Patterns | `at` (one-shot), `every` (interval), + 5-field `cron` (`ZoneInfo`) | `services/cron_expr.py`, `Schedule.tsx`, `custom_tools.py` |
| **5A** | Voice + Text + UI CRUD Parity | Enforce `request_full_context` even in `compact` voice mode | `cloud_router.py` (`_llm_relay`) |
| **6A** | Direct Reminder UX & Memory | `tts_say` OLED + speaker + async `session_note` breadcrumb | `cloud_router.py`, `cloud_link.c` |
| **7A** | Offline `agent` Fallback | Backend LLM + MCP fallback for non-hardware Telegram tasks | `cloud_router.py` (`_run_backend_agent_cron_fallback`) |
| **8A** | Matcher Engine, Bounds & Pacing | Pure-Python 5-field matcher, `500/80/1000` caps, `0.25 s` pacing | `services/cron_expr.py`, `config_store.py`, `cloud_router.py` |
| **9A** | AI `execution_mode` Disambiguation | Passive reminders -> `"direct"`; tools/queries/hardware -> `"agent"` | `custom_tools.py` (`_infer_execution_mode`, schema) |

---

## Detailed Decisions

### `1A` — Timezone Source of Truth (`Asia/Kuala_Lumpur`, `UTC+8`)
- **Problem**: The Oracle Cloud Singapore VPS host and Python Docker image defaulted to `Etc/UTC`, and LLM relay prompts did not include the user's current `Asia/Kuala_Lumpur` wall-clock time. Naive `datetime.now()` calls, server logs, and LLM-generated `"Z"`-suffixed ISO strings drifted by 8 hours.
- **Decision**:
  1. Install `tzdata` and set `TZ=${TZ:-Asia/Kuala_Lumpur}` in `espet-backend/Dockerfile` and `espet-backend/docker-compose.yml`.
  2. Inject an `## Authoritative Device Clock` banner (`YYYY-MM-DD HH:MM:SS TZ (Weekday) | Timezone | Unix epoch`) into **every** `_llm_relay()` turn (both compact voice and full context).
  3. Store and evaluate all trigger deadlines as Unix epoch integers, while `local_to_epoch(..., assume_local_if_z=True)` prevents AI-generated `"Z"` suffixes on local KL strings from shifting by 8 hours.

### `2A` — 100% Backend Ownership & Retiring ESP32 `cron.json`
- **Problem**: Mirroring jobs to ESP32 `/spiffs/cron.json` capped schedules at `16` jobs (`31`-char name, `255`-char message), risked overflowing `SYNC_BUF_SIZE`, and created split-brain state between local `cron_*` tools and backend `manage_schedules`.
- **Decision**:
  1. Backend `config_store.py` is the single source of truth; `device_bundle()` returns `"jobs": []`.
  2. ESP32 firmware unregisters `cron_add`, `cron_list`, `cron_update`, and `cron_remove` from `tool_registry.c`, and `config_sync.c` / `cloud_link.c` no longer read or upload `/spiffs/cron.json`.
  3. `cron_service.c` retains its periodic task strictly for on-device `heartbeat_trigger()`.
  4. Offline handling: `at` jobs overdue `>900 s` expire cleanly; `every` / `cron` jobs skip missed ticks to the next future run without burst catch-up; Telegram-targeted jobs continue firing from the backend even when the ESP32 is powered off.

### `3A` — Explicit `execution_mode`: `"direct"` vs. `"agent"`
- **Problem**: Passive reminders (*"Drink water"*) do not need the ESP32 ReAct AI loop (which adds LLM latency/tokens and can misinterpret simple text), whereas smart tasks (*"Check unread emails"*, *"Turn off white LED"*) require tools and reasoning.
- **Decision**: Every job carries `execution_mode: "direct" | "agent"`:
  - **`direct`**: Zero LLM cost. Sends `tts_say` to ESP32 (`system`) or sends `"⏰ Reminder: <message>"` directly via Telegram Bot API (`telegram`).
  - **`agent`**: Sends `cron_fire` to ESP32 (`message_bus_push_inbound`) to execute the full ReAct `agent_loop` with hardware and MCP tools.
  - Legacy jobs without `execution_mode` default to `"agent"` so existing tool tasks continue working seamlessly.

### `4A` — Calendar Schedule Patterns (`at`, `every`, `cron`)
- **Problem**: Fixed-second intervals (`every`) cannot express wall-clock routines like *"every day at 08:00 AM"* or *"Monday–Friday at 09:30 AM"* without drifting across restarts/edits.
- **Decision**: Support three schedule kinds across backend, AI tool, and Dashboard UI:
  1. **One-time (`at`)**: exact local datetime or relative delay (`in_seconds` / `in_minutes`).
  2. **Interval (`every`)**: recurring interval (`>= 60 s`).
  3. **Calendar (`cron`)**: standard 5-field expression (`minute hour dom mon dow`) evaluated in `ZoneInfo(device.timezone)`. The UI provides **Daily / Weekly** (time picker + `Mon`–`Sun` buttons) and **Custom Cron** modes.

### `5A` — Deterministic Voice + Text + UI CRUD Parity
- **Problem**: Text/Telegram turns run in full context (`_ensure_manage_schedules_tool`), whereas Voice starts in `compact` mode where small models sometimes answered verbally without calling `request_full_context`.
- **Decision**: Run `_SCHEDULE_INTENT_RE` detection inside `_llm_relay()` **even when `compact=True`**. If a voice user asks for any schedule/reminder CRUD and the compact model replies without calling `request_full_context`, `_llm_relay()` retries with `tool_choice={"type": "function", "function": {"name": "request_full_context"}}` so the ESP32 immediately expands to full context and executes `manage_schedules`.

### `6A` — Direct Reminder Delivery UX & Follow-Up Memory
- **Decision**: When `direct` fires on ESP32 (`system`), the backend sends `tts_say` with `display_title` (job name, `<=16` chars), `display_body` (message preview, `<=16` chars), `text`, and `session_note` (`"[Scheduled reminder delivered: <message>]"`). After speaking and updating OLED (zero audio delay), `cloud_link.c` appends `session_note` to `MIMI_UNIFIED_SESSION_ID` (`session_append`), enabling immediate voice follow-ups like *"snooze 5 minutes"*.

### `7A` — Offline `agent` Fallback for Telegram
- **Decision**: When an `agent` job's deadline arrives while the ESP32 is offline:
  - If `channel == "system"` or hardware-bound (`LED`, `GPIO`, `camera`, `photo`, `button`, `OLED`), hold within the 15-minute grace window (`at`) or skip (`every`/`cron`).
  - If `channel == "telegram"` and non-hardware-dependent (e.g., Gmail, Calendar, Drive, web search), run `_run_backend_agent_cron_fallback()` using backend LLM + `CUSTOM_TOOLS` + connected MCP servers and deliver the result to Telegram directly.

### `8A` — Pure-Python Matcher, Scale Bounds, and Burst Pacing
- **Decision**:
  - Implement a zero-dependency pure-Python 5-field cron matcher (`espet-backend/services/cron_expr.py`) to avoid native/C build complexity in ARM64 Docker.
  - Raise limits to **`500` jobs max**, **`80`-char name**, **`1000`-char message**, and **`64`-char `cron_expr`**.
  - Stagger multiple WebSocket deliveries to the same device by `0.25 s` inside `run_cron_scheduler_tick()` so simultaneous `:00` jobs never overflow ESP32's 16-slot `s_inbound_queue`.

### `9A` — AI Auto-Classification (`direct` vs. `agent`)
- **Decision**: When creating a job via Voice or Text (`manage_schedules`), passive human reminders (*"remind me to drink water"*, *"wake me up"*, *"stretch"*) resolve to **`direct`**, while action/query/tool requests (*"check unread emails"*, *"summarize calendar"*, *"turn off LED"*, *"take photo"*) resolve to **`agent`**. The tool response explicitly states whether a **Direct Reminder** or **AI Agent Task** was created so the user can adjust immediately or in the UI.
