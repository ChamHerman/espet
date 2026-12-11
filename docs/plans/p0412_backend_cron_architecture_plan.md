# Backend-Authoritative Cron Architecture & Timezone Alignment Plan

## Goal Description

Move ESPET's scheduled job (cron) system **100% to the FastAPI backend** (`espet-backend/`) and eliminate UTC vs. `Asia/Kuala_Lumpur` (`+08:00`) clock drift, ESP32 hardware limits (16 jobs / 31-char names / 255-char messages / `/spiffs/cron.json`), and split-brain state across Voice, Text/Telegram, and Dashboard UI.

This plan implements every decision confirmed during discovery (`1A`–`9A`):
1. **Timezone alignment everywhere (`Asia/Kuala_Lumpur`)**: Set container `TZ` on the VPS/Docker host, fix UTC-suffixed LLM timestamps, and inject the live KL clock into every LLM relay turn (both compact voice and full mode).
2. **Backend-owned unlimited scheduler**: Remove the 16-job / SPIFFS bottleneck, add standard 5-field calendar cron (`Daily`, `Weekdays`, `Specific Days`, `Custom Cron`) alongside `every` and `at`, and retire firmware `cron_*` CRUD tools so `manage_schedules` is the single source of truth.
3. **Explicit `execution_mode` (`"direct"` vs `"agent"`)**:
   - **`direct` (No AI loop)**: Zero-token, sub-second reminders via `tts_say` (speaker + OLED + unified session breadcrumb) or direct Telegram bot delivery.
   - **`agent` (Full ReAct AI loop)**: Triggers ESPET's `agent_loop` via `cron_fire` for tool-using/reasoning tasks (LED/hardware control, camera, Gmail/Calendar/Drive, web search), with a backend LLM+MCP Telegram fallback when the ESP32 is offline.
4. **Deterministic Voice + Text + UI CRUD**: Enforce schedule-intent escalation even during compact voice turns so Voice, Telegram, Web Chat, and the Dashboard UI create, list, edit, toggle, and delete jobs reliably.

---

## Architecture Overview

```mermaid
flowchart TD
    subgraph Sources["Unified CRUD Inputs"]
        V["Voice (Compact -> Escalated)"]
        T["Telegram / Web Chat"]
        UI["Dashboard Schedule UI"]
    end

    Sources --> MS["Backend Store (config_store.py)<br/>500 jobs max · TZ=Asia/Kuala_Lumpur<br/>kind: at | every | cron<br/>execution_mode: direct | agent"]

    MS -->|"2s tick (run_cron_scheduler_tick)"| DISP{"execution_mode?"}

    DISP -->|"direct + channel=system"| TTS["WS: tts_say (+ session_note)<br/>Zero LLM · OLED + Speaker + Breadcrumb"]
    DISP -->|"direct + channel=telegram"| TGD["Direct Telegram Bot API<br/>Works even if ESP32 offline"]
    DISP -->|"agent + ESP32 online"| CF["WS: cron_fire -> inbound queue<br/>Full ESP32 ReAct agent_loop + tools"]
    DISP -->|"agent + ESP32 offline + telegram"| BKA["Backend LLM + MCP Fallback<br/>Delivers summary to Telegram"]
```

---

## User Review Required

> [!IMPORTANT]
> **Retiring ESP32-Local `cron.json` & Firmware `cron_*` Tools**:
> Per confirmed decision `2A`, ESP32 firmware will stop registering `cron_add`, `cron_list`, `cron_update`, and `cron_remove`, and `/api/config` will no longer sync web jobs to `/spiffs/cron.json`. This removes the 16-slot limit and split-brain bugs completely, meaning schedules require backend connectivity to fire (for `system` OLED/voice jobs; Telegram jobs continue running on the backend even when the ESP32 is powered off).

> [!NOTE]
> **Default `execution_mode` Migration Behavior**:
> Existing jobs already saved in `data/config_*.json` without an `execution_mode` field will default to `"agent"` during deserialization so existing AI tasks (e.g., *"help me to get how many emails"*) keep invoking tools cleanly, while new UI/AI-created passive reminders use `"direct"`.

