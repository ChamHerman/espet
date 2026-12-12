# ESPET — Full System Overview

> **ESPET** (Embodied Sensing & Personal Execution Terminal) is an embodied AI agent built on an
> **ESP32-S3** microcontroller. It listens, speaks, shows, and — most importantly — **acts**: it runs a
> ReAct agent loop on-device, calls local hardware tools directly, and reaches external services
> (Gmail, Google Calendar, Google Drive) through a customized MCP backend.
>
> The on-device agent is called **MimiClaw**.
>
> | | |
> |---|---|
> | **Firmware** | Pure C, ESP-IDF v5.5+, FreeRTOS (`main/`) |
> | **Backend** | Python 3.11+, FastAPI (`espet-backend/`) |
> | **Dashboard** | Vanilla HTML/CSS/JS + anime.js (`espet-backend/static/`) |
> | **LLM** | OpenAI-compatible endpoint (LM Studio / cloud) or Anthropic API |
> | **Docs** | This file · [firmware architecture](ARCHITECTURE.md) · [wiring](ESPET_PINS.MD) |

---

## 1. Big Picture

```
        YOU
        │  "Hey Nova" wake word · camera button · Telegram / Feishu / dashboard
        ▼
┌────────────────────────────────────────────────────────────────────┐
│                     ESP32-S3 DEVICE  (MimiClaw)                    │
│                                                                    │
│  ┌──────────── INPUT ────────────┐   ┌──────── OUTPUT ─────────┐  │
│  │ INMP441 I²S microphone        │   │ MAX98357A I²S speaker    │  │
│  │ Green button (PTT / trigger)  │   │ SSD1306 OLED Expressive  │  │
│  │ White button (camera / PT)    │   │ Eyes · Telegram / Feishu │  │
│  │ Telegram long-poll + Feishu   │   └──────────────────────────┘  │
│  └───────────────┬───────────────┘                                 │
│                  │ inbound message                                 │
│                  ▼                                                 │
│        ┌──────────────────┐      ┌──────────────────────────┐      │
│        │   Message Bus    │─────▶│  AGENT LOOP (Core 1)     │      │
│        │  (FreeRTOS q)    │      │  ReAct, max 16 iters     │      │
│        └──────────────────┘      │                          │      │
│                                  │  1. Build context        │      │
│  ┌──────────── DAEMONS ───────┐  │     (SOUL+USER+MEMORY+   │      │
│  │ heartbeat     — periodic   │─▶│      skills + history)   │      │
│  │ config_sync   — web config │  │  2. Call LLM             │      │
│  └────────────────────────────┘  │  3. tool_use? → dispatch │      │
│                                  │  4. Feed result back     │      │
│                                  │  5. Repeat until done    │      │
│  ┌──────────── TOOLS ─────────┐  └────────────┬─────────────┘      │
│  │ LOCAL  : gpio, audio,      │               │                    │
│  │ camera, files, time,       │               │ remote tool        │
│  │ web_search                 │               │                    │
│  │ REMOTE : gmail / calendar /│               │                    │
│  │ docs / drive  ─────────────┼───────┐       │                    │
│  └────────────────────────────┘       │       │                    │
│                                       ▼       ▼                    │
│  SPIFFS: SOUL.md · USER.md · MEMORY.md · sync_state              │
└───────────────────────────────────────┼───────────────────────────┘
                                        │ WiFi · HTTP + Bearer device key
                                        ▼
┌────────────────────────────────────────────────────────────────────┐
│                     ESPET BACKEND  (FastAPI :8000)                 │
│                                                                    │
│  POST /api/mcp/execute ── single generic tool endpoint             │
│        │  auto-routes by tool name (no if/else anywhere)           │
│        ▼                                                           │
│  MCP Client ──▶ Google remote MCP servers (Gmail/Cal/Docs/Drive)   │
│  OAuth Manager ──▶ encrypted token store (SQLite, auto-refresh)    │
│  Config Store ──▶ data/config.json (profile/personality/memory/    │
│                    device settings/web cron jobs, per-section      │
│                    versions — this is what the device pulls)       │
│  Web Dashboard ──▶ GET /  (control center UI)                      │
└────────────────────────────────────────────────────────────────────┘
```

The split is deliberate: **the ESP32 never holds OAuth tokens and never runs Python**; the
**backend never talks to hardware**. Everything crosses exactly one authenticated HTTP boundary.

---

## Getting Started — Run It

### Backend server (FastAPI, serves the dashboard)

```bash
cd espet-backend

# First time only:
python3 -m venv venv
source venv/bin/activate          # macOS/Linux  ·  Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # edit .env with your Google OAuth client ID / secret
                                  # and set DEVICE_API_KEY to match the firmware

# Every time:
npm run dev:win                   # Windows: uses venv\Scripts\python.exe + uvicorn --reload
npm run dev:mac                   # macOS: activates venv, python main.py
python main.py                    # or activate venv first and run directly

The server auto-seeds `data/config.json` with the default SOUL.md, USER.md and
MEMORY.md (mirrors `spiffs_data/`). The dashboard is just [http://localhost:8000](http://localhost:8000).

### One-time Google OAuth

Open the dashboard → **Overview** → click **Login with Google** (or **Re-link
Google** if you've linked before). The consent screen opens in a **popup**, so
the dashboard never navigates away. When you finish, the page detects the new
token, reconnects the MCP servers automatically, and the Overview card flips to
**Connected**. (If popups are blocked, open `http://localhost:8000/auth/google`
directly instead.) Tokens are stored in `db/tokens.db` and refreshed
automatically forever.

> **If the card says "Linked" but the MCP servers say "Auth required":** your
> stored refresh token is dead (`invalid_grant` on refresh). Just click
> **Re-link Google** and complete the consent again — the backend reconnects
> with the fresh token, no restart needed.

### Flash the firmware

```bash
# 1. Build & flash (BACKEND_IP / HOST_IP auto-detected by main/CMakeLists.txt;
#    Wi-Fi & API config handled via BLE provisioning, mDNS, and Serial CLI NVS)
idf.py build flash monitor
```

The device pulls `GET /api/config` on boot and every `sync_interval_s` seconds
(five minutes by default, configurable on the Device page). Direct provider
requests use the last synchronized copy. Cloud Link requests use the latest
saved backend settings on the next model request without waiting for sync.

On load, the dashboard uses the latest device reported by `GET /api/devices`
for Assistant settings and manual sync. The target stays fixed until the
dashboard reloads, while device status continues to update. The Assistant
sync card shows the target ID and status as read-only information.

The cloud LLM relay reads the requesting device's current USER, SOUL, and
MEMORY on each model request. USER controls the owner's current name and other
profile fields, even if earlier chat or retrieved memories disagree. Renames
use the Web profile editor or the explicit profile update tool. Background
extraction can initialize an unset name from the owner's own statement, but
cannot overwrite a profile edit made while extraction is pending.

### Rebuild the dashboard / vendor assets

```bash
cd espet-backend
npm install --legacy-peer-deps   # lobe-charts peer-wants @lobehub/ui ^4; 5.x is fine at runtime
# install-scripts approve esbuild + @lobehub/editor (postinstall) if npm blocks them

npm run build:app       # React SPA: src/ → static/vendor/app/ (also stamps cache-bust ?v in index.html)
npm run build           # alias for build:app
```

Built assets are committed to `static/vendor/app/`, so the firmware
CI never needs Node. Rebuild after any change under `src/` (dashboard).
`--legacy-peer-deps` is required once because
`@lobehub/charts` declares a `@lobehub/ui@^4` peer while the app ships 5.x.


### Ports & services quick reference

| Port | Service | Notes |
|------|---------|-------|
| `:8000` | FastAPI backend | Dashboard + API + MCP router |
| `:1234` | LM Studio (optional) | LLM inference if using local model |
| `:18789` | WebSocket gateway | On the ESP32, LAN debug clients |
| `:18790` | Feishu webhook receiver | On the ESP32 |

---

## 2. Hardware Platform

Shared board: **ESP32-S3 N16R8** (16 MB flash, 8 MB PSRAM), partitioned by `partitions.csv`:
two 3 MB app slots, 7.8 MB SPIFFS (agent files), 2 MB `model` partition (WakeNet
wake-word models, esp-sr), 64 KB coredump.

| Peripheral | Chip / Part | Pins | Notes |
|---|---|---|---|
| Microphone | INMP441 (I²S) | SD 40, SCK 38, WS 39 | L/R tied to GND; always-on WakeNet listener ("Hey Nova") |
| Speaker amp | MAX98357A (I²S) | DIN 21, BCLK 38, LRC 39 | Shares I²S bus with the mic — full-duplex TX+RX pair; tones + TTS WAV playback (§7.1 voice flow) |
| Camera button | Push (input pull-up) | 41 | Short press = snapshot → Telegram, hold ≥600 ms = video |
| White button | Push (input pull-up) | *Unassigned* | Disabled / unassigned |
| Camera | OV2640 | (esp32-camera driver) | Snapshot + video for VLM questions |

Full wiring reference: [ESP32-S3 pin map](ESPET_PINS.MD) · [board reference photo](../vault/esp32-pins.jpg).

---

## 3. Firmware (`main/`)

### 3.1 Boot sequence (`mimi.c`)

```
nvs_flash → SPIFFS → message_bus → memory_store → skill_loader → session_mgr
→ wifi_manager → http_proxy → telegram_bot → feishu_bot → llm_proxy
→ tool_registry → camera → snap_proc → button_handler → heartbeat
→ config_sync → agent_loop → serial_cli
│
wifi start ──fail──▶ BLE Wi-Fi onboarding (PROV_ESPET_XXXX, Web Bluetooth/app, reboots on success)
│ok
outbound dispatch task → agent_loop_start → backend_discovery_start (last)
→ telegram/feishu start → heartbeat_start → ws_server → config_sync_start
```

The persistent `snap_proc` task reserves a 16 KiB internal RAM stack before Wi-Fi startup. After playback, it appends the photo or camera-and-voice exchange to the shared SPIFFS session. Flash access can disable the PSRAM cache, so the task needs an internal stack for this operation.

### 3.2 The agent loop (`agent/agent_loop.c`) — ReAct pattern

Each voice turn starts with the model. The compact request contains the current
message and up to four recent messages (384 bytes each) from the final 8 KiB of
the shared session. Direct requests include SOUL and USER excerpts (512 and 384
bytes); the relay uses a current SOUL excerpt and the full saved USER. Compact
skips vector lookup and MCP expansion. The model can answer, call
`request_full_context` for saved memory, skills, live data or additional
history, or call `end_conversation` with a farewell. Only the final answer is
delivered and saved.

1. **Context build** (`context_builder.c`): SOUL and enabled skills guide
   behavior; USER controls the owner's profile; saved MEMORY provides established
   context. Cloud Link uses the latest backend-managed skill settings and file
   contents; device-only skills stay available. Recent daily notes and chat
   history are references for follow-ups, not verified facts or new requests.
   The provider receives prior dialogue in one JSON memo, separate from the
   current request and its live tool calls and results.
2. **LLM call** (`llm_proxy.c`): streams from the configured provider (cloud OpenAI-compatible
   such as `apihub.agnes-ai.com`, local LM Studio via `HOST_IP:1234`, or Anthropic). The OLED shows
   `ESPETing` with zero to three trailing dots, advancing every ~300 ms while the agent prepares
   and waits for the model. With working notices enabled, Telegram sends `ESPETing...` once per
   turn and the Cloud Link dashboard uses it to start its spinner.
3. **Dispatch**: the LLM answers with either `text` (→ outbound queue → speaker/
   chat) or `tool_use`. The main model produces a single-pass `[OLED: Line 1 | Line 2]` header
   at the start of final conversational text responses; `agent_loop.c` parses and extracts this tag immediately
   upon LLM completion on Core 1, displaying it on the SSD1306 OLED in <5ms with an active readability hold
   (speech duration + 5s buffer, min 8s total), strips the tag in-place for clean session history storage
   and outbound delivery, and pushes to `s_outbound_queue`. Outbound dispatcher transmits voice
   immediately without blocking on Telegram network roundtrips. Each tool_use goes to the **tool registry**:
   - tool exists locally → executed on-chip (`tool_gpio`, `tool_audio`,
     `tool_camera` (`take_photo`), `get_device_status`, `restart_device`, `tool_files`, `tool_get_time`, `tool_web_search`)
   - otherwise → `POST /api/mcp/execute` to the backend (`tool_registry.c`). The firmware receives the HTTP response in a 16 KiB PSRAM buffer. It reports oversized or malformed responses and results that exceed the caller's output buffer. The agent's tool output buffer is 8 KiB.
4. **Loop**: the tool result is fed back as a new LLM message. Max 16 iterations /
   4 tool calls per request, with a final tool-free summary pass if max iterations are reached. Safety: GPIO writes go through `gpio_policy.c`.

### 3.3 Memory system (`memory/` & `espet-backend/services/`)

ESPET employs a hierarchical 3-tier memory lifecycle balancing device flash limits against long-term semantic persistence:

1. **Tier 1: On-Device Hot Working Scratchpad (`/spiffs/memory/MEMORY.md`)**:
   - Markdown file on SPIFFS. The firmware includes up to 4,095 bytes when it builds the full agent context.
   - After the cloud LLM relay sends its final conversational reply, the background `MemoryOrganizer` classifies task progress, durable SQLite-Vec memories, and profile updates. The latest owner input is the source for new facts, not the assistant reply. Profile fields belong in USER rather than vector memory. This includes compact voice replies and skips intermediate tool replies and scheduled jobs.
   - The automatic `Active Tasks` section is capped at 2 KiB and preserves manual Markdown. Each matched task has one current entry. Confirmed progress and corrections replace that entry. Completed or cancelled tasks are removed after any extracted durable conclusions are persisted. If that write fails, the task stays.
   - The backend increments the memory version and requests sync only when the section changes. Manual edits and device reports retain the backend-managed section, including when the submitted copy is stale. `POST /api/memory/distill` is a separate, explicit summary operation.
   - The dashboard uses the same compact Markdown preview for the scratchpad and source editor previews. The scratchpad's raw source is only shown in the **Edit Working Memory** modal.
   - Session history is mutex-protected and unified across interactive owner surfaces (Telegram, Voice, Camera+Voice, Web Chat, WebSocket, Serial CLI) in `/spiffs/sessions/tg_main.jsonl` via `session_resolve_id()` (last 20 messages, tagged with origin markers like `[via voice, STT transcript]` / `[via telegram]` and compact `[Tools executed: ...]` breadcrumbs written asynchronously after outbound queuing), while background `cron`/`heartbeat` sessions stay isolated in `tg_<chat_id>.jsonl`.

2. **Tier 2: Lightweight Execution Action Audit Log (`action_logs` table)**:
   - Dedicated SQLite table storing raw tool invocations (`gpio_write`, `read_file`, `take_photo`, etc.) with 7-day rolling TTL (`purge_expired_actions`).
   - **Completely decoupled from vector RAG**: raw tool execution traces never enter `vec_memories`, preventing vector database bloat and semantic pollution.
   - Only significant external real-world state mutations (e.g. emails sent, calendar events created) are promoted to semantic event memory.

3. **Tier 3: Deep Semantic Vector Memory (SQLite-Vec `vec_memories`)**:
   - Uses `fastembed` (BAAI/bge-small-en-v1.5, 384 dimensions) with sqlite-vec cosine distance.
   - **3-Factor Salience Rubric**: Autonomous background extraction (`MemoryOrganizer`) evaluates turns against Durability (>30 days), Actionability, and User Relevance before saving.
   - **Conflict Resolution & Upsert**: Automatically detects conflicting or updated preferences (cosine distance <= 0.18) and updates existing chunks in-place rather than accumulating duplicate contradictions.
   - **Context-Aware Retrieval**: Recent dialogue can resolve pronouns and entities before vector search. Relevant nonconflicting results enter `## Saved Long-Term Memory`; current saved Markdown takes precedence, and recent actions are for reference only.
   - **Agent Memory Tools**: Exposed via MCP / custom tools: `memory_save`, `memory_search`, `memory_update`, and `memory_forget`.
   - **Dashboard listing is server-paginated**: `GET /api/memory/list` takes `limit` (1–200) and `offset` and returns `total`; the Memory view requests 25 per page by default (10/25/50/100 selectable) and steps back a page when a delete empties the current one. “Select All” toggles only visible rows and selection persists across pages. Rows show the statement, category, and timestamp without internal source names; search and deletion permission help are in info buttons.
   - **Retrieval accuracy benchmark**: `espet-backend/scripts/benchmark_memory_accuracy.py` loads disposable databases and calls the production query route on loopback. Labeled background, confusable, and cross-device workloads compare API recall with exhaustive in-device cosine rank; see [`docs/long_term_memory_accuracy.md`](../docs/long_term_memory_accuracy.md).

| File / Store | Written by | Read by | Purpose |
|---|---|---|---|
| `/spiffs/config/SOUL.md` | web dashboard (config sync) | context builder | Personality, values, hard behavior rules |
| `/spiffs/config/USER.md` | web dashboard / MemoryOrganizer | context builder | Who the user is, language, timezone, context |
| `/spiffs/memory/MEMORY.md` | MemoryOrganizer / dashboard / config sync / serial CLI | context builder | Current task state and manual notes |
| `/spiffs/sessions/*` | session_mgr | agent loop | Rolling conversation history (20 msgs) |
| `action_logs` (backend DB) | cloud_router tool interceptor | audit / diagnostics | Ephemeral execution traces (7-day TTL) |
| `vec_memories` (backend DB) | MemoryOrganizer / agent tools | RAG injection / agent tools | Deep semantic vector memory with embeddings |

### 3.4 Proactive daemons

- **Backend Scheduler (`api/cloud_router.py`, `services/cron_expr.py`, `config_store.py`)** — the only schedule engine in the system; the firmware ships no cron service, no `/spiffs/cron.json` and no `tool_cron` (the stale file is removed once at boot). Stores up to **500 jobs** (80-char name, 1000-char message) in `config_store.py`, evaluated in the device's IANA timezone (`Asia/Kuala_Lumpur`; container `TZ=Asia/Kuala_Lumpur`, `tzdata` on Windows). Supports three kinds (`every`, `at`, and 5-field `cron`) and two execution modes: **`direct`** (zero-LLM `tts_say` with OLED + `session_note` breadcrumb on device, or direct Telegram Bot API even when ESP32 is offline) and **`agent`** (`cron_fire` -> ESP32 `agent_loop`, with a backend LLM+MCP fallback for non-hardware Telegram jobs when ESP32 is offline). `manage_schedules` is the single CRUD source of truth across Voice (with compact-mode `request_full_context` escalation), Text/Telegram, and Dashboard UI. Device reports and websocket `device_jobs_update` / `device_job_deleted` frames can no longer write jobs (a report carrying `jobs` is rejected with 400), and legacy `source="device"` jobs are dropped on load.
  New schedules default to the ESPET speaker, OLED, and Telegram (`channel="both"`). When a spoken request leaves delivery unspecified, the cloud relay enforces this default before forwarding the create tool call to the ESP32. Telegram delivery requires a target chat.
  An explicit interval always wins over a relative timestamp: "every 1 minute from now" is `kind="every"` + `interval_s=60` (+ optional `in_seconds` as the first-fire delay); sending both an interval and an absolute `at_local`/`at_epoch` is rejected as **ambiguous**. `max_runs` (0 = unlimited, max 1000) caps repeats and the job is disabled with `completed_at` set when the budget is spent; a failed delivery records `last_error` and refunds the run. `channel="email"` delivers through the connected Gmail executor (10 s timeout, one retry, outside the store lock) and is not counted as a run when it fails.
  Every create/update/toggle returns a **receipt read back from the store** (`verified: true`, `job`, `jobs_total`, `summary`); identical creates dedupe to the existing job (`deduped: true`). The relay prompt requires the assistant to quote that summary instead of inventing a job.
  Job schema (backend-managed):
  ```json
  {
    "id": "8830acf0", "name": "Morning briefing", "enabled": true,
    "kind": "every" | "at" | "cron",
    "execution_mode": "direct" | "agent",
    "interval_s": 86400,          // for "every"
    "at_epoch": 1789088400,       // for "at"
    "cron_expr": "0 8 * * 1-5",   // for "cron"
    "message": "Give me a summary of my day",
    "channel": "system" | "telegram" | "both" | "email",
    "chat_id": "cron", "email_to": "",
    "max_runs": 0, "run_count": 0, "completed_at": null,
    "last_error": null, "last_result": null,
    "delete_after_run": false,
    "last_run": 0, "next_run": 0
  }
  ```
- **`heartbeat/heartbeat.c`** — every 30 min injects a heartbeat prompt so the
  agent can check for due context and act unprompted (Herman's proactive loop).
  Runs as its own 3 KB / priority 3 / core 0 FreeRTOS task (`heartbeat_start()`),
  which replaced the cron task's timer loop; SPIFFS VFS I/O stays off `Tmr Svc`.
- **Quiet / Sleep Hours Gate (`services/quiet_hours.py`)** — user-configurable
  sleep window (`quiet_hours_enabled`, `quiet_hours_start`, `quiet_hours_end`,
  `quiet_hours_mode` in `config_store.py`) evaluated against the device's IANA
  timezone with overnight wrap-around (`[start, end)`). Enforced across all three
  proactive engines without blocking reactive voice/button/chat turns:
  - `suppress` (default): skips due scheduled jobs (advances `next_run` without
    consuming `max_runs`, records `last_result="suppressed (quiet hours)"`),
    short-circuits 30-min heartbeat relays to `HEARTBEAT_OK` before calling the
    upstream LLM, and suppresses Proactive Vision owner welcomes, stranger
    alerts, and background watch sampling.
  - `silent`: mutes ESP32 speaker & OLED (`tts_say`, `cron_fire`, owner welcome,
    heartbeat, and stranger-alert speaker alarms), while allowing silent
    Telegram and Email deliveries (including backend LLM+MCP fallback for
    non-hardware agent schedules).
- **`sync/backend_discovery.c`** — runtime backend discovery. After Wi-Fi
  connects (and on every config-sync cycle) it queries mDNS for
  `_espet._tcp.local.` (advertised by the FastAPI backend via python-zeroconf)
  and caches the base URL `http://<ip>:<port>`. Because PTR/SRV and A records
  can arrive in separate mDNS response packets, it follows up with
  `mdns_query_a("<instance>")` (bare hostname, no `.local`) to fetch the IPv4
  address. Discovery starts only after all boot services are up — the
  internal-RAM mDNS task starved boot-time allocations (cfg_sync task creation
  failure, i2c/OLED assert crash) when started mid-boot. All backend
  callers (`tool_registry.c`, `config_sync.c`, `voice_client.c`) build URLs
  via `backend_discovery_base_url()`, which falls back to the compile-time
  `MIMI_BACKEND_URL` until discovery succeeds — so a changing laptop IP no
  longer requires a rebuild. ESPET prioritizes a saved backend URL at startup.
  If it remains unavailable, a LAN candidate whose `/health` check passes becomes
  the active URL for that boot. The manual URL remains in NVS until replaced or cleared.
  A blank Backend URL preserves the saved URL. Selecting automatic LAN discovery clears it.
- **`sync/config_sync.c`** — web-config pull (see §5). Also syncs **skill
  files**: when the `skills` config version advances, the device pulls
  `GET /api/skills/sync` (separate endpoint — the bundle is far larger than
  the 32 KB config buffer), writes each enabled skill to `/spiffs/skills/`,
  and deletes previously-synced files that disappeared (disabled or removed
  on the web). Skills flashed at build time or created by the agent via
  `write_file` are never touched (filename-based ownership tracking in
  `sync_state.json`, mirroring the cron `synced_ids` contract).

### 3.5 Channels (`channels/`)

- **Telegram** (`telegram_bot.c`) — long-polling inbound, outbound text + photos
  (`telegram_bot_photo.c`). Bot token stored in NVS (`telegram_set_token`),
  set once via serial CLI. Replies go to the originating chat. (Note: when
  hybrid cloud link is active, polling is offloaded to backend gateway).
- **Cloud Gateway Link** (`channels/cloud_link/cloud_link.c`) — persistent
  outbound WebSocket connection (`/api/cloud/ws/device`) to the backend.
  Transports inbound Telegram updates (`message_in`), outbound replies
  (`message_out`, `photo_out`), and tunnels LLM inference requests
  (`llm.request` / `llm.response`) for keyless device execution. When an
  upstream OpenAI-compatible provider rejects tool calls due to leaked
  `<value#hex>` argument delimiter tags failing `enum` or scalar type checks,
  `_llm_relay()` and the offline cron fallback retry with relaxed tool schemas
  and `mcp_normalizer.py` / `mcp_router.py` strip leaked tags and restore
  typed scalars before returning or executing tool calls. It also
  receives `camera_stream_start` / `camera_stream_stop` control frames that
  start the OV2640 live-stream task on demand, plus `tts_say` frames for
  backend-triggered local speech such as owner welcome alerts. `tts_say` can
  carry explicit OLED `display_title` / `display_body` lines so speech text and
  display text do not have to be identical.
- **Feishu / Lark** (`feishu_bot.c`) — archived channel integration, disabled
  by default via Kconfig toggle (`CONFIG_ESPET_ENABLE_FEISHU=n` in `sdkconfig.defaults`).
  When enabled, operates webhook receiver on :18790 with NVS credentials.
- **Serial CLI** (`cli/serial_cli.c`) — local console for setup/debug, works
  without WiFi.
- **WebSocket gateway** (`gateway/ws_server.c`, :18789) — LAN clients for
  live inspection.

### 3.6 Connectivity & onboarding

`wifi/wifi_manager.c` (NVS credential store, dedicated `wifi_reconn` FreeRTOS task with exponential backoff delay + 15s per-attempt connect timeout, `IP_EVENT_STA_LOST_IP` handling, periodic STA driver stop/start cycling on repeated runtime failures, finite boot retries before BLE onboarding vs infinite runtime reconnect once connected with OLED `WiFi lost` / `WiFi Connected` recovery, and clean deauth on reboot) and `onboard/wifi_onboard_ble.c`
(BLE Wi-Fi provisioning via Apache NimBLE and Protocomm with Security 0 plain text;
allows personal hotspot onboarding without app via Web Bluetooth, releases BT RAM
on completion; mandatory onboarding mechanism for the device — entered on boot
when credentials fail after retries or triggered on-demand via `forget_wifi` voice/chat tool
or serial CLI `wifi_prov`). Boot-time AP scanning was removed to guarantee clean, collision-free
direct station connection in ~1-3s. Legacy SoftAP captive portal has been completely retired.
The Web Bluetooth setup page presents Wi-Fi credentials and the optional backend URL in
separate sections. **Save & Connect** sends the backend setting before provisioning Wi-Fi.
After joining Wi-Fi at startup, if `config_sync_first_sync()` did not already succeed, the config-sync task checks the current URL's
`/health` endpoint (with a 15 s timeout for `https://`, 3 s for `http://`, up to 2 attempts) and verifies mDNS candidates if that check fails.
When `config_sync_first_sync()` already succeeded, it skips the redundant startup `/health` probe and initial pull.
When both paths fail, ESPET immediately reboots into a three-minute BLE session.
The page can replace Wi-Fi, the backend URL, or both. Devices advertise
`saved-wifi` when backend-only submissions may reuse credentials. Both the pending setup request and
the one-session limit survive software reboots in RTC no-init memory.
The flag is reset after successful config sync, Wi-Fi provisioning, or power cycling.
Once running, config sync checks reachability after a failed pull and retries
verified LAN discovery until the backend returns, pausing 10 seconds between failures.
`ota/` for firmware updates.
---

## 4. Backend (`espet-backend/`)

### 4.1 Roles

| Role | How |
|---|---|
| **MCP host/router** | Connects to Google's official remote MCP servers (Gmail, Calendar, Docs, Drive) listed in `config/mcp_servers.json`; auto-discovers all tool schemas at startup into one registry (`mcp/client.py`, `mcp/registry.py`) |
| **Single tool endpoint** | `POST /api/mcp/execute` forwards `{tool_name, arguments}` to whichever MCP server owns that tool — adding a new MCP server needs **zero code changes** on backend or firmware |
| **Auth manager** | One-time Google OAuth consent at `/auth/google` (launched from the dashboard's **Login with Google** popup); access + refresh tokens in `db/tokens.db`, refreshed automatically. After a re-auth the dashboard calls `POST /api/mcp/reconnect` to re-discover tools with the fresh token — no backend restart needed. The ESP32 only ever presents the shared device API key |
| **Config source of truth** | `config_store.py` + `data/config.json` — everything the web dashboard edits (see §5) |
| **Dashboard host** | Serves the control center UI at `/` (`api/ui_router.py` + `static/`) |
| **Timezone handling** | Every timestamp a person reads is Kuala Lumpur time (`services/kl_time.py`), independent of the server or browser timezone: the zone-less UTC `CURRENT_TIMESTAMP` values SQLite stores are returned by `rag_service.py` as KL ISO 8601 instants, "today" and the calendar briefing use an aware KL clock, and the dashboard formats every timestamp with `timeZone: Asia/Kuala_Lumpur` (`src/time.ts`) |

**MCP Marketplace.** System → MCP Marketplace → Browse features GitHub and Lucidchart. GitHub connects to its
hosted all-tools endpoint using a personal access token. Lucidchart connects to its
standard MCP endpoint using OAuth with PKCE. The backend saves
encrypted credentials under `db/mcp-integrations/` (beside the configured
token database), restores connections at startup, and publishes the
provider’s full paginated tool catalog as `GET /api/tools?catalog=true`.
Dashboard controls are at `/api/integrations`; the Lucid callback is
`/auth/mcp/lucid/callback`. Use the Dashboard over localhost for Lucid OAuth
or set `LUCID_MCP_REDIRECT_URI` to its HTTPS callback.

Add custom MCP accepts a name, a public HTTPS Streamable HTTP endpoint on
port 443, and an optional bearer token. FastAPI discovers tools before
saving the encrypted connection. It validates and pins the public DNS
address while retaining the endpoint’s TLS hostname, and rejects HTTP
redirects. Installed services can refresh tool lists or disconnect. Tools
from custom services use stable provider-qualified IDs and join the same
live tool catalog queried by the Agent. Custom services that require OAuth
need a provider integration.

The Marketplace Explore button opens a modal and fetches the latest active
entries from the official MCP Registry through FastAPI. Server-name search and cursor pagination run on
the registry. The backend caches successful pages for five minutes and can
serve a cached page during a registry outage. Explore labels local packages
and unsupported connections and prefills Add with compatible public HTTPS
Streamable HTTP endpoints. ESPET installs an entry only after the user
submits the form and MCP tool discovery succeeds.

The device’s `GET /api/tools` response includes four stable MCP tools for
search, schema, execution, and large-result pagination. The Agent can use
the live backend catalog without reloading a complete copy or rebooting
after a provider changes. All discovered managed tools are available under
provider-qualified IDs. Search ranks tool-name matches ahead of matches in
descriptions. When no tool matches every keyword, search returns ranked partial matches and a shorter-query hint. Lucid Mermaid and structured diagram creation can run for 90 seconds. The device receives a result ID when creation takes over six seconds and can poll mcp_read_result without resubmitting the write. The cloud relay expands cached first pages of tool schemas and Lucid MCP reference documents for the requesting device, up to 96 KiB per current turn. Larger documents retain device pagination. The cloud LLM relay supplies currently discovered Lucid drawing tool IDs for explicit Lucid requests when the device offers MCP inspection and execution. Browsing Lucid without keywords puts the diagram creators and script catalog on the first page. The discovery tool guides the agent to Lucidchart's Mermaid and
structured diagram creators, or its script catalog for existing documents.
Providers enforce account permissions and the
backend rejects calls after disconnect. Large results are paged from a
short-lived, device-scoped cache; the tool is executed once. Built-in Google
tools still use their direct REST clients. The Dashboard Tools catalog previews up to three
lines of each description in equal-height cards, including on first paint, and
opens clipped descriptions through Read more beside Schema. The catalog paginates
client-side (24 per page by default, 12/24/48/96 selectable); search and category
changes reset to page 1.

### 4.2 API surface

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/` | — | Web dashboard |
| `GET` | `/health` | — | Status + connected MCP servers/tool counts |
| `GET` | `/auth/google` · `/auth/status` | — | OAuth login + link state (status also reports `token_valid` + `token_updated_at`) |
| `GET` | `/api/tools` · `/api/tools?catalog=true` | device key | Device tool schema list or complete managed MCP catalog |
| `GET/POST/DELETE` | `/api/integrations` | device key | List, add, refresh, or disconnect managed MCP services |
| `POST` | `/api/integrations/custom/connect` | device key | Discover tools and save a public Streamable HTTP connection |
| `GET` | `/api/integrations/registry` | device key | Search and page through public MCP Registry entries |
| `GET` | `/auth/mcp/lucid/callback` | OAuth state | Complete Lucidchart authorization and return to the Dashboard |
| `POST` | `/api/mcp/execute` | device key | Execute any remote tool |
| `POST` | `/api/mcp/reconnect` | device key | Re-run MCP discovery with the current token (after Google re-auth) |
| `GET` | `/api/config` | device key | **Config bundle the device pulls** |
| `GET` | `/api/config/version` | device key | Per-section versions (cheap poll) |
| `PUT` | `/api/ui/profile` · `/soul` · `/memory` | device key | Edit USER.md / SOUL.md / MEMORY.md |
| `PUT` | `/api/ui/device` | device key | Name, timezone (IANA + generated POSIX TZ), sync interval, speaker voice/volume, camera-button routing, quiet hours (`quiet_hours_*`) |
| `GET/POST/PUT/DELETE` | `/api/ui/jobs[/{id}]` | device key | Web-managed cron jobs |
| `GET/POST/PUT/DELETE` | `/api/ui/skills[/{id}]` | device key | Web-managed skill markdown files |
| `GET` | `/api/skills/sync` | device key | Skill bundle the device pulls when `versions.skills` advances (enabled skills only) |
| `POST` | `/api/voice/transcribe` | device key | Raw 16 kHz mono PCM (or WAV) in → Groq Whisper STT (with local faster-whisper fallback) → `{"text"}` out |
| `POST` | `/api/voice/tts` | device key | `{"text"}` in → edge-tts + ffmpeg with saved speaker volume → 16 kHz mono 16-bit WAV out |
| `GET` | `/api/voice/last-capture-audio` | — | Most recent 16 kHz mono 16-bit WAV captured from hardware mic |
| `WS` | `/api/cloud/ws/device` | query `?key=` | Bidirectional WebSocket link for hybrid device operation |
| `WS` | `/api/camera/ws/device` | query `?key=&device_id=` | ESP32 live camera binary JPEG ingress |
| `GET` | `/api/camera/stream` | query `?key=` | Browser MJPEG stream; viewer count starts/stops ESP32 camera streaming |
| `GET` | `/api/camera/snapshot` | query `?key=` | Latest JPEG frame from backend camera buffer |
| `GET/POST/PUT` | `/api/camera/status` · `/stream/start` · `/stream/stop` · `/config` | device key | Camera stream status, manual control, and raw/processed mode config |
| `GET/POST/DELETE` | `/api/camera/owner-face/status` · `/owner-face` · `/owner-face/preview` · `/owner-face/test-detect` · `/owner-face/policy` · `/owner-face/rearm` | device key / query key for preview | Local owner face enrollment/status/deletion/preview, camera-sampled owner detection test, Presentation Demo watch-policy toggle, and instant welcome cooldown/absence re-arm using optional InsightFace + ONNXRuntime embeddings |
| `GET/POST` | `/api/cloud/bindings` · `/bind` · `/unbind` | device key | Manage Telegram `chat_id` to `device_id` routing bindings |
| `GET/PUT` | `/api/cloud/gateway-config` | device key | View/update runtime Telegram bot token and LLM relay settings |
| `GET` | `/api/cloud/gateway-status` | dashboard session | Boolean onboarding status for the effective Telegram gateway and LLM relay configuration |
| `POST` | `/api/cloud/test-telegram` · `/test-llm` | device key | Live diagnostic tests for bot token and LLM endpoint |
| `POST` | `/api/cloud/record/start` · `/stop` · `/abort` | — / device key (`abort`) | Remotely trigger, stop, or abort ESP32 manual mic recording and Whisper transcription |
| `GET/POST` | `/api/cloud/voice-listen` | — | Query/toggle ESP32 autonomous VAD wake word listener state |
| `POST` | `/api/cloud/tts-say` | device key | Push `tts_say` frame to connected ESP32 to test MAX98357A speaker + OLED |
| `GET` | `/api/voice/captures/{capture_id}` | — | Fetch exact WAV bytes from the bounded per-capture ring (`Cache-Control: no-store`) |
| `GET` | `/api/voice/debug/config` · `/voices` · `/last-result` | device key | Inspect active STT/TTS settings, `last_capture.wav` stats, preset voices, and latest capture diagnostics |
| `POST` | `/api/voice/debug/transcribe` · `/tts` · `/regression` | device key | Debug STT (last capture / WAV / bypass flags), TTS with WAV/latency headers, and non-destructive regression suite |
| `GET` | `/cloud` | — | Web configuration dashboard for hybrid cloud gateway |
| `GET` | `/stt` | — | Voice & speaker hardware debug/testing bench (INMP441, MAX98357A, browser mic/file STT, TTS, regression suite) |

Auth model: one shared **device API key** (`Bearer`, set in `.env` and
`main/mimi_config.h`) for everything — single-user scope by design. CORS open
on LAN; put TLS in front before leaving the local network.

### 4.3 What the device-pull bundle looks like

`GET /api/config` (≈1–5 KB, fits the 32 KB device buffer with headroom):

```json
{
  "versions": { "user": 2, "soul": 1, "memory": 1, "device": 2, "jobs": 3, "skills": 4 },
  "user_md":   "# User Profile\n\n- Name: Jeff\n...",
  "soul_md":   "I am MimiClaw, a personal AI assistant...",
  "memory_md": "# Long-term Memory\n...",
  "device": {
    "name": "MimiClaw",
    "timezone": "Asia/Kuala_Lumpur",
    "posix_tz": "KUALAL-8",
    "tts_voice": "",
    "tts_volume": 100,
    "photo_destination": "web",
    "photo_telegram_chat_id": "",
    "quiet_hours_enabled": false,
    "quiet_hours_start": "23:00",
    "quiet_hours_end": "07:00",
    "quiet_hours_mode": "suppress",
    "sync_interval_s": 120
  }
}
```

The bundle carries only the `skills` **version** — skill *content* is pulled
separately from `GET /api/skills/sync` (`{version, skills:[{id, name,
filename, content}]}`, enabled only) so the 32 KB config buffer is never at
risk. Limits mirrored on both ends: max 16 skills, 8192 bytes content each,
filename slug `skills/<name>.md`.

### 4.4 Production Deployment (Oracle Cloud SG + Kiri + Host Caddy)

For 24/7 low-latency access from Malaysia (~5–15 ms RTT), `espet-backend` runs
containerized on **Oracle Cloud Infrastructure (OCI) Always Free** (`ap-singapore-1`,
2 OCPU / 8 GB ARM64 `aarch64`):

- **Container Runtime (`Dockerfile`, `docker-compose.yml`, `.dockerignore`)**:
  Single container (`espet-backend`) managed via **Kiri** (`kiri compose up -d --build`,
  Docker Engine API compatible), bound strictly to loopback `127.0.0.1:8000` with
  persistent mounts for `./data`, `./db`, `./.env:ro`, and `./.cache` (with
  `HF_HOME` and `FASTEMBED_CACHE_PATH` pointing inside `/root/.cache` so
  `faster-whisper` `base` and `fastembed` weights persist across rebuilds).
  The build context excludes the entire runtime `db/` directory, including
  private MCP integration state. The container accesses it through its mount.
- **TLS & Ingress (`deploy/Caddyfile`)**: Native Host **Caddy** terminates automatic
  Let's Encrypt HTTPS/WSS on port `443` behind a **Cloudflare DNS-only (Grey Cloud)**
  `A` record, proxying directly to `127.0.0.1:8000` (`flush_interval -1`) with zero
  tunnel proxy hop.
- **Auto-Deploy (`.github/workflows/deploy-backend.yml`)**: Pushes to `main` touching
  `espet-backend/**` SSH into the Oracle VPS, reset to `origin/main`, rebuild via
  `kiri compose up -d --build`, and verify `http://127.0.0.1:8000/health`.
- **Full Runbook**: See [`docs/ORACLE_KIRI_DEPLOYMENT.md`](../docs/ORACLE_KIRI_DEPLOYMENT.md).

---

## 5. Config Sync — how web edits reach the device

The device is a pure HTTP **client** (no inbound connections), so sync is
pull-based with per-section versioning:

```
Web dashboard                 Backend                     ESP32
─────────────                 ───────                     ─────
edit profile  ──PUT──▶  bump versions.user (n+1)
                              │
                              ◀────── GET /api/config ────── (boot + every interval)
version n+1 > applied n  ──▶  write USER.md to SPIFFS
                              save sync_state.json
                              (unchanged sections are NOT rewritten)
edit skills   ──PUT──▶  bump versions.skills (n+1)
                              │
                              ◀── GET /api/skills/sync ──── only when version advanced
                              write /spiffs/skills/*.md, unlink removed
```

Rules implemented in `main/sync/config_sync.c`:

1. **Per-section versions** (`user`, `soul`, `memory`, `device`, `jobs`,
   `skills`) — a section is applied only when its version is strictly greater
   than the last applied value, persisted in `/spiffs/config/sync_state.json`.
2. **Markdown sections** are overwritten on device (backend is source of truth).
3. **Timezone**: backend converts the IANA zone to a POSIX TZ string; device
   applies it with `setenv("TZ") + tzset()` so cron "at" jobs and timestamps
   are local. (DST rules are simplified to the standard-time offset.)
4. **Schedules**: the bundle carries no jobs and the device no longer merges a
   job list. Schedules are created, updated and fired by the backend only
   (§3.4); the device applies memory/skills/timezone and nothing else.
5. **Skills ownership** (tracked by filename):
   - the sync state remembers which skill filenames came from the web
     (`synced_skills`); web skills are written/overwritten, web-deleted or
     web-disabled skills are unlinked from `/spiffs/skills/`;
   - skills flashed at build time (`spiffs_data/skills/`) or created on-device
     by the agent (`write_file`) never enter that list and are never touched;
   - skill content is pulled from `GET /api/skills/sync`, not the config
     bundle (size); the section is applied in `sync_skills()`, outside the
     generic `apply_section` loop.
6. **Memory semantics**: a dashboard edit wins *once* (version bump), after
   which the agent freely consolidates memory again — the UI shows this warning.
7. **Avatar is dashboard-only**: the `avatar` config section (3D agent look)
   is version-tracked in the store but **excluded from the device bundle** —
   the ESP32 never pulls it.

---

## 6. Web Dashboard (`espet-backend/`)

The English-language Control Center uses `GET /login` and a server-side
master-password session (`DASHBOARD_MASTER_PASSWORD`). The session protects
dashboard pages, REST data, camera media, and browser chat; the footer signs out
with `POST /logout`. Firmware REST and device WebSockets keep their device-key
authentication. `GET /health` remains available for discovery and monitoring.

**React 19 + antd 6 + `@lobehub/ui` SPA** (2026-09 redesign). Source lives in
`espet-backend/src/` (TypeScript/TSX); esbuild bundles it to
`static/vendor/app/` (ESM + code-splitting — the entry is ~13 KB, lobe-editor's
Lexical/shiki/mermaid and lobe-charts/recharts are lazy chunks). The committed
bundle is served by FastAPI exactly as before (`GET /` → `static/index.html`,
`/static` mount); the SPA consumes the `/api/config`, `/api/ui/*`, `/health`,
`/auth/*`, `/api/tools` endpoints. Build: `npm run build:app`.

**Brand + visual system (2026-09 design pass):**
- **Monochrome system**: black + white only. Canvas `#050507` with a moving
  dimmed-white-on-black gradient (4 white orbs on full-viewport paths); every
  container is a dimmed-white glass overlay (`rgba(255,255,255,0.05-0.08)` +
  backdrop blur). The one chromatic exception: **primary buttons** are a very
  dim light blue (`rgba(96,165,250,0.22→0.14)` gradient, `#dbeafe` text).
  Status is the one hue exception besides primary buttons: **dimmed semantic
  colors** — success/live/online = mint `#8fd9ae`, failure/offline = red
  `#eda7a7`, warning/attention = yellow `#e6cf94`, general = glass black+white
  (antd `colorSuccess/colorError/colorWarning` set to these in `theme.tsx`, so
  Badge dots, Alerts, danger buttons and toasts inherit them).
- **Logo**: `static/brand/espet_logo.png` — 46 px in the nav, 40 px in the Chat
  header, 128 px in the pre-mount boot splash, and the favicon.
- **Fonts**: default UI font (Outfit) for all rendered content — including
  markdown *previews*; **JetBrains Mono only for raw markdown sources** (the
  Edit textareas) and technical values (`.espet-mono`, antd `fontFamilyCode`).
- **Main buttons + selection controls**: the dim light-blue accent family —
  global CSS on `.ant-btn-primary` (dim blue gradient) and `.ant-switch-checked`
  (blue gradient track); `Segmented` + solid `Radio.Button` selected states and
  `::selection` use `rgba(147,197,253,0.22)` bg + `#dbeafe` text via antd
  component tokens. Spring lift on hover, desaturated disabled. Global
  `controlHeight: 40` so inputs/selects/buttons share one size (addonBefore
  groups align with their Save button); antd `Button` tokens widen padding
  (`paddingInline:18`).
- **Status**: semantic glass pills — `StatusChip` (`StatusChips.tsx`, 13 px,
  7/15 padding, colored dot + optional pulse, **Title Case** text: "Not
  Connected", "Backend Online", "Unsaved Changes"). Meta badges use `ui.tsx`
  `Badge` tone `default/success/warning/danger`.
- **Markdown inputs — one unified editor**: `SourceField`
  (`components/SourceField.tsx`) everywhere, **no View/Edit Segmented anymore**.
  Small "Content (markdown)" caption above antd Tabs **Edit | Preview** (Edit
  default): Edit = raw markdown source in an exact-byte JetBrains Mono textarea
  (so `#`, `**`, `-` survive verbatim to the device; the Lexical WYSIWYG was
  dropped for this reason and `@lobehub/editor` is no longer imported),
  Preview = read-only `@lobehub/ui` `Markdown` in the default UI font. Skills
  passes a `byteLimit` (8 KB counter); `canonical()` (whitespace-tolerant dirty
  compare) lives in SourceField. Profile keeps its outer Fields ↔ Markdown tabs
  that convert the structured form ↔ raw USER.md.
- **Wording**: the product is **ESPET** everywhere in the UI (views, routes,
  default SOUL/MEMORY/skill text, device-name default in `config_store.py` and
  the seeded `data/config.json`); **MimiClaw appears only as the credit** —
  footer "ESPET Control Center · powered by MimiClaw" (firmware C identifiers
  `mimi_*` and docs keep the name as internal/credit usage).
- **System on phones**: Messaging channels and What the device pulls fit at
  320 px. On narrow screens, the Cloud Gateway action sits below the heading,
  badges sit below channel descriptions, and long sync values wrap in place.

**Theme note:** uses `antd-style`'s `ThemeProvider` directly, not
`@lobehub/ui`'s wrapper (lobe-ui 5.40.3's ThemeProvider throws in a useMemo
outside its expected context). `createStyles`/`useTheme` come from `antd-style`.

**Navigation:** floating **glass pill** on desktop (`motion` spring entrance,
gentle scale-shrink on scroll, magic-move gradient pill under the active item via
`layoutId`) — brand logo · Home · Agent · Chat · Assistant · System (no status
chips in the nav). **Assistant and System are
single scroll pages, not dropdowns** (2026-09): clicking them navigates to a
page stacking the old views in order — Personality → Profile → Memory →
Schedule → Skills, and Device → Tools. A fixed **right-side bubble rail**
(`SectionRail`) joins solid 36 px icon bubbles (32 px mobile) with a vertical
white line that passes through their centres; scroll-spy (probe at 35%
viewport, ResizeObserver re-measure while lazy content loads) lights the
bubble of the section you're in; tapping one smooth-scrolls and deep-links
`#assistant/<section>` via replaceState. The label pill is collapsed to zero
width except on the **active** bubble and slides open on **hover** — the rail
never crowds the content. Labels size to their text
(`max-width: min(180px, 42vw)`) on an opaque glass surface, hide entirely below
1024 px, and are pointer-pass-through (only the dot is a hit target), so they
never steal clicks from the content underneath. The nav pill likewise renders
icon-only items between 820 and 1080 px and clips at its own border
(`min-width: 0; overflow: hidden`). Bare section hashes (`#memory`, `#device`) alias to
their page+section. Under 820px
the top bar collapses to a floating brand pill + **bottom glass dock** that
navigates directly (no dropdowns/sheets anymore). A `--espet-nav-h` spacer keeps
content clear of the fixed bar (desktop Chat height uses it too). Scroll rules:
`html { overflow-x: clip; overflow-y: auto }`, `body { overflow-x: clip }`,
`#root { min-height: 100% }` — the viewport scroll lives on `html` so antd
Modal's body scroll-lock can't reset it (fixed: opening New job / New skill
modals no longer jumps the page to top); `hidden` (instead of `clip`) would
make body a scroll container and break `window.scrollY`.
Dialogs, image previews and selection popups lock the document scroll until
dismissed. Desktop Chat omits the footer and gives remaining viewport height
to the scrollable history.

| View | What it does |
|---|---|
| **Home** (Overview) | New-owner landing: onboarding checklist (backend / Google / personalised / device address / cloud gateway), stat cards, **charts** (tools-per-server donut, client-sampled health sparkline — the server sync-activity chart awaits the metrics endpoint), device card, MCP servers card, Google OAuth popup + MCP reconnect, and Owner Face Profile (upload, preview, remove, and Test Detection for the selected device) below the welcome card |
| **Mobile Home** (≤819 px) | Compact uncropped owner preview with photo guidance in an info tooltip; swipeable MCP categories with a partial next item, one-row tool pagination, and a schema wrap toggle. |
| **Mobile dashboard** (≤819 px) | Sign out is in the top bar; scrolling pages reserve space below their content for the safe-area-aware dock. Desktop keeps Sign out in the footer. |
| **Cloud** | Configuration for the Telegram gateway poller, LLM proxy relay, and chat bindings. On mobile, info tooltips replace explanatory prose and Hybrid Mode help sits to the left of Reload and Save & Restart. |
| **Chat** | Browser connects to the backend relay at `/api/cloud/ws/chat`; the relay routes messages to ESP32 over Cloud Link in a dashboard session separate from Telegram. On mobile the composer follows the visual viewport, while the primary dock stays anchored behind the keyboard across dashboard pages. |
| **Camera** | Live view of the OV2640 through the backend relay: `<img>` consumes `/api/camera/stream` MJPEG, the backend rotates incoming ESP32 frames/snapshots (`camera_rotation_deg`, default `270`° / 90° CCW) across live streaming, `vision-query`, and `photo_out` before display, Vision LLM, or Telegram delivery; reference-counts viewers and sends `camera_stream_start/stop` over `/api/cloud/ws/device`; Snapshot opens `/api/camera/snapshot`, the dashboard requests 8 FPS and uses the backend’s default 270° orientation, AI Overlay toggles raw vs processed mode and renders vector corner-bracket face & hand-gesture HUD overlays aligned to the `object-fit: contain` frame (`Owner` / `Unknown Face` / `Face` + MediaPipe hand gestures), stale-frame detection auto-restarts the stream when `last_frame_age_ms` exceeds the live threshold, and the Gestures switch keeps a low-rate standby JPEG feed running for MediaPipe, independently of viewers, AI Overlay, and owner enrollment. Each device fires one action per held gesture. Two consecutive valid detections without either tracked pose re-arm gesture actions, even if the next pose is the same. Owner face and stranger detection still use the existing sampling windows in standby. Local AI controls support gesture actions (`Victory` → Telegram snapshot, `Thumb_Up` → `wake_trigger`), Stranger Alert (captures & sends rotated unknown-face snapshots to Telegram + OLED/TTS when the owner is absent, with 120s/15s cooldown), optional Google Calendar/Gmail welcome briefings (via `token_store`), Presentation Demo mode, Re-arm Welcome, and a `Quiet Hours` warning chip when active |
| **Profile** | USER.md — **Fields / Markdown** tabs: structured form (name/language/timezone/notes) or raw USER.md source editing (both convert on tab switch); mobile footer fits Reset to default, Revert, and Save on one row |
| **Assistant** (scroll page) | One page stacking Personality → Profile → Memory → Schedule → Skills with the bubble rail; mobile cards are centered, the rail clears their controls, and each section keeps its own dirty tracking + save flow |
| **Personality** (section) | SOUL.md — select a short preset name, then **Apply** to save it; preview/edit in `SourceField`. On mobile each preset fits one row with its description on the trait badge |
| **Memory** (section) | Working Memory uses the unified Edit / Preview editor and quick-note append. On mobile Long-Term Memory separates search and browse from a Manage disclosure for cleanup, deletion permission, and bulk deletion |
| **Skills** | Skill CRUD; editor uses an **exact-byte source textarea + lobe Markdown preview** (Edit/Preview tabs, not WYSIWYG) so the `# Title` contract and 8192-byte cap survive to the device |
| **Schedule** | Cron job CRUD (antd Form modal: recurring/one-time, device/Telegram delivery), plus a compact Quiet Hours status strip with link to Device settings and `Quiet Hours` warning badges on suppressed job rows; on mobile New job and the count sit below the title |
| **Device** | Name, timezone, sync interval, speaker voice/volume, camera-button routing, **Quiet hours** (toggle, mode, 24-hour start/end times), channel overview, config-version pull table |
| **Tools** | Searchable/filterable MCP tool explorer + JSON schema modal; `@lobehub/icons` brand marks |

The cloud Telegram gateway splits long text replies into ordered messages within
Telegram's per-message limit before calling `sendMessage`. The device's speaker
can play the reply while the gateway sends the text.

Web Chat posts camera snapshots as photos and vision replies as photos with the
same description sent to Telegram. After a camera result, Web Chat suppresses a
standalone photo acknowledgement from the same device. Vision queries
(`/api/camera/vision-query` and `/api/camera/routed-vision-query`) route images
to the backend's configured LLM provider and model (`gateway_settings.llm_config()`).

Device settings save the physical camera button destination and its selected
Telegram chat. Button captures default to Web Chat. Telegram delivery requires
a chat bound to the originating device and never falls back to another binding.
Chat-initiated captures use the originating dashboard or Telegram conversation.
The routed camera endpoint reports actual photo delivery for the button OLED.
Web Chat retains up to 80 recent capture files with separate photo URLs.

UX: dirty-state tracking with unsaved-changes navigation guard, toasts
(antd `App` context), confirm dialogs, `prefers-reduced-motion` respected,
cache-busted entry (`?v=<hash>` stamped by the build). **Visual tokens are
standardized in `DESIGN.MD` (repo root) — the single source of truth; any
frontend UI change must follow and update it (AGENTS.md "Design Token
Rule").** There are no persistent status chips (config version and backend
health are no longer displayed); **"Unsaved Changes" shows on the container
being edited** (`SectionDirtyChip` in the card header of
Personality/Profile/Memory/Device), never in the nav. The
footer is a hairline-bordered monochrome line: "ESPET Control Center · powered
by MimiClaw".


---

## 7. End-to-end flows

### 7.1 Voice pipeline (hands-free: "Hey Mimi" / "Mimi" → software wake verification → command → spoken reply)

Wake word runs via **VAD + Backend Whisper wake word verification**:
The ESP32 runs continuous low-overhead energy VAD listening (32 ms frames, adaptive threshold:
`max(420, 1.33× ambient floor)` capped at 14000, 3 consecutive frames ≈ 96 ms required).
The ambient floor is a min-statistics estimator (instant fall, bounded rise ~750 RMS/s) that
runs on **every** frame, so it converges even in a loud room where all frames exceed the fixed
threshold. When speech is detected, it captures the utterance with a 250ms pre-roll (rewinding
the I2S ring buffer by 4000 samples so the wake word prefix is preserved intact) until 700ms
silence or a 15 s cap, then sends it to the FastAPI backend (`POST /api/voice/transcribe`).
Whisper (with a **neutral/empty** `initial_prompt` — wake words in the prompt were verified to
bias the decoder into hallucinating the wake word from noise/echo) verifies whether the utterance
begins with any configured wake word (e.g., `"mimi"`, `"hey mimi"`, `"expert"`, `"hey expert"`,
`"espet"`, `"米米"`), then applies a **confidence gate** (`voice_min_avg_logprob` −1.1,
`voice_max_no_speech_prob` 0.75) plus a pre-Whisper RMS gate (`voice_min_rms` 250) to reject
hallucinated wake words:
- If wake word does NOT match (or is rejected by the confidence gate): silently ignored.
- If one-shot command ("Hey Mimi take a photo"): backend strips the wake word (repeated
  leading wake words are also stripped, e.g. "米米 米米" → no command) and returns the command
  text; ESP32 queues it immediately to the ReAct agent loop!
- If wake word only ("Hey Mimi"): ESP32 plays the pre-cached "Yes?" ack, clears stale
  mic samples after playback drains, then opens the command window without a fixed settle delay. A follow-up command
  waits up to 3.5 seconds for three consecutive 32 ms speech frames and ends after 1.5 seconds (`COMMAND_TRAILING_MS=1500`) of trailing silence, with a 15-second recording limit. The OLED displays animated loading dots (`Listening`..`...` / `Your turn`..`...`) over “Say command” while listening, then switches immediately to animated `ESPETing...` before posting the captured audio to backend STT. Both spoken wake paths enqueue Telegram notices
  without waiting for network I/O. The outbound dispatcher uses the chat ID captured at wake
  and sends via Cloud Link or the direct bot. A full queue drops the notice and logs a warning.
During the two-step voice interaction, the device pauses live and background-watch camera stream frames from wake acknowledgement through command transcription. Capture, timeout, and transcription error paths all release the pause. Start and stop requests still determine whether streaming resumes.

After a locally initiated voice reply plays successfully, the 700 ms echo guard runs before the OLED shows “Your turn”. The user has six seconds to start a follow-up without repeating the wake word. Subsequent commands use the same voice session, camera pause and endpoint rules. The device submits the detected speech with 250 ms margins to STT. Silence closes the window quietly. When the model recognizes a sign-off it can close the follow-up window for that turn and speak its farewell. Non-voice replies and failed or aborted playback do not open the window.

Agent replies are routed via `voice_client_speak()` → `POST /api/voice/tts` → MAX98357A speaker.
Device settings persist `tts_volume` via the existing `PUT /api/ui/device` route.
The backend applies 0–200% PCM gain to new TTS responses, with 100% as the
default and a peak limiter above 100%. TTS uses the request device ID when
present and otherwise falls back to the latest registered device.

**Generation-Scoped Wake-Word Barge-In, Speaker Serialization & Echo Guard**:
The voice client separates local VAD capture state (`s_vad_busy`) from active turn tracking (`s_agent_turn_active` + monotonic `uint32_t turn_gen` propagated via `mimi_msg_t`):
- The VAD wake listener pauses while `s_vad_busy` is `true`, while speaker audio/TTS is active (`tool_audio_is_speaker_busy()`, derived under `s_audio_mux` from refcounted `s_speaker_session_depth > 0 || s_playing || s_cache_clearing`), when manual/active recording runs (`tool_audio_is_busy()`), or during the post-playback echo guard (`mic_guard_active()`, 700 ms).
- Because `s_agent_turn_active` does not pause VAD listening, saying a wake word while `agent_loop_task` is thinking triggers `voice_abort_if_turn_active()` to advance `s_aborted_gen` monotonically (`turn_gen <= s_aborted_gen`). Stale turns in `agent_loop.c`, `outbound_dispatch_task` (`mimi.c`), and `tool_audio_play_wav_turn()` drop cleanly without aborting `'Yes?'` (`turn_gen = 0`), standalone cues (`tts_say`, `snap_process_task`, `audio_spktest`), or the newly queued command.
- Concurrent speaker callers (`outbound_dispatch_task`, `snap_process_task`, `tts_say_task_fn`, `ack_play`) serialize strictly on `s_tx_mutex` during I2S TX (never across HTTP downloads), and `play_tone_wait()` / `tool_audio_play_wav_turn()` drain ~160 ms of silence through the TX DMA ring before unparking `mic_feeder_task`.
- After playback, `voice_client_speak_with_display_turn()` arms a **700 ms echo guard** (`ECHO_GUARD_MS`): VAD is skipped and the ring/DMA are flushed until the amp tail + room reverb decay.
- Guard timers: A 60 s turn watchdog clears orphaned `s_agent_turn_active` flags, and a 32 s audio recording safety watchdog disarms hung recording states.

```
[LISTEN ] voice_wake task monitors mic stream via energy VAD (32 ms frames, adaptive threshold,
          floor-tracked: max(420, 1.33×ambient), cap 14000; 3 consecutive frames to trigger)
[CAPTURE] Speech detected → arm capture with 250 ms pre-roll from ring buffer
          Captures until 700 ms silence (adaptive cutoff ≈1.25×ambient) or 15 s utterance cap
[VERIFY ] POST /api/voice/transcribe ──▶ backend faster-whisper (neutral prompt)
          ├─ rms < voice_min_rms ──▶ skip STT, no wake
          ├─ Wake not matched ──▶ silent ignore, flush ring, resume listening
          ├─ Wake matched (confidence ok) ──▶ if s_agent_turn_active, abort old gen; assign new_gen
          ├─ One-shot command ("Hey Expert what's the weather") ──▶ push to agent bus (turn_gen = new_gen)
          └─ Wake only ("Hey Expert") ──▶ play "Yes?" ack (turn_gen=0) ──▶ flush stale mic samples ──▶ show “Say command” and capture
              (if no command/only wake word heard, ignore & clear cache, do not queue to agent)
[ THINK ] Agent ReAct loop executes tools & LLM API (checks voice_client_is_turn_aborted(msg.turn_gen))
[ SPEAK ] voice_client_speak_turn(): split at UTF-8 sentence boundaries and fetch the first WAV
          ──▶ play on MAX98357A while tts_prefetch requests the next segment via POST /api/voice/tts
          ──▶ repeat in order within one refcounted speaker session (160 ms I²S DMA drain per WAV)
          ──▶ playback done ──▶ ECHO_GUARD_MS (700 ms) ──▶ tool_audio_clear_cache() ──▶ turn_finished(gen) ──▶ resume LISTEN!
```

The hardware speaker test and spoken replies use the same playback path. The
prefetch worker holds at most one next segment in PSRAM. Long sentences split
at a nearby word boundary or UTF-8 character boundary, with a 320-byte cap per
request and an 800-character limit per utterance. If prefetch is unavailable,
the caller fetches each segment in order.
Playback can pause between segments if the next WAV is still being synthesized
or downloaded. The browser-only speaker test still downloads one full WAV.

Echo control: the listener pauses while the speaker is active (`tool_audio_is_speaker_busy()`),
during manual/active recording (`tool_audio_is_busy()`), or while the post-playback echo guard is active,
so the device never wakes on its own voice.
Configurable in `espet-backend/config.py` / `.env`: `voice_wake_words` (default: `"expert,hey expert,hi expert,espet,hey espet,mimi,hey mimi,hi mimi,ok mimi,hi esp,米米,咪咪,小米"`),
`voice_stt_model` (default `base`), `voice_stt_device` (default `auto` — CUDA with CPU fallback),
`voice_stt_beam_size` (default `1` — greedy fast decoding), `voice_stt_compute_type` (default `auto`),
`voice_language` (None = auto), `voice_tts_voice`, `voice_stt_prompt` (default empty — never put wake words here),
`voice_min_avg_logprob`, `voice_max_no_speech_prob`, `voice_min_rms`.
The local December 2 voice trial overrides `VOICE_WAKE_WORDS` in the backend .env with “Hey ABC” / “嘿 ABC”, including spaced-letter transcripts. Reloading the backend applies it to the device.

### 7.2 Reactive (Jeff): *"Email Dr Wong a summary of my proposal doc"*

```
voice → INMP441 → agent_loop
  ctx = SOUL + USER + MEMORY + transcript + tools
  LLM #1 → tool_use(docs_read_document)  → POST /api/mcp/execute → Google Docs MCP
  LLM #2 → tool_use(gmail_send_email)    → POST /api/mcp/execute → Gmail MCP
  LLM #3 → end_turn("Done — summary sent.")
speaker reply
```

### 7.3 Proactive (Herman): scheduled briefing

```
backend scheduler (job due) → cron_fire frame "Give me a summary of my day"
→ agent loop (identical to a user message)
→ tools (calendar_list_events, gmail_search_threads…) → reply to channel
  (system = voice, or telegram chat_id)
```

### 7.4 Configuration: dashboard → device

See §5. Typical latency = next sync tick (device also pulls on every boot).

---

## 8. Repository map

```
espet/
├── main/                      firmware (ESP-IDF component)
│   ├── mimi.c                 boot + service wiring
│   ├── mimi_config.h          all compile-time constants & pin map
│   ├── agent/                 agent_loop, context_builder
│   ├── llm/                   llm_proxy (provider abstraction, streaming)
│   ├── tools/                 local tools + tool_registry (local/remote dispatch)
│   ├── cron/  heartbeat/  sync/    proactive daemons + config pull
│   ├── memory/                memory_store, session_mgr
│   ├── channels/              telegram_bot, feishu_bot
│   ├── gateway/  cli/  onboard/  ota/  wifi/  proxy/  bus/  skills/
│   ├── voice/                 voice_client (WakeNet "Hey Nova" → STT → bus, TTS → speaker)
├── spiffs_data/               default SOUL.md · USER.md · MEMORY.md · skills
├── espet-backend/
│   ├── main.py                FastAPI app wiring
│   ├── Dockerfile             ARM64 Kiri/Docker image (Python 3.11 + ffmpeg)
│   ├── docker-compose.yml     single-container loopback + persistent volume config
│   ├── deploy/Caddyfile       Host Caddy TLS/WSS reverse proxy template
│   ├── config_store.py        data/config.json store + versioning + TZ/jobs helpers
│   ├── api/                   health · mcp_router · tools_router · auth_router
│   │                          config_router (device pull + UI CRUD) · ui_router (dashboard)
│   │                          voice_router (STT faster-whisper · TTS edge-tts)
│   ├── auth/                  device_auth (Bearer key) · oauth_manager · token_store
│   ├── mcp/                   client + auto-discovery registry
│   ├── db/tokens.db           OAuth token store (SQLite)
│   ├── package.json           front-end SPA deps (react 19, antd 6, lobe-ui) + esbuild
│   ├── tools/build-app.mjs    esbuild entry → static/vendor/app/ (SPA)
│   ├── static/                index.html · stt.html · ble_prov.html · vendor/app/
│   └── data/config.json       live config (gitignored, seeded on first run)
├── DESIGN.MD                  dashboard design system doc (tokens, components, layout)
├── docs/ARCHITECTURE.md       firmware-deep architecture
├── docs/ESPET_PINS.MD         wiring table
├── docs/roadmaps/             dated backend and proactive-assistant roadmaps
└── vault/                     historical plans, prototypes, and reference material
```

---

## 9. Two-FYP split (how this repo maps to the reports)

Per `AGENTS V3.MD` (SPLIT v2): all hardware/driver bring-up is **shared L0
work**. Above that:

| | **Jeff — Reactive** | **Herman — Proactive** |
|---|---|---|
| Question | How can an edge agent parse multimodal requests and execute multi-step tools reliably? | How can an embodied agent initiate helpful actions and adapt without commands? |
| Owns (code) | `agent_loop.c`, `tool_registry.c`, `tool_*.c`, backend MCP router + OAuth | `heartbeat.c`, `memory_store.c`, `context_builder.c`, backend scheduler (`config_store.py` / `cloud_router.py`), delivery stack |
| Metrics | tool-selection accuracy, multi-step success, e2e latency | trigger precision/recall, false-interruption rate, memory retention |

The web dashboard + config sync span both halves (it configures Jeff's
tools/auth *and* Herman's schedules/memory) — treat it as shared platform
infrastructure in the reports, like L0.

The [September 2026 proactive-assistant roadmap](roadmaps/HERMAN_ROADMAP.MD) records the original gap analysis for Herman's FYP.

---

## 10. Known limitations / next steps

- HTTP + shared API key on LAN — add TLS/reverse proxy before remote exposure.
- POSIX TZ carries no DST rules (fine for MY; 1h drift in DST zones).
- `/auth/status` reports "Linked" if token *records* exist even when the stored
  refresh token is dead (`invalid_grant`). Fix is one click: **Re-link Google**
  on the Overview → new token stored → `POST /api/mcp/reconnect` reconnects.
- Memory sync is "web wins once", not a merge — a proper CRDT-style merge is
  future work.
- Cron "at" jobs entered on the web use the dashboard's configured timezone;
  keep Device timezone and Profile timezone identical.
- The device applies config only while powered + connected; offline queues
  are not persisted.
- Voice STT/TTS runs on the backend only — voice flow silently degrades to
  error beeps when the server is unreachable; first utterance after backend
  boot is slow (Whisper model cold load).
- Voice command capture is single-buffered: re-triggering while the previous
  command is still uploading can overwrite the PCM being sent (future:
  double-buffer).
- Wake phrase is fixed to the free WakeNet models ("Hey Nova"); custom wake
  words require Espressif commercial models.

---

## Performance evaluation

`scripts/benchmark_espet.py` provides eight separately runnable evaluation
scenarios. It sends agent workloads over the device WebSocket, monitors button
and heap events over UART, and triggers board-to-backend requests through the
existing serial tool command. Each run records its samples in CSV. The operator
guide is `scripts/benchmark_espet.md`.

## Recent Changes

Append-only session log. Newest first. One line per change:
`- YYYY-MM-DD — summary (files: ...)`.

- 2026-12-11 — Consolidated the architecture, wiring, and tool references under `docs/`; historical project artifacts live in `vault/` (files: README.md, AGENTS.md, docs/, vault/).

- 2026-12-08 — Removed unconfigurable separate `vision_model` so `/api/camera/vision-query` and `/api/camera/routed-vision-query` send images directly to the backend's configured LLM provider and model (`gateway_settings.llm_config()`), and hardened response extraction for `null` content, `<think>` blocks, and SSE streams (files: espet-backend/api/camera_router.py, espet-backend/services/gateway_settings.py, espet-backend/tests/test_camera_vision.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-07 — Added user-configurable Sleep / Quiet Hours across the backend proactive interruption gate (Backend Scheduler, 30-Min Heartbeat, and Proactive Vision with `suppress` and `silent` modes) and responsive `DESIGN.MD`-compliant dashboard UI on Device, Schedule, and Camera views (files: espet-backend/services/quiet_hours.py, espet-backend/config_store.py, espet-backend/api/config_router.py, espet-backend/api/cloud_router.py, espet-backend/services/camera_processor.py, espet-backend/api/camera_router.py, espet-backend/src/types.ts, espet-backend/src/api.ts, espet-backend/src/time.ts, espet-backend/src/components/Icon.tsx, espet-backend/src/global.css, espet-backend/src/views/Device.tsx, espet-backend/src/views/Schedule.tsx, espet-backend/src/views/Camera.tsx, espet-backend/static/index.html, espet-backend/static/vendor/app/, espet-backend/tests/test_quiet_hours.py, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).

- 2026-12-06 — Fitted the System tab’s messaging and sync cards to narrow phones without clipping actions, badges, or sync values (files: espet-backend/src/views/Device.tsx, DESIGN.MD).

- 2026-12-05 — Removed name-question and follow-up phrase matching. Conversational requests now include the current saved name and use model interpretation (files: espet-backend/api/cloud_router.py, espet-backend/tests/test_context_engineering.py, espet-backend/tests/test_cloud_gateway.py).

- 2026-12-05 — Routed short follow-ups on the current-name topic to a fresh profile lookup (files: espet-backend/api/cloud_router.py, espet-backend/tests/test_context_engineering.py).

- 2026-12-05 — Answered direct current-name questions from the live device profile so historical replies cannot supply the answer (files: espet-backend/api/cloud_router.py, espet-backend/tests/test_context_engineering.py).

- 2026-12-05 — Protected saved profile names from background conversation extraction and clarified incomplete rename requests (files: espet-backend/config_store.py, espet-backend/services/memory_organizer.py, espet-backend/api/cloud_router.py, espet-backend/tests/test_working_memory.py, espet-backend/tests/test_context_engineering.py).

- 2026-12-05 — Excluded the runtime database directory from the backend image build context so restricted MCP integration files do not block deployment (files: espet-backend/.dockerignore).

- 2026-12-05 — Made the saved User Profile name authoritative for Telegram replies while retaining conversation history and retrieved memories (files: espet-backend/api/cloud_router.py, espet-backend/tests/test_context_engineering.py).

- 2026-12-05 — Automatically targeted the latest device on dashboard load and removed the Assistant device selector (files: espet-backend/src/store.tsx, espet-backend/src/views/AssistantPage.tsx, espet-backend/static/index.html, espet-backend/static/vendor/app/, DESIGN.MD).

- 2026-12-05 — Fixed boot-time `main` task stack overflow (`***ERROR*** A stack overflow in task main has been detected`) right after Wi-Fi connect: `config_sync_first_sync()` was executing `sync_once()` (HTTPS/TLS + cJSON + skills sync) directly on `app_main()`'s 3584-byte stack; it now runs on a dedicated `MIMI_CONFIG_SYNC_STACK` (12 KB) worker task (`cfg_first`) synchronized via a static binary semaphore, and `sync_task_main` waits for any in-flight first sync before starting (files: main/sync/config_sync.c, .agent/SYSTEM_OVERVIEW.md).

- 2026-12-05 — Paginated the Long-Term Memory list (server-side via `/api/memory/list` `limit`/`offset`, 25 per page default, page clamp after deletes, cross-page ID selection with "Select page" header), the MCP Marketplace grid (client-side, 6 per page) and the Tools catalog (client-side, 24 per page), all sharing a centered `.espet-pagination` footer (files: espet-backend/src/views/Memory.tsx, espet-backend/src/views/Integrations.tsx, espet-backend/src/views/Tools.tsx, espet-backend/src/global.css, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).

- 2026-12-05 — Camera AI and voice no longer stall the backend on the 2-OCPU Oracle VPS: `OwnerFaceService._ensure_model()` now uses double-checked locking on a dedicated `_model_lock` (separate from `_lock`, which `enroll()` already holds while calling into `_faces()`, so reusing it would deadlock), so the camera page opening while the owner-watch loop ticks can no longer build two or three `buffalo_l` models at once (measured: 3 concurrent cold checks went from 3 duplicate constructions / 5.95 s to 1 construction / 1.49 s); ONNX Runtime is capped via `SessionOptions(intra_op_num_threads=2, inter_op_num_threads=1)` instead of the default "use every core"; `_get_stt_model()` got the same double-checked lock (`_stt_lock` + `_load_stt_model()`) and `cpu_threads` changed from `min(4, cpu_count)` to `max(1, min(2, cpu_count - 1))` so a 2-core box gets 1 thread, not 4; `main.py` lifespan now warms both models in a background task (`_warm_models`, cancelled on shutdown) so the first request never pays the cold load (warm event-loop stall: 91.8 ms max vs 701.8 ms cold); `_dependency_error()` memoizes its three `importlib.util.find_spec` probes; blocking `write_bytes`/`read_bytes` in `/api/camera/last-photo` and `_publish_snap_to_telegram` moved to `asyncio.to_thread`; the dashboard's live camera status poll relaxed from 350 ms to 1000 ms (detections only refresh at `camera_face_interval_s = 0.4`); and the corrupt 52-byte `data/last_photo.jpg` placeholder was removed so `/last-photo` returns a clean 404 until a real capture lands (files: espet-backend/services/owner_face_service.py, espet-backend/api/voice_router.py, espet-backend/api/camera_router.py, espet-backend/main.py, espet-backend/src/views/Camera.tsx, espet-backend/static/vendor/app/, .agent/SYSTEM_OVERVIEW.md).

- 2026-12-05 — Live camera stream stops collapsing for two reasons: (1) `python main.py` ran uvicorn with `reload=True` and no excludes, so every runtime write (SQLite WAL in `db/`, `data/last_photo.jpg`, `data/config.json`) restarted the backend and dropped the ESP32 camera socket; `RELOAD_EXCLUDES` now excludes `data/`, `db/` and `tmp*/*` by absolute path and the README documents the matching `--reload-exclude` flags. (2) A wedged device now escalates instead of being nudged: `/api/camera/ws/device` tracks `last_rx_ts` (reported as `device_last_rx_age_ms`) and closes a socket that is silent for 15 s so the firmware reconnects, `_sync_stream` sends `camera_stream_start` with `"force": true` once per 8 s while frames are older than 6 s, and the dashboard replaces its 350 ms start-and-remount loop with a single retry on a 3 s→6 s→12 s backoff that bumps the MJPEG URL only when the backend actually pushed (files: espet-backend/main.py, espet-backend/api/camera_router.py, espet-backend/services/camera_processor.py, espet-backend/src/views/Camera.tsx, espet-backend/README.md, .agent/SYSTEM_OVERVIEW.md).

- 2026-12-05 — Settings edited in the dashboard while ESPET is offline now reach the device on the next successful connection: `hello_ack` carries backend config `versions`, the cloud link pulls before reporting (and no longer pushes a stale `MEMORY.md` on connect), boot runs one bounded `config_sync_first_sync()` before services start, the sync loop retries failed sections and reports applied versions, and `apply_device_report` rejects reports stamped older than the backend (files: espet-backend/api/cloud_router.py, espet-backend/config_store.py, main/channels/cloud_link/cloud_link.c, main/sync/config_sync.c, main/sync/config_sync.h, main/mimi.c, main/mimi_config.h, docs/telegram_hardware_testing.md, espet-backend/tests/test_config_sync_alignment.py).

- 2026-12-05 — Fixed rail click-through: `SectionRail`'s `<nav>` container was a fixed `z-index: 25` box with no `pointer-events` rule, so with the active label open its ~226 px invisible column covered the right edge of every card and swallowed clicks on `Sync Now` and other right-aligned buttons; the rail now sets `pointer-events: none` (dots keep `auto`) and DESIGN.MD states the container is click-through (files: espet-backend/src/components/SectionRail.tsx, DESIGN.MD).

- 2026-12-05 — Fixed nav overflow and click-through: `GlassNav` gained an icon-only compact tier at 1080 px (plus `min-width: 0; overflow: hidden` on the bar), real `<button>` items with `aria-current`/focus ring, and a 46 px dock button below 400 px; `SectionRail` labels now use `max-width: min(180px, 42vw)` on an opaque glass surface, hide below 1024 px, and pass clicks through (only the dot takes pointer events) (files: espet-backend/src/components/GlassNav.tsx, espet-backend/src/components/SectionRail.tsx, espet-backend/static/vendor/app/, DESIGN.MD).

- 2026-12-03 — Moved Owner Face Profile from Camera to Home below the welcome card. Enrollment, preview, removal, and Test Detection use the selected dashboard device (files: espet-backend/src/components/OwnerFaceProfile.tsx, espet-backend/src/views/Home.tsx, espet-backend/src/views/Camera.tsx, DESIGN.MD).

- 2026-12-02 — Added Stranger Alert for Camera owner-absent monitoring: `camera_processor.py` tracks consecutive `Unknown Face` frames when `owner_face_enrolled` is true and no `Owner` is present (3 frames / 120s cooldown in Standard mode; 2 frames / 15s cooldown in Presentation Demo mode, across both live stream and background watch), firing `set_stranger_alert_callback` (`_handle_stranger_alert` in `camera_router.py`) to save `last_photo.jpg`, send a rotated Telegram photo warning (`⚠️ [Stranger Alert]`), and trigger ESP32 TTS + OLED `Stranger Alert`; added `Stranger Alert` toggle, danger chip, cooldown tag, and toast in `Camera.tsx` and `api.ts` (files: espet-backend/services/camera_processor.py, espet-backend/api/camera_router.py, espet-backend/src/api.ts, espet-backend/src/views/Camera.tsx, .agent/SYSTEM_OVERVIEW.md).

- 2026-12-02 — Added global camera orientation rotation (`270`° / 90° CCW default) and simplified Camera AI & UI: added `rotate_bgr_image`/`rotate_jpeg_bytes` in `camera_vision_ai.py` applied across live frames (`camera_processor.py`), `vision-query` (`camera_router.py`), and `photo_out` (`cloud_router.py`) before storage, Vision LLM, or Telegram delivery; tuned MediaPipe `GestureRecognizer` (`min_hand_detection_confidence=0.32`, `num_hands=2`, 1-frame fast trigger at `>=0.65`) so rotated `Victory` (`✌️`) and `Thumb_Up` (`👍`) trigger reliably; removed OLED eye tracking (`face_state` pushes) and FER+ emotion recognition (`emotion-ferplus-8.onnx`); moved Owner Face Profile enrollment (upload/preview/remove/Test Detection) into `Camera.tsx` alongside the new rotation selector and removed the duplicate Owner Profile / Demo Mode / checklist controls from `Home.tsx` (files: espet-backend/config.py, espet-backend/services/camera_vision_ai.py, espet-backend/services/owner_face_service.py, espet-backend/services/camera_processor.py, espet-backend/api/camera_router.py, espet-backend/api/cloud_router.py, espet-backend/src/api.ts, espet-backend/src/views/Camera.tsx, espet-backend/src/views/Home.tsx, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).

- 2026-12-02 — Added embodied Camera AI suite (OLED eye tracking, MediaPipe gesture control, Google Calendar/Gmail welcome briefing, and FER+ emotion empathy): added `face_state` and `wake_trigger` (`voice_client_trigger_wake()`) handlers in firmware (`cloud_link.c`, `voice_client.c/.h`); added `camera_vision_ai.py` (FER+ `emotion-ferplus-8.onnx` + MediaPipe `gesture_recognizer.task`) and `owner_briefing.py` (Google Calendar next event + unread Gmail count via `token_store`); updated `camera_processor.py` and `camera_router.py` with live OLED eye tracking (`look_left`/`look_right`/`happy`/`idle`), `Victory` (Telegram snap) and `Thumb_Up` (voice wake) gesture triggers, emotion-aware OLED/TTS reactions, and runtime toggles; updated `Camera.tsx` and `api.ts` with emotion labels, gesture bounding boxes, and feature toggles (files: main/voice/voice_client.h, main/voice/voice_client.c, main/channels/cloud_link/cloud_link.c, espet-backend/services/camera_vision_ai.py, espet-backend/services/owner_briefing.py, espet-backend/services/owner_face_service.py, espet-backend/services/camera_processor.py, espet-backend/api/camera_router.py, espet-backend/requirements.txt, espet-backend/src/api.ts, espet-backend/src/views/Camera.tsx, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).

- 2026-12-02 — Added live Camera vector face HUD overlay, InsightFace inference optimizations, and Presentation Demo watch controls: `owner_face_service.py` now loads only `detection`/`recognition` modules (`allowed_modules`) with CUDA/CPU selection and emits `frame_width`/`frame_height`/`bbox_norm` (including unregistered `Face` detection in live AI HUD mode); `camera_processor.py` adds 0.4s default inference cadence, 1-frame grace miss hysteresis, runtime `CameraWatchPolicy` (`demo_mode`: 12s watch / 10s absence / 15s cooldown vs standard 60s / 600s / 1800s), and `rearm_welcome()`; `camera_router.py` adds wakeup-event + early-exit watch sampling and `/owner-face/policy` + `/owner-face/rearm` endpoints; `Camera.tsx` renders smoothed semantic corner-bracket bounding boxes aligned to the `object-fit: contain` frame with Presentation Demo and Re-arm Welcome controls synced with `Home.tsx` (files: espet-backend/config.py, espet-backend/services/owner_face_service.py, espet-backend/services/camera_processor.py, espet-backend/api/camera_router.py, espet-backend/src/api.ts, espet-backend/src/views/Camera.tsx, espet-backend/src/views/Home.tsx, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).

- 2026-11-20 — Fixed Wi-Fi reboot AUTH_EXPIRE (2) / AUTH_FAIL (202) and premature BLE onboarding fallback: (1) Added clean Wi-Fi teardown and deauth in `wifi_onboard_ble.c`: explicitly calls `esp_wifi_disconnect()` and `esp_wifi_stop()` with settling delays before `esp_restart()` so AP router receives 802.11 Deauth frame and clears client association table before reboot. (2) Configured universal Wi-Fi STA compatibility in `wifi_manager.c`: disabled PMF (`pmf_cfg.capable = false`) to eliminate 802.11w SA query re-auth failures on home routers; relaxed authmode threshold to `WIFI_AUTH_WPA_PSK`; enabled `WIFI_ALL_CHANNEL_SCAN` and `WIFI_CONNECT_AP_BY_SIGNAL`; added masked credential debug logging; added explicit disconnect before reconnect in `on_reconnect_timer()`. (3) Backoff & Boot Timeout Alignment: capped `MIMI_WIFI_RETRY_MAX_MS` to 8000ms in `mimi_config.h` (23s total backoff) and increased `wifi_manager_wait_connected` timeout in `mimi.c` from 30s to 60s, ensuring all 5 retries execute without getting prematurely aborted by BLE onboarding fallback (files: main/onboard/wifi_onboard_ble.c, main/wifi/wifi_manager.c, main/mimi_config.h, main/mimi.c, .agent/SYSTEM_OVERVIEW.md).

- 2026-11-14 — Removed "Speaking..." placeholder on OLED: updated `voice_client.c` and `mimi.c` to remove the static "Speaking..." display text, now directly rendering the spoken response text on the SSD1306 OLED across lines 1 and 2 during audio playback (files: main/voice/voice_client.c, main/mimi.c, .agent/SYSTEM_OVERVIEW.md).

- 2026-11-12 — Disabled direct owner welcome bypass endpoint: `/api/camera/owner-face/test-welcome` now returns a disabled error and no longer sends TTS/OLED, preventing stale dashboard bundles from triggering Owner Detected without camera verification; frontend keeps only Test Detection (`/test-detect`) (files: espet-backend/api/camera_router.py, espet-backend/src/api.ts, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-12 — Changed Owner Profile test from bypass welcome to true detection test: new `/api/camera/owner-face/test-detect` temporarily starts camera sampling, waits for a fresh owner face match, and only then sends the welcome TTS/OLED action; Home button now says Test Detection and reports detected/action/offline outcomes (files: espet-backend/api/camera_router.py, espet-backend/src/api.ts, espet-backend/src/views/Home.tsx, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-12 — Added Owner Profile "Test Welcome" web button: new `/api/camera/owner-face/test-welcome` endpoint sends the same `tts_say` owner welcome frame to the ESP32 without waiting for a face match, letting the dashboard verify speaker + OLED `Owner Detected` / `Welcome Back` behavior manually (files: espet-backend/api/camera_router.py, espet-backend/src/api.ts, espet-backend/src/views/Home.tsx, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-12 — Fixed owner welcome trigger after consecutive face matches: preserved the initial absent/return state across the confirmation window so the second confirmed match can trigger TTS, and accepted `camera_stream_status` frames in the cloud router to avoid harmless unknown-frame errors during background camera watch (files: espet-backend/services/camera_processor.py, espet-backend/api/cloud_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-12 — Added explicit OLED lines for owner welcome TTS: firmware `tts_say` now accepts `display_title` / `display_body` and calls `voice_client_speak_with_display()` so the speaker can say the configured welcome text while OLED shows `Owner Detected` / `Welcome Back` instead of a hard-split sentence (files: main/voice/voice_client.h, main/voice/voice_client.c, main/channels/cloud_link/cloud_link.c, espet-backend/api/camera_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-12 — Added backend background owner watch so owner detection is no longer tied to an open Camera page: FastAPI lifespan starts/stops an owner-watch task that periodically opens a low-FPS camera stream for enrolled online devices, samples for a few seconds, and stops it when no dashboard viewer is active; Home Owner Profile shows the background watch cadence (files: espet-backend/api/camera_router.py, espet-backend/main.py, espet-backend/config.py, espet-backend/services/owner_face_service.py, espet-backend/src/api.ts, espet-backend/src/views/Home.tsx, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-12 — Added owner welcome TTS trigger: backend owner detection now maintains confirmed-match count, absence threshold, and cooldown (`camera_owner_welcome_*` settings) and sends `tts_say` over the device cloud WebSocket when the owner returns; firmware cloud link handles `tts_say` in a detached task using `voice_client_speak()` so the ESP32 speaker says the welcome line without blocking the WS event loop (files: espet-backend/services/camera_processor.py, espet-backend/api/camera_router.py, espet-backend/config.py, espet-backend/src/api.ts, main/channels/cloud_link/cloud_link.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-12 — Moved Owner Profile setup from Camera to Home and added owner photo preview: backend now stores the uploaded owner image beside the embedding and serves `/api/camera/owner-face/preview`; Home shows Owner Profile with preview, upload/remove controls, enrollment checklist item, and dependency status; Camera now only displays Owner Detected / Last Seen and links back to Owner Settings (files: espet-backend/services/owner_face_service.py, espet-backend/api/camera_router.py, espet-backend/src/api.ts, espet-backend/src/views/Home.tsx, espet-backend/src/views/Camera.tsx, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-12 — Added local owner face enrollment/detection for Camera: optional InsightFace + ONNXRuntime service stores per-device owner embeddings under `data/owner_faces/`, adds `/api/camera/owner-face` upload/status/delete endpoints, runs owner matching about once per second on live frames, and Camera page shows Owner Detected, Owner Enrolled/Not Set, similarity, and Last Seen time (files: espet-backend/services/owner_face_service.py, espet-backend/services/camera_processor.py, espet-backend/api/camera_router.py, espet-backend/config.py, espet-backend/requirements.txt, espet-backend/src/api.ts, espet-backend/src/views/Camera.tsx, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-12 — Hardened live camera stream against stuck frames: firmware stream task now drops failed sends and reconnects the camera WebSocket while streaming remains enabled; backend camera status reports `last_frame_age_ms` and the MJPEG generator nudges `camera_stream_start` if no new frame arrives for 3 s; dashboard marks streams as Stalled and auto-reloads the MJPEG URL while re-requesting stream start (files: main/tools/tool_camera.c, espet-backend/services/camera_processor.py, espet-backend/api/camera_router.py, espet-backend/src/api.ts, espet-backend/src/views/Camera.tsx, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-12 — Fixed firmware link failure when `CONFIG_BT_ENABLED` is disabled: `wifi_onboard_ble.c` now compiles BLE provisioning only when Bluetooth is enabled and otherwise falls back to SoftAP captive-portal onboarding, avoiding undefined `wifi_prov_scheme_ble` symbols (files: main/onboard/wifi_onboard_ble.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-12 — Implemented backend-relayed real-time camera streaming: firmware camera mutex now arbitrates still photos, video recording, and live stream capture; cloud link accepts `camera_stream_start/stop`; new FastAPI camera processor/router ingests binary JPEG frames on `/api/camera/ws/device`, serves MJPEG `/api/camera/stream`, snapshots, status, and manual stream/config endpoints; Camera dashboard now uses backend MJPEG with FPS and raw/CV controls; added synthetic backend smoke test script (files: main/mimi_config.h, main/tools/tool_camera.c, main/tools/tool_camera.h, main/channels/cloud_link/cloud_link.c, espet-backend/services/camera_processor.py, espet-backend/api/camera_router.py, espet-backend/config.py, espet-backend/main.py, espet-backend/src/api.ts, espet-backend/src/views/Camera.tsx, espet-backend/static/index.html, espet-backend/scripts/test_camera_stream.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-09 — OLED cold-boot readiness fix: added 100 ms power stabilization delay and 5-attempt retry loop (50 ms spacing) in display_status.c to accommodate SSD1306 power-on reset / charge pump ramp-up latency on USB cold plug (files: main/display/display_status.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — STT recognition accuracy & tolerance upgrade: upgraded backend Whisper default from 'base' (74M) to 'small' (244M); enabled beam search (beam_size=3, best_of=3) and context priming initial_prompt in voice_router.py to drastically improve accent and conversational tolerance; added +8 dB (2.5x) digital gain to capture_task in tool_audio.c so audio_record_test captures healthy RMS amplitudes instead of low-signal whisper noise (files: espet-backend/config.py, espet-backend/api/voice_router.py, main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Hybrid mode implementation (Plan C-Hybrid): offload Telegram long polling and credentials to FastAPI backend; persistent `/api/cloud/ws/device` WebSocket link; keyless LLM inference tunneling (`llm.request` / `llm.response`) via `cloud_link.c` and `llm_proxy.c`; runtime gateway settings persistence in `data/gateway_config.json` with dynamic poller restart; `/cloud` standalone configuration dashboard with live diagnostics; 10/10 automated host E2E tests verified (files: main/channels/cloud_link/cloud_link.c, main/channels/cloud_link/cloud_link.h, main/llm/llm_proxy.c, espet-backend/api/cloud_router.py, espet-backend/services/gateway_settings.py, espet-backend/static/cloud.html, espet-backend/tests/test_cloud_gateway.py, docs/HYBRID_MODE_PLAN.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-06 — Speaker-blur fix: `play_tone` (beeps) and
  `tool_audio_play_wav` (ack WAV) did NOT raise `s_speaker_busy`, so the
  mic feeder kept racing I2S TX during every beep/ack — the project's own
  field rule (concurrent mic reads corrupt TX) turned beeps and acks into
  noise ("blur sound"). Both players now gate the mic for the whole
  playback (idempotent with voice_client's outer session gate), so every
  speaker output parks the feeder by construction. Pin audit confirmed
  shared BCLK 38 / WS 39 full-duplex wiring is correct and conflict-free
  (files: main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-06 — Phantom camera-snap fix: saying "Hi ESP" auto-captured a photo
  to Telegram. Root cause: the wake-ack speaker burst (MAX98357A current
  spike) couples into GPIO 41 (camera button, weak internal pull-up) as
  edge pairs, and the white-button path had NO debounce — `DEBOUNCE_MS` and
  `s_last_snap_time` were declared but never used, so any LOW→HIGH pair
  < 600 ms apart counted as a short click. Added MIN_PRESS_MS 50 minimum
  pulse width (shorter pulses logged as "treated as noise") and a
  CLICK_LOCKOUT_MS 400 re-trigger lockout (files:
  main/tools/button_handler.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-06 — TTS-outage triage + self-heal: backend verified healthy
  end-to-end (TTS endpoint returns a 16 kHz WAV, mDNS advertises the current
  IP 192.168.0.179:8000, baked fallback IP matches, device keys match).
  Gap closed: mDNS discovery ran only once at boot (6 attempts) — a backend
  that was down at boot or moved IP afterwards left the device on a dead
  URL until reboot. Added `backend_discovery_invalidate()`; voice STT/TTS
  failure paths now drop the cached URL and re-discover in the background
  (files: main/sync/backend_discovery.c, main/sync/backend_discovery.h,
  main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-06 — Voice reliability fixes: (1) `ack_fetch()` leaked
  `s_speaker_busy` when `esp_http_client_init` failed → mic feeder parked
  forever, wake word deaf until reboot; session now released on all paths.
  (2) `voice_backend_url()` shared static buffer raced between the wake task
  (STT) and outbound task (speak) — now caller-owned buffers. (3) Command
  window: 5 s lead-in before the 1.6 s silence stop applies (was: 1.6 s from
  ack, cutting users off), speech RMS threshold 350→200 (soft trailing words
  no longer missed), no-speech capture skips the STT round-trip. (4) WakeNet
  partial-frame carry-over: a partially filled 512-sample model frame is no
  longer discarded on the next loop pass. (5) STT requests now send
  `X-Audio-Rate`; backend resamples if it differs from 16 kHz (was: silent
  assumption). (6) Feeder ring-full comment corrected (drops newest, not
  oldest) (files: main/voice/voice_client.c, main/tools/tool_audio.c,
  espet-backend/api/voice_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-06 — TTS language fix: default edge-tts voice switched from Cantonese
  zh-HK-HiuMaanNeural to Mandarin zh-CN-XiaoxiaoNeural (files:
  espet-backend/config.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-05 — OLED diagnostic: I2C + panel ACK verified via boot capture
  (display init OK, no assert) but panel stays black. Added boot self-test in
  display_hw_init: full-screen fill for 0.8 s — visible flash proves panel
  electrically OK (then software rendering issue); black means panel
  power/charge-pump fault (files: main/display/display_status.c,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-10-06 — OLED hunt hardened after field false-positive (flaky ACK on
  strap GPIO 0 / addr 0x3D locked the hunt onto bogus pins): require two
  consecutive ACKs, un-lock and re-hunt if init/refresh NACKs, and only
  delete the I2C driver when actually installed. Panel confirmed dead on all
  169 pin combos — module replacement pending (files:
  main/display/display_status.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-05 — Re-added SSD1306 as the text status display: display_status.c
  now drives the panel directly (I2C0 GPIO 2/1, two 16px text lines, no eye
  animation task) and re-registered the oled_print tool ({"text": "..."}).
  Warning: ssd1306 component asserts on runtime I2C failure — keep panel
  connected (files: main/display/display_status.c, main/tools/tool_registry.c,
  main/idf_component.yml, main/CMakeLists.txt, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-05 — Added main/display/display_status.{c,h}: display-agnostic
  two-line status module (serial-console output as placeholder; swap
  display_status_output() for the real driver when new display hardware is
  chosen). Wired into actions: boot Starting/Ready-idle, msg received,
  Thinking/Replying/LLM error (agent_loop), Tool:/Done:/Tool failed
  (tool_registry), Listening/Speaking/Voice err + idle restore (voice_client),
  WiFi FAILED (wifi_manager), Backend not found (backend_discovery)
  (files: main/display/display_status.{c,h}, main/mimi.c, main/agent/agent_loop.c,
  main/tools/tool_registry.c, main/voice/voice_client.c, main/wifi/wifi_manager.c,
  main/sync/backend_discovery.c, main/CMakeLists.txt, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-05 — Removed all SSD1306 OLED display code (crashing on i2c alloc
  assert in ssd1306 component): deleted tool_oled.{c,h}, dropped oled_print tool
  registration, oled_display_status calls, espressif/ssd1306 dependency, OLED
  prompt lines, and boot animation start. Display to be replaced later;
  GPIO 1/2 (I2C0) freed (files: main/tools/tool_oled.{c,h}, main/mimi.c,
  main/tools/tool_registry.c, main/agent/agent_loop.c, main/agent/context_builder.c,
  main/CMakeLists.txt, main/idf_component.yml, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-05 — (rev 2) mDNS A-record lookup fixed to bare hostname; discovery
  deferred to post-boot to avoid internal-RAM starvation crash.
- 2026-10-05 — Backend IP is no longer hardcoded at build time: backend
  advertises `_espet._tcp.local.` via python-zeroconf (new dependency) and the
  firmware resolves it at runtime with espressif/mdns (new managed component);
  compile-time `BACKEND_IP` remains the fallback. Fixes TTS/STT/config-sync
  breakage after router/IP changes (files: main/sync/backend_discovery.{c,h},
  main/sync/config_sync.c, main/voice/voice_client.c, main/tools/tool_registry.c,
  main/mimi.c, main/CMakeLists.txt, main/idf_component.yml,
  espet-backend/main.py, espet-backend/requirements.txt, package.json,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Feeder 8 KB .bss stack overflowed (field: StoreProhibited in
  uxListRemove via vTaskDelay from mic_feeder_task; kernel list corruption also took Telegram
  down). i2s_channel_read's TLS/queue call chain is deeper than budgeted. Feeder stack now
  12 KB in PSRAM via heap_caps_malloc + xTaskCreateStatic (no internal-RAM cost, no runtime
  fragmentation) (files: main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — mic_feed task creation failed in the field (same fragmented-internal-heap
  failure as voice_wake: "mic feeder failed to start: ESP_FAIL"). Feeder now uses
  `xTaskCreateStatic` with an 8 KB static .bss stack — no runtime allocation at all
  (files: main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Two ring-rollout bugs fixed via debug instrumentation: (1) voice_task's
  read buffer was WAKE_CHUNK_SAMPLES (480) but WakeNet consumes 512 — ring_read overflowed
  up to 32 samples past the PSRAM task stack, corrupting the debug counters (insane values,
  5 s report firing every 20 ms); buffer now 512. (2) mic_feed spin at prio 7 starved IDLE1
  (WDT every 5 s) because continuous DMA means i2s_channel_read returns instantly — added
  vTaskDelay(1) per 32 ms consumed (3x realtime pace, 4 s ring absorbs jitter) (files:
  main/voice/voice_client.c, main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Ring-buffer integration actually landed this time: the previous session's
  edit script died on an assert before writing voice_client.c, so the field build still read
  I2S directly (frames=2/5s persisted, plus a latent bug — 64000-sample ring is not a power
  of two, `& MASK` wrapped wrongly; ring resized to 65536). voice_wake now truly consumes
  `tool_audio_ring_read`, feeder starts with voice_client_start (files:
  main/tools/tool_audio.c, main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Wake-word audio starvation fixed with RX ring buffer: debug stats proved the
  mic path fine (peak_rms 11360) but WakeNet starved (frames=5/5s, paused/empty=850) — I2S DMA
  holds only ~128 ms (4×512-frame descriptors) and the prio-3 wake task loses the CPU to
  prio-5 network tasks, so DMA overruns between reads. New architecture: high-priority (7,
  core 1) `mic_feed` task shovels DMA → 4 s PSRAM ring (`tool_audio_rx_stream_start/
  ring_read/ring_available` in tool_audio); voice_wake now reads the ring at its own pace.
  Feeder started/stopped with the voice client (files: main/tools/tool_audio.{c,h},
  main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Wake-listen debug instrumentation (field: "Hi ESP" not triggering): voice_task
  now prints a rate-limited 5 s report — frames fed to WakeNet, avg/peak RMS, loud-frame count,
  paused/empty iterations — plus live `voice-level audio rms=N` lines when speech-level audio
  appears, an explicit NO-AUDIO-FRAMES warning if the mic stream is dead, and the model's
  det_threshold in the boot line. Diagnosis keys: frames=0 → RX plumbing; low peak → mic
  level/position; frames OK + no DETECTED → threshold/pronunciation (files:
  main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-10 — `audio_spktest` 4-stage speaker diagnostic added (tool_registry registered):
  1) 440 Hz full-volume tone (amp/wiring/power), 2) locally generated 1 kHz WAV through
  play_wav (no network), 3) 1 kHz volume ramp 1.0/0.4/0.15 (TTS speech sits at ~-24 dBFS —
  quieter than all steps; a faint-ramp result points at speaker sensitivity, fix is a
  playback gain), 4) full server-TTS pipeline via voice_client_speak. Verdict routing in
  serial log + JSON. Context: TTS was audible once, then went silent across firmware
  iterations; log shows successful downloads/plays, so the bisection splits hw vs
  parser vs pipeline (files: main/tools/tool_audio.{c,h}, main/tools/tool_registry.c,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Speaker-session gate fixes TTS "noise burst": field test (tone beeped OK,
  "ESPeting..." came out as static) proved the amp/mic wiring fine and isolated the fault to
  the feeder racing the TTS path — parking only during playback left the HTTP download phase
  (and its TLS/crypto CPU load) corrupting TX. New `tool_audio_speaker_session_begin/end`
  gates: RX feeder parks for download + playback + ack-cache windows. Hardware bisection
  recipe for future: `tool_exec audio_play_tone` (local sine, no server) separates amp
  issues from pipeline issues (files: main/tools/tool_audio.{c,h}, main/voice/voice_client.c,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — `npm run dev:mac` now starts the backend with hot reload
  (`uvicorn main:app --reload --host 0.0.0.0 --port 8000` — same as dev:win; python main.py
  had no auto-reload so voice_router edits needed a manual restart). Note: backend must be
  running for TTS/STT; device-side playback issues after the ring rework are being bisected
  with `tool_exec audio_play_tone` (local sine, no server) to split hardware vs software
  (files: espet-backend/package.json, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Three root causes fixed from probe data (`zero_reads=0, ring_written=870k`,
  but WakeNet saw rms=0): (1) THE no-detection bug — the ring refactor read into `chunk`
  while detect() consumes `s_wn_buf`: the model was fed calloc'd zeros; ring now reads
  straight into s_wn_buf. (2) Feeder harvested only ~25% of DMA frames (256-frame clamp on
  descriptor-granular reads) — buffer now 4096 frames (16 KB static), 200 ms read timeout,
  full harvest. (3) rx_read rewrote to consume the ring in BOTH modes — the feeder is the
  sole DMA owner (dual consumers raced: each got half). Added tool_audio_ring_flush(),
  called after busy-pause and on capture_arm so stale audio never enters a capture; mic_feed
  parks during playback (s_playing) to stop TTS stutter. Note: voice output was functionally
  intact — perceived slowness was TLS timeouts (RSSI -76) + feeder/playback race, both now
  addressed (files: main/tools/tool_audio.{c,h}, main/voice/voice_client.c,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Zero-audio probe for wake path: field showed ring feeding exact-zero frames
  to WakeNet (rms=0) while voice output stuttered. Added DMA->ring health counters
  (`s_feeder_reads/s_feeder_zeros/s_ring_written`, non-static, extern in voice_client) and a
  `[debug] feeder: ... frame[0..3]=` raw-sample dump in the 5 s listen report — pinpoints
  whether zeros originate at I2S DMA, the ring, or the slot extraction (files:
  main/tools/tool_audio.c, main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Long-reply voice truncation fixed: 2nd voice reply (194-char Chinese text →
  262 KB WAV) exceeded the 256 KB TTS download buffer (field: `TTS FAILED ... oom=1` → error
  beep, no speech). TTS RX buffer raised to 2 MB (PSRAM), and `sanitize_tts_text()` now caps
  spoken text at 800 chars (+"…") ≈ 1.1 MB WAV / ~35 s speech — bounded under the buffer
  (files: main/voice/voice_client.c, espet-backend/api/voice_router.py,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Telegram replies now spoken + "ringtone" playback diagnostics: every final
  Telegram text reply is also TTS-spoken (dispatcher telegram branch calls
  `voice_client_speak`). Backend gained `sanitize_tts_text()` (strips emoji/pictographs that
  garble edge-tts). `tool_audio_play_wav` logs the WAV header fields + first data bytes to
  diagnose wrong-audio playback from the serial log. Field-verified backend WAVs for the exact
  failing reply are healthy 16 kHz/mono speech (4.3 s, RMS 2177) — device-side playback was
  the suspect (files: main/mimi.c, main/tools/tool_audio.c,
  espet-backend/api/voice_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — TLS AES alloc failure fixed: intermittent "esp-aes: Failed to allocate memory"
  killed LLM calls ("Sorry, I encountered an error") — the HW AES accelerator's on-demand
  internal-RAM DMA buffers fail under post-esp-sr memory pressure. Switched TLS to software
  AES (CONFIG_MBEDTLS_HARDWARE_AES=n); payloads are small, perf impact negligible. Note:
  wake-starvation watchdog errors from the previous fix are gone in field logs; WakeNet
  model lives in flash/model partition via mmap, PSRAM holds buffers — the binding resource
  is internal DIRAM only (files: sdkconfig.defaults.esp32s3, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Wake listener CPU starvation fixed: voice_wake at prio 5 ran the
  read→detect loop flat out (continuous I2S data) and starved IDLE0 — task watchdog fired
  every 5 s, Telegram TLS handshakes failed (esp-aes alloc errors → agent "Sorry, I
  encountered an error"). Lowered to prio 3 and added vTaskDelay(1) per detect frame;
  consumption (32 ms audio per ~10 ms tick) still outpaces the mic. Requires reflash
  (files: main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Voice task stack moved to PSRAM: the 16 KB internal stack kept failing to
  allocate after WiFi/TLS/telegram fragment internal RAM (field log: "failed to create voice
  task" twice, plus esp-aes alloc failures). `voice_client_start()` now uses
  `xTaskCreateStatic` with a 12 KB PSRAM stack
  (new `CONFIG_SPIRAM_ALLOW_STACK_EXTERNAL_MEMORY=y`) and a 6 KB internal-stack dynamic
  fallback (files: main/voice/voice_client.c, sdkconfig.defaults.esp32s3,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Wake-word bring-up fixes from first field flash: (1) voice task stack 16→8 KB
  (16 KB xTaskCreate failed on fragmented internal RAM — the listener never ran); (2)
  `tool_audio_rx_read` gained a LISTEN mode (unarmed reads return live audio to the wake task;
  previously it returned nothing unless a capture was armed, so WakeNet was never fed);
  (3) voice replies now mirror to the last Telegram chat (`telegram_send_to_last_chat`) AND
  are spoken — including the "ESPeting..." working status (files: main/voice/voice_client.c,
  main/tools/tool_audio.c, main/mimi.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Hands-free wake word (Option B, esp-sr WakeNet): GPIO 41 reassigned to the
  camera button (short = snapshot to Telegram, hold ≥600 ms = video; previous white-button
  logic, PTT retired — `MIMI_GPIO_BTN_CAM`, `MIMI_GPIO_BTN_PTT=-1`). Voice is now voice-first:
  `voice_client_start()` loads the WN9 "hiesp" model (`CONFIG_SR_WN_WN9_HIESP`) from a new
  2 MB `model` partition, the `voice_wake` task streams the mic into WakeNet via a new
  exclusive capture API (`tool_audio_capture_arm/rx_read/disarm` replacing the PTT API),
  and on detection plays a "Yes?" ack (TTS WAV pre-cached at boot, beep fallback) then opens
  a command window (1.6 s silence / 10 s cap) feeding the existing transcribe→agent→speak
  pipeline. Listener pauses while the speaker plays (echo control). partitions.csv: apps
  2→3 MB (esp-sr/esp-dl grew the image ~324 KB), spiffs 11.8→7.8 MB (agent files use ~8 KB).
  idf_component.yml: +espressif/esp-sr ^2.0.0. voice_client_on_ptt_stop kept for manual
  triggering only (files: partitions.csv, sdkconfig.defaults.esp32s3, main/idf_component.yml,
  main/mimi_config.h, main/tools/button_handler.{c,h}, main/tools/tool_audio.{c,h},
  main/voice/voice_client.{c,h}, main/mimi.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Voice pipeline end-to-end (STT + TTS): new backend
  `api/voice_router.py` — `POST /api/voice/transcribe` (raw 16 kHz mono PCM →
  faster-whisper local, VAD filter, thread-offloaded; returns `{"text"}`) and
  `POST /api/voice/tts` (`{"text"}` → edge-tts neural voice (default zh-HK-HiuMaanNeural,
  CJK/env configurable) → ffmpeg → 16 kHz mono 16-bit WAV); settings `voice_stt_model`,
  `voice_language`, `voice_tts_voice` in config.py; deps faster-whisper/edge-tts/numpy in
  requirements.txt; endpoints live-verified (STT round-trip exact, 401 on bad key).
  Firmware: `tool_audio_play_wav()` (RIFF chunk-walk parser, slot-duplicated TX streaming)
  + `tool_audio_beep()` in tool_audio; new `voice/voice_client.c` (PSRAM HTTP client:
  PTT release → beep → POST PCM → transcript → inbound bus as system:"voice" message →
  agent reply → outbound dispatcher calls `voice_client_speak()` → TTS fetch → WAV playback);
  wired in mimi.c (PTT release hook, system-channel speak) + CMake SRCS; removed
  `audio_mictest` diagnostic tool. Known limits: re-pressing PTT during a pipeline run can
  overwrite the PCM buffer mid-upload; voice flow requires the backend reachable (files:
  espet-backend/api/voice_router.py, espet-backend/main.py, espet-backend/config.py,
  espet-backend/requirements.txt, main/tools/tool_audio.c, main/tools/tool_audio.h,
  main/voice/voice_client.c, main/voice/voice_client.h, main/mimi.c, main/CMakeLists.txt,
  main/tools/tool_registry.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Added `audio_mictest` mic quality diagnostic (quiet 3 s baseline vs 3 s speak
  window, differential RMS verdict) with capture-health checks for the field-observed noise issue:
  stuck-sample ratio (0xFFFF wiring signature — L/R not grounded / SD marginal), clipping in the
  quiet window, and DC offset; verdict states STT-readiness. Registered in tool_registry (files:
  main/tools/tool_audio.c, main/tools/tool_audio.h, main/tools/tool_registry.c,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Speaker bring-up confirmed working in the field (fault was DIN wiring on GPIO 21).
  Removed the bring-up test tools `audio_selftest` and `audio_maxtest` (plus Goertzel/pad-probe/
  loopback helpers and selftest constants) from tool_audio; kept the production surface:
  full-duplex I2S init, `audio_play_tone` (freq/duration/volume), `audio_record_test`, green-button
  PTT capture (files: main/tools/tool_audio.c, main/tools/tool_audio.h, main/tools/tool_registry.c,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Added `audio_maxtest` deep MAX98357A diagnostic tool (amp has no readback, so it
  tests 3 layers): (1) GPIO pad-toggle probes on BCLK/WS (static = driver/wire fault) and DIN at
  idle-vs-live (static live = DIN wire on wrong pin, e.g. old GPIO 2), (2) three full-volume
  listen tones (440/1k/2k Hz), (3) Goertzel narrowband 1 kHz loopback — compares the mic's 1 kHz
  bin at baseline vs during the tone (ratio ≥3×), which detects the speaker even through the
  ~7000-RMS mic noise floor where the RMS loopback fails. Registered in tool_registry (files:
  main/tools/tool_audio.c, main/tools/tool_audio.h, main/tools/tool_registry.c,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Audio selftest hardening: field test showed LOOPBACK false-pass (mic ambient
  floor RMS ~11000 dwarfed the fixed 500 threshold). Reworked part 3 as a differential test —
  800 ms silent baseline vs 2 s full-volume 1 kHz tone; pass requires tone RMS > 2× baseline
  AND > +500 delta. Failure path now prints a MAX98357A-specific checklist (SD/SD_MODE pin
  shutdown, DIN pin-move from old GPIO 2, VIN 5V, speaker terminals) (files:
  main/tools/tool_audio.c, main/tools/tool_audio.h, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Audio bring-up: rewrote `tool_audio.c` from RX-only mic stub into full-duplex
  I2S (TX+RX pair on I2S_NUM_0 sharing BCLK 38/WS 39, both channels enabled from init with
  `auto_clear` silence). Implemented MAX98357A speaker playback (`audio_play_tone` with
  freq/duration/volume params), added `audio_selftest` tool (3-part: 3 s mic RMS verdict +
  440/880 Hz audible tones + 2 s acoustic loopback where the mic must hear the 1 kHz speaker
  tone — proves the whole output chain), registered in tool_registry (files:
  main/tools/tool_audio.c, main/tools/tool_audio.h, main/tools/tool_registry.c,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Reduced Telegram poll timeout from 30s to 5s (MIMI_TG_POLL_TIMEOUT_S), ensured empty secrets take precedence over NVS proxy to avoid phantom proxy deadlocks, and enabled comprehensive Telegram/proxy diagnostics logging (files: main/mimi_config.h, main/proxy/http_proxy.c, main/channels/telegram/telegram_bot.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Fixed Telegram bot getUpdates response truncation and memory starvation: moved HTTP response buffers to PSRAM (heap_caps_calloc/heap_caps_realloc), expanded esp_http_client RX/TX buffer sizes to 4096 bytes, added limit=5 query parameter to getUpdates to page messages safely, and flushed stale 15-message Telegram backlog (files: main/channels/telegram/telegram_bot.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-08 — Configured cloud LLM endpoint for agnes-2.5-flash (https://apihub.agnes-ai.com/v1/chat/completions) via MIMI_SECRET_OPENAI_URL, disabled Wi-Fi modem sleep (esp_wifi_set_ps(WIFI_PS_NONE)) in wifi_manager and wifi_onboard to eliminate BEACON_TIMEOUT disconnections, and added Wi-Fi connection check to telegram_poll_task (files: main/mimi_secrets.h, main/mimi_config.h, main/wifi/wifi_manager.c, main/onboard/wifi_onboard.c, main/channels/telegram/telegram_bot.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-08 — Updated hardware pin assignments to new physical wiring: OLED SCL/SDA -> GPIO 2/1, Green Button -> GPIO 41, White LED -> GPIO 42, Audio BCLK/WS -> GPIO 38/39, Amp DIN -> GPIO 21, Mic SD -> GPIO 40, White Button unassigned (files: main/mimi_config.h, main/tools/tool_oled.c, main/tools/button_handler.h, main/tools/button_handler.c, main/tools/tool_audio.c, main/agent/context_builder.c, main/tools/tool_registry.c, spiffs_data/config/SOUL.md, spiffs_data/skills/gpio-control.md, espet-backend/config_store.py, .agent/ESPET_PINS.MD, AGENTS.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — **Frontend redesign (this session, frontend-only):** replaced the
  vanilla `app.js`/`style.css`/anime.js dashboard with a **React 19 + antd 6 +
  @lobehub/ui** SPA in `espet-backend/src/` (esbuild → `static/vendor/app/`,
  code-split, committed, cache-busted). New glass **top nav** (desktop) /
  **bottom dock** (<820px), animated gradient orbs, dark theme. All 10 views
  ported incl. a new **Chat** view (direct browser→ESP32 WS gateway :18789,
  localStorage transcript) and **Home** onboarding checklist + lobe-charts.
  Personality/Memory use lobe-editor; Skills use exact-byte source + preview.
  **No backend/firmware code changed** — same endpoints. Fixes: used antd-style
  ThemeProvider (lobe-ui's throws), gated editor onChange to stop false-dirty.
  Rewrote `.agent/ESPET_PINS.MD` to the NEW pin map (OLED 2/1, green btn 41,
  LED 42, I2S 38/39, mic 40, speaker 21; white button removed). Deferred
  backend/firmware work (SQLite, metrics endpoint, chat relay, firmware pin remap)
  to `.agent/NEXT_PLAN_BACKEND.MD`. Verified all views + mobile + dirty-guard via
  Playwright, 0 console errors (files: espet-backend/src/**, espet-backend/
  static/index.html, espet-backend/package.json, tools/build-app.mjs,
  tsconfig.json, .agent/ESPET_PINS.MD, .agent/NEXT_PLAN_BACKEND.MD,
  .agent/SYSTEM_OVERVIEW.md; deleted static/app.js, static/style.css,
  static/vendor/anime.iife.min.js).

- 2026-09-10 — **Dim-blue accent family + control height:** global
  `controlHeight: 40` (inputs/selects now match the 40px buttons — fixes the
  misaligned `http://` addon vs Save in Camera/Device rows); checked `Switch`
  gets the dim-blue gradient (global CSS), selected `Segmented` items and
  solid `Radio.Button` (Schedule modal Trigger) get
  `rgba(147,197,253,0.22)`/`#dbeafe` component tokens (was grey bg + white
  text), `::selection` dim blue. DESIGN.MD §1/§2/§4/§6 updated (files:
  espet-backend/src/theme.tsx, src/global.css, DESIGN.MD,
  .agent/SYSTEM_OVERVIEW.md).

- 2026-09-10 — Top nav pill now fits its content and centers itself
  (`width: fit-content` + `margin-inline: auto` on the fixed bar; nav flex
  `none`) — no more dead space on the right since the status chips moved to
  the bottom-right dock; UnsavedChip still widens it transiently. DESIGN.MD §4
  updated (files: espet-backend/src/components/GlassNav.tsx, DESIGN.MD).

- 2026-09-10 — **Status/design polish pass (frontend-only):** (1) semantic
  status colors — `colorSuccess/colorError/colorWarning` now dimmed mint
  `#8fd9ae` / red `#eda7a7` / yellow `#e6cf94` (general stays glass neutral);
  new `StatusChip` + `SectionDirtyChip` primitives in StatusChips.tsx, `ui.tsx`
  Badge tones remapped to `default/success/warning/danger`, toasts gained an
  `"info"` kind, all status text Title Case. (2) Chat header avatar → brand
  logo (white-on-light invisible bot icon fixed; dark icon color on transcript
  avatars). (3) Schedule modal switch labels spaced. (4) Modal-open scroll
  jump fixed — viewport scroll moved to `html` (`overflow-y: auto`,
  `#root min-height: 100%`) so antd's body scroll-lock can't reset it. (5)
  "Unsaved Changes" moved from nav to the edited container's card header
  (soul/profile/memory/device). (6) Markdown editing unified on `SourceField`
  (Edit|Preview tabs + label prop + `canonical()`); `MarkdownField.tsx`
  deleted. DESIGN.MD §1/§2/§3/§4/§6 rewritten (files: espet-backend/src/
  theme.tsx, store.tsx, ui.tsx, global.css, components/StatusChips.tsx,
  components/GlassNav.tsx, components/SourceField.tsx, deleted components/
  MarkdownField.tsx, views/{Chat,Camera,Home,Agent,Device,Schedule,Skills,
  Personality,Memory,Profile}.tsx, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-10 — Palette fully de-blued: the slate text ramp (blue-tinted
  grays) replaced with pure neutral grays across all of src (text #f5f5f5 /
  #a3a3a3 / #737373, bg #050505, orbs/scrollbars/Chart palette neutralized);
  Agent's "manual overrides active" antd `Tag color="blue"` → neutral; boot
  splash glow + theme-color switched blue/emerald → white; footer stripped to
  plain text (no border/background). DESIGN.MD token tables updated to match
  (files: espet-backend/src/**, static/index.html, DESIGN.MD).
- 2026-09-10 — Design standardization: **DESIGN.MD rewritten** as the single
  source of truth for the monochrome token system (canvas/glass/text ramp/
  brightness-based tones/dim-blue primary/typography/layout/motion/component
  rules) with a new mandatory **Design Token Rule in AGENTS.md** (every frontend
  UI change must follow + update DESIGN.MD); persistent status chips (config
  version, backend health) moved from the nav's right side into a fixed
  **bottom-right StatusDock** (desktop only; mobile keeps the compact row in
  the top pill; UnsavedChip pulse stays in the nav); footer redesigned to
  neutral monochrome (hairline top border, slate/gray text — was the last
  blue-tinted #475569 element) (files: DESIGN.MD, AGENTS.md,
  espet-backend/src/components/StatusChips.tsx, GlassNav.tsx, src/App.tsx,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-09-09 — Monochrome redesign + Camera page: whole system switched to
  black + white (canvas #050507, white floating orbs, dimmed-white glass
  overlays, brightness-based tones; primary buttons = the only accent, very dim
  light blue; antd tokens + charts + nav/rail/chips/bubbles all desaturated);
  fonts — Outfit for all rendered content incl. markdown previews, JetBrains
  Mono only for raw markdown sources + technical values (dropped
  `.espet-md-mono`/`.espet-editor-surface` rules); new **Camera** view polling
  `http://<device>:18789/camera.jpg` with rate Segmented, Snapshot, LIVE tag,
  shared device address, graceful offline state (firmware route = NEXT_PLAN
  §6); camera icon added (files: espet-backend/src/global.css, theme.tsx,
  ui.tsx, components/GlassNav.tsx, SectionRail.tsx, StatusChips.tsx,
  MarkdownField.tsx, SourceField.tsx, views/Camera.tsx, Home.tsx, Chat.tsx,
  Agent.tsx, Skills.tsx, routes.ts, App.tsx, components/Icon.tsx,
  .agent/NEXT_PLAN_BACKEND.MD).
- 2026-09-09 — Assistant/System nav rework: dropdowns and mobile bottom-sheets
  removed; Assistant is one scroll page (Personality → Profile → Memory →
  Schedule → Skills) and System another (Device → Tools), reusing the existing
  view components unchanged. New `SectionRail` — right-side glass bubbles on a
  vertical blue→mint line with scroll-spy active state (label pills on desktop,
  icon-only circles <820px), tap-to-scroll + `#assistant/<section>` deep links,
  bare `#memory`-style hashes alias to page+section. Fixed a latent bug found
  along the way: `html,body { overflow-x: hidden }` made body a scroll
  container so `window.scrollY` never moved (nav scroll-shrink and the rail
  spy were dead); switched to `overflow-x: clip`. Routes gained
  `parseRoute({view,section})`; App holds `{view, section}` state (files:
  espet-backend/src/routes.ts, components/SectionRail.tsx,
  views/AssistantPage.tsx, views/SystemPage.tsx, components/GlassNav.tsx,
  src/App.tsx, src/global.css, src/views/Home.tsx).
- 2026-09-09 — Design follow-up pass: bigger brand logo (46 px nav / 128 px
  boot splash); fixed Assistant/System dropdowns (NavItem now forwards antd
  Dropdown trigger props to the DOM node); roomier status chips + antd Button
  tokens (paddingInline 18, controlHeight 40); **Edit mode now shows raw
  markdown source** in a mono textarea everywhere (Lexical WYSIWYG dropped from
  MarkdownField — `@lobehub/editor` no longer imported, bundle 16.0→15.5 MB);
  **all UI wording renamed MimiClaw → ESPET** (views, routes, DEFAULT_SOUL,
  EMPTY_MEMORY, config_store defaults, seeded data/config.json, spiffs_data
  SOUL/MEMORY/skill-creator) with MimiClaw kept only as the shell footer credit
  "powered by MimiClaw" (files: espet-backend/src/components/GlassNav.tsx,
  MarkdownField.tsx, StatusChips.tsx, src/global.css, src/theme.tsx,
  src/App.tsx, src/views/*.tsx, src/routes.ts, static/index.html,
  espet-backend/config_store.py, spiffs_data/config/SOUL.md,
  spiffs_data/memory/MEMORY.md, spiffs_data/skills/skill-creator.md).
- 2026-09-09 — Dashboard design pass: brand logo (`static/brand/espet_logo.jpg`
  from the FYP brand folder) in nav/boot splash/favicon; gradient orbs now float
  full-viewport (4 orbs, multi-waypoint keyframes); primary buttons painted with
  the blue→mint brand gradient; nav status chips use antd `Badge status` dots
  (processing pulse = unsaved); all .md surfaces render in JetBrains Mono
  (`fontFamilyCode` + `.espet-md-mono`); every markdown input gained View/Edit
  modes (Personality/Memory Segmented toggle, Skills Edit/Preview tabs, Profile
  Fields/Markdown tabs with two-way conversion); top nav became a floating glass
  pill with `motion` spring entrance, scroll shrink, and layoutId magic-move
  active pill (files: espet-backend/src/components/GlassNav.tsx,
  StatusChips.tsx, MarkdownField.tsx, SourceField.tsx, GradientBackground.tsx,
  src/global.css, src/theme.tsx, src/views/Profile.tsx, src/views/Chat.tsx,
  static/index.html, static/brand/espet_logo.jpg).
- 2026-09-08 — Added skills management end-to-end: web CRUD (`/api/ui/skills`
  + Skills dashboard view with editor modal), device sync (`GET /api/skills/sync`
  pulled only when `versions.skills` advances; filename-based ownership in
  `sync_state.json` protects agent-created and flashed skills), backend seeds
  the 4 default skills, skills prompt buffer 2048→3072 bytes. Also added
  `.agent/HERMAN_ROADMAP.MD` (proactive-half gap analysis + prioritized
  roadmap) (files: espet-backend/config_store.py, espet-backend/api/config_router.py,
  main/sync/config_sync.c, main/agent/context_builder.c,
  espet-backend/static/app.js, espet-backend/static/index.html,
  .agent/HERMAN_ROADMAP.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-07 — Added `npm run dev:win` / `npm run dev:mac` launch scripts to
  `espet-backend/package.json` (Windows: venv python + uvicorn --reload :8000;
  macOS: source venv/bin/activate + python main.py); run from `espet-backend/`
  (files: espet-backend/package.json, .agent/SYSTEM_OVERVIEW.md).
- 2026-09-07 — Dashboard layout fix: `.main` now centers horizontally next to the
  sidebar (`margin-inline: auto`; was flush-left leaving dead space) and cache
  version bumped to style.css?v=8. Added DESIGN.MD documenting the dashboard
  design system (tokens, components, layout, motion, a11y) (files:
  espet-backend/static/style.css, espet-backend/static/index.html, DESIGN.MD).
- 2026-09-07 — Added session memory rule: every feature/new implementation must
  auto-update this file in the same change (log entry + touched sections);
  rule added to AGENTS.md (files: AGENTS.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-07 — Phantom camera-snap hardening: the 2026-10-06 pulse-width fix
  was still insufficient — saying "Hi ESP" snapped a photo because the coupled
  pulse outlasts MIN_PRESS_MS 50. Camera button (GPIO 41) press acceptance now
  also requires (a) speaker not busy (`tool_audio_is_busy()`), (b) at least
  200 ms after playback ends (AUDIO_GLITCH_COOLDOWN_MS — the coupled pulse can
  outlast the burst), and (c) the live pin still LOW when button_task runs
  (transient rejection). MIN_PRESS_MS raised 50 → 80 ms (files:
  main/tools/button_handler.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-07 — Real video capture for the camera button: long-press previously
  ran a mock task that captured frames and dropped them (nothing was ever sent
  to Telegram). `tool_camera.c` now records JPEG frames into a 4 MB PSRAM
  store at ~10 fps (300-frame / 4 MB auto-stop), assembles an in-place MJPEG
  AVI container (constant 224-byte header written last, idx1 appended after
  the last chunk — no copies), and returns it via
  `tool_camera_video_stop_and_get()` / `tool_camera_video_release()`. New
  `telegram_send_video[_to_last_chat]()` uploads via sendVideo multipart
  (video/avi, supports_streaming, 60 s timeout, 4 KB chunked writes). mimi.c
  long-press release path: stop → assemble → send → release (files:
  main/tools/tool_camera.c, main/tools/tool_camera.h,
  main/channels/telegram/telegram_bot.c, main/channels/telegram/telegram_bot.h,
  main/mimi.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-07 — Video task creation fix: first field test showed
  "Failed to create video task" — the internal heap is too fragmented after
  WiFi/TLS/Telegram come up to hand out a contiguous 4 KB task stack (same
  root cause as the mDNS task start failure). video_task now uses a
  PSRAM-allocated stack via xTaskCreateStatic (3 KB internal-stack
  xTaskCreate fallback), matching the voice_task pattern (files:
  main/tools/tool_camera.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-07 — Video send fixes: (1) PSRAM leak — tool_camera_video_stop_and_get
  transferred the 4.1 MB AVI store by nulling its internal pointer, so
  tool_camera_video_release() freed nothing; ownership now stays inside
  tool_camera (release() frees the store, start() refuses to run while an
  unreleased capture exists). (2) "no active Telegram chat ID yet" skip on the
  first button press after a reboot — s_last_chat_id is now persisted to NVS
  (tg_config/last_chat, written only on change) and restored at bot init.
  (3) photo/video to_last_chat wrappers return ESP_ERR_INVALID_STATE instead
  of fake ESP_OK on skip; mimi.c logs a clear hint (files:
  main/tools/tool_camera.c, main/channels/telegram/telegram_bot.c, main/mimi.c,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-10-07 — OLED hunt removal + public DNS fallback: the display driver
  hunted 25 SCL×SDA pin pairs on EVERY display update (25-pair I2C scan per
  status change) and its candidate list included GPIO 41 (camera button) and
  42 (LED) — pulsing them caused phantom button edges and ~1 s stalls.
  display_status.c now probes only the authoritative pins from
  .agent/ESPET_PINS.MD (SCL=2, SDA=1) once; on NACK (panel dead/unwired) the
  display is disabled until reboot with a single clear error, and 5
  consecutive refresh failures disable it too. wifi_manager.c sets public DNS
  fallbacks (8.8.8.8, 1.1.1.1) on the STA netif at GOT_IP — when the
  DHCP-provided router DNS is unresponsive, lwIP retries these instead of
  failing all TLS connects (field-observed outage windows) (files:
  main/display/display_status.c, main/wifi/wifi_manager.c,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-10-07 — Outbound Telegram retry: during network outage windows the
  outbound dispatcher dropped replies after a single failed send (field log:
  a fully-processed reply was lost). Telegram sends in the outbound task now
  retry 6× at 5 s intervals (~30 s resilience) before giving up; voice speak
  still only fires on final success (files: main/mimi.c,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-10-07 — lwIP socket starvation fix (root cause of flappy
  "network outages"): device logs showed `esp-tls: Failed to create socket`
  and failures against the LOCAL backend too — not the router/ISP. Arithmetic:
  bot opens a fresh TLS connection per ~6 s poll, each closed client socket
  sits in TIME_WAIT for 2*MSL; defaults needed ~20 TIME_WAIT slots
  (120 s each) against CONFIG_LWIP_MAX_SOCKETS=10 → all new connections
  (LAN + WAN) stalled until slots aged out, then recovered — matching every
  observed outage window. Raised CONFIG_LWIP_MAX_SOCKETS 10 → 16 and
  CONFIG_LWIP_TCP_MSL 60000 → 10000 (TIME_WAIT ≈ 20 s) in sdkconfig +
  sdkconfig.defaults.esp32s3; fullclean rebuild. Voice pipeline ("Hi ESP"
  wake word, mic feeder, TTS/STT) DISABLED for field debug at the user's
  request — voice_client_start() and voice_client_speak() call sites commented
  in mimi.c (esp-sr is a large internal-RAM consumer and TTS held sockets for
  30 s); re-enable via those markers once stable (files: sdkconfig,
  sdkconfig.defaults.esp32s3, main/mimi.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-07 — Added docs/ARCH_COMPARISON_DIRECT_VS_CLOUD.md: design study
  comparing Plan A (current direct-connect: device polls Telegram + calls LLM
  itself, LAN backend for tools) vs Plan C (cloud gateway: single persistent
  device WSS connection to a hosted server running the Telegram gateway, LLM
  orchestration, and registry) — data flows, ASCII diagrams, adv/disadv,
  side-by-side table, and a firmware/backend migration map for productization
  (files: docs/ARCH_COMPARISON_DIRECT_VS_CLOUD.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-07 — Hybrid mode implemented (branch `newplan`, Plan C-Hybrid slice,
  docs/HYBRID_MODE_PLAN.md): the backend gains a cloud-gateway role —
  `services/device_registry.py` (device connections + chat bindings, JSON
  persistence), `services/telegram_gateway.py` (single getUpdates poller,
  routes updates to the owning device, send_text/send_photo), and
  `api/cloud_router.py` (WS `/api/cloud/ws/device` with device-key auth,
  hello handshake, message_in/message_out/photo_out frames, binding REST).
  Gated by `CLOUD_GATEWAY_ENABLED`/`TELEGRAM_BOT_TOKEN` in settings.
  Firmware: NEW `main/channels/cloud_link/` (esp_websocket_client, one
  persistent outbound WSS to /ws/device, hello/hello_ack, frame reassembly,
  message_in → bus channel "cloud"); `MIMI_CHAN_CLOUD` added to message_bus;
  when `MIMI_CLOUD_LINK_ENABLE=1` (default) mimi.c starts cloud_link instead
  of telegram polling and the outbound dispatcher sends "cloud" replies with
  6×5 s retries. Agent loop/memory/tools unchanged. Host E2E tests
  (espet-backend/tests/test_cloud_gateway.py, mock Telegram HTTP server +
  real WS device client): 8/8 passed (auth, handshake, inbound routing,
  outbound send, auto-bind, persistence, disconnect safety, photo). Hardware
  build/flash + TC-09 deferred by request (files: espet-backend/services/*,
  espet-backend/api/cloud_router.py, espet-backend/main.py,
  espet-backend/config.py, espet-backend/tests/test_cloud_gateway.py,
  main/channels/cloud_link/*, main/bus/message_bus.h, main/mimi_config.h,
  main/CMakeLists.txt, main/mimi.c, docs/HYBRID_MODE_PLAN.md,
  .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Fixed firmware compile errors and WebSocket 403 handshake in hybrid mode:
  removed non-existent `esp_websocket_client_config_t.buffer_size_tx`, corrected event
  registration API to `esp_websocket_register_events` (was `esp_websocket_client_register_events`),
  included `esp_crt_bundle.h` for `crt_bundle_attach`, updated firmware WS URL path to
  `/api/cloud/ws/device`, and added `/ws/device` alias in `espet-backend/main.py`
  (files: main/channels/cloud_link/cloud_link.c, espet-backend/main.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Fixed hybrid mode Telegram gateway dispatch and reconnection:
  made `ws_device` frame loop in `api/cloud_router.py` query `get_gateway()` dynamically
  so runtime gateway restarts apply to existing client sockets, enabled `enable_close_reconnect`
  in `cloud_link.c` so the ESP32 survives backend restarts, and added bootstrap env keys to `.env`
  (files: espet-backend/api/cloud_router.py, main/channels/cloud_link/cloud_link.c, espet-backend/.env, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Added docs/VOICE_AUDIO_STATUS.md: detailed audit document in Chinese
  listing all commented-out and active microphone, speaker, TTS, and STT code locations,
  field-debug context, and recovery steps (files: docs/VOICE_AUDIO_STATUS.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Upgraded hybrid Telegram gateway to 30s seamless long-polling with 0s idle rest delay; removed redundant poll interval UI field from cloud dashboard (files: espet-backend/services/telegram_gateway.py, espet-backend/api/cloud_router.py, espet-backend/config.py, espet-backend/static/cloud.html, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Restored Telegram reply TTS audio output in mimi.c (both direct and cloud-link channels); purged obsolete PTT (Push-To-Talk) button code and configs from button_handler and voice_client, retaining single GPIO 41 button strictly for camera snap and video capture; updated docs/VOICE_AUDIO_STATUS.md (files: main/mimi.c, main/tools/button_handler.h, main/tools/button_handler.c, main/mimi_config.h, main/voice/voice_client.h, main/voice/voice_client.c, docs/VOICE_AUDIO_STATUS.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Re-enabled hands-free wake word listener (voice_client_start) in mimi.c; completely decoupled voice replies from Telegram (voice chat responses go directly to MAX98357A speaker with zero Telegram traffic); updated docs/VOICE_AUDIO_STATUS.md (files: main/mimi.c, main/voice/voice_client.c, docs/VOICE_AUDIO_STATUS.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Fixed wake word diagnostics and I2S RX arbitration: moved 5s WakeNet debug report to the top of voice_task loop in voice_client.c so frame/feeder stats output unconditionally; added rate-limited warning logging for feeder DMA read failures in tool_audio.c and paused mic_feeder_task during standalone s_recording sessions to prevent I2S RX contention (files: main/voice/voice_client.c, main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Fixed mic_feeder_task DMA read starvation: reduced feeder read buffer from oversized 16 KB (4096 samples) to AUDIO_READ_CHUNK_BYTES (2048 bytes / 256 frames / 16 ms) with 500ms timeout matching proven capture_task, preventing persistent 200ms DMA timeouts; preserved partial reads (files: main/tools/tool_audio.c, main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Boosted wake word sensitivity: applied 2.5x digital gain (+8 dB) to INMP441 samples in mic_feeder_task, switched WakeNet to DET_MODE_95 (aggressive detection), and lowered detection threshold from 0.63 to 0.45 (files: main/tools/tool_audio.c, main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Added direct STT testing in audio_record_test: exposed voice_client_transcribe and wired audio_record_test to send captured PCM directly to /api/voice/transcribe and print recognized speech in serial terminal (files: main/voice/voice_client.h, main/voice/voice_client.c, main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Implemented Option 3 Software Wake Word pipeline with custom wake words ("Mimi" / "Hey Mimi" / "米米"): replaced rigid on-chip "Hi ESP" WakeNet with low-overhead energy VAD (RMS > 950 for 2 frames) and 250ms pre-roll capture on ESP32; added backend wake word verification filter (`check_wake_word`, `voice_wake_words` in config.py) in `/api/voice/transcribe`; supported both one-shot commands ("Hey Mimi turn on LED" -> direct ReAct execution) and two-step wake ("Mimi" -> "Yes?" ack -> follow-up command); ambient talk without wake word is silently ignored; updated idle OLED message to "Say Mimi to wake" (files: main/voice/voice_client.c, main/voice/voice_client.h, main/tools/tool_audio.c, main/tools/tool_audio.h, main/display/display_status.c, espet-backend/config.py, espet-backend/api/voice_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Fixed mic_feeder_task starvation during utterance capture and added "Hey Expert" wake word: fixed feeder task falsely parking during armed recording by replacing s_recording with s_capture_task_handle check; calibrated VAD threshold to RMS 420 based on actual room floor (210 RMS) and speech peak (750 RMS); added "expert", "hey expert", "hi expert" to config.py and Whisper prompt (files: main/tools/tool_audio.c, main/voice/voice_client.c, main/display/display_status.c, espet-backend/config.py, espet-backend/api/voice_router.py, espet-backend/.env, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Optimized voice response latency: reduced trailing silence cutoff threshold CMD_SILENCE_MS from 1200ms to 700ms in voice_client.c, cutting 500ms of post-speech waiting delay (files: main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-08 — Implemented half-duplex turn-taking with paused mic during LLM reasoning and TTS playback: once a command is queued to the agent, voice client marks s_busy=true and suspends mic VAD/ring reads, preventing self-triggering from speaker audio, avoiding Wi-Fi packet contention during tool execution, and saving backend Whisper compute; voice_client_speak clears s_busy and flushes ring buffer upon playback completion (files: main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-09 — Optimized voice listening latency and robustness: reduced wake utterance cap from 8.0s to 1.5s (UTTERANCE_MAX_MS=1500) and command cap from 10.0s to 4.5s (CMD_MAX_MS=4500); added adaptive dynamic silence threshold tracking (silence_cutoff = s_ambient_noise_rms + 80) in voice_client.c; implemented single-sample rail pop deglitcher in mic_feeder_task (tool_audio.c) to suppress electrical I2S full-scale spikes (files: main/voice/voice_client.c, main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-09 — Fixed audio cache persistence and spurious wake re-triggering: implemented `tool_audio_clear_cache()` draining both hardware I2S DMA FIFO and software ring buffer; added explicit cache clearing and 150ms/250ms acoustic settle cooldowns after playing 'Yes?' and after agent TTS replies; in `voice_run_command`, isolated pure wake word detections (e.g. repeated '米米') from real commands, discarding empty commands instead of falsely sending '米米' to the agent LLM loop (files: main/tools/tool_audio.h, main/tools/tool_audio.c, main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-09 — Fixed premature command cutoff after 'Yes?' ack: removed aggressive 700ms silence timeout that immediately aborted listening; ensured the full 4.5s command window strictly begins after 'Yes?' finishes; added guaranteed 2.5s minimum speaking grace period before trailing silence (1200ms) can complete, and updated OLED to indicate active command listening (files: main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-09 — Fixed empty Google MCP servers card on Home dashboard: replaced fragile DonutChart (whose Recharts ResponsiveContainer collapsed to 0 width inside display:grid placeItems:center) with a clear list of connected servers displaying names, status dots, and tool counts (Gmail, Calendar, Drive, Docs) with success badge tone (files: espet-backend/src/views/Home.tsx, espet-backend/static/vendor/app/chunks/Home-WQ7WBSGL.js, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-09 — Fixed OLED electrical interference causing continuous mic false triggers: SSD1306 internal charge pump (300-450 kHz) and shared 3.3V/GND breadboard rails induced large DC bias/ripple (~8500 raw RMS in quiet room), trapping VAD in a 24/7 capture-upload loop that made the mic seem insensitive to user speech; implemented a 1st-order DC-blocking IIR high-pass filter (fc ≈ 20Hz) in `mic_feeder_task` (`tool_audio.c`) to strip DC offsets/ground drift, and implemented `calc_ac_rms()` (zero-mean AC RMS) in `voice_client.c` for VAD listening, command trailing silence, and utterance capture so pure DC rail shifts can never trigger speech detection (files: main/tools/tool_audio.c, main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-09 — Added Cloud tab to top navigation bar beside Agent and added shared GlassNav bar with bidirectional routing to /cloud: updated `PRIMARY` routes order (`routes.ts` & `chunk-UXN76GPX.js`), added routing interception in `index.js` to redirect clicks to `/cloud`, and added floating glass navbar with active Cloud pill and cross-view routes (Home, Agent, Chat, Camera, Assistant, System) in `cloud.html` (files: espet-backend/src/routes.ts, espet-backend/static/cloud.html, espet-backend/static/index.html, espet-backend/static/vendor/app/index.js, espet-backend/static/vendor/app/chunks/chunk-UXN76GPX.js, .agent/SYSTEM_OVERVIEW.md).


- 2026-10-10 — Fixed endless self-wake loop (device re-woke with nobody speaking): root cause was TTS echo/noise > fixed VAD threshold → capture → Whisper (biased by wake words in `initial_prompt`) hallucinating "米米" → unconditional wake match → "Yes?" → loop. Backend: removed wake words from `initial_prompt` (now neutral/empty `voice_stt_prompt`), added pre-STT RMS gate (`voice_min_rms` 250), per-segment confidence gate (`voice_min_avg_logprob` −1.1 / `voice_max_no_speech_prob` 0.75, values calibrated against 19 real utterances vs 15 hallucination cases), and repeated-wake-word stripping in `check_wake_word` ("米米 米米" → wake-only, no command). Firmware: 700 ms post-playback echo guard (`ECHO_GUARD_MS`) replacing the 250 ms cooldown, 450 ms ack settle before the command window (`ACK_SETTLE_MS`), adaptive VAD threshold `max(420, 1.33×ambient)` capped at 14000 with a min-statistics floor tracker that runs on every frame (converges in a loud room where all frames exceed the old fixed threshold), trigger raised from 2 to 3 consecutive frames, and adaptive trailing-silence cutoff (files: espet-backend/api/voice_router.py, espet-backend/config.py, main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-10 — Fixed VAD noise floor never converging + stale-backend-IP link death (field log after the previous voice fix): (1) the ambient-floor estimator lived in voice_task, which is blocked for 1.5 s + seconds of STT on every capture, so it crawled 420→1068 over two minutes while the room sat at ~9000 RMS and false-triggered forever; moved estimation into the always-running mic_feeder_task as a ~4 s sliding-window minimum of per-read RMS (stationary room noise vs transient speech ⇒ min locks onto the floor, converges on the first read, and cannot be dragged up mid-utterance) exposed as `s_mic_floor`, consumed by voice_client's `vad_trigger_threshold()`. (2) `cloud_link_start()` ran before mDNS discovery and built the WebSocket from the stale compiled-in IP; the WS client reconnects to a FIXED URI, so it retried the dead address forever (TLS-timeout storm starving Core 0 and stalling STT to 17-21 s). Added a cloud supervisor task that rebuilds the client whenever the discovered URL changes. (3) the boot-time `tool_registry_fetch_remote_tools()` hit the same stale IP and never retried, leaving 0 remote tools; added a bounded background retry task (re-fetch is idempotent). (files: main/tools/tool_audio.c, main/voice/voice_client.c, main/channels/cloud_link/cloud_link.c, main/mimi.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-10-11 — Fixed wake word recognition failures on "Hey Mimi": resolved Whisper punctuation mismatch in check_wake_word (commas/periods in "Hey, Mimi." previously caused 100% regex match failure); added fallback to vad_filter=False when Silero VAD discards short speech segments; added mapping for Japanese Whisper phonetic transcriptions ("耳"/"にみ" -> "mimi"); added anti-repetition limits (repetition_penalty=1.2, no_repeat_ngram_size=3, max_new_tokens=96) to prevent 20s token generation hangs on ambient noise; saved incoming captures to data/last_capture.wav with detailed RMS/length logging; increased firmware wake utterance capture cap from 1.5s to 2.5s (UTTERANCE_MAX_MS=2500) to prevent premature cutoffs; and fixed `mic_feeder_task` premature loop break on ring buffer full that zeroed `sumsq` and poisoned `s_mic_floor` to 0, trapping VAD in a permanent false-triggering loop on ambient OLED/breadboard electrical noise (files: espet-backend/api/voice_router.py, main/voice/voice_client.c, main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-06 — Resolved TTS 403 failure, changed idle prompt to "Say Hey Mimi", and eliminated VAD continuous false-trigger loop: upgraded `edge-tts` to 7.3.1 fixing Microsoft Bing 403 Forbidden endpoint deprecation; updated `display_status_idle()` to "Say Hey Mimi" and prioritized "mimi,hey mimi" in wake word configurations; removed obsolete +8 dB (2.5x) digital mic gain in `mic_feeder_task` and `capture_task` that caused rail-to-rail audio clipping (28000+ RMS); clamped DC filter `s_dc_y_prev` accumulator to prevent numeric blowup; added auto-detection/switch for INMP441 Left vs Right slot if L/R pin is floating/high; and guarded `vad_trigger_threshold` against perpetual loops when floor exceeds `VAD_RMS_THRESHOLD_MAX` (files: espet-backend/requirements.txt, espet-backend/config.py, espet-backend/.env, main/display/display_status.c, main/tools/tool_audio.c, main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-06 — Removed the #agent 3D companion tab and avatar customizer from the dashboard navigation: removed agent from primary route declarations, unmounted agent view from SPA router with graceful fallback to #overview, eliminated toy.bundle.js from index.html, removed /#agent link from cloud.html, and bumped cache-buster token (files: espet-backend/src/routes.ts, espet-backend/src/App.tsx, espet-backend/static/cloud.html, espet-backend/static/index.html, espet-backend/static/vendor/app/index.js, espet-backend/static/vendor/app/chunks/chunk-UXN76GPX.js, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-06 — Diagnosed and fixed Telegram bot non-responsiveness and multi-developer LAN mDNS collision: (1) identified that ESP32 was connecting to another teammate's machine (`192.168.0.231`) on the same LAN due to `resolve_once` querying mDNS with `max_results=1`; updated `backend_discovery.c` to query up to 8 instances and prioritize matching the compiled-in `BACKEND_IP`; updated backend Zeroconf registration in `espet-backend/main.py` to use hostname-specific server (`espet-{host_tag}.local.`) and instance names, eliminating DNS server cache collisions. (2) fixed test suite in `test_cloud_gateway.py` corrupting `data/gateway_config.json` with dead mock ports (`http://127.0.0.1:50056/v1`) by isolating `gateway_settings.persist_path` to `tmp_dir`. (3) diagnosed upstream `agnes-2.5-flash` model endpoint timeout and switched to working fast model `qwen/qwen3.6-plus:free` / `agnes-3.0-flash`. Verified ESP32 successfully connected to local backend (`localhost:8000`), chat bindings intact, and cloud gateway polling actively (files: espet-backend/main.py, espet-backend/tests/test_cloud_gateway.py, main/sync/backend_discovery.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-06 — Restricted backend Whisper STT to English and Chinese (`voice_allowed_languages="en,zh"`): auto-detection now constrains decoding strictly to `en` and `zh`, eliminating foreign script hallucinations (such as Georgian `ka`); added confidence gate (< 3% prob for allowed languages discarded as noise) and regex script sanitizer (files: espet-backend/config.py, espet-backend/.env, espet-backend/api/voice_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-06 — Added dedicated Web STT Tester (`/stt`), remote manual mic recording controls, and VAD listener switch: implemented `tool_audio_manual_record_start` / `tool_audio_manual_record_stop` and `voice_client_set_listen` in firmware; added WebSocket frame handlers for `record_start`, `record_stop`, and `voice_listen` in `cloud_link.c`; implemented REST endpoints `POST /api/cloud/record/start`, `POST /api/cloud/record/stop`, `GET/POST /api/cloud/voice-listen`, and `GET /api/voice/last-capture-audio` with async future correlation in `cloud_router.py` and `voice_router.py`; created standalone glassmorphism tester UI at `static/stt.html` adhering to `DESIGN.MD` with live hardware recording button, transcript view, metrics grid, audio playback of the physical mic WAV, and autonomous VAD toggle to eliminate ambient wake false triggers (files: main/voice/voice_client.h, main/voice/voice_client.c, main/tools/tool_audio.h, main/tools/tool_audio.c, main/channels/cloud_link/cloud_link.c, espet-backend/services/device_registry.py, espet-backend/api/cloud_router.py, espet-backend/api/voice_router.py, espet-backend/api/ui_router.py, espet-backend/static/stt.html, espet-backend/static/cloud.html, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-06 — Denoised breadboard mic electrical buzz and boosted voice level: identified 169.17 Hz SSD1306 OLED charge-pump switching ripple + DC offset drowning out speech; added `denoise_and_boost_audio` in `voice_router.py` with DC strip, 110 Hz high-pass, 169 Hz multi-harmonic notch filter, and 12x dynamic voice normalization; updated firmware `capture_task` in `tool_audio.c` with DC-blocking high-pass filter and automatic channel railing protection (files: espet-backend/api/voice_router.py, main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-06 — Fixed sound pitch change and robotic comb distortion: removed sample-by-sample Left/Right channel swapping in firmware `capture_task` (`tool_audio.c`) that was violently chopping waveforms and doubling pitch; replaced backend multi-harmonic comb filter in `voice_router.py` with linear 80 Hz studio low-cut filter and gentle 3x voice normalization, mathematically preserving authentic human voice pitch (files: main/tools/tool_audio.c, espet-backend/api/voice_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-06 — Added narrow 3-band IIR biquad notch filter (169.2 Hz, 338.3 Hz, 507.5 Hz) in `voice_router.py`: achieved 85% reduction in breadboard OLED charge-pump hum without affecting voice vowels or formants; provided hardware bottom-port acoustic aperture guidance (files: espet-backend/api/voice_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-06 — Restored natural human voice pitch and playback speed: diagnosed 2x speed / chipmunk pitch bug caused by ESP32 I2S DMA mono slot-mask decimation (`capture_task` assumed stereo interleaved buffer `[L, R]` and indexed `dma_buf[f * 2]`, dropping 50% of speech samples and halving effective sample rate to 8 kHz); implemented `detect_pitch_f0` and `check_and_fix_pitch` in `espet-backend/api/voice_router.py` to automatically detect octave-shifted pitch (> 270 Hz) and upsample 8k -> 16k, restoring exact natural human pitch (~179.8 Hz) and 1x speed; updated firmware `capture_task` in `main/tools/tool_audio.c` to read all consecutive 32-bit DMA words for genuine 16 kHz capture; updated `data/last_capture.wav` (files: espet-backend/api/voice_router.py, main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-07 — Implemented BLE Wi-Fi provisioning (Apache NimBLE) with Web Bluetooth support (no app needed): resolved phone personal hotspot teardown issue during SoftAP onboarding by implementing `main/onboard/wifi_onboard_ble.c` using `wifi_prov_mgr` and `wifi_prov_scheme_ble`; device advertises `PROV_ESPET_XXXX`, scans 2.4 GHz channels, receives credentials over BLE with Security 0, verifies connection and IP, saves to NVS (`MIMI_NVS_WIFI`), and deinitializes BLE stack releasing controller RAM back to heap; added `wifi_prov` CLI command in `main/cli/serial_cli.c`; integrated standalone Web Bluetooth onboarding page in `docs/ble_prov.html` and `espet-backend/static/ble_prov.html` for single-tap pairing from phone/desktop Chrome without installing any mobile app; updated boot sequence in `main/mimi.c` and Kconfig in `sdkconfig.defaults.esp32s3` (files: main/onboard/wifi_onboard_ble.h, main/onboard/wifi_onboard_ble.c, main/mimi.c, main/cli/serial_cli.c, main/CMakeLists.txt, sdkconfig.defaults.esp32s3, docs/ble_prov.html, espet-backend/static/ble_prov.html, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-07 — Fixed crash (InstrFetchProhibited / stack overflow on Core 0) and I2S DMA reader contention when passive voice detection is disabled: diagnosed (1) `websocket_task` in `cloud_link.c` running on default 4KB stack overflowing during incoming `record_start`/`voice_listen` frames (`A1` pushed past stack boundary into heap corrupting register window return address in `console_write`); boosted `cfg.task_stack` to 8192 bytes and moved STT transcription on `record_stop` to detached worker task `stt_trans` (8KB stack); (2) eliminated `capture_task` and direct `i2s_channel_read` calls in `tool_audio_manual_record_start`, `tool_audio_rx_flush`, and `timed_capture` that collided with `mic_feeder_task` holding I2S binary semaphore (`i2s_common: i2s_channel_read(1412): The channel is not enabled`); `mic_feeder_task` is now the sole DMA reader and directly populates `s_pcm_buf` when `s_recording` is active (files: main/channels/cloud_link/cloud_link.c, main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-07 — Accelerated STT inference: switched faster-whisper default model from 'small' (244M) to 'base' (74M); switched decoding to greedy (`beam_size=1`, `best_of=1`); added cross-platform auto device resolution in `voice_router.py` with Windows NVIDIA CUDA DLL bridge (`_setup_windows_cuda_dlls`) and clean CPU fallback (using Apple Accelerate on macOS); reduced STT latency from 6–10s to sub-second (files: espet-backend/config.py, espet-backend/api/voice_router.py, espet-backend/requirements.txt, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-07 — Restyled BLE provisioning page with the backend design system (DESIGN.MD tokens): replaced slate-blue palette with near-black glassmorphism (#050505 canvas, glass card, neutral gray text ramp), Outfit + JetBrains Mono fonts, dim-blue gradient primary button, neutral badge pill + brand row, and mint/red semantic log colors; JS/Web Bluetooth flow and element IDs unchanged; kept docs/ble_prov.html and espet-backend/static/ble_prov.html byte-identical and recorded the page in DESIGN.MD's implementation list (files: docs/ble_prov.html, espet-backend/static/ble_prov.html, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-09 — Implemented Assistant Page device synchronization and redesign (Plan `docs/plans/p0911_sync_espet_backend.md`): (1) Multi-Device Registry & Store: expanded `DeviceRegistry` (`services/device_registry.py`) with persistent `data/devices.json` tracking known physical devices, online state, IPs, and last-seen timestamps; updated `config_store.py` with per-device configuration files (`data/config_<device_id>.json`) with fallback seeding, updated `_DEFAULT_USER_MD` baseline (Name: ESPET, Language: Chinese / English, Timezone: Asia/Kuala_Lumpur), and added `apply_device_report` merging incoming memory and cron jobs. (2) 2-Way Real-Time WebSocket Synchronization: added `cloud_link_send_sync_report` in firmware `cloud_link.c` reading `/spiffs/memory/MEMORY.md` and `/spiffs/cron.json` into `device_sync_report` frames sent on boot and triggered after tool writes/edits in `tool_files.c` and `tool_cron.c`; added `sync_now` frame push in `cloud_router.py` (`notify_device_sync`) waking firmware sync task via `config_sync_trigger()`; updated `config_sync.c` `fetch_json` to attach device MAC ID query parameter and `X-Device-Id` header. (3) Assistant Page Redesign: added top `<DeviceSyncBar />` card in `AssistantPage.tsx` with device selector, status badge, and immediate "Sync Now" button; redesigned `Personality.tsx` with 5 behavior presets (Default ESPET, Robotic Pet, Executive Butler, Curious Scholar, Minimalist Cyber) and dedicated `SourceField` preview/edit modal; aligned `Profile.tsx` defaults with auto-detected timezone; updated `Memory.tsx` with Title Case headers, scoped SQLite-Vec RAG search, and removed obsolete "Sync from MEMORY.md" and alert callouts; updated `Schedule.tsx` and `Skills.tsx` with Title Case headers and info tooltips, and removed full-width section callout banners (files: espet-backend/services/device_registry.py, espet-backend/config_store.py, espet-backend/api/cloud_router.py, espet-backend/api/config_router.py, main/channels/cloud_link/cloud_link.h, main/channels/cloud_link/cloud_link.c, main/sync/config_sync.h, main/sync/config_sync.c, main/tools/tool_files.c, main/tools/tool_cron.c, espet-backend/src/api.ts, espet-backend/src/store.tsx, espet-backend/src/routes.ts, espet-backend/src/views/AssistantPage.tsx, espet-backend/src/views/Personality.tsx, espet-backend/src/views/Profile.tsx, espet-backend/src/views/Memory.tsx, espet-backend/src/views/Schedule.tsx, espet-backend/src/views/Skills.tsx, espet-backend/src/components/Icon.tsx, espet-backend/src/types.ts, espet-backend/tests/test_cloud_gateway.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-09 — Implemented System Prompt, RAG Memory & Profile Alignment (Plan `docs/plans/p0911_fix_sysprompt_rag_v3.md`): (1) Refactored `Icon.tsx` using `React.forwardRef` and extended `React.SVGProps<SVGSVGElement>` with inline-flex span wrappers across `AssistantPage.tsx`, `Personality.tsx`, `Profile.tsx`, `Schedule.tsx`, `Skills.tsx`, and `Memory.tsx` to fix Ant Design tooltip hover interactions. (2) Clarified Working Memory architecture: relabeled Tier 1 in `Memory.tsx` to "Working Memory (Device Scratchpad)", replaced inline editing with bounded scrollable preview (max 220px, badges, monospace) and dedicated edit modal, updated `_DEFAULT_MEMORY_MD` in `config_store.py` to scratchpad template, and fixed `_DEFAULT_USER_MD` Name to `(not set)`. (3) Noise Filtering & Clean-up: added `NOISE_TOOLS` filter (`get_current_time`, `cron_list`, `gpio_read`, `gpio_read_all`, `read_file`, `list_dir`, `memory_search`, `memory_save`) in `_capture_episodic_action` (`cloud_router.py`), implemented `delete_noisy_actions` in `rag_service.py`, added `POST /api/memory/auto-organize` endpoint in `memory_router.py`, and added "AI Auto-Organize" button in `Memory.tsx`. (4) Profile Auto-Sync & Memory Organizer: implemented `parse_user_md`, `build_user_md`, and `patch_user_profile` in `config_store.py`; created `MemoryOrganizer` (`services/memory_organizer.py`) with markdown JSON fence stripping, smart command gating, structured LLM extraction for user profiles and semantic memories with deduplication search, and background turn evaluation in `_llm_relay`. (5) Firmware Prompt & Tool Alignment: replaced verbose 73-line prompt in `main/agent/context_builder.c` with compact neutral bootstrap retaining hardware mappings (White LED: GPIO 42, Green Button: GPIO 41, SPIFFS paths) and updated section headers; corrected `gpio_read` tool description in `main/tools/tool_registry.c` (files: espet-backend/src/components/Icon.tsx, espet-backend/src/views/AssistantPage.tsx, espet-backend/src/views/Personality.tsx, espet-backend/src/views/Profile.tsx, espet-backend/src/views/Schedule.tsx, espet-backend/src/views/Skills.tsx, espet-backend/src/views/Memory.tsx, espet-backend/config_store.py, espet-backend/services/rag_service.py, espet-backend/services/memory_organizer.py, espet-backend/api/cloud_router.py, espet-backend/api/memory_router.py, espet-backend/src/api.ts, main/agent/context_builder.c, main/tools/tool_registry.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-09 — Fixed FreeRTOS `Tmr Svc` stack overflow crash on 30-minute heartbeat: `heartbeat.c` previously registered a FreeRTOS software timer (`s_heartbeat_timer = xTimerCreate(...)`) that invoked `fopen(MIMI_HEARTBEAT_FILE, "r")` inside the `Tmr Svc` timer daemon task; because `Tmr Svc` stack is constrained to 2048 bytes (`CONFIG_FREERTOS_TIMER_TASK_STACK_DEPTH=2048`), SPIFFS VFS traversal overflowed the stack after 30 minutes of uptime (`1806668 ms`) causing panic and reboot; resolved by removing the software timer and delegating periodic heartbeat polling to `cron_task_main` in `main/cron/cron_service.c` (running with dedicated 4096-byte stack) via `heartbeat_trigger()`, with zero extra heap allocations (files: main/heartbeat/heartbeat.h, main/heartbeat/heartbeat.c, main/cron/cron_service.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-09 — Implemented Hybrid Clock Synchronization and Cron Staleness Gate: resolved issue where uncalibrated 1970 clock caused accumulated one-shot cron jobs to burst simultaneously upon late time queries and remain active in web dashboard: (1) Backend Time Sync: added `server_epoch` to `GET /api/config` (`config_store.py`) and initial `time_sync` frame on WebSocket connection (`cloud_router.py`); in `apply_device_report`, automatically deactivates one-shot jobs that were deleted on device or are overdue by >15 min (`enabled = False`), updating web dashboard toggles. (2) Firmware Time Sync: `config_sync.c` and `cloud_link.c` immediately sync system clock on boot via `settimeofday()`; `wifi_manager.c` registers `esp_sntp` (`pool.ntp.org`, `time.google.com`) as secondary fallback on `IP_EVENT_STA_GOT_IP`. (3) Cron Staleness Gate: in `cron_service.c`, guarded `cron_process_due_jobs` against uncalibrated clocks (`now < 1700000000`), added 15-minute expiration drop for `CRON_KIND_AT` jobs (prevents stale message alerts), and dispatches `cloud_link_send_sync_report()` on any job state change (files: espet-backend/config_store.py, espet-backend/api/cloud_router.py, main/sync/config_sync.c, main/channels/cloud_link/cloud_link.c, main/wifi/wifi_manager.c, main/cron/cron_service.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-09 — Implemented Embodied AI Voice Pipeline with Industry VAD Constraints and Telegram Bridge (Plan `docs/plans/p0911_voice_pipeline.md`): (1) Voice Timing Constraints: updated `voice_client.c` with the Alexa/Xiaozhi 3-tier VAD model (`CMD_MAX_MS=8000`, `CMD_LEAD_MS=3500`, `CMD_SILENCE_MS=1200`, `CMD_MIN_SPEECH_MS=300`) preventing truncated conversational utterances while capping PSRAM audio buffers to 256 KB. (2) 3-Tier VAD State Machine: in `voice_run_command()`, added initial silence timeout (cancels immediately and alerts Telegram without sending empty audio to Whisper if user says nothing within 3.5s), endpointing trailing silence cutoff (ends capture cleanly after 1.2s silence following >=300ms speech), and hard cap (8.0s). (3) Interactive Telegram Feedback: added real-time Telegram status notifications for wake detection ("🎤 Wake word matched" / "🎤 I heard you! Listening..."), captured command transcription ("🗣️ You: ..."), and timeout/error alerts. (4) Response Bridge: in `mimi.c` `outbound_dispatcher_task`, routed system voice replies to bound Telegram chat ("🤖 ESPET: ...") so users receive immediate text responses while hardware speaker is unavailable, while keeping `voice_client_speak()` intact for concurrent TTS synthesis (files: main/voice/voice_client.c, main/mimi.c, docs/plans/p0911_voice_pipeline.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-13 — Guaranteed 1x normal speed playback for all voice captures: added `voice_hw_rate_8k` setting (default True in `config.py`) and updated `check_and_fix_pitch` in `voice_router.py` to deterministically upsample 8k hardware PCM to 16k regardless of voice pitch register, eliminating 2x accelerated minion sound on website playback and passing natural-tempo audio to Whisper (files: espet-backend/config.py, espet-backend/api/voice_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-13 — Implemented Multimodal Push-To-Talk (Hold-to-Speak Vision) and fixed false 'speaker active' press drop: (1) Added `tool_audio_is_speaker_busy()` in `tool_audio.{c,h}` checking only `s_playing || s_speaker_busy` and updated `button_handler.c` to use it instead of `tool_audio_is_busy()` (which was falsely dropping valid clicks whenever mic recording or passive VAD was active); updated `tool_audio_manual_record_start` to force-disarm background passive VAD so manual button record takes priority. (2) Re-architected GPIO 41 button interaction from short/long press timer into embodied Multimodal Push-to-Talk: button down immediately captures JPEG frame via `tool_camera_take_picture()` and arms manual mic recording (`tool_audio_manual_record_start`); button release stops mic capture and dispatches detached worker `snap_process_task` (8KB stack). If held (>= 400ms, speech detected), transcribes voice via Whisper STT (`voice_client_transcribe`), uploads photo to Telegram with the spoken query as caption, and pushes the question to the agent loop (`chat_id = "voice"`) for spoken TTS + Telegram AI answers; if short click (< 400ms), sends photo with default caption (files: main/tools/tool_audio.h, main/tools/tool_audio.c, main/tools/button_handler.h, main/tools/button_handler.c, main/mimi.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-13 — Decoupled firmware from mimi_secrets.h & implemented End-to-End Multimodal Vision Query with Rule-based Only-Capture branch: (1) Added `/api/camera/vision-query` endpoint in FastAPI `camera_router.py` accepting raw JPEG body and optional voice query; for empty queries (short click / only-capture), executes zero-LLM rule-based logic to send photo to Telegram with prompt caption and returns fixed prompt ("What do you want to know about this picture?") for hardware TTS speaking; for voice queries (capture & ask), uploads photo to Telegram labeled as user query ("👤 You asked: ..."), forwards image + query directly to SenseNova multimodal Vision LLM (`sensenova/sensenova-6.8-flash-lite` on `api.xkiro.com`), posts AI answer to Telegram ("🤖 ESPET: ..."), and returns the answer for device TTS playback. (2) Implemented `voice_client_vision_query` in firmware `voice_client.{c,h}` streaming binary JPEG to backend with base64 query header, completely eliminating device-side dependency on Telegram bot tokens and LLM API keys in `mimi_secrets.h`. (3) Updated `snap_process_task` in `main/mimi.c` and `telegram_send_photo_to_last_chat` in `telegram_bot.c` to route through the backend multimodal vision pipeline (files: espet-backend/api/camera_router.py, espet-backend/services/gateway_settings.py, espet-backend/data/gateway_config.json, main/voice/voice_client.h, main/voice/voice_client.c, main/mimi.c, main/channels/telegram/telegram_bot.c, main/CMakeLists.txt, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-14 — Fixed panic reset on button photo capture: (1) Diagnosed FreeRTOS assertion panic (`ESP_RST_PANIC`) caused by cross-task mutex release — `button_task` took `s_cam_mutex` in `tool_camera_take_picture()` and `snap_process_task` gave it in `tool_camera_return_picture()`, violating FreeRTOS mutex holder invariant; switched `s_cam_mutex` to a binary semaphore (`xSemaphoreCreateBinary`) which permits safe cross-task synchronization. (2) Fixed potential double-return / race condition on `s_snap_fb` by clearing `s_snap_fb = NULL` immediately upon transferring ownership to `job` in `on_camera_button_up()`. (3) Handled short noise glitches (< 80ms) in `button_handler.c` by invoking `s_up_cb(0)` to return any captured buffer instead of leaving it dangling. (4) Fixed potential null pointer dereference and memory leak in `voice_tts_fetch` (`voice_client.c`). Added detailed breadcrumb logging across snapshot lifecycle (files: main/tools/tool_camera.c, main/tools/button_handler.c, main/mimi.c, main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-14 — Fixed stale/lagging frame capture on button press: resolved issue where camera returned past/old frame instead of real-time image by switching `camera_config.grab_mode` from `CAMERA_GRAB_WHEN_EMPTY` to `CAMERA_GRAB_LATEST`, and adding immediate pre-buffered stale frame flush in `tool_camera_take_picture()` to guarantee capturing a freshly exposed frame at the exact moment of the button click (files: main/tools/tool_camera.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-14 — Resolved remote tool fetch failure (`Invalid JSON from /api/tools (len=131071)`): (1) Backend tool payload optimization: in `espet-backend/api/tools_router.py`, deduplicated custom tools over MCP tools with identical names, and truncated oversized descriptions (notably `update_doc` which had 35.8 KB of docs) down to 300 characters, shrinking response payload from 134 KB to 67 KB (50% reduction). (2) Firmware buffer and schema alignment: in `main/tools/tool_registry.c`, expanded `MAX_TOOLS` from 64 to 128, increased `response_buf` allocation from 128 KB to 256 KB in PSRAM, and added fallback parsing for `"input_schema"` alongside `"parameters"`, ensuring all remote tool schemas are registered into the agent loop without buffer truncation (files: espet-backend/api/tools_router.py, main/tools/tool_registry.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-14 — Streamlined active tools and eliminated low-value/diagnostic tool bloat: (1) In `espet-backend/api/tools_router.py`, filtered out 24 low-value, administrative, or overly complex MCP tools (Gmail spam/untrash/labels/drafts, Drive permissions/base64 download/copy, Docs batchUpdate), reducing backend tools response to 21 high-impact tools and shrinking payload from 67 KB to 36 KB (~73% total reduction from initial 134 KB). (2) In `main/tools/tool_registry.{c,h}`, added `.hidden` flag to `mimi_tool_t` so low-level hardware diagnostics (`gpio_read_all`, `audio_play_tone`, `audio_record_test`, `audio_spktest`) remain callable via serial REPL (`mimi> tool_exec ...`) but are excluded from the LLM system prompt, eliminating prompt token overhead and hallucinated test-tone execution during normal conversations (files: espet-backend/api/tools_router.py, main/tools/tool_registry.h, main/tools/tool_registry.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-14 — Replaced gated Google MCP servers with native Custom REST Tools: (1) In `espet-backend/config/mcp_servers.json`, emptied external MCP servers list (`[]`), terminating connections to Developer-Preview-gated Google MCP endpoints (gmailmcp, calendarmcp, docsmcp, drivemcp). (2) In `espet-backend/api/custom_tools.py`, implemented direct standard Google REST API tools: `gmail_check_inbox` (fetches latest/unread inbox emails with sender, subject, date, snippet), `gmail_search_emails` (searches messages by query/keyword), `delete_event` (deletes calendar event by title/ID), and `read_drive_file` (exports Google Docs as plain text or downloads file content). Verified all 10 custom tools execute with Status 200 OK, slashing `/api/tools` payload from 36 KB to 4.6 KB (files: espet-backend/config/mcp_servers.json, espet-backend/api/custom_tools.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-14 — Implemented OLED Expressive Animated Eyes on SSD1306 (inspired by intellar/oled_eye_display): created procedural geometry rendering engine in `main/display/display_face.{c,h}` running as unpinned FreeRTOS task `oled_anim_task` (priority 5, 4 KB stack) rendering at ~30 FPS on 128×64 panel via I2C0 (GPIO 2 SCL, GPIO 1 SDA); features procedural rounded-rect eyes (40×40 px) with natural blinks (every 2.5–5.5s), random gaze micro-saccades (left/right/center), and emotional state morphing (Listening, Thinking, Speaking, Happy anime smiling arches, Sleeping slits); updated `display_status.c` to auto-map status updates to face states with text fallback for Wi-Fi provisioning; enhanced `oled_print` tool in `tool_registry.c` enabling LLM agent and serial CLI to set emotions directly (files: main/display/display_face.h, main/display/display_face.c, main/display/display_status.h, main/display/display_status.c, main/CMakeLists.txt, main/tools/tool_registry.c, docs/superpowers/specs/2026-11-14-oled-eye-animation-design.md, docs/superpowers/plans/2026-11-14-oled-eye-animation.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-15 — Implemented Web Desktop Chat Console with Cloud Link relay and session isolation: (1) Added `/api/cloud/ws/chat` WebSocket relay endpoint in `espet-backend/api/cloud_router.py` connecting browser directly to backend without mDNS/IP configuration hurdles; routes messages to ESP32 as `message_in` with `chat_id = "dashboard"` keeping Web conversations strictly isolated in `/spiffs/sessions/tg_dashboard.jsonl` from Telegram (`tg_<id>.jsonl`) while sharing core memory (SOUL.md, USER.md, MEMORY.md); handles `message_out` routing for `dashboard` and `ws_*`, prevents dashboard messages from leaking to Telegram Bot API, persists conversation ring buffer in `data/web_chat_history.json`, and catches `⏳ Thinking...` to stream real-time thinking states; (2) Redesigned `espet-backend/src/views/Chat.tsx` with auto-connect on mount, auto-reconnect on drop, device online status badge, persistent chat history sync, thinking spinner support, and rebuilt SPA bundle with `npm run build:app` (files: espet-backend/api/cloud_router.py, espet-backend/src/views/Chat.tsx, espet-backend/static/vendor/app/**, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-15 — Added local tools for camera snapshot, device health vitals, and clean delayed restart: implemented and registered `take_photo` (captures OV2640 frame and transmits to Telegram chat), `get_device_status` (gathers WiFi SSID/RSSI, IP address, uptime, free DRAM/PSRAM, SPIFFS flash usage, and on-chip CPU temperature via esp_driver_tsens), and `restart_device` (initiates delayed 1.5s background reboot allowing the ReAct loop to complete and deliver confirmation message to user); reinforced hardware camera capability in `context_builder.c` system prompt to prevent base LLM refusal responses (files: main/CMakeLists.txt, main/tools/tool_registry.c, main/agent/context_builder.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-15 — Added captured photo rendering to Web Chat console: updated `Chat.tsx` to render incoming photo attachments directly inside chat bubbles using Ant Design `<Image />` with native lightbox zoom/preview, updated `cloud_router.py` to auto-associate recent camera snapshots with outbound web console messages, implemented public `/api/camera/last-photo` endpoint in `camera_router.py` with automatic JPEG file persistence, and refreshed tool response in `tool_registry.c` (files: espet-backend/src/views/Chat.tsx, espet-backend/api/cloud_router.py, espet-backend/api/camera_router.py, main/tools/tool_registry.c, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-15 — Implemented OLED Key Word Reasoning for Spoken Responses: created `espet-backend/services/oled_summarizer.py` extracting 2 punchy lines (strictly <= 16 chars each) matching SSD1306 128x64 monospace limits, delivered via `X-OLED-Line1` and `X-OLED-Line2` HTTP headers in `POST /api/voice/tts` without added latency; updated `voice_client.c` in firmware to capture headers in `rx_event_handler` and display key words via `display_status_set` while speaking the full sentence over TTS; added clean on-device word-wrapping fallback (files: espet-backend/services/oled_summarizer.py, espet-backend/api/voice_router.py, espet-backend/tests/test_oled_summarizer.py, espet-backend/scripts/test_oled_tts.py, main/voice/voice_client.c, docs/superpowers/specs/2026-11-15-oled-keyword-reasoning-design.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-15 — Enforced unconditional BLE Provisioning mode for Wi-Fi onboarding: removed SoftAP captive-portal fallback and `#if CONFIG_BT_ENABLED` branching in `wifi_onboard_ble.c`, added compile-time check `#if !CONFIG_BT_ENABLED #error ...`, retired `wifi_onboard.c` from `main/CMakeLists.txt`, updated `docs/ble_prov.html` and `espet-backend/static/ble_prov.html` labels for better Wi-Fi onboarding familiarity, and added Bluetooth NimBLE defaults to `sdkconfig.defaults`; device now strictly and always enters BLE Provisioning mode whenever Wi-Fi is disconnected (files: main/onboard/wifi_onboard_ble.c, main/CMakeLists.txt, sdkconfig.defaults, docs/ble_prov.html, espet-backend/static/ble_prov.html, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-18 — Archived Feishu channel integration, added sdkconfig Kconfig toggle, and fixed outbound dispatch fallthrough bug: (1) Diagnosed and fixed outbound dispatch bug in `main/mimi.c` where `#if MIMI_CLOUD_LINK_ENABLE ... #else` accidentally stripped the Feishu channel check and caused all cloud-routed messages (`chat_id = -5358063159`) to unconditionally fall through to `feishu_send_message()` logging `ESP_ERR_INVALID_STATE`; decoupled channel branches so cloud replies terminate independently. (2) Created `main/Kconfig.projbuild` defining `CONFIG_ESPET_ENABLE_FEISHU` (default `n`), configured `CONFIG_ESPET_ENABLE_FEISHU=n` in `sdkconfig.defaults` and `sdkconfig.defaults.esp32s3`, and wired `MIMI_FEISHU_ENABLE` macro in `main/mimi_config.h`. (3) Completely guarded out Feishu tasks, credentials, and CLI commands (`feishu_bot.c`, `feishu_bot.h`, `serial_cli.c`, `wifi_onboard.c`, `onboard_html.h`) with safe inline stubs, saving RAM, sockets, and task stacks; updated dashboard channel status in `Device.tsx` (files: main/Kconfig.projbuild, sdkconfig.defaults, sdkconfig.defaults.esp32s3, main/mimi_config.h, main/mimi.c, main/channels/feishu/feishu_bot.h, main/channels/feishu/feishu_bot.c, main/cli/serial_cli.c, main/onboard/wifi_onboard.c, main/onboard/onboard_html.h, espet-backend/src/views/Device.tsx, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-18 — Optimized Wi-Fi boot startup and added 'forget_wifi' voice/chat reset tool: (1) Fixed boot connection failures and wasted retries: eliminated `wifi_manager_scan_and_print()` from `app_main` in `main/mimi.c` which previously forced `esp_wifi_disconnect()` and channel scan 10ms after station start (causing reasons 36, 202 AUTH_FAIL, and 205 CONNECTION_FAIL); added WPA2/WPA3 PMF capability (`pmf_cfg.capable = true`, `threshold.authmode = WIFI_AUTH_WPA2_PSK`) in `wifi_manager_start()`; replaced blocking `vTaskDelay()` in `event_handler` with non-blocking `esp_timer` (`s_reconnect_timer`) preventing `sys_evt` event loop freezes; stopped Wi-Fi cleanly in `wifi_manager_trigger_ble_prov()` before rebooting. (2) Reverted button 5s BLE hold to preserve pure push-to-talk: GPIO 41 button remains strictly short click = snapshot, hold = multimodal voice query. (3) Added `forget_wifi` local agent tool in `main/tools/tool_registry.c`: enables user to reset Wi-Fi by voice or chat ("forget wifi", "reset wifi"); tool delivers confirmation, erases NVS credentials via `wifi_manager_clear_credentials()`, and triggers delayed reboot into BLE Provisioning mode (files: main/mimi.c, main/wifi/wifi_manager.c, main/tools/button_handler.h, main/tools/button_handler.c, main/tools/tool_registry.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-18 — Integrated Telegram reply for Multimodal Vision Queries & implemented LLM-powered Dual-Output OLED Architecture: (1) Diagnosed and fixed Telegram reply delivery bug in `camera_router.py` where `gw.send_message()` threw an AttributeError (`TelegramGateway` method is `send_text()`); added `send_message = send_text` alias in `TelegramGateway` (`telegram_gateway.py`) and called `send_text()` so vision query answers are reliably delivered as '🤖 ESPET: ...' to the user's Telegram chat alongside the captured photo. (2) Implemented LLM-powered Dual-Output Architecture for OLED and Telegram/Speaker: updated Vision LLM system prompt in `camera_router.py` with structured JSON schema returning 2 concise ASCII lines (<= 16 chars each) in English/Pinyin for the physical 128x64 OLED display alongside the full conversational reply; added robust markdown/JSON extraction; returned `oled_l1`/`oled_l2` in `/api/camera/vision-query`. (3) Replaced heuristic stopword regex filter with asynchronous LLM-based OLED distillation in `oled_summarizer.py` (`extract_oled_keywords_llm`) running concurrently with edge-tts audio generation in `voice_router.py` with zero added latency. (4) Updated firmware `voice_client.h`/`voice_client.c` with `voice_client_vision_query_full` and updated `snap_process_task` in `mimi.c` to immediately display the LLM's distilled lines via `voice_client_speak_with_display()` during voice playback; verified clean firmware compilation and 13/13 backend unit tests passing (files: espet-backend/services/telegram_gateway.py, espet-backend/api/camera_router.py, espet-backend/services/oled_summarizer.py, espet-backend/api/voice_router.py, espet-backend/tests/test_oled_summarizer.py, espet-backend/tests/test_camera_vision.py, main/voice/voice_client.h, main/voice/voice_client.c, main/mimi.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-19 — Added Backend Server URL configuration via BLE Provisioning (Web Bluetooth): (1) Added optional 'Backend Server URL' input field in Web Bluetooth interface (`docs/ble_prov.html` and `espet-backend/static/ble_prov.html`), automatically transmitting custom JSON payload over BLE to ESPET endpoint `custom-config` before Wi-Fi credentials. (2) Implemented custom protocomm endpoint `custom-config` in `main/onboard/wifi_onboard_ble.c` storing validated backend URL to NVS namespace `backend_cfg` (`MIMI_NVS_BACKEND`, key `url`) or clearing it if empty. (3) Updated `backend_discovery.c` to check NVS for configured backend URL, immediately priming connection base URL and providing fast fallback on mobile hotspots where client mDNS multicast is filtered. (4) Synchronized `sdkconfig` to ensure Bluetooth and NimBLE defaults match `sdkconfig.defaults`; verified clean firmware build (files: docs/ble_prov.html, espet-backend/static/ble_prov.html, main/mimi_config.h, main/onboard/wifi_onboard_ble.c, main/sync/backend_discovery.c, sdkconfig, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-19 — Prioritized runtime NVS Wi-Fi credentials over compile-time secrets: updated `wifi_manager.c` (`wifi_manager_init` and `wifi_manager_has_credentials`) to check NVS first before falling back to `MIMI_SECRET_WIFI_SSID`, preventing hardcoded build secrets from overriding runtime BLE/CLI credentials upon reboot; cleared `MIMI_SECRET_WIFI_SSID` and `MIMI_SECRET_WIFI_PASS` in `main/mimi_secrets.h` to enforce pure BLE onboarding (files: main/wifi/wifi_manager.c, main/mimi_secrets.h, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-19 — Added TLS certificate bundle verification across all backend REST HTTP clients: attached `esp_crt_bundle_attach` across `tool_registry.c` (`/api/tools`, `/api/mcp/execute`), `config_sync.c` (`/api/config`), and `voice_client.c` (`/api/voice/tts`, `/api/voice/transcribe`, `/api/camera/vision-query`), resolving `ESP_ERR_MBEDTLS_SSL_SETUP_FAILED` [0x8017] when connecting to HTTPS backend cloud endpoints (files: main/tools/tool_registry.c, main/sync/config_sync.c, main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-19 — Resolved `esp_task_stack_is_sane_cache_disabled` panic when resolving backend URL from tasks with PSRAM stack: moved NVS backend URL resolution to boot-time `backend_discovery_init()` running on DRAM main task and made `backend_discovery_base_url()` 100% in-memory; tasks with PSRAM stacks (like `camera_stream_task` and `agent_loop_task`) never invoke SPI flash / NVS, eliminating flash cache disable assertion crashes (files: main/sync/backend_discovery.h, main/sync/backend_discovery.c, main/mimi.c, main/onboard/wifi_onboard_ble.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-19 — Fixed live camera streaming write timeout and WebSocket stability over WAN/TLS: increased frame send timeout in tool_camera.c from 200ms to 1500ms (pdMS_TO_TICKS(1500)) preventing esp_transport_poll_write(0) and connection aborts when streaming 30-50KB JPEG frames over cellular hotspot / WAN; boosted camera WebSocket task_stack to 8192 bytes and buffer_size to 16384 bytes for mbedTLS TLS handling; added sent <= 0 failure handling with 100ms yield and 1500ms reconnect backoff (files: main/tools/tool_camera.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-20 — Implemented ultra-low latency single-pass OLED summary architecture and audio-first dispatch: (1) Added prompt instructions in `context_builder.c` and `spiffs_data/config/SOUL.md` for the main agent model to output `[OLED: Line 1 | Line 2]` directly in its response, dropping distillation latency to 0ms and eliminating secondary LLM API roundtrips. (2) Implemented `extract_and_strip_oled_tag` on Core 1 in `agent_loop.c` to immediately display the 2-line summary on the 128x64 OLED upon LLM completion (<5ms visual feedback) and clean the tag in-place before saving to session history and outbound dispatch. (3) Added timed text hold and extend APIs in `display_status.{c,h}` keeping summary text visible throughout audio playback plus a 5-second buffer (min 8s total) before smoothly returning to the animated living eyes face. (4) Reordered outbound dispatch in `mimi.c` for voice system messages to speak audio immediately without waiting for Telegram network latency. (5) Removed blocking secondary LLM summarizer from espet-backend `/api/voice/tts` in `voice_router.py`, speeding up TTS synthesis by 1.5–3.0s (files: main/agent/context_builder.c, spiffs_data/config/SOUL.md, main/agent/agent_loop.c, main/display/display_status.h, main/display/display_status.c, main/voice/voice_client.c, main/mimi.c, espet-backend/api/voice_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-20 — Decoupled action logs, added 3-factor salience rubric, conflict-resolving upsert, working memory distillation, and context-aware RAG priming: (1) Decoupled tool action traces from vector RAG: created lightweight `action_logs` table (7-day rolling TTL) in `memory_db.py` for raw execution traces, purged noisy actions from `vec_memories` via `rag_service.delete_noisy_actions`, and restricted semantic event promotion strictly to high-salience mutations (emails sent, calendar events created) in `cloud_router.py`. (2) 3-Factor Salience Rubric & Conflict Resolution: upgraded `MemoryOrganizer` prompt with durability (>30 days), actionability, and user relevance criteria, and implemented `upsert_memory_with_conflict_resolution` in `rag_service.py` to update modified facts in-place and skip duplicates. (3) Context-Aware RAG Retrieval & Attention Priming: added pronoun/entity resolution from prior turns before vector queries in `cloud_router.py`, formatted retrieved facts into a prominent `## Established User Context (Priority: Follow Strictly)` banner, and maintained sub-15ms roundtrip latency. (4) Bounded Memory Distillation & Agent Tools: added `distill_working_memory` ensuring on-device SPIFFS `MEMORY.md` stays strictly <= 3 KB, exposed `GET /api/memory/actions` and `POST /api/memory/distill` endpoints in `memory_router.py`, and added `memory_update` and `memory_forget` MCP tools to `custom_tools.py` with full unit test coverage (files: espet-backend/services/memory_db.py, espet-backend/services/rag_service.py, espet-backend/services/memory_organizer.py, espet-backend/api/cloud_router.py, espet-backend/api/memory_router.py, espet-backend/api/custom_tools.py, espet-backend/tests/test_memory_system.py, espet-backend/tests/test_rag_service.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-20 — Fixed mic + camera concurrency lockout and implemented voice interruption / barge-in: decoupled VAD wake listener from agent thinking state (`s_busy`) in `voice_client.c` so listening remains active during tool execution and camera snapshots; added voice interruption APIs to abort in-flight LLM/tool turns and skip obsolete TTS; fixed manual recording state leak in `mimi.c` on glitch pulses in `on_camera_button_up(0)`; resolved INMP441 L/R auto-switch latch in `tool_audio.c`; added 35s thinking watchdog and 32s recording watchdog (files: main/agent/agent_loop.c, main/mimi.c, main/tools/tool_audio.c, main/voice/voice_client.c, main/voice/voice_client.h, docs/plans/p2011_fix_mic_camera_tradeoff_plan.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-20 — Implemented Voice Self-Modification Suite and Dynamic VAD Listening: (1) Dynamic VAD & Flexible Listening: extended utterance capture cap from 2.5s to 15s (`VOICE_MAX_RECORD_MS = 15000`) with unified 1200ms trailing silence cutoff (`CMD_SILENCE_MS = 1200`), allowing full conversational prompts to be captured without truncation in both one-shot and two-step wake modes. (2) Self-Modification Backend Tools: added `update_personality` (presets: default, robotic_pet, butler, scholar, or custom traits/rules), `update_user_profile` (name, language, timezone, preferences), `manage_memory` (unified vector RAG + on-device MEMORY.md working notes), `manage_skills` (CRUD + toggle for modular markdown skills), `manage_schedules` (cron jobs), and `manage_device_settings` (name/timezone) in `custom_tools.py`, directly updating `config_store.py` and pushing real-time WebSocket sync to the device. (3) Instant SPIFFS Synchronization: updated `tool_registry.c` to automatically trigger `config_sync_trigger()` upon execution of any self-modification tool, immediately reflecting changes in `/spiffs/config/` and `/spiffs/skills/` without waiting for the 5-minute sync timer. (4) System Prompt Guidance: updated `context_builder.c` instructing the ReAct agent on its autonomous self-modification authority and tools (files: main/voice/voice_client.c, espet-backend/api/custom_tools.py, main/tools/tool_registry.c, main/agent/context_builder.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-20 — Fixed audio recording latch on command timeout: added missing `tool_audio_capture_disarm()` in `voice_client.c` when wait-for-speech times out (3.5s) so `s_recording` is reset, allowing the timeout beep to play and preventing VAD listening from pausing indefinitely; added abort checks in `voice_run_command()`; updated feeder debug log labels (files: main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-20 — Real-Time Frontend Web UI, Backend & ESP32 Synchronization: (1) Hardware Identity in Remote Tools: updated `tool_remote_execute` in `main/tools/tool_registry.c` to read Wi-Fi STA MAC address (`ESP-%02X%02X...`) and send `X-Device-Id` HTTP header to `/api/mcp/execute`, guaranteeing remote tools target the active hardware device. (2) Backend Device Targeting & Web Broadcast: updated `espet-backend/api/mcp_router.py` to accept `X-Device-Id` and inject `device_id` into tool arguments; updated `espet-backend/services/device_registry.py` with absolute path resolution and online/MAC-derived device prioritization; updated `notify_device_sync` in `espet-backend/api/cloud_router.py` to broadcast `config_updated` frames to active browser WebSocket clients. (3) Byte-for-Byte Personality Alignment: aligned all 5 presets (`default`, `robotic_pet`, `butler`, `scholar`, `minimalist`) and alias dictionary in `espet-backend/api/custom_tools.py` with `Personality.tsx`, ensuring canonical matching activates the matching preset tag. (4) Reactive Web Dashboard: added lightweight `/api/config/version` polling (2.5s interval and on window focus) in `espet-backend/src/store.tsx`; updated `Personality.tsx` with strict `checked={isCurrentActive}` radio logic and reactive draft synchronization; updated `Profile.tsx`, `Memory.tsx`, and `Skills.tsx` with reactive `useEffect` hooks reloading drafts and data on version bumps; compiled SPA distribution via `npm run build:app` (files: main/tools/tool_registry.c, espet-backend/services/device_registry.py, espet-backend/api/mcp_router.py, espet-backend/api/cloud_router.py, espet-backend/api/custom_tools.py, espet-backend/src/api.ts, espet-backend/src/store.tsx, espet-backend/src/views/Personality.tsx, espet-backend/src/views/Profile.tsx, espet-backend/src/views/Memory.tsx, espet-backend/src/views/Skills.tsx, espet-backend/src/views/Device.tsx, espet-backend/static/vendor/app/**, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-27 — Removed voice interruption / barge-in mechanism and restored strict half-duplex turn-taking: removed `s_abort_requested` and `voice_client_{request_abort,is_abort_requested,clear_abort}` from `voice_client.{h,c}`, removed all abort checks from `voice_run_command()`, `voice_speak_internal()`, `agent_loop.c`, and `tool_audio_play_wav()` in `tool_audio.c`, restored `s_busy` gating in `voice_task()` so wake-word listening pauses cleanly during active turns while preserving hardware fixes (button-glitch disarm, INMP441 L/R restore, 32s/35s watchdogs, timeout disarm) (files: main/voice/voice_client.h, main/voice/voice_client.c, main/agent/agent_loop.c, main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-27 — Upgraded `/stt` into a full Voice & Speaker Hardware Debug and Regression Testing Bench: (1) Backend Debug & Speaker Control APIs: added `GET /api/voice/debug/config`, `GET /api/voice/debug/voices`, `POST /api/voice/debug/transcribe` (supports `use_last_capture`, WAV/PCM upload, `skip_pitch_fix`, `skip_denoise`, `skip_rms_gate`, `skip_confidence_gate`, and acoustic/logprob telemetry without mutating `last_capture.wav`), `POST /api/voice/debug/tts` (returns 16 kHz WAV with timing/format/OLED headers), and `POST /api/voice/debug/regression` (non-destructive suite covering wake-word parsing, PCM/WAV roundtrip, 8k→16k resampling, notch denoise, silence gate, synthetic Whisper check, TTS WAV contract, and TTS→STT loopback) in `espet-backend/api/voice_router.py`; fixed `vad_filter=False` retry segment assignment; added `tts_say_status` handling and `POST /api/cloud/tts-say` in `espet-backend/api/cloud_router.py` to trigger physical ESP32 MAX98357A speaker + OLED tests cleanly over `/ws/device`. (2) Debug Bench UI (`espet-backend/static/stt.html`): rebuilt `/stt` as a dense functional bench with device/API-key/VAD controls, live runtime config readout, ESP32 INMP441 capture + re-run STT, browser mic (16 kHz WAV) & file upload STT isolation, waveform canvases, browser TTS + ESP32 speaker playback + TTS→STT loopback, one-click regression runner, production contract verifier, and event log (files: espet-backend/api/voice_router.py, espet-backend/api/cloud_router.py, espet-backend/static/stt.html, espet-backend/tests/test_voice_debug_bench.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-27 — Fixed stale captured audio & progressive STT/audio lockouts across `/stt`, backend, and ESP32 firmware: (1) Backend Capture Isolation: added bounded per-capture WAV ring (`GET /api/voice/captures/{capture_id}`, `GET /api/voice/debug/last-result`) and atomic `os.replace` writes in `voice_router.py` (skipping `last_capture.wav` overwrites on silence/empty transcripts), attached exact `audio_url` + Whisper metrics to `POST /api/cloud/record/stop`, and added `POST /api/cloud/record/abort` in `cloud_router.py`. (2) `/stt` UI Fixes (`stt.html`): fixed `<audio>` element refresh (`cache: "no-store"`, `Blob` URL revocation, explicit `.load()`), eliminated double-Whisper re-transcription after `record/stop`, fixed `AudioContext` leak (`try/finally` close) on browser mic/file decode, and added **Force Reset Mic** button. (3) ESP32 Firmware Audio/CloudLink Hardening: replaced unescaped 512-byte `snprintf` in `cloud_link.c` with `cJSON` and moved `stt_trans`/`tts_say` worker stacks to PSRAM `xTaskCreateStatic`; added `s_manual_owner`/`s_pcm_locked` ownership guards and `tool_audio_manual_record_abort()` in `tool_audio.{c,h}` (plus `s_speaker_busy` check in `manual_record_start` and release hooks in `mimi.c` & `cloud_link.c`); paused `voice_task` during `tool_audio_is_manual_active()` and debounced `backend_discovery_invalidate()` to 3 consecutive failures in `voice_client.c` (files: espet-backend/api/voice_router.py, espet-backend/api/cloud_router.py, espet-backend/static/stt.html, espet-backend/tests/test_voice_debug_bench.py, main/tools/tool_audio.h, main/tools/tool_audio.c, main/channels/cloud_link/cloud_link.c, main/voice/voice_client.c, main/mimi.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-27 — Fixed speaker output failures, playback concurrency races, and destructive GPIO bus policy: (1) Generation-Scoped Wake-Word Barge-In: decoupled `s_vad_busy` from `s_agent_turn_active` in `voice_client.{h,c}` and added monotonic `uint32_t turn_gen` to `mimi_msg_t` (`message_bus.h`), propagated across `agent_loop.c` → `outbound_dispatch_task` (`mimi.c`) → `tool_audio_play_wav_turn()`, eliminating self-abort on `'Yes?'`, standalone `tts_say` / `snap_process_task` / `audio_spktest`, and newly woken commands while supporting clean barge-in without a 35s deaf window. (2) Speaker Session Refcounting & TX Serialization (`tool_audio.{h,c}`): derived `s_speaker_busy` under `portMUX_TYPE s_audio_mux` from refcounted `s_speaker_session_depth > 0 || s_playing || s_cache_clearing`, replaced `tool_audio_clear_cache()`'s unsafe `was_busy` restore, added non-recursive `s_tx_mutex` strictly around I2S TX writes, drained 160 ms of zero frames through TX DMA before unparking `mic_feeder_task`, wrapped `audio_spktest_execute()` in a continuous speaker session, and fixed WAV `fmt ` bounds check (`idx + 24 <= len`), unsigned sample shift, and `play_tone` volume check. (3) GPIO Policy & Pinout Docs: restricted `MIMI_GPIO_ALLOWED_CSV` (`gpio_policy.h`) to `"41,42"` protecting active I2S (`21,38,39,40`), OLED I2C (`1,2`), and Camera DVP (`4-18`) pins, removed legacy GPIO 38/39 pull-ups in `tool_gpio.c`, updated `tool_registry.c` `gpio_read_all` description, and aligned `AGENTS.md` and `.agent/ESPET_PINS.MD` (files: main/bus/message_bus.h, main/voice/voice_client.h, main/voice/voice_client.c, main/tools/tool_audio.h, main/tools/tool_audio.c, main/agent/agent_loop.c, main/mimi.c, main/tools/gpio_policy.h, main/tools/tool_gpio.c, main/tools/tool_registry.c, AGENTS.md, .agent/ESPET_PINS.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-27 — Fixed ESP32-S3 I2S0 full-duplex clock/GPIO-matrix split silencing MAX98357A speaker and aligned genuine 16 kHz RX capture: diagnosed in ESP-IDF v5.5.4 `i2s_std.c` that passing asymmetric `tx_cfg` (`I2S_STD_SLOT_BOTH`, `dout=21`) and `rx_cfg` (`I2S_STD_SLOT_LEFT`, `din=40`) failed the `memcmp` full-duplex check, leaving both channels as independent simplex Masters (`sig_loopback=0`) and causing `s_rx_handle` init to overwrite GPIO 38/39 (`BCLK`/`WS`) away from TX; unified `tool_audio_init()` (`main/tools/tool_audio.c`) onto a single `memset`-zeroed `i2s_std_config_t` (`I2S_STD_SLOT_BOTH`, `left_align=true`, `dout=21`, `din=40`) so TX runs as Master and RX runs as synchronized full-duplex Slave on shared `BCLK`/`WS`; updated `voice_hw_rate_8k` default to `False` in `espet-backend/config.py` and simplified `check_and_fix_pitch` in `espet-backend/api/voice_router.py` so genuine 16 kHz RX audio is not falsely stretched (files: main/tools/tool_audio.c, espet-backend/config.py, espet-backend/api/voice_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-27 — Fixed speaker lockout by background VAD, Wi-Fi transient disconnect BLE trap, and loopback backend URL provisioning: (1) Separated manual/timed recording (`s_manual_owner || s_timed_capture`) from preemptible background wake-word VAD capture in `main/tools/tool_audio.{c,h}` (`audio_preempt_vad_if_needed()`, `tool_audio_was_capture_preempted()`, wrapped `audio_play_tone` in a speaker session) and exited VAD capture loops cleanly on preemption in `main/voice/voice_client.c`, preventing `play_tone: busy (recording=1)` from blocking `audio_play_tone`, `audio_spktest`, and WAV playback during active VAD. (2) Updated `main/wifi/wifi_manager.c` and `main/mimi_config.h` (`MIMI_WIFI_MAX_RETRY=7`, `MIMI_WIFI_RUNTIME_RETRY_MAX_MS=30000`, `pmf_cfg.capable=true`) so transient runtime Wi-Fi drops keep retrying with backoff instead of rebooting into blocking BLE provisioning. (3) Added `backend_discovery_is_loopback_url()` in `main/sync/backend_discovery.{c,h}` (auto-ignoring/clearing `localhost`/`127.x`/`::1`/`0.0.0.0` in NVS on boot), rejected loopback URLs in `main/onboard/wifi_onboard_ble.c` and Web Bluetooth pages (`espet-backend/static/ble_prov.html`, `docs/ble_prov.html`), and added `set_backend <url|clear>` plus `backend_cfg` display/reset in `main/cli/serial_cli.c` (files: main/tools/tool_audio.h, main/tools/tool_audio.c, main/voice/voice_client.c, main/wifi/wifi_manager.c, main/mimi_config.h, main/sync/backend_discovery.h, main/sync/backend_discovery.c, main/onboard/wifi_onboard_ble.c, main/cli/serial_cli.c, espet-backend/static/ble_prov.html, docs/ble_prov.html, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-30 — Consolidated repository agent rules into single root `AGENTS.md` (#11): deleted obsolete `.agent/AGENTS.MD` and `.agent/AGENTS V2.MD`, and merged ESPET ("Expert" — Embodied ESP32 Pet) and TAR UMT FYP contributor context into `AGENTS.md` (files: AGENTS.md, .agent/AGENTS.MD, .agent/AGENTS V2.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-30 — Removed obsolete `mimi_secrets.h` compile-time secrets & `MIMI_SECRET_*` fallbacks (#13): deleted `main/mimi_secrets.h` and `main/mimi_secrets.h.example`, stripped `MIMI_SECRET_*` macro definitions and build-time fallback/override branches across `mimi_config.h`, `wifi_manager.c`, `llm_proxy.{h,c}` (also loading NVS `MIMI_NVS_KEY_MODEL` on init), `http_proxy.c`, `tool_web_search.c`, `telegram_bot.c`, `feishu_bot.c`, `wifi_onboard.c`, and `serial_cli.c` while preserving CMake `HOST_IP`/`BACKEND_IP` discovery, and updated `.gitignore`, `CONTRIBUTING.md`, `AGENTS.MD`, `skills/deploy/`, and active docs (files: main/mimi_secrets.h.example, main/mimi_config.h, main/wifi/wifi_manager.c, main/llm/llm_proxy.h, main/llm/llm_proxy.c, main/proxy/http_proxy.c, main/tools/tool_web_search.c, main/channels/telegram/telegram_bot.c, main/channels/feishu/feishu_bot.c, main/onboard/wifi_onboard.c, main/cli/serial_cli.c, .gitignore, AGENTS.MD, CONTRIBUTING.md, .agents/skills/espet-build-flash/SKILL.md, skills/deploy/SKILL.md, skills/deploy/scripts/deploy.sh, skills/deploy/scripts/validate.sh, docs/WIFI_ONBOARDING_AP.md, docs/im-integration/README.md, docs/im-integration/FEISHU_SETUP.md, docs/tool-setup/README.md, docs/tool-setup/TAVILY_SETUP.md, main/channels/feishu/README.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-30 — Rebranded `README.md` to ESPET and removed translated variants (#12): deleted `README_CN.md` and `README_JA.md`, rewrote root `README.md` with ESPET ("Expert" — Embodied ESP32 Pet) branding, navbar logo (`espet-backend/static/brand/espet_logo.jpg`), portfolio README layout, latest full-duplex voice/vision/Cloud Link/React 19 modules, hardware pinout & NVS/BLE Quick Start, TAR UMT FYP attribution (Cham Herman, Jeff Wong), and MimiClaw/OpenClaw acknowledgments (files: README.md, README_CN.md, README_JA.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-30 — Resolved two-axis code review findings for #11–#13: normalized root `AGENTS.MD` casing to `AGENTS.md`, fixed `README.md` Serial CLI prompt from `mimi>` to `espet>`, updated `docs/ARCHITECTURE.md` to remove stale `mimi_secrets.h` documentation, and fixed `json_add_effective_config()` in `main/onboard/wifi_onboard.c` to treat empty NVS strings as unset before falling back to `default_val` (files: AGENTS.md, README.md, docs/ARCHITECTURE.md, main/onboard/wifi_onboard.c, .agents/skills/espet-build-flash/SKILL.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-30 — Replaced all Unicode emojis in `README.md` with local SVG icons under `docs/assets/icons/*.svg` (files: README.md, docs/assets/icons/*.svg, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-30 — Parallelized multi-modal output pipeline (OLED + Speaker TTS + Telegram/Cloud Chat) so outputs execute concurrently without blocking each other: (1) Added dedicated PSRAM-stacked `voice_tts` FreeRTOS worker + `s_tts_queue` (`voice_client_speak_async_turn()`) in `main/voice/voice_client.{h,c}`, updated `voice_speak_internal()` to show OLED text immediately before blocking on `/api/voice/tts` HTTP fetch, and queued inbound voice turns before sending Telegram echoes; (2) Updated `main/agent/agent_loop.c` to push final replies to `s_outbound_queue` immediately after updating OLED (concurrently with SPIFFS `session_append()`); (3) Refactored `outbound_dispatch_task()` in `main/mimi.c` (`dispatch_voice_turn_async()` + `send_with_retries()`) so `MIMI_CHAN_SYSTEM` ("voice"), `MIMI_CHAN_TELEGRAM`, and `MIMI_CHAN_CLOUD` enqueue TTS asynchronously (<1 ms) and immediately dispatch Telegram/Cloud chat in parallel instead of waiting for WAV playback; (4) Parallelized Telegram photo upload with Vision LLM inference and Telegram/Web Chat reply broadcast in `espet-backend/api/camera_router.py` (files: main/voice/voice_client.h, main/voice/voice_client.c, main/agent/agent_loop.c, main/mimi.c, espet-backend/api/camera_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-30 — Removed retired SoftAP captive-portal onboarding code & docs and standardized documentation on BLE Wi-Fi provisioning: deleted `main/onboard/wifi_onboard.{c,h}`, `main/onboard/onboard_html.h`, and `docs/WIFI_ONBOARDING_AP.md`; stripped unused `MIMI_ONBOARD_*` macros from `main/mimi_config.h`; wrote `docs/WIFI_BLE_PROVISIONING.md`; updated `README.md`, `AGENTS.md`, `docs/ARCHITECTURE.md`, `docs/tool-setup/README.md`, and `.agent/SYSTEM_OVERVIEW.md` (files: docs/WIFI_BLE_PROVISIONING.md, docs/WIFI_ONBOARDING_AP.md, main/onboard/wifi_onboard.c, main/onboard/wifi_onboard.h, main/onboard/onboard_html.h, main/mimi_config.h, README.md, AGENTS.md, docs/ARCHITECTURE.md, docs/tool-setup/README.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-30 — Fixed long-term RAG memory deletion UX & safety across backend, agent tools, and Memory dashboard: (1) Added `allow_agent_memory_delete` policy toggle (default `False`) in `espet-backend/config.py` and `services/gateway_settings.py`, plus transactional `delete_memories_by_ids()` and `delete_all_memories()` in `services/rag_service.py`; (2) Added `GET/PUT /api/memory/settings`, `POST /api/memory/delete-batch`, and `POST /api/memory/delete-all` enforcing exact typed confirmation phrases in `api/memory_router.py`; (3) Added `memory_list` / `clear_all` support and substring fallback in `api/custom_tools.py` + `main/agent/context_builder.c`, gating all agent RAG deletions behind `allow_agent_memory_delete` and requiring `confirm=true` for full wipes instead of failing silently via thresholded vector search; (4) Added **Allow Agent to Delete Memories** switch, multi-select checkboxes, **Delete Selected**, **Delete All**, and typed-sentence confirmation modal in `espet-backend/src/views/Memory.tsx` + `src/api.ts` + `DESIGN.MD` (files: espet-backend/config.py, espet-backend/services/gateway_settings.py, espet-backend/services/rag_service.py, espet-backend/api/memory_router.py, espet-backend/api/custom_tools.py, espet-backend/src/api.ts, espet-backend/src/views/Memory.tsx, espet-backend/tests/test_memory_system.py, espet-backend/static/vendor/app/, espet-backend/static/index.html, main/agent/context_builder.c, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-30 — Fixed `Failed to create snap_process_task` internal-SRAM exhaustion on camera button press: converted `snap_process_task` in `main/mimi.c` into a persistent static worker (`snap_worker_task` + `s_snap_queue`, 16 KB stack in PSRAM via `xTaskCreateStatic`, pre-started in `app_main()` before Wi-Fi/services fragment DRAM) so button releases enqueue jobs without allocating internal SRAM; trimmed `button_task` stack in `main/tools/button_handler.c` from 16 KB to 6 KB (with `pdPASS` check) freeing 10 KB of internal SRAM (files: main/mimi.c, main/tools/button_handler.c, AGENTS.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-30 — Engineered cross-channel unified session context & STT repair with zero outbound I/O delay: (1) Unified interactive owner session (`MIMI_UNIFIED_SESSION_ID = "main"` / `/spiffs/sessions/tg_main.jsonl`) with FreeRTOS mutex locking in `main/memory/session_mgr.{h,c}` across Voice, Camera+Voice, Telegram, Web Chat, WebSocket, and CLI (keeping `cron`/`heartbeat` isolated); (2) Tagged user messages with origin prefixes (`[via voice, STT transcript]`, `[via telegram]`, `[via web_chat]`), recorded compact `[Tools executed: ...]` breadcrumbs inside `main/agent/agent_loop.c` **after** pushing outbound OLED/TTS/Telegram replies, appended Camera+Voice Q&A turns post-playback in `main/mimi.c`, resolved Telegram target `chat_id` for voice-created `cron_add` jobs, and added STT correction rules in `main/agent/context_builder.c`; (3) Added `X-STT-Mode: command` (`voice_client_transcribe_with_mode()`) in `main/voice/voice_client.{h,c}` + 60s-cached entity hint `initial_prompt` (excluding wake words) in `espet-backend/api/voice_router.py`, plus origin-prefix stripping, correction-clue RAG reformulation, and conditional `list_recent_actions()` injection in `espet-backend/api/cloud_router.py` (`espet-backend/tests/test_context_engineering.py`) (files: main/memory/session_mgr.h, main/memory/session_mgr.c, main/agent/agent_loop.c, main/agent/context_builder.c, main/mimi.c, main/voice/voice_client.h, main/voice/voice_client.c, espet-backend/api/voice_router.py, espet-backend/api/cloud_router.py, espet-backend/tests/test_context_engineering.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-11-30 — Cleaned up README, MIT LICENSE, ESP-IDF `v5.5.4` pinning, and deleted retired 3D avatar & contributing files: deleted `espet-backend/tools/toy-entry.js`, `espet-backend/static/vendor/toy.bundle.js`, `espet-backend/static/vendor/models/robot.glb`, `espet-backend/src/components/ToyAvatar.tsx`, `espet-backend/src/views/Agent.tsx`, `espet-backend/src/views/avatar.ts`, and `CONTRIBUTING.md`; removed `/api/ui/avatar` endpoints and `config_store` avatar helpers (`get_avatar`/`update_avatar`), removed `three`/`build:vendor` from `espet-backend/package.json` and `AvatarState` from `src/{types.ts,api.ts}` and rebuilt `static/vendor/app/`; updated `README.md` (removed `Role & Focus`, FYP wording, contributing link, and 3D references; linked `@jeffwgg`), updated `LICENSE` to `ChamHerman`, and pinned ESP-IDF to `v5.5.4` across `README.md`, `AGENTS.md`, `.github/workflows/{build,release}.yml`, `scripts/*.sh`, and `skills/deploy/SKILL.md` (files: README.md, LICENSE, AGENTS.md, CONTRIBUTING.md, .github/workflows/build.yml, .github/workflows/release.yml, scripts/*.sh, skills/deploy/SKILL.md, espet-backend/package.json, espet-backend/README.md, espet-backend/config_store.py, espet-backend/api/config_router.py, espet-backend/src/{types.ts,api.ts}, espet-backend/static/index.html, espet-backend/static/vendor/**, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Increased the firmware's remote tool response buffer from 4 KiB to 16 KiB in PSRAM and added explicit errors for oversized HTTP responses, malformed execution responses, and results that exceed the caller's output buffer (files: main/tools/tool_registry.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Added GitHub and Lucidchart MCP connections, live access to all discovered read/write tools, and bounded tools for catalog discovery and result paging (files: espet-backend/mcp/, espet-backend/api/, espet-backend/src/, main/agent/agent_loop.c, main/tools/tool_registry.c, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Displayed `ESPETing...` as OLED text while the agent processes a request and used the same working notice for Telegram, with silent delivery and Cloud Link spinner support (files: main/mimi_config.h, main/agent/agent_loop.c, main/mimi.c, main/voice/voice_client.c, espet-backend/api/cloud_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Standardized Dashboard tool card heights and added a Read more modal for descriptions that overflow (files: espet-backend/src/views/Tools.tsx, espet-backend/src/global.css, espet-backend/api/tools_router.py, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Made a blank Backend URL in BLE setup clear the saved URL so ESPET can discover the backend over mDNS after joining Wi-Fi (files: docs/ble_prov.html, espet-backend/static/ble_prov.html, docs/WIFI_BLE_PROVISIONING.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Split the BLE provisioning form into Wi-Fi and Backend sections with a shared Save & Connect action (files: docs/ble_prov.html, espet-backend/static/ble_prov.html, docs/WIFI_BLE_PROVISIONING.md, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Added Start BLE over USB and temporary backend-only provisioning so users can save or clear the backend URL while retaining Wi-Fi credentials (files: main/onboard/wifi_onboard_ble.c, main/onboard/wifi_onboard_ble.h, main/cli/serial_cli.c, main/mimi.c, main/CMakeLists.txt, main/sync/backend_discovery.c, main/sync/backend_discovery.h, docs/ble_prov.html, espet-backend/static/ble_prov.html, docs/WIFI_BLE_PROVISIONING.md, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Replaced the USB wake button with automatic backend-only BLE recovery after startup health checks fail, retaining saved Wi-Fi and limiting recovery to one session until reset (files: main/sync/config_sync.c, main/onboard/wifi_onboard_ble.c, main/onboard/wifi_onboard_ble.h, main/mimi.c, main/cli/serial_cli.c, docs/ble_prov.html, espet-backend/static/ble_prov.html, docs/WIFI_BLE_PROVISIONING.md, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Kept the saved backend URL when Wi-Fi provisioning is submitted with a blank URL. Backend-only setup still uses blank to select automatic discovery (files: docs/ble_prov.html, espet-backend/static/ble_prov.html, docs/WIFI_BLE_PROVISIONING.md, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Added verified LAN backend fallback before automatic BLE recovery. LAN fallback is temporary and only an explicit save or clear changes the manual URL (files: main/sync/backend_discovery.c, main/sync/backend_discovery.h, main/sync/config_sync.c, docs/WIFI_BLE_PROVISIONING.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Animated the OLED's `ESPETing` ellipsis during agent processing using the existing display task (files: main/display/display_face.c, main/display/display_face.h, main/display/display_status.c, main/mimi_config.h, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Removed startup retry waits before backend-only BLE recovery. ESPET now opens recovery as soon as the current URL check and one LAN discovery pass fail (files: main/mimi.c, main/sync/backend_discovery.c, main/sync/backend_discovery.h, main/sync/config_sync.c, docs/WIFI_BLE_PROVISIONING.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Renamed the Home dashboard card to MCP servers (files: espet-backend/src/views/Home.tsx, espet-backend/static/vendor/app/, espet-backend/static/index.html, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Added the MCP Marketplace with Browse and Installed views, public HTTPS custom servers, encrypted connection persistence, and live tool discovery (files: espet-backend/mcp/, espet-backend/api/integrations_router.py, espet-backend/src/, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Ranked MCP searches by tool-name relevance and added Lucidchart discovery guidance for creating populated diagrams and finding existing-document editing tools (files: espet-backend/mcp/agent_tools.py, espet-backend/tests/test_mcp_integrations.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Added a live official MCP Registry catalog to Marketplace Explore with search, pagination, compatibility labels, and prefilled connection details (files: espet-backend/mcp/registry_browser.py, espet-backend/mcp/integrations.py, espet-backend/api/integrations_router.py, espet-backend/src/, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Recovered from overly specific MCP searches with partial matches and Lucid diagram discovery hints (files: espet-backend/mcp/agent_tools.py, espet-backend/tests/test_mcp_integrations.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Moved the MCP Registry list, search, and pagination into an Explore modal opened from beside Add custom MCP (files: espet-backend/src/views/Integrations.tsx, espet-backend/src/views/RegistryExplore.tsx, espet-backend/src/global.css, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Prioritized diagram creation and script discovery on keyword-free Lucid catalog requests (files: espet-backend/mcp/agent_tools.py, espet-backend/tests/test_mcp_integrations.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Supplied live Lucid drawing capabilities in the cloud relay before the model decides whether to call tools (files: espet-backend/api/cloud_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Added device-scoped polling for slow Lucid diagram creation (files: espet-backend/mcp/agent_tools.py, espet-backend/mcp/integrations.py, espet-backend/mcp/streamable.py, espet-backend/api/mcp_router.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Retried verified LAN backend discovery during runtime unavailability, including when a failed manual URL remains saved after the startup recovery window (files: main/sync/config_sync.c, docs/WIFI_BLE_PROVISIONING.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-01 — Fixed the backend recovery reboot loop by retaining the BLE request and one-session limit across software resets. Intentional Wi-Fi shutdown no longer reports a connection failure (files: main/onboard/wifi_onboard_ble.c, main/mimi.c, main/wifi/wifi_manager.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-02 — Enabled Wi-Fi changes during BLE backend recovery and explicit LAN discovery selection (files: main/onboard/wifi_onboard_ble.{c,h}, docs/ble_prov.html, espet-backend/static/ble_prov.html, docs/WIFI_BLE_PROVISIONING.md, DESIGN.MD).
- 2026-12-02 — Delivered complete cached tool schemas and Lucid references to the cloud model within a bounded prompt budget, avoiding tool rounds spent reading device-sized pages (files: espet-backend/mcp/agent_tools.py, espet-backend/api/cloud_router.py, espet-backend/api/mcp_router.py, espet-backend/tests/test_mcp_integrations.py).
- 2026-12-02 — Generalized MCP reasoning and execution reliability across all connected MCP servers: replaced Lucid-only relay prompt injection with universal live catalog guidance (`_add_connected_mcp_capabilities`), added `Integrations.resolve()` auto-resolution and closest-match hints for unprefixed/misspelled `tool_id`s, added argument hints on schema/parameter errors, raised sync MCP wait/timeouts (`PENDING_WAIT_SECONDS = 25.0`, 30s general MCP call timeout, 45s firmware remote tool HTTP timeout), raised `MIMI_AGENT_MAX_TOOL_ITER` to 16, and added a final tool-free summary pass in `agent_loop.c` (files: espet-backend/mcp/integrations.py, espet-backend/mcp/agent_tools.py, espet-backend/api/cloud_router.py, espet-backend/tests/test_mcp_integrations.py, main/mimi_config.h, main/tools/tool_registry.c, main/agent/agent_loop.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-02 — Upgraded cloud MCP execution to Dynamic Top-K Direct Tool Injection: `_add_connected_mcp_capabilities()` now scores connected MCP tools against the user query and injects up to 15 full OpenAI function schemas (within a 28 KB budget) directly into `body["tools"]`, `POST /api/mcp/execute` directly routes `provider__tool` calls through `use_tool()` without requiring the `mcp_use_tool` wrapper (keeping `mcp_find_tools`/`mcp_get_tool`/`mcp_read_result` as fallback), and expanded `llm_tool_call_t.name` from 32 to 128 bytes so long MCP tool IDs are not truncated on ESP32 (files: espet-backend/api/cloud_router.py, espet-backend/api/mcp_router.py, espet-backend/tests/test_mcp_integrations.py, main/llm/llm_proxy.h, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-02 — Moved spoken wake Telegram notices to the nonblocking outbound queue and split wake/follow-up silence thresholds for the first 700/900 ms trial (files: main/voice/voice_client.c, main/bus/message_bus.{c,h}, main/mimi.c, main/channels/telegram/telegram_bot.{c,h}).
- 2026-12-02 — Switched the local wake trial to “嘿 ABC” / “Hey ABC” and handled Chinese sentence punctuation on wake-only transcripts (files: espet-backend/.env, espet-backend/api/voice_router.py).
- 2026-12-02 — Displayed “Say command” as OLED text when follow-up capture is armed, keeping the listening animation during the wake acknowledgement (files: main/display/display_status.c).

- 2026-12-02 — Connected saved Device names and optional spoken aliases to wake matching, with a dashboard dictionary advisory. Existing devices use the environment list until Device settings are saved (files: voice_router.py, config_router.py, config_store.py, Device.tsx).
- 2026-12-02 — Simplified the Camera page by removing FPS and rotation controls, their readouts, and the gesture instruction footer (files: Camera.tsx, DESIGN.MD).
- 2026-12-02 — Replaced the Device settings voice-debug link and free-text pronunciation with dictionary suggestions. The selected pronunciation controls wake matching while the device display name stays intact (files: Device.tsx, config_router.py, voice_router.py, DESIGN.MD).
- 2026-12-02 — Moved MCP Marketplace and Tools to the bottom of Home, removed the separate MCP server and available-tool cards, and left System for device settings (files: Home.tsx, SystemPage.tsx, App.tsx, routes.ts).
- 2026-12-02 — Paused live and owner-watch camera stream frames during two-step voice capture and transcription (files: main/tools/tool_camera.{c,h}, main/voice/voice_client.c).
- 2026-12-02 — Ended follow-up recordings after two seconds below the energy threshold and added rate-limited command RMS, threshold, and quiet-time logs (files: main/voice/voice_client.c).
- 2026-12-03 — Added Oracle Cloud SG (2 OCPU / 8 GB ARM64) + Kiri + Host Caddy production backend deployment stack and CI/CD pipeline (#16–#19): created ARM64-cached `espet-backend/Dockerfile`, single-service loopback `espet-backend/docker-compose.yml` (with `./data`, `./db`, `./.env:ro`, `./.cache` mounts), `.dockerignore`, and STT CPU defaults in `.env.example` (#16); added `espet-backend/deploy/Caddyfile` for zero-tunnel Let's Encrypt HTTPS/WSS streaming (#17); added `.github/workflows/deploy-backend.yml` SSH auto-deploy + `/health` gate (#18); wrote `docs/ORACLE_KIRI_DEPLOYMENT.md`, added deployment contract tests in `espet-backend/tests/test_deploy_config.py`, and updated `.agent/SYSTEM_OVERVIEW.md` (#19) (files: espet-backend/Dockerfile, espet-backend/docker-compose.yml, espet-backend/.dockerignore, espet-backend/.env.example, espet-backend/deploy/Caddyfile, .github/workflows/deploy-backend.yml, espet-backend/tests/test_deploy_config.py, docs/ORACLE_KIRI_DEPLOYMENT.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-03 — Capped pre-confirmation wake audio at two seconds including pre-roll and retained the existing follow-up command timing (files: main/voice/voice_client.c).
- 2026-12-03 — Restored the voice timing from the camera-pause release, including the original wake cap and follow-up command endpointing (files: main/voice/voice_client.c).

- 2026-12-03 — Added short-command endpointing after two seconds of silence and six-second wake-free follow-ups after local voice replies (files: main/voice/voice_client.c, main/voice/command_endpoint.h, tests/voice/test_command_endpoint.c).

- 2026-12-03 — Routed microphone greetings locally and standalone knowledge questions through compact requests with full-agent escalation (files: main/agent/agent_loop.c, main/agent/voice_route.{c,h}, main/llm/llm_proxy.{c,h}, main/channels/cloud_link/cloud_link.{c,h}, main/CMakeLists.txt, espet-backend/api/cloud_router.py, espet-backend/tests/test_context_engineering.py, tests/agent/test_voice_route.c).

- 2026-12-03 — Replaced fixed voice replies and phrase routing with model-directed conversation, bounded profile and recent history, and on-demand tool access (files: main/agent/agent_loop.c, main/agent/voice_context.{c,h}, main/memory/session_mgr.{c,h}, main/llm/llm_proxy.{c,h}, main/voice/voice_client.{c,h}, main/CMakeLists.txt, tests/agent/test_voice_context.c, espet-backend/tests/test_context_engineering.py).

- 2026-12-03 — Enabled continuous low-FPS gesture detection with the Camera page closed, sharing the stream with live viewers and timed owner samples and preserving gesture cooldowns (files: espet-backend/api/camera_router.py, espet-backend/services/camera_processor.py, espet-backend/services/camera_vision_ai.py, espet-backend/src/views/Camera.tsx, espet-backend/static/index.html, espet-backend/static/vendor/app/, espet-backend/tests/test_background_gestures.py).
- 2026-12-03 — Replaced timed gesture cooldowns with one action per hold and re-arming after two neutral samples in standby and live modes (files: espet-backend/services/camera_processor.py, espet-backend/services/camera_vision_ai.py, espet-backend/services/owner_face_service.py, espet-backend/tests/test_background_gestures.py).

- 2026-12-03 — Removed the fixed 450 ms wake acknowledgement delay so spoken and gesture wake arm command capture and show “Say command” directly after playback and mic cleanup (files: main/voice/voice_client.c, .agent/SYSTEM_OVERVIEW.md).

- 2026-12-03 — Added a persisted System speaker voice setting. Production TTS uses it for new replies, and devices refresh the cached wake acknowledgement at startup (files: config_router.py, config_store.py, voice_router.py, Device.tsx, api.ts, types.ts).

- 2026-12-03 — Replaced Chinese dashboard and gateway messages with English and added master-password dashboard sessions, sign-out, and browser API authentication (files: auth/dashboard_auth.py, auth/device_auth.py, api/ui_router.py, api/cloud_router.py, api/camera_router.py, main.py, src/, static/, DESIGN.MD).

- 2026-12-03 — Fixed the camera-button reset after Telegram delivery and voice playback by reserving the snapshot worker stack in internal RAM for SPIFFS session access (files: main/mimi.c, AGENTS.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-03 — Expanded `docs/ORACLE_KIRI_DEPLOYMENT.md` into the complete end-to-end deployment source of truth, adding hosting/tunnel/Kiri architectural comparisons, `iptables` `172.16.0.0/12` container-bridge rules, `/home/ubuntu/espet` ownership guidance, and the full production troubleshooting log (files: docs/ORACLE_KIRI_DEPLOYMENT.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-03 — Enabled Face AI (`insightface`, `onnxruntime`, `opencv-python-headless`) in `espet-backend/requirements.txt` and added persistent `./.cache/insightface:/root/.insightface` volume mount in `espet-backend/docker-compose.yml` & `Dockerfile` (files: espet-backend/requirements.txt, espet-backend/Dockerfile, espet-backend/docker-compose.yml, espet-backend/tests/test_deploy_config.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-03 — Enabled Hand Gesture AI (`mediapipe>=1.0.0` in `espet-backend/requirements.txt`) and added automatic one-time download of `gesture_recognizer.task` into `data/models/` in `espet-backend/services/camera_vision_ai.py` (files: espet-backend/requirements.txt, espet-backend/services/camera_vision_ai.py, espet-backend/tests/test_deploy_config.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-03 — Added `libgl1`, `libglib2.0-0`, `libgles2`, and `libegl1` system libraries to `espet-backend/Dockerfile` for MediaPipe `GestureRecognizer` runtime on `python:3.11-slim-bookworm` (files: espet-backend/Dockerfile, espet-backend/tests/test_deploy_config.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-03 — Replaced the `esp_timer` Wi-Fi reconnect callback in `main/wifi/wifi_manager.c` with a dedicated `wifi_reconn` FreeRTOS task (exponential backoff delay capped at `MIMI_WIFI_RUNTIME_RETRY_MAX_MS=15000`, `MIMI_WIFI_CONNECT_TIMEOUT_MS=15000` per-attempt connect/DHCP timeout, `esp_wifi_connect()` error & `IP_EVENT_STA_LOST_IP` handling, periodic STA stop/start driver cycling every 5 consecutive runtime failures, finite `MIMI_WIFI_MAX_RETRY` boot fallback to BLE vs infinite runtime reconnect once connected, and OLED `"WiFi Connected"` -> idle recovery on `IP_EVENT_STA_GOT_IP`) (files: main/wifi/wifi_manager.c, main/mimi_config.h, main/mimi.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-03 — Fixed Scheduled Jobs / Cron CRUD, timezone alignment, and on-device execution across Dashboard, Backend, and ESP32 firmware: (1) Fixed `espet-backend/src/views/Schedule.tsx` single-child `<Form.Item noStyle><Switch /></Form.Item>` binding + modal `useEffect` sync so New Job defaults `Enabled` ON and Edit Job renders exact state/custom intervals, and replaced UTC `.toISOString().slice(0, 16)` with exact `at_epoch` + local `YYYY-MM-DDTHH:mm:ss` formatting (`Schedule.tsx`, `config_store.py`, rebuilt `static/vendor/app/`); (2) Upgraded `manage_schedules` in `espet-backend/api/custom_tools.py` to full CRUD (`create`, `list`, `update`, `toggle`, `delete`) with parameter aliases, `ZoneInfo(device_tz)` conversion, and error handling, plus real-time `broadcast_config_updated` & `device_job_deleted` WS sync in `espet-backend/api/cloud_router.py`; (3) Added `cron_update` (`main/tools/tool_cron.{h,c}`, `main/cron/cron_service.{h,c}`, `main/tools/tool_registry.c`), preserved unchanged `next_run`/`last_run` in `main/sync/config_sync.c`, tightened cron tick to `10s` (`main/mimi_config.h`), routed `system:cron` replies to speaker TTS (`main/mimi.c`), clarified voice/agent schedule prompts (`voice_context.c`, `context_builder.c`, `agent_loop.c`), and added `espet-backend/tests/test_cron_schedules.py` (files: espet-backend/src/views/Schedule.tsx, espet-backend/src/store.tsx, espet-backend/static/index.html, espet-backend/static/vendor/app/, espet-backend/config_store.py, espet-backend/api/cloud_router.py, espet-backend/api/custom_tools.py, espet-backend/tests/test_cron_schedules.py, main/mimi_config.h, main/mimi.c, main/cron/cron_service.{h,c}, main/tools/tool_cron.{h,c}, main/tools/tool_registry.c, main/channels/cloud_link/cloud_link.{h,c}, main/sync/config_sync.c, main/agent/{agent_loop.c,context_builder.c,voice_context.c}, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-03 — Hardened schedule tool reliability and sync across Cloud Relay and ESP32: added server-side `_ensure_manage_schedules_tool` + `tool_choice="required"` anti-hallucination retry in `espet-backend/api/cloud_router.py` when initial schedule/reminder turns produce text without a tool call; added `POST /api/config/report` HTTP fallback (`config_router.py`, `config_sync.{h,c}`), fixed `sync_once()` version check (`==` instead of `<=`) so switching/resetting backends never skips sections in `main/sync/config_sync.c`, added recursive mutex locking in `main/cron/cron_service.c`, and exposed `in_seconds`/`in_minutes` on `cron_add` (`tool_cron.c`, `tool_registry.c`) (files: espet-backend/api/cloud_router.py, espet-backend/api/config_router.py, espet-backend/tests/test_cron_schedules.py, main/sync/config_sync.{h,c}, main/cron/cron_service.c, main/tools/tool_cron.c, main/tools/tool_registry.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-03 — Added backend-authoritative cron execution and clock-skew protection: FastAPI lifespan runs a 2s scheduler (`run_cron_scheduler_tick` in `cloud_router.py`, `pop_due_jobs` + stale-report guard in `config_store.py`) that pushes `cron_fire` WS frames to the ESP32 and syncs `last_run`/`next_run`/auto-disable back to Dashboard & device (`cloud_link.c` enqueues `cron_fire` onto `message_bus_push_inbound`, `cron_service.c` keeps local timer as offline fallback and raises `cron_load_jobs` buffer limit to 16 KB); added `wifi_manager_on_server_clock_synced()` (`wifi_manager.{h,c}`, `config_sync.c`, `cloud_link.c`) to stop public `pool.ntp.org` SNTP and updated `tool_get_time.c` to read synced system time instead of overwriting `server_epoch` (files: espet-backend/config_store.py, espet-backend/api/cloud_router.py, espet-backend/main.py, espet-backend/tests/test_cron_schedules.py, main/wifi/wifi_manager.{h,c}, main/sync/config_sync.c, main/channels/cloud_link/cloud_link.c, main/tools/tool_get_time.c, main/cron/cron_service.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-04 — Migrated cron scheduling 100% to backend with `Asia/Kuala_Lumpur` timezone alignment, calendar cron, and Direct/Agent execution modes (Issue #23, decisions `1A`–`9A`): added `TZ=Asia/Kuala_Lumpur` + `tzdata` in `Dockerfile`/`docker-compose.yml` and injected live KL device clock into all `_llm_relay()` turns; added pure-Python 5-field `services/cron_expr.py`, lifted `config_store.py` bounds to `500` jobs / `80` name / `1000` message, stopped pushing `jobs` in `device_bundle()`, and added `execution_mode` (`"direct"` vs `"agent"`) + offline grace/Telegram handling; updated `manage_schedules` (`custom_tools.py`) with `cron_expr`/`daily_at`/`days_of_week`, `assume_local_if_z=True`, and auto-classification, and updated `cloud_router.py` with compact-voice `request_full_context` escalation, `tts_say`+`session_note` for direct reminders, `0.25s` burst pacing, and backend LLM+MCP fallback for offline Telegram agent jobs; updated `Schedule.tsx` + `types.ts` (rebuilt `static/vendor/app/`) with Daily/Weekly + Custom Cron + Direct/AI Task selectors; retired firmware `cron_*` tool registrations (`tool_registry.c`) and `/spiffs/cron.json` sync/upload (`config_sync.c`, `cloud_link.c`) while preserving `heartbeat_trigger()` (`cron_service.c`) and adding `session_note` logging in `tts_say_task_fn` (`cloud_link.c`); documented decisions in `docs/CRON_ARCHITECTURE_DECISIONS.md` (files: espet-backend/Dockerfile, espet-backend/docker-compose.yml, espet-backend/services/cron_expr.py, espet-backend/config_store.py, espet-backend/api/custom_tools.py, espet-backend/api/cloud_router.py, espet-backend/src/types.ts, espet-backend/src/views/Schedule.tsx, espet-backend/static/index.html, espet-backend/static/vendor/app/, espet-backend/tests/test_cron_schedules.py, main/channels/cloud_link/cloud_link.c, main/tools/tool_registry.c, main/agent/context_builder.c, main/agent/agent_loop.c, main/cron/cron_service.c, main/sync/config_sync.c, docs/CRON_ARCHITECTURE_DECISIONS.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-04 — Fixed Dashboard job disappearance and added real-time app-wide sync: `broadcast_config_updated()` (`cloud_router.py`) now includes the fresh `jobs` array alongside `versions`; added `client.jobs()` (`src/api.ts`) and updated `loadConfig()` (`src/store.tsx`) to merge `/api/ui/jobs` so `GET /api/config` returning `jobs: []` no longer wipes UI jobs; added an app-wide `/api/cloud/ws/chat` WebSocket listener in `StoreProvider` so Voice, Telegram, and scheduler job updates reflect immediately in the UI (files: espet-backend/api/cloud_router.py, espet-backend/src/api.ts, espet-backend/src/store.tsx, espet-backend/static/index.html, espet-backend/static/vendor/app/, espet-backend/tests/test_cron_schedules.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-04 — Fixed infinite cron recursion and passive reminder classification (`direct` + `both` delivery): tightened `_AGENT_TASK_HINT_RE` and `_infer_execution_mode()` in `custom_tools.py` so passive human reminders (including `"Send reminder..."` or `"Ask Jeff to email..."`) stay `"direct"` even if the LLM passes `"agent"`; added `channel="both"` (`config_store.py`, `custom_tools.py`, `cloud_router.py`, `Schedule.tsx`, `types.ts`, `cloud_link.c`) for simultaneous OLED+Voice + Telegram reminders; tagged `cron_fire` turns with `is_cron_fire` (`message_bus.h`, `cloud_link.c`, `agent_loop.c` -> `[via scheduled_cron]:`) and stripped `manage_schedules` / schedule-enforcement in `cloud_router.py` on fired cron turns so scheduled jobs can never recursively re-schedule themselves (files: espet-backend/config_store.py, espet-backend/api/custom_tools.py, espet-backend/api/cloud_router.py, espet-backend/src/types.ts, espet-backend/src/views/Schedule.tsx, espet-backend/static/index.html, espet-backend/static/vendor/app/, espet-backend/tests/test_cron_schedules.py, main/bus/message_bus.h, main/channels/cloud_link/cloud_link.c, main/agent/agent_loop.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-04 — Made OLED + Voice + Telegram (`channel="both"`) the default output for all new jobs with Telegram-binding validation: replaced the single channel dropdown in `Schedule.tsx` with independent **OLED + Voice** and **Telegram** switches (both ON by default), exposed `telegram_chat_id` on `/api/devices` (`device_registry.py`), defaulted `channel="both"` in `create_job` (`config_router.py`), `execute_manage_schedules` (`custom_tools.py`), and `patch_tool_input_with_context` (`agent_loop.c`), and blocked default/`both` creation when no Telegram chat ID is bound to the target ESPET (allowing explicit OLED + Voice only `'system'`) (files: espet-backend/services/device_registry.py, espet-backend/api/config_router.py, espet-backend/api/custom_tools.py, espet-backend/src/api.ts, espet-backend/src/views/Schedule.tsx, espet-backend/static/index.html, espet-backend/static/vendor/app/, espet-backend/tests/test_cron_schedules.py, main/agent/agent_loop.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-04 — Added clean Direct Reminder text + `oled_text` support and Gmail recipient lookup/OAuth fallback: `config_store.py`, `custom_tools.py`, `cloud_router.py`, `Schedule.tsx`, and `types.ts` now store `oled_text` (<=16 chars) for `direct` jobs (`tts_say` `display_body`) and deterministically strip LLM prompt meta-instructions (`_clean_direct_reminder`) so Voice/Telegram deliver clean reminder wording; `execute_gmail_send_email` (`custom_tools.py`, `context_builder.c`) blocks `@example.com` placeholders, searches `user_md`/`soul_md`/`memory_md`/RAG memory for recipient clues, and emails the Google OAuth user a recipient-not-found notice if unknown (files: espet-backend/config_store.py, espet-backend/api/custom_tools.py, espet-backend/api/cloud_router.py, espet-backend/src/types.ts, espet-backend/src/views/Schedule.tsx, espet-backend/static/index.html, espet-backend/static/vendor/app/, espet-backend/tests/test_cron_schedules.py, main/agent/context_builder.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-03 — Added the ESPET evaluation runner and operator guide for WebSocket latency, burst and paced load, UART push-to-talk latency, device/backend tool timings, seeded history, heap stability, and manual outage/recovery tests with CSV output (files: scripts/benchmark_espet.py, scripts/benchmark_espet.md, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-04 — Updated the compact voice prompt to ask for clarification when an action or its target is unclear and escalate clear requests that need tools or additional context (files: main/agent/voice_context.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-04 — Added a Device settings speaker volume slider with persisted gain for new ESPET voice replies (files: espet-backend/src/views/Device.tsx, espet-backend/src/types.ts, espet-backend/src/api.ts, espet-backend/config_store.py, espet-backend/api/config_router.py, espet-backend/api/voice_router.py, DESIGN.MD).
- 2026-12-04 — Added sentence-based ESP32 TTS playback with one-segment background prefetch for voice replies and the hardware speaker test (files: main/voice/voice_client.c, main/voice/tts_segment.c, main/voice/tts_segment.h, main/CMakeLists.txt, tests/voice/test_tts_segment.c).
- 2026-12-04 — Fixed missing long Telegram replies in cloud mode by sending ordered text chunks within the Telegram message limit (files: espet-backend/services/telegram_gateway.py, espet-backend/tests/test_cloud_gateway.py).
- 2026-12-04 — Prevented a panic after direct cron playback by handing successful reminder history from the PSRAM TTS task to the internal-RAM outbound task for SPIFFS writes (files: main/channels/cloud_link/cloud_link.c, main/bus/message_bus.h, main/mimi.c).
- 2026-12-04 — Kept Web camera replies aligned with Telegram by attaching the photo to the vision answer and suppressing redundant standalone camera acknowledgements (files: espet-backend/api/camera_router.py, espet-backend/api/cloud_router.py, espet-backend/tests/test_camera_vision.py).
- 2026-12-04 — Added explicit per-device camera-button delivery settings, original-chat routing for camera requests, and OLED delivery status (files: espet-backend/api/camera_router.py, espet-backend/api/cloud_router.py, espet-backend/api/config_router.py, espet-backend/auth/dashboard_auth.py, espet-backend/config_store.py, espet-backend/src/views/Device.tsx, main/agent/agent_loop.c, main/voice/voice_client.c, main/tools/tool_registry.c, main/mimi.c, DESIGN.MD).
- 2026-12-04 — Removed the legacy browser-local device address controls and wired the Home cloud checklist to a boolean based on effective gateway configuration, including environment defaults and saved overrides (files: espet-backend/api/cloud_router.py, espet-backend/src/api.ts, espet-backend/src/views/Home.tsx, espet-backend/src/views/Device.tsx, espet-backend/tests/test_cloud_gateway.py, DESIGN.MD).
- 2026-12-04 — Automatically classified active task progress and durable facts after cloud conversational replies, replaced matched device scratchpad entries in place, and removed completed entries after durable conclusions were saved (files: espet-backend/api/cloud_router.py, espet-backend/config_store.py, espet-backend/services/memory_organizer.py, espet-backend/services/working_memory.py, espet-backend/services/rag_service.py, espet-backend/api/custom_tools.py, espet-backend/api/config_router.py, espet-backend/src/views/Memory.tsx, espet-backend/tests/test_working_memory.py, espet-backend/tests/test_context_engineering.py, espet-backend/tests/test_memory_system.py).
- 2026-12-04 — Removed all config-version wording and local-network framing from the Dashboard: deleted `StatusDock`/`StatusChips`/`ConfigChip` (fixed bottom-right chips and mobile top-bar chips) and the `maxVersion` store value, dropped `· vN` labels from Personality/Profile/Memory headers and the Device settings card, turned the Device "What the device pulls" table into a version-free sync list, reworded the transport note and Camera/Cloud/Hybrid copy to drop "LAN"/"local server", and updated `DESIGN.MD` §4/§6 accordingly (`versions` stays in the config bundle for sync reconcile only) (files: espet-backend/src/components/StatusChips.tsx, espet-backend/src/components/GlassNav.tsx, espet-backend/src/App.tsx, espet-backend/src/store.tsx, espet-backend/src/views/Device.tsx, espet-backend/src/views/Personality.tsx, espet-backend/src/views/Profile.tsx, espet-backend/src/views/Memory.tsx, espet-backend/src/views/Cloud.tsx, espet-backend/src/routes.ts, espet-backend/src/ui.tsx, espet-backend/static/vendor/app/, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-04 — Regrouped the System page (Device settings) from a single narrow column into labelled sections ("Identity", "Sync, audio & camera") laid out on the shared two-column `cols2` grid, moved the timezone/sync/volume/voice/camera hints under their controls, and right-aligned Save on its own row; documented the settings-form pattern in `DESIGN.MD` §4 (files: espet-backend/src/views/Device.tsx, DESIGN.MD, espet-backend/static/vendor/app/, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-04 — Enforced OLED, speaker, and Telegram delivery when a spoken schedule request leaves its outputs unspecified, and recognized wake-up phrasing during schedule tool enforcement (files: espet-backend/api/cloud_router.py, espet-backend/tests/test_cron_schedules.py).
- 2026-12-05 — Made the backend the only schedule engine and fixed recurring reminders: `_normalize_schedule_kind` now resolves an explicit interval before any absolute timestamp (`in_seconds` with `interval_s` is a first-fire delay), so "every 1 minute from now" stays `kind=every` instead of collapsing into a one-shot; interval + absolute time is rejected as ambiguous. Jobs gained `max_runs`/`run_count`/`completed_at`/`last_error`/`last_result`, the scheduler completes a job when its budget is spent and refunds a run on failed delivery, and `channel=email` delivers through the connected Gmail executor (10 s timeout, one retry) outside the store lock, including while the device is offline. Create/update/toggle return a receipt read back from the store (`verified`, `job`, `jobs_total`, `summary`) and duplicate creates dedupe. `POST /api/config/report` now rejects a `jobs` payload with 400, the `device_jobs_update`/`device_job_deleted` frames are ignored, and legacy `source="device"` jobs are dropped on load. Firmware: deleted `main/cron/cron_service.{c,h}` and `main/tools/tool_cron.{c,h}`; `heartbeat.c` owns a 3 KB / prio 3 / core 0 ticker task, `/spiffs/cron.json` is removed once at boot, and the `cron_start` console command became `heartbeat_start`. UI: job cards show run progress and a Completed badge, email targets, and the editor gained an email switch (exclusive with OLED/Telegram) plus a stop-after-N-runs field. (files: espet-backend/config_store.py, espet-backend/api/custom_tools.py, espet-backend/api/cloud_router.py, espet-backend/api/config_router.py, espet-backend/services/rag_service.py, espet-backend/requirements.txt, espet-backend/tests/test_cron_schedules.py, espet-backend/src/types.ts, espet-backend/src/views/Schedule.tsx, main/CMakeLists.txt, main/mimi.c, main/mimi_config.h, main/heartbeat/heartbeat.c, main/sync/config_sync.{c,h}, main/cli/serial_cli.c, main/agent/context_builder.c, main/cron/, main/tools/tool_cron.{c,h}, .agent/SYSTEM_OVERVIEW.md)
- 2026-12-05 — Made every backend and dashboard timestamp Kuala Lumpur time regardless of server or browser timezone: added `services/kl_time.py` (aware KL clock + `sqlite_utc_to_kl`), relabelled the zone-less UTC `CURRENT_TIMESTAMP` values returned by `rag_service.py` (memory rows, search hits, action logs) and `token_updated_at` as KL ISO 8601 instants, derived the working-note date from the KL clock instead of the process timezone, converted calendar briefing event times to KL explicitly (replacing the Linux-only `%-I`), and added `src/time.ts` so the dashboard renders all timestamps with `timeZone: Asia/Kuala_Lumpur` (Memory, Assistant, Camera, Schedule); added `tests/test_kl_time.py` (files: espet-backend/services/kl_time.py, espet-backend/services/rag_service.py, espet-backend/services/owner_briefing.py, espet-backend/api/custom_tools.py, espet-backend/api/auth_router.py, espet-backend/src/time.ts, espet-backend/src/views/Memory.tsx, espet-backend/src/views/AssistantPage.tsx, espet-backend/src/views/Camera.tsx, espet-backend/src/views/Schedule.tsx, espet-backend/static/index.html, espet-backend/static/vendor/app/, espet-backend/tests/test_kl_time.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-05 — Added a reproducible localhost long-term memory accuracy benchmark and evidence report, separating embedding rank, distance cutoff, and global candidate filtering (files: espet-backend/scripts/benchmark_memory_accuracy.py, espet-backend/scripts/memory_accuracy_workload.py, espet-backend/scripts/summarize_memory_accuracy.py, docs/long_term_memory_accuracy.md, docs/long_term_memory_accuracy.csv, docs/long_term_memory_onset.csv).
- 2026-12-05 — Fixed dashboard pagination jumps and a clipped page-size dropdown: Long-Term Memory paged through a single `loadMemoryPage(page, size)` entry point guarded by a request id, so antd's combined page/page-size `onChange` re-pulls once at the new size instead of mis-setting the page to the page size, and a stale response can no longer overwrite a newer one. While Memory fetches, the current rows stay in place at reduced opacity rather than swapping to a "Loading…" placeholder, keeping card height stable. `.espet-pagination` is now `position: relative; z-index: 5` with a dropdown z-index override so the size dropdown renders above the following glass card. Marketplace and Tools clamp the page when the result set shrinks instead of resetting on every keystroke (files: espet-backend/src/views/Memory.tsx, espet-backend/src/views/Integrations.tsx, espet-backend/src/views/Tools.tsx, espet-backend/src/global.css, espet-backend/static/index.html, espet-backend/static/vendor/app/, DESIGN.MD, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-05 — Kept page-size dropdowns in Long-Term Memory, MCP Marketplace, and Tools above adjacent glass cards, including Scheduled Jobs, by rendering the menus outside the card stack (files: espet-backend/src/views/Memory.tsx, espet-backend/src/views/Integrations.tsx, espet-backend/src/views/Tools.tsx, espet-backend/src/global.css, DESIGN.MD).
- 2026-12-05 — Prevented long Tools catalog descriptions from spilling over adjacent cards when switching pages. Previews stay within three lines and Read more opens the full text (files: espet-backend/src/views/Tools.tsx, espet-backend/src/global.css, DESIGN.MD).
- 2026-12-05 — Made saved settings and durable memory authoritative over chat history, applied dashboard profile edits on the next Cloud Link request, and prevented background extraction from overwriting newer profile edits (files: main/agent/, main/llm/llm_proxy.{c,h}, espet-backend/api/cloud_router.py, espet-backend/config_store.py, espet-backend/services/memory_organizer.py).
- 2026-12-05 — Separated personality preset selection from the saved preset and moved Apply to one button at the bottom right of the card (files: espet-backend/src/views/Personality.tsx, DESIGN.MD).
- 2026-12-05 — Removed Action from the Long-Term Memory dashboard filters and category picker. Existing Action records remain visible under All Categories and can be reassigned when edited (files: espet-backend/src/views/Memory.tsx, espet-backend/static/vendor/app/).
- 2026-12-05 — Simplified the Long-Term Memory dashboard, moved explanatory copy into info buttons, hid internal source names, and made page selection preserve other pages' selections (files: espet-backend/src/views/Memory.tsx, DESIGN.MD, espet-backend/static/vendor/app/).
- 2026-12-05 — Restored visible personality preset names next to their trait badges (files: espet-backend/src/views/Personality.tsx).
- 2026-12-05 — Rendered Working Memory as Markdown by default and restored the pencil icon on Edit Working Memory (files: espet-backend/src/views/Memory.tsx, DESIGN.MD).
- 2026-12-05 — Made dashboard Markdown previews more compact without changing raw editors or chat messages (files: espet-backend/src/components/MarkdownPreview.tsx, espet-backend/src/components/SourceField.tsx, espet-backend/src/views/Memory.tsx, DESIGN.MD).
- 2026-12-06 — Kept mobile Assistant controls clear of the section rail, simplified preset names and put mobile descriptions behind trait badges, and separated long-term memory search, browsing and management (files: espet-backend/src/App.tsx, espet-backend/src/global.css, espet-backend/src/components/AssistantHelp.tsx, espet-backend/src/views/{AssistantPage,Personality,Profile,Memory,Schedule}.tsx, DESIGN.MD, espet-backend/static/index.html, espet-backend/static/vendor/app/).
- 2026-12-06 — Restored category colors in the long-term memory list and search results without changing filters (files: espet-backend/src/views/Memory.tsx, DESIGN.MD).
- 2026-12-06 — Removed Daily Note from dashboard filters and new-memory categories; archived records retain their badge and remain listed and searchable (files: espet-backend/src/views/Memory.tsx, DESIGN.MD).
- 2026-12-06 — Centered the mobile Assistant cards, moved the section rail toward the right edge, and kept New skill below its heading so the rail stays clear of controls (files: espet-backend/src/App.tsx, espet-backend/src/components/SectionRail.tsx, espet-backend/src/views/{Schedule,Skills}.tsx, espet-backend/src/global.css, DESIGN.MD, espet-backend/static/index.html, espet-backend/static/vendor/app/).
- 2026-12-06 — Fit all three User Profile actions on one mobile row and shortened Save profile to Save (files: espet-backend/src/views/Profile.tsx, espet-backend/src/global.css, DESIGN.MD, espet-backend/static/index.html, espet-backend/static/vendor/app/).
- 2026-12-06 — Fit Clear, Revert, and Save on one mobile row in the Working Memory editor (files: espet-backend/src/views/Memory.tsx, espet-backend/src/global.css, DESIGN.MD, espet-backend/static/index.html, espet-backend/static/vendor/app/).
- 2026-12-06 — Shortened memory selection actions to Select All and Delete (N), and increased contrast for checked and partially selected memories (files: espet-backend/src/views/Memory.tsx, espet-backend/src/global.css, DESIGN.MD, espet-backend/static/index.html, espet-backend/static/vendor/app/).
- 2026-12-06 — Added a directional chevron to the mobile Manage memories disclosure (files: espet-backend/src/components/Icon.tsx, espet-backend/src/views/Memory.tsx, DESIGN.MD, espet-backend/static/index.html, espet-backend/static/vendor/app/).
- 2026-12-06 — Anchored mobile navigation behind the keyboard instead of lifting or hiding it on focus (files: espet-backend/src/App.tsx, espet-backend/src/components/GlassNav.tsx, espet-backend/static/index.html, DESIGN.MD).
- 2026-12-06 — Compacted mobile Home owner enrollment, exposed swipeable MCP categories, added schema wrapping and single-row pagination, and moved Sign out above the bottom dock (files: App.tsx, GlassNav.tsx, OwnerFaceProfile.tsx, Tools.tsx, ui.tsx, global.css, DESIGN.MD).
- 2026-12-06 — Extended top-bar Sign out and bottom dock clearance to every mobile dashboard page (files: App.tsx, GlassNav.tsx, DESIGN.MD).
- 2026-12-06 — Moved mobile Cloud help into tooltips, kept its configuration actions on one row, and fitted mobile Chat around the keyboard so only history scrolls (files: App.tsx, GlassNav.tsx, Cloud.tsx, Chat.tsx, DESIGN.MD).
- 2026-12-06 — Moved Hybrid Mode help to the left of the mobile Cloud configuration buttons (files: Cloud.tsx, DESIGN.MD).
- 2026-12-06 — Fitted desktop Chat to the viewport, restored visible personality preset names, and locked background scrolling beneath dashboard dialogs and selection popups (files: App.tsx, Chat.tsx, global.css, DESIGN.MD).
- 2026-12-07 — Added upstream tool-call recovery for leaked `<value#hex>` argument delimiter tags: detected provider `"Could not execute tool(s): ... not in enum"` validation rejections in `_llm_relay()` and offline cron fallback, retried with `enum`-folded (and scalar-type-relaxed) tool schemas, stripped leaked `<value#hex>` prefixes/suffixes and restored typed scalars in `mcp_normalizer.py` / `mcp_router.py`, and added regression tests in `test_cron_schedules.py` (files: espet-backend/api/mcp_normalizer.py, espet-backend/api/cloud_router.py, espet-backend/api/mcp_router.py, espet-backend/tests/test_cron_schedules.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-07 — Switched wake-word detection from software RMS VAD + backend Whisper verification to on-chip `esp-sr` WakeNet10 (`CONFIG_SR_WN_WN10_HEYNOVA=y`, `"Hey Nova"`): updated `sdkconfig.defaults.esp32s3` and `sdkconfig` (`CONFIG_SR_WN_WN10_HEYNOVA=y`, `CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL=256`), registered `main/esp-dl-wakenet10.yml` in `main/CMakeLists.txt` so `esp-dl` links `dl_tie728_w8a16_conv2d_11cn` (`0x0202`) omitted by `esp-sr-req.yml`, started `config_sync_start()` before `voice_client_start()` in `main/mimi.c`, initialized `esp_srmodel_init("model")` + `esp_wn_handle_from_name()` inside `voice_client_start()` on `main_task`'s internal SRAM stack (avoiding `esp_partition_mmap` cache-freeze panics on PSRAM task stacks), and rewrote `voice_task` in `main/voice/voice_client.c` to run `wakenet->detect()` on 16 kHz I2S ring chunks, triggering immediate `ack_play()` + `voice_run_command()` on `WAKENET_DETECTED` while preserving barge-in, gesture wake, and follow-up listening (files: sdkconfig.defaults.esp32s3, sdkconfig, main/esp-dl-wakenet10.yml, main/CMakeLists.txt, main/mimi.c, main/voice/voice_client.c, main/voice/voice_client.h, main/tools/tool_audio.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-07 — Updated Dashboard System (`Device.tsx`) UI to reflect fixed `"Hey Nova"` on-chip WakeNet wake phrase: removed `checkWakeName` lookups, `wake_pronunciation` selector, and `"Wake phrase after saving: Hey ..."` hint, keeping `Device name` strictly as the dashboard display name and rebuilding `static/vendor/app/` (files: espet-backend/src/views/Device.tsx, espet-backend/static/index.html, espet-backend/static/vendor/app/, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-07 — Reduced voice command trailing silence (`COMMAND_TRAILING_MS` 2000→1500 ms) in `main/voice/command_endpoint.h`, switched the OLED immediately to `ESPETing...` before posting audio to STT in `main/voice/voice_client.c`, and generalized `FACE_STATE_WORKING` in `main/display/display_face.{c,h}` and `main/display/display_status.c` so `Listening...` / `Your turn...` over `Say command` animate looping loading dots on the SSD1306 OLED (files: main/voice/command_endpoint.h, main/voice/voice_client.c, main/display/display_face.h, main/display/display_face.c, main/display/display_status.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-07 — Added Groq Whisper STT primary path (`whisper-large-v3-turbo` via `GROQ_API_KEY` + pooled `httpx.AsyncClient`) in `espet-backend/api/voice_router.py` and `espet-backend/config.py`, returning `verbose_json` confidence stats (`avg_logprob`, `no_speech_prob`) with automatic fallback to local `faster-whisper` on missing key or upstream error; updated `.env.example` and added unit tests in `espet-backend/tests/test_stt_speed.py` (files: espet-backend/config.py, espet-backend/.env.example, espet-backend/api/voice_router.py, espet-backend/tests/test_stt_speed.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-07 — Replaced per-request HTTP/TLS teardown across `/api/voice/tts` and `/api/voice/transcribe` in `main/voice/voice_client.c` with a mutex-guarded persistent keep-alive client (`voice_http_post`, auto-reset and one-shot retry on stale sockets) and raised `TTS_SEGMENT_MIN_BYTES` from 24 to 96 in `main/voice/tts_segment.c` so short replies fetch in one request without repeated mbedTLS handshakes (files: main/voice/voice_client.c, main/voice/tts_segment.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-07 — Protected active voice conversations and follow-up (`Your turn`) windows from background `tts_say` / `Stranger Alert` interruptions across firmware and backend: added `voice_client_is_conversation_busy()` in `main/voice/voice_client.{c,h}` so `main/channels/cloud_link/cloud_link.c` rejects non-forced `tts_say` frames with `voice_busy` during active capture/thinking/playback/follow-up, guarded `turn_gen == 0` playback in `voice_client_speak_with_display_turn()` against clearing an active `s_conversation_gen` or overwriting `ESPETing...`, tracked active LLM relays via `is_device_voice_busy()` in `espet-backend/api/cloud_router.py` so `espet-backend/api/camera_router.py` suppresses `Stranger Alert` / `Owner Welcome` TTS (while still sending Telegram alerts) during active voice turns, and added regression tests in `espet-backend/tests/test_quiet_hours.py` (files: main/voice/voice_client.h, main/voice/voice_client.c, main/channels/cloud_link/cloud_link.c, espet-backend/api/cloud_router.py, espet-backend/api/camera_router.py, espet-backend/tests/test_quiet_hours.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-07 — Fixed `task main` boot stack overflow and manual `/api/cloud/tts-say` speaker test failures: raised `CONFIG_ESP_MAIN_TASK_STACK_SIZE` from 3584 to 8192 in `sdkconfig.defaults.esp32s3` for `app_main()` HTTPS/mbedTLS (`ack_fetch()`/`config_sync_first_sync()`) + `esp_srmodel_init("model")`, moved URL buffers in `voice_http_post()` (`main/voice/voice_client.c`) to static storage under `s_voice_http_mutex`, bumped `CLOUD_WORKER_STACK_WORDS` to 12288 in `main/channels/cloud_link/cloud_link.c`, passed `"force": true` from `/api/cloud/tts-say` in `espet-backend/api/cloud_router.py` so manual speaker tests bypass `voice_busy`, and surfaced exact error reasons in `espet-backend/static/stt.html` (files: sdkconfig.defaults.esp32s3, main/voice/voice_client.c, main/channels/cloud_link/cloud_link.c, espet-backend/api/cloud_router.py, espet-backend/static/stt.html, espet-backend/tests/test_voice_debug_bench.py, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-09 — Removed the retired discrete white status LED (GPIO 42) across firmware, SPIFFS skills, backend prompts/heuristics, unit tests, and repository docs: deleted `MIMI_GPIO_LED_WHITE`, narrowed `MIMI_GPIO_ALLOWED_CSV` to `"41"`, simplified `tool_gpio_init()`, updated GPIO tool descriptions and `context_builder.c`, removed LED keywords/heuristics from `config_store.py`, `custom_tools.py`, `cloud_router.py`, `oled_summarizer.py`, and `memory_organizer.py`, and updated affected unit tests and docs (files: main/mimi_config.h, main/tools/gpio_policy.h, main/tools/tool_gpio.c, main/tools/tool_registry.c, main/agent/context_builder.c, spiffs_data/config/SOUL.md, spiffs_data/skills/gpio-control.md, espet-backend/config_store.py, espet-backend/api/custom_tools.py, espet-backend/api/cloud_router.py, espet-backend/api/voice_router.py, espet-backend/services/oled_summarizer.py, espet-backend/services/memory_organizer.py, espet-backend/scripts/test_oled_tts.py, espet-backend/tests/test_*.py, README.md, AGENTS.md, .agent/ESPET_PINS.MD, .agent/SYSTEM_OVERVIEW.md, docs/CRON_ARCHITECTURE_DECISIONS.md, docs/telegram_hardware_testing.md).
- 2026-12-09 — Fixed spurious boot-time BLE Backend Setup reboot on HTTPS backends (`main/sync/config_sync.c`): `sync_task_main()` now skips `check_backend_on_startup()` and the redundant immediate `sync_or_reconnect()` when `config_sync_first_sync()` already succeeded (`s_first_sync_ok`), `fetch_json()` raises the unauthenticated `/health` timeout from 3 s to 10 s for `https://` URLs (`MIMI_BACKEND_HTTPS_HEALTH_TIMEOUT_MS`), and `check_backend_on_startup()` retries `backend_is_healthy()` (`MIMI_BACKEND_STARTUP_RETRIES = 2`) before falling back to mDNS and BLE setup (files: main/sync/config_sync.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-09 — Hardened WSS/HTTPS connection timeouts and reconnect backoff for high-latency WAN backends: raised `wss://` WebSocket `network_timeout_ms` to 20 s and enabled TCP keepalive in `main/channels/cloud_link/cloud_link.c` and `main/tools/tool_camera.c`; added early error-event abort, exponential retry backoff (1.5 s–15 s, interruptible in 100 ms slices), and `s_stream_task` unwind guard in `camera_stream_task` / `tool_camera_stream_start` (`main/tools/tool_camera.c`) to stop tight TLS-handshake loops from starving Core 0 WakeNet and `cloud_link`; raised HTTPS timeouts to 15 s in `main/sync/config_sync.c` and `main/tools/tool_registry.c` (files: main/channels/cloud_link/cloud_link.c, main/tools/tool_camera.c, main/sync/config_sync.c, main/tools/tool_registry.c, .agent/SYSTEM_OVERVIEW.md).
- 2026-12-12 — Switched default dashboard/UI logo and favicon references from missing `static/brand/espet_logo.jpg` to transparent `static/brand/espet_logo.png` across the React SPA, static HTML pages, and design docs, and rebuilt `static/vendor/app/` (files: espet-backend/static/index.html, espet-backend/static/cloud.html, espet-backend/static/stt.html, espet-backend/src/components/GlassNav.tsx, espet-backend/src/views/Chat.tsx, espet-backend/src/views/Login.tsx, espet-backend/static/vendor/app/, DESIGN.MD, docs/SYSTEM_OVERVIEW.md).
- 2026-12-12 — Updated AI response harness across cloud prompt builder, on-device context builder, and default `SOUL.md` to forbid echoing internal IDs, Unix epoch timestamps, or raw tool metadata/verbatim schedule summaries in user-facing replies unless explicitly requested (files: espet-backend/api/cloud_router.py, main/agent/context_builder.c, espet-backend/config_store.py, spiffs_data/config/SOUL.md, docs/SYSTEM_OVERVIEW.md).
- 2026-12-12 � Fixed login-page broken logo: the unauthenticated dashboard allowlist still permitted only the removed /static/brand/espet_logo.jpg, so /static/brand/espet_logo.png was redirected to login; allowlist now uses the PNG (files: espet-backend/auth/dashboard_auth.py, docs/SYSTEM_OVERVIEW.md).