---

## Proposed Changes

### 1. Container & Host Timezone Alignment (`Asia/Kuala_Lumpur`)

#### [MODIFY] [Dockerfile](file:///c:/repository/espet/espet-backend/Dockerfile)
#### [MODIFY] [docker-compose.yml](file:///c:/repository/espet/espet-backend/docker-compose.yml)

The Oracle SG host runs `Etc/UTC` (`2026-12-03 01:14 PM` UTC = `21:14` KL), and the backend container has no `TZ` environment variable. Install `tzdata` and set default `TZ=Asia/Kuala_Lumpur` so OS timestamps, Uvicorn logs, and Python `datetime.now()` default to UTC+8.

```yaml
# espet-backend/docker-compose.yml
    environment:
      - TZ=${TZ:-Asia/Kuala_Lumpur}
```

```dockerfile
# espet-backend/Dockerfile (ENV block + apt-get tzdata)
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Kuala_Lumpur \
...
RUN apt-get update && apt-get install -y --no-install-recommends \
    ... \
    tzdata \
    && rm -rf /var/lib/apt/lists/*
```

---

### 2. Pure-Python Calendar Cron Matcher & Backend Store

#### [NEW] [cron_expr.py](file:///c:/repository/espet/espet-backend/services/cron_expr.py)

Add a lightweight, zero-external-dependency 5-field cron expression module (`minute hour day_of_month month day_of_week`) evaluated inside `ZoneInfo(device_tz)`:
- Supports `*`, `*/N`, ranges `1-5`, lists `1,3,5`, named months (`jan`–`dec`), and weekdays (`sun`–`sat`, `0` and `7` both mapped to Sunday).
- Exposes:
  - `validate_cron_expr(expr: str) -> str | None`
  - `next_cron_epoch(expr: str, tz_name: str, after_epoch: int) -> int` (scans minute-by-minute in `ZoneInfo(tz_name)` up to 366 days ahead, handling timezone offsets safely).
  - `describe_cron_expr(expr: str) -> str` (human-readable labels like `"Daily at 08:00"`, `"Weekdays at 09:30"`, `"Mon, Wed, Fri at 18:00"`).

---

#### [MODIFY] [config_store.py](file:///c:/repository/espet/espet-backend/config_store.py)

Lift hardware limits and integrate `cron` schedules + `execution_mode`:
- **Updated Bounds**:
  ```python
  JOB_MAX_COUNT = 500
  JOB_MAX_NAME = 80
  JOB_MAX_MESSAGE = 1000
  JOB_MAX_CRON_EXPR = 64
  _VALID_MODES = {"direct", "agent"}
  _VALID_KINDS = {"every", "at", "cron"}
  ```
- **Schema Normalization**:
  - Each job supports `kind: "every" | "at" | "cron"`, optional `cron_expr`, and `execution_mode: "direct" | "agent"` (legacy jobs without `execution_mode` normalized to `"agent"` via a shared helper `_normalize_job(job)`).
  - Update `_validate_job_payload` to validate `kind in _VALID_KINDS`, `execution_mode in _VALID_MODES`, and `validate_cron_expr(cron_expr)` when `kind == "cron"`.
  - Add `assume_local_if_z: bool = False` option to `local_to_epoch()` (used by AI tool inputs so accidental LLM `"2026-12-04T21:30:00Z"` strings don't shift KL time by 8 hours).
- **Scheduler Transitions (`add_job`, `update_job`, `pop_due_jobs`)**:
  - `add_job` / `update_job`: compute `next_run` via `next_cron_epoch(job["cron_expr"], dev_tz, now_epoch)` when `kind == "cron"`.
  - `pop_due_jobs(device_id, now_epoch)`:
    - Add offline-aware handling: check whether ESP32 is connected for `system` vs `telegram` delivery, or support `pop_due_jobs(device_id, now_epoch, *, online: bool = True)`:
      - When offline and `execution_mode == "direct" and channel == "telegram"`: still pop & advance (`direct` Telegram does not need ESP32 online).
      - When offline and `channel == "system"`: for `"at"` jobs overdue `<= 900s`, keep pending until device reconnects; overdue `> 900s`, disable/`delete_after_run`; for recurring `"every"`/`"cron"`, skip missed wall-clock ticks cleanly and advance `next_run` past `now` without burst-firing old ticks.
  - `device_bundle(cfg)`: return `"jobs": []` so ESP32 never pulls or caps hundreds of backend jobs inside `SYNC_BUF_SIZE` (32 KB), and guard `apply_device_report()` to preserve backend-owned schedules cleanly (`memory_md` sync unchanged).

---

### 3. Authoritative Backend Dispatcher, Prompt Clock Injection & Voice Escalation

#### [MODIFY] [cloud_router.py](file:///c:/repository/espet/espet-backend/api/cloud_router.py)

1. **Inject Current KL Local Clock Into Every LLM Relay Turn** (`_llm_relay`):
   - Prepend/append to the system prompt in **both** `compact=True` and `compact=False`:
     ```python
     dev_tz = store.get_config(device_id).get("device", {}).get("timezone", "Asia/Kuala_Lumpur")
     now_dt = datetime.now(ZoneInfo(dev_tz))
     clock_banner = (
         f"## Authoritative Device Clock\n"
         f"Current local time: {now_dt.strftime('%Y-%m-%d %H:%M:%S %Z (%A)')} | "
         f"Timezone: {dev_tz} | Unix epoch: {int(now_dt.timestamp())}"
     )
     ```
2. **Compact Voice Schedule Escalation (`5A`)**:
   - Inspect user utterance against `_SCHEDULE_INTENT_RE` **even when `compact=True`**. If a voice user asks to create, list, edit, enable/disable, or delete a schedule/cron/reminder and the compact model answers text without calling `request_full_context`, execute a single retry with `tool_choice={"type": "function", "function": {"name": "request_full_context"}}` (since `request_full_context` triggers `agent_loop.c` line 591 to switch cleanly to full context with `manage_schedules` attached).
3. **Dual-Mode Scheduler Dispatch (`run_cron_scheduler_tick`)**:
   - Iterate **all known configured devices** (`store.list_device_ids()` + active `registry.connections`), not just WebSocket-connected ones, so Telegram jobs keep firing when ESP32 is unplugged.
   - Stagger multiple simultaneous deliveries to the same device (`await asyncio.sleep(0.25)`) to protect ESP32's 16-slot `s_inbound_queue`.
   - Route each popped due job by `(execution_mode, channel, online)`:
     - **`direct` + `telegram`**: Send `f"⏰ Reminder: {job['message']}"` directly via `get_gateway().send_text(chat_id, ...)` (zero LLM call, works offline).
     - **`direct` + `system` (ESP32 online)**: Push `tts_say` frame:
       ```python
       frame = {
           "type": "tts_say",
           "text": job["message"],
           "display_title": (job["name"] or "Reminder")[:16],
           "display_body": job["message"][:16],
           "session_note": f"[Scheduled reminder delivered: {job['message']}]",
       }
       ```
     - **`agent` + ESP32 online**: Push `cron_fire` frame over `/ws/device` so ESP32 `agent_loop` runs tools/reasoning and delivers reply.
     - **`agent` + ESP32 offline + `telegram`**: If task is not hardware-bound (checked via simple hardware keyword check e.g. LED/GPIO/camera/photo/button), run `_run_backend_agent_cron_fallback(device_id, job, chat_id)` using backend LLM + `CUSTOM_TOOLS` + connected MCP tools (`gmail`, `calendar`, `drive`, etc.) and send the result via `TelegramGateway.send_text()`.

---

#### [MODIFY] [custom_tools.py](file:///c:/repository/espet/espet-backend/api/custom_tools.py)

Upgrade `manage_schedules` (`CUSTOM_TOOLS["manage_schedules"]`) and fix `execute_list_events` `utcnow()` warning:
- Add parameters to `input_schema`:
  - `execution_mode`: `"direct" | "agent"` with explicit auto-classification rules (`9A`: passive reminders = `"direct"`, queries/summaries/emails/calendar/GPIO/camera actions = `"agent"`).
  - `schedule_type`: `["every", "at", "cron"]`
  - `cron_expr`: 5-field cron string (`"0 8 * * *"`, `"30 9 * * 1-5"`)
  - Convenience aliases `time_of_day` / `daily_at` (`"08:00"`) and `days_of_week` (`"1-5"`, `"mon,wed,fri"`) synthesized into `cron_expr` cleanly if small LLMs omit raw cron syntax.
- Enforce local KL interpretation in `_resolve_at_schedule()` by rejecting accidental UTC `"Z"` shifts (`assume_local_if_z=True`).
- Return structured confirmation noting both schedule wording in `dev_tz` and mode: e.g. `"Created Direct Reminder 'Wake up' (fires daily at 08:00 Asia/Kuala_Lumpur)"` or `"Created AI Agent Task 'Morning emails' (cron 0 8 * * *)"`.
- Update `CUSTOM_TOOLS["list_events"]` line 257 from `datetime.datetime.utcnow()` to `datetime.now(timezone.utc)`.

---

### 4. Dashboard Schedule UI & Design Tokens

#### [MODIFY] [types.ts](file:///c:/repository/espet/espet-backend/src/types.ts)
#### [MODIFY] [Schedule.tsx](file:///c:/repository/espet/espet-backend/src/views/Schedule.tsx)
#### [MODIFY] [DESIGN.MD](file:///c:/repository/espet/DESIGN.MD)

- Update `Job` interface in `types.ts`:
  ```ts
  kind: "every" | "at" | "cron";
  cron_expr?: string;
  execution_mode?: "direct" | "agent";
  last_run?: number;
  next_run?: number;
  ```
- Update `Schedule.tsx`:
  - Replace 16-slot limit UI (`JOB_MAX = 500`, `JOB_NAME_MAX = 80`, `JOB_MSG_MAX = 1000`); header pill shows `{jobs.length} active · {jobs.length}/500`.
  - **Execution Mode selector** (monochrome/dim-blue per `DESIGN.MD` — `Radio.Group optionType="button" buttonStyle="solid"`):
    - `direct`: **Direct Reminder** *(instant voice/OLED or Telegram, no AI)*
    - `agent`: **AI Agent Task** *(runs tools & reasoning)*
  - **Trigger Builder**: **Interval (`every`)**, **Daily / Weekly** (AntD `TimePicker` HH:mm + day-of-week pills `Mon..Sun` compiling to `cron_expr`), **Custom Cron (`cron`)** (monospace 5-field expression with live preview badge), **One-time (`at`)**.
  - Job list row shows monochrome badge distinguishing `Direct` vs `AI Task` (never non-design hues — strictly `#d4d4d4` / `rgba(255,255,255,0.06)` per `DESIGN.MD` §2) alongside schedule text and next run time in browser local time.
- Rebuild SPA bundle via `npm run build:app` (`espet-backend/static/vendor/app/` + `index.html`).

---

### 5. ESP32 Firmware Streamlining & Unified Session Breadcrumb

#### [MODIFY] [cloud_link.c](file:///c:/repository/espet/main/channels/cloud_link/cloud_link.c)

- Extend `tts_say_req_t` and `tts_say` handler with optional `session_note` field. Inside `tts_say_task_fn`, **after** `voice_client_speak_with_display()` completes (zero playback delay), call `session_append(MIMI_UNIFIED_SESSION_ID, "assistant", req->session_note)` (`session_mgr.h`) so immediate voice/text follow-ups (*"snooze 5 minutes"*) have full awareness of the delivered reminder.
- Keep `cron_fire` handler for `agent` jobs (`message_bus_push_inbound`).
- In `cloud_link_send_sync_report()`, omit `/spiffs/cron.json` upload (send `"memory_md"` only) so stale flash cannot clash with backend scheduler state.

#### [MODIFY] [tool_registry.c](file:///c:/repository/espet/main/tools/tool_registry.c)
#### [MODIFY] [context_builder.c](file:///c:/repository/espet/main/agent/context_builder.c)
#### [MODIFY] [agent_loop.c](file:///c:/repository/espet/main/agent/agent_loop.c)
#### [MODIFY] [cron_service.c](file:///c:/repository/espet/main/cron/cron_service.c)
#### [MODIFY] [config_sync.c](file:///c:/repository/espet/main/sync/config_sync.c)

- **Remove local cron tool registration (`tool_registry.c`)**: Stop registering `cron_add`, `cron_list`, `cron_update`, and `cron_remove` (keeping `tool_cron.c` decoupled from agent tools cleanly), so every Voice, Telegram, Web Chat, and CLI schedule command executes `manage_schedules` on the backend.
- **Update prompts (`context_builder.c`, `agent_loop.c`)**: Instruct the agent to call `manage_schedules` directly with `execution_mode` (`"direct"` vs `"agent"`), `schedule_type` (`"at"`, `"every"`, `"cron"`), and `channel`/`chat_id`, removing obsolete `cron_add` references while preserving `patch_tool_input_with_context()` for `manage_schedules`.
- **Keep `heartbeat` safe (`cron_service.c` & `config_sync.c`)**: Preserve `cron_task_main()` ticking `heartbeat_trigger()`, skip loading/polling SPIFFS `cron.json` job execution, and make `apply_jobs()` / `config_sync_push_report()` no-op for `jobs` so ESP32 flash never drops or fights backend jobs.

---

### 6. Documentation

#### [MODIFY] [SYSTEM_OVERVIEW.md](file:///c:/repository/espet/.agent/SYSTEM_OVERVIEW.md)
Update §3.4, §4.3, §5, §6, and append the session entry under `Recent Changes` (mandatory per `AGENTS.md`).

---

## Verification Plan

### Automated Tests
1. **Backend test suite** (`espet-backend/`):
   ```powershell
   Set-Location espet-backend
   python -m pytest tests/test_cron_schedules.py tests/test_deploy_config.py tests/test_background_gestures.py tests/test_memory_system.py -v
   ```
   Expanded test coverage in `tests/test_cron_schedules.py`:
   - `cron_expr.py`: 5-field parsing/validation, weekday/daily KL timezone DST-free boundary wrap (23:55 -> next day 08:00 KL), invalid expressions rejected.
   - Unlimited capacity (`>16` jobs created successfully, up to `500`, name up to 80, message up to 1000).
   - `local_to_epoch(..., assume_local_if_z=True)` preventing 8-hour UTC shift on LLM timestamps.
   - Direct vs Agent dispatch: `direct` `system` pushes `tts_say` with `session_note` (no `cron_fire`), `direct` `telegram` delivers even when ESP32 offline, `agent` online pushes `cron_fire`, `agent` offline `telegram` invokes backend fallback, compact voice schedule phrase enforces `request_full_context` escalation.
2. **Frontend SPA build** (`espet-backend/`):
   ```powershell
   npm run build:app
   ```
3. **ESP32-S3 Firmware build** (repo root):
   ```powershell
   . C:\Espressif\tools\Microsoft.v5.5.4.PowerShell_profile.ps1
   idf.py build
   ```
4. **Diff hygiene**:
   ```powershell
   git diff --check
   ```

### Manual Verification
1. Deploy backend to Oracle SG (`<ORACLE_VM_HOST>`) via CI/CD (`main` branch push) and flash rebuilt firmware onto ESP32-S3 (`idf.py -p <PORT> flash`).
2. Confirm container time shows `MYT` (`Asia/Kuala_Lumpur`, `+08:00`) matching Malaysia wall-clock time.
3. Create **Direct Reminder** via Dashboard UI (one-time KL time 1 min ahead + Daily/Weekly pill) -> verify instant OLED + speaker reminder at exact second, plus immediate voice follow-up (*"snooze 5 minutes"*).
4. Create **AI Agent Task** via Telegram & Voice (*"Check how many unread emails I have every morning at 8 AM"*, *"Turn off the white LED in 1 minute"*) -> verify tool execution, Dashboard updates, and Telegram delivery even while ESP32 is unplugged for non-hardware agent tasks.
