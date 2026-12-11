<div align="center">

<a href="./espet-backend/static/brand/espet_logo.png">
  <img src="./espet-backend/static/brand/espet_logo.png" alt="ESPET Logo" width="132" height="132" />
</a>

<br />

<a href="https://git.io/typing-svg">
  <img src="https://readme-typing-svg.herokuapp.com?font=Fira+Code&weight=700&size=19&duration=2800&pause=1000&color=38BDF8&center=true&vCenter=true&width=760&height=44&lines=ESPET+(ESPet)+%E2%80%94+Embodied+ESP32+Pet;Pronounced+%22Expert%22+%E2%80%A2+Edge-Cloud+AI+Companion;ESP32-S3+Firmware+%2B+FastAPI+Companion+Backend;WakeNet+Voice+%E2%80%A2+Vision+AI+%E2%80%A2+OLED+Eyes+%E2%80%A2+Google+%26+MCP" alt="Typing SVG" />
</a>

### **Embodied ESP32 Pet** *(pronounced **"Expert"**)* — A Physical Personal AI Assistant

An embodied, edge-cloud hybrid personal AI companion running pure-C FreeRTOS firmware on **ESP32-S3-N16R8**, paired with an asynchronous **FastAPI** companion backend, on-chip **WakeNet** + **Groq / Faster-Whisper STT & Edge-TTS** voice pipeline, **OV2640** multimodal vision & **InsightFace / MediaPipe** camera AI, **SSD1306** animated OLED eyes, and a **React 19 Control Center**.

<br />

[![Target](https://img.shields.io/badge/Target-ESP32--S3%20N16R8-E7352C?style=for-the-badge&logo=espressif&logoColor=white)](./main/mimi_config.h)
[![ESP-IDF](https://img.shields.io/badge/ESP--IDF-v5.5.4-00979D?style=for-the-badge&logo=espressif&logoColor=white)](https://docs.espressif.com/projects/esp-idf/en/v5.5.4/esp32s3/)
[![Backend](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=for-the-badge&logo=fastapi&logoColor=white)](./espet-backend/main.py)
[![Frontend](https://img.shields.io/badge/React-19%20%2B%20LobeUI-61DAFB?style=for-the-badge&logo=react&logoColor=black)](./espet-backend/src/App.tsx)
[![MCP](https://img.shields.io/badge/Google%20%26%20MCP-Workspace%20%2B%20Apps-4285F4?style=for-the-badge&logo=google&logoColor=white)](./espet-backend/api/custom_tools.py)
[![License](https://img.shields.io/badge/License-MIT-green.svg?style=for-the-badge)](./LICENSE)

<br />

[Overview](#-executive-summary) ·
[Showcase](#-control-center-showcase) ·
[Stack](#-technology-stack) ·
[Architecture](#-system-architecture) ·
[Hardware](#-hardware-pinout-reference) ·
[Quick Start](#-quick-start) ·
[Docs](#-documentation)

</div>

---

## <img src="./docs/assets/icons/book-open.svg" alt="" width="20" height="20" align="absmiddle" /> Executive Summary

**ESPET** (**ESPet** — **Embodied ESP32 Pet**, pronounced **"Expert"** in English) transforms a palm-sized **ESP32-S3 (16 MB Flash, 8 MB Octal PSRAM)** hardware node into an expressive, proactive physical assistant. Built upon the foundational **MimiClaw / OpenClaw** microcontroller agent architecture, ESPET enforces a strict edge-cloud boundary:

- **Real-Time Embedded Edge (`main/`)**: Dual-core Xtensa LX7 FreeRTOS firmware drives procedural **SSD1306 OLED** animated eyes, full-duplex 16 kHz **I2S0** audio, on-chip **ESP-SR WakeNet** (`"Hey Nova"`), **OV2640 DVP camera**, tactile push-button capture, local SPIFFS markdown/session storage, and an on-device **ReAct tool-calling loop**.
- **Asynchronous Companion Backend (`espet-backend/`)**: A **FastAPI** server acts as the **Cloud Link** gateway (Telegram poller + server-side LLM relay), **Google Workspace** & **MCP Marketplace** host (`GitHub`, `Lucidchart`, custom MCP servers), **Groq / Faster-Whisper STT & Edge-TTS** voice engine, **InsightFace / MediaPipe** vision processor, **sqlite-vec** RAG memory store, and **React 19 Control Center**.

> **Core Security Invariant**: The ESP32 microcontroller never stores Google OAuth tokens, Telegram bot tokens, or cloud LLM API keys when running in Hybrid Cloud Link mode, and the Python backend never directly touches hardware GPIO, I2C, I2S, or DVP buses.

### Core Architectural Pillars

1. <img src="./docs/assets/icons/mic.svg" alt="" width="16" height="16" align="absmiddle" /> **On-Chip WakeNet Voice, Gesture Wake & Barge-In**: Continuous offline **"Hey Nova"** (`ESP-SR` WakeNet in a dedicated 2 MB flash partition) and **Thumbs-Up gesture wake** over full-duplex 16 kHz I2S0 with DC-blocking high-pass filtering, pre-cached `"Yes?"` ack, segmented streaming TTS, keep-alive HTTP socket reuse, and monotonic `turn_gen` barge-in. Backend STT supports **Groq Whisper** (`whisper-large-v3-turbo`) with automatic **local `faster-whisper`** fallback (`en`/`zh` constrained).
2. <img src="./docs/assets/icons/camera.svg" alt="" width="16" height="16" align="absmiddle" /> **Embodied Vision, Face/Gesture AI & Expressive OLED**: `GPIO 41` push-button supports short-press photo capture and hold-to-speak multimodal queries (`/api/camera/vision-query`). Live camera streaming powers local **InsightFace (`buffalo_l`)** owner welcome & stranger alerts, **MediaPipe** hand gestures (Peace / Thumbs-Up), and ~30 FPS **SSD1306** eye animations synchronized with `[OLED: Line 1 | Line 2]` response summaries.
3. <img src="./docs/assets/icons/plug.svg" alt="" width="16" height="16" align="absmiddle" /> **Hybrid Cloud Link, 3-Tier Memory & Quiet-Hours Automation**: Persistent `/ws/device` WebSocket relays Telegram, desktop Web Chat, and server-side LLM turns while keeping hardware tool execution on-device. Combines Tier-1 SPIFFS `MEMORY.md` working scratchpad, Tier-2 per-channel JSONL sessions, and Tier-3 **sqlite-vec + fastembed** semantic RAG with background `MemoryOrganizer` extraction, up to 500 timezone-aware scheduled jobs, and **Sleep / Quiet Hours** gating.
4. <img src="./docs/assets/icons/shield.svg" alt="" width="16" height="16" align="absmiddle" /> **Zero-Config Provisioning, OAuth Vault & Hardware Safety**: Provision Wi-Fi and backend URLs wirelessly via **Web Bluetooth** (`ble_prov.html`, `PROV_ESPET_XXXX`) or UART Serial REPL into **NVS**, discover LAN backends via **mDNS** (`_espet._tcp`) with loopback filtering, protect routes with **Dashboard Session Auth** + **Device Bearer Auth** (`CONFIG_ESPET_BACKEND_API_KEY`), and restrict LLM GPIO access strictly to safe pin `GPIO 41`.

---

## <img src="./docs/assets/icons/layers.svg" alt="" width="20" height="20" align="absmiddle" /> Control Center Showcase

The **React 19 + Ant Design 6 + `@lobehub/ui`** Control Center provides a unified glassmorphism interface across desktop and mobile viewports.

<div align="center">
  <a href="./docs/assets/screenshots/dashboard-overview.png">
    <img src="./docs/assets/screenshots/dashboard-overview.png" alt="ESPET Control Center Overview" width="100%" />
  </a>
  <br />
  <sub><b>Overview (Home)</b> — Live device & backend health, Owner Face Profile enrollment, Google OAuth status, scheduled job summary, onboarding checklist, and MCP Marketplace.</sub>
</div>

<br />

<table>
  <tr>
    <td width="50%" align="center">
      <a href="./docs/assets/screenshots/cloud-gateway.png">
        <img src="./docs/assets/screenshots/cloud-gateway.png" alt="Cloud Gateway" width="100%" />
      </a>
      <br />
      <sub><b>Cloud Gateway (Hybrid Mode)</b> — Backend-hosted Telegram long-poller, server-side LLM relay (keys stay off-device), and Chat-to-ESP32 bindings.</sub>
    </td>
    <td width="50%" align="center">
      <a href="./docs/assets/screenshots/camera-vision.png">
        <img src="./docs/assets/screenshots/camera-vision.png" alt="Live Camera and Vision AI" width="100%" />
      </a>
      <br />
      <sub><b>Camera & Vision AI</b> — Live OV2640 stream with AI overlay, Owner Face detection, Stranger Alert, MediaPipe gestures (Peace / Thumb Up), and standby watch policy.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <a href="./docs/assets/screenshots/assistant-personality.png">
        <img src="./docs/assets/screenshots/assistant-personality.png" alt="Personality and Behavior Presets" width="100%" />
      </a>
      <br />
      <sub><b>Assistant · Personality (<code>SOUL.md</code>)</b> — Behaviour presets and live Markdown preview/editor synced directly to device SPIFFS.</sub>
    </td>
    <td width="50%" align="center">
      <a href="./docs/assets/screenshots/assistant-memory.png">
        <img src="./docs/assets/screenshots/assistant-memory.png" alt="Working and Long-Term Vector Memory" width="100%" />
      </a>
      <br />
      <sub><b>Assistant · Hybrid Memory</b> — Bounded on-device <code>MEMORY.md</code> scratchpad paired with searchable <code>sqlite-vec</code> semantic RAG memory and AI Clean up.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <a href="./docs/assets/screenshots/assistant-schedules.png">
        <img src="./docs/assets/screenshots/assistant-schedules.png" alt="Scheduled Jobs" width="100%" />
      </a>
      <br />
      <sub><b>Assistant · Scheduled Jobs</b> — Timezone-aware Direct Reminders and AI Agent Tasks (up to 500 jobs) with Quiet Hours gating and multi-channel delivery.</sub>
    </td>
    <td width="50%" align="center">
      <a href="./docs/assets/screenshots/system-settings.png">
        <img src="./docs/assets/screenshots/system-settings.png" alt="System Device Settings" width="100%" />
      </a>
      <br />
      <sub><b>System · Device & Quiet Hours</b> — Device identity, IANA/POSIX timezone sync, Edge-TTS voice & volume, camera button routing, and sleep/quiet hours.</sub>
    </td>
  </tr>
</table>

<div align="center">
  <a href="./docs/assets/screenshots/tool-registry.png">
    <img src="./docs/assets/screenshots/tool-registry.png" alt="Unified Tool Registry Explorer" width="100%" />
  </a>
  <br />
  <sub><b>Unified Tool Registry Explorer</b> — Filterable tool catalogue spanning Gmail, Google Calendar, Drive, Docs, Semantic Memory, GitHub, Lucidchart, and custom MCP servers with JSON Schema inspection.</sub>
</div>

---

## <img src="./docs/assets/icons/wrench.svg" alt="" width="20" height="20" align="absmiddle" /> Technology Stack

### Embedded Firmware & Hardware (`main/`)
| Layer | Technologies |
|---|---|
| **MCU & RTOS** | ![ESP32-S3](https://img.shields.io/badge/ESP32--S3--N16R8-16MB%20Flash%20%2F%208MB%20PSRAM-E7352C?style=flat-square&logo=espressif&logoColor=white) ![FreeRTOS](https://img.shields.io/badge/FreeRTOS-Dual%20Core%20SMP-007ACC?style=flat-square) ![ESP-IDF](https://img.shields.io/badge/ESP--IDF-v5.5.4-00979D?style=flat-square) |
| **Voice & Audio** | ![ESP-SR](https://img.shields.io/badge/ESP--SR-WakeNet%20%22Hey%20Nova%22-FF6F00?style=flat-square) ![I2S](https://img.shields.io/badge/I2S0-Full--Duplex%2016kHz-555555?style=flat-square) `INMP441` MEMS Mic · `MAX98357A` Class-D Amp · Segmented TTS |
| **Vision & Display** | ![OV2640](https://img.shields.io/badge/OV2640-DVP%20Camera-2E7D32?style=flat-square) ![SSD1306](https://img.shields.io/badge/SSD1306-128x64%20I2C%20OLED-000000?style=flat-square) ~30 FPS procedural eye engine (`display_face.c`) |
| **Connectivity & Storage** | Wi-Fi STA · NimBLE GATT (`PROV_ESPET_XXXX`) · mDNS (`_espet._tcp`) · WebSocket · NVS · 7.8 MB SPIFFS (`SOUL.md`, `USER.md`, `MEMORY.md`, `skills/*.md`, JSONL) + 2 MB `model` partition |

### Companion Backend & Control Center (`espet-backend/`)
| Layer | Technologies |
|---|---|
| **API & Runtime** | ![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=flat-square&logo=fastapi&logoColor=white) ![Uvicorn](https://img.shields.io/badge/Uvicorn-ASGI%20%2B%20WebSockets-499848?style=flat-square) `httpx` · `zeroconf` |
| **Voice, Vision & RAG** | Groq Whisper / `faster-whisper` (STT) · `edge-tts` (TTS) · `insightface` + `onnxruntime` · `mediapipe` · `opencv-python-headless` · `sqlite-vec` · `fastembed` · `aiosqlite` |
| **Tools, MCP & Auth** | ![MCP](https://img.shields.io/badge/MCP%20SDK-2.0%2B-111111?style=flat-square) Native Google REST Tools (`Gmail`, `Calendar`, `Drive`, `Docs`) · Streamable HTTP MCP (`GitHub`, `Lucidchart`, Custom) · Encrypted OAuth SQLite + Fernet Credential Store · Session & Bearer Auth |
| **Web Dashboard** | ![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black) ![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?style=flat-square&logo=typescript&logoColor=white) ![Ant Design](https://img.shields.io/badge/Ant%20Design-6.x-0170FE?style=flat-square&logo=antdesign&logoColor=white) `@lobehub/ui` · `motion` · `esbuild` |

---

## <img src="./docs/assets/icons/server.svg" alt="" width="20" height="20" align="absmiddle" /> System Architecture

```text
               [ Voice ("Hey Nova") / GPIO 41 Button / Telegram / Web Chat / Gesture ]
                                                 │
                                                 ▼
┌─────────────────────────────────────────────────────────────────────────────────────────────────┐
│                              ESP32-S3 FIRMWARE (FreeRTOS Dual-Core)                             │
│                                                                                                 │
│   Core 0 (Networking & I/O)                        Core 1 (Compute & Real-Time Audio)           │
│   ├─ Wi-Fi STA / NimBLE GATT / mDNS (_espet._tcp)  ├─ I2S0 Full-Duplex Audio + DC Filter        │
│   ├─ Cloud Link (/ws/device) & WS Gateway (:18789) ├─ ESP-SR WakeNet ("Hey Nova") & Barge-In    │
│   ├─ Config Sync, Clock Sync & Outbound Dispatcher └─ ReAct Agent Loop (max 16 iters / 4 calls) │
│   ├─ Serial REPL CLI (115200 baud) & Camera Stream     ├─ Context: SOUL / USER / MEMORY / Skills│
│   └─ FreeRTOS Message Bus (PSRAM payloads) ◄───────────┴─ Tool Registry (Local C + Remote MCP)  │
└────────────────────────────────┬──────────────────────────────────┬─────────────────────────────┘
                                 │ Local C Tools                    │ HTTPS / WSS / LAN (:8000)
                                 ▼                                  ▼
         ┌──────────────────────────────────┐   ┌─────────────────────────────────────────────────┐
         │       ESP32-S3 PERIPHERALS       │   │          FASTAPI COMPANION BACKEND (:8000)      │
         │  • SSD1306 I2C OLED (30 FPS Eyes)│   │  • Cloud Gateway (Telegram + LLM Relay)         │
         │  • MAX98357A Speaker / INMP441   │   │  • Google REST Tools + MCP Marketplace          │
         │  • OV2640 Camera (DVP)           │   │  • Groq / Faster-Whisper STT & Edge-TTS         │
         │  • GPIO 41 Camera/Voice Button   │   │  • Vision LLM + InsightFace + MediaPipe         │
         └──────────────────────────────────┘   │  • sqlite-vec RAG + MemoryOrganizer             │
                                                │  • Cron Scheduler (500 jobs) & Quiet Hours      │
                                                │  • React 19 Control Center SPA + /stt Bench     │
                                                └─────────────────────────────────────────────────┘
```

### Key Subsystems & Capabilities

- **Dual-Core ReAct Agent Engine (`main/agent/`)**: Core 1 executes up to `16` ReAct iterations (`4` tool calls per request) with large JSON ASTs and streaming buffers allocated in 8 MB Octal PSRAM, while Core 0 services Cloud Link WebSockets, config sync, and non-blocking outbound dispatch.
- **On-Chip WakeNet & Voice Debug Bench (`main/voice/`, `api/voice_router.py`, `/stt`)**: Unifies `INMP441` RX and `MAX98357A` TX on 16 kHz I2S0 with reference-counted speaker locking, segmented TTS playback (`tts_segment.c`), monotonic `turn_gen` barge-in, 3-band OLED hum notch filtering, and a standalone `/stt` tester UI.
- **Multimodal Camera, Face & Gesture AI (`main/tools/tool_camera.c`, `services/camera_processor.py`)**: Combines hardware button snap/voice queries with live dashboard streaming, InsightFace owner enrollment & stranger alerts, and MediaPipe hand-gesture triggers (including remote Thumbs-Up wake).
- **Google Workspace & MCP Marketplace (`api/custom_tools.py`, `mcp/integrations.py`, `api/mcp_normalizer.py`)**: Provides low-overhead direct Google Workspace tools (`Gmail`, `Calendar`, `Drive`, `Docs`), Fernet-encrypted **GitHub**, **Lucidchart**, and custom MCP integrations, plus automatic small-LLM argument normalization (`snake_case` → `camelCase`, alias repair).
- **16 MB Flash Partition Layout (`partitions.csv`)**: Dual **3 MB** OTA slots (`ota_0`, `ota_1`), **7.8 MB** SPIFFS (`SOUL.md`, `USER.md`, `MEMORY.md`, `skills/*.md`, JSONL sessions), **2 MB** `model` partition (`esp-sr` WakeNet), **24 KB** `nvs`, and **64 KB** `coredump`.

<details>
<summary><strong>Repository Structure</strong> (click to expand)</summary>

```text
espet/
├── main/                          # Pure C ESP-IDF v5.5.4 firmware (ESP32-S3)
│   ├── mimi.c                     # Boot sequence, NVS/SPIFFS init, button & task wiring
│   ├── mimi_config.h              # Pinout constants, FreeRTOS stacks/priorities, defaults
│   ├── Kconfig.projbuild          # CONFIG_ESPET_BACKEND_API_KEY & CONFIG_ESPET_ENABLE_FEISHU
│   ├── agent/                     # ReAct execution loop & system context builder
│   ├── voice/                     # WakeNet ("Hey Nova") + segmented TTS + STT/TTS client
│   ├── tools/                     # GPIO policy, OLED, full-duplex I2S audio, OV2640 camera, web
│   ├── display/                   # SSD1306 30 FPS procedural eye animations & status driver
│   ├── channels/                  # Cloud Link (/ws/device), Telegram, optional Feishu
│   ├── onboard/                   # NimBLE GATT Wi-Fi & backend provisioning
│   ├── sync/                      # mDNS (_espet._tcp) discovery & bidirectional config sync
│   └── cli/                       # Interactive UART Serial REPL console (115200 baud)
├── spiffs_data/                   # Default persona, user profile, memory & markdown skills
│   ├── config/                    # SOUL.md, USER.md
│   ├── memory/                    # MEMORY.md
│   └── skills/                    # daily-briefing.md, gpio-control.md, weather.md, ...
├── espet-backend/                 # Async Python 3.11+ FastAPI companion backend
│   ├── main.py                    # App entrypoint, mDNS advertisement, lifespan & warmup
│   ├── api/                       # /api/mcp, /api/voice, /api/camera, /api/cloud, /api/memory
│   ├── auth/                      # Dashboard session auth, device Bearer auth & encrypted OAuth
│   ├── mcp/                       # MCP Marketplace (GitHub, Lucidchart, custom MCP) & client
│   ├── services/                  # RAG, MemoryOrganizer, InsightFace, MediaPipe, Cron, Quiet Hours
│   ├── src/                       # Dashboard SPA source (React 19 + Ant Design 6 + @lobehub/ui)
│   └── static/                    # Compiled SPA bundle, /stt debug bench & /static/ble_prov.html
├── docs/                          # Hardware runbooks, architecture notes & visual assets
├── vault/                         # Archived plans, sketches & reference material
├── partitions.csv                 # 16 MB Flash table (2x3 MB OTA, 7.8 MB SPIFFS, 2 MB model)
└── AGENTS.md                      # Canonical repository development guidelines
```

</details>

---

## <img src="./docs/assets/icons/cpu.svg" alt="" width="20" height="20" align="absmiddle" /> Hardware Pinout Reference

Configured in [`main/mimi_config.h`](./main/mimi_config.h) and [`main/tools/gpio_policy.h`](./main/tools/gpio_policy.h) for **ESP32-S3-WROOM-1-N16R8**:

| Peripheral | Component | GPIO Pin(s) | Protocol / Policy Notes |
|---|---|---|---|
| **OLED Display** | SSD1306 (128×64) | **GPIO 1 (SDA), GPIO 2 (SCL)** | I2C0 (internal pull-up; protected) |
| **Camera Sensor** | OV2640 DVP | **GPIO 4–13, 15–18** | DVP parallel bus & SCCB (protected) |
| **Audio I2S Clock** | INMP441 / MAX98357A | **GPIO 38 (BCLK), GPIO 39 (WS)** | Shared full-duplex I2S0 master clocks (protected) |
| **Audio Data** | INMP441 / MAX98357A | **GPIO 40 (Mic IN), GPIO 21 (Spk OUT)** | Full-duplex 16 kHz I2S0 audio (protected) |
| **Tactile Button** | Green Push Button | **GPIO 41** | Input pull-up; short click = snap, hold = voice+vision query |
| **UART Console** | CP2102 / CH340 Bridge | **GPIO 43 (TX), GPIO 44 (RX)** | Interactive Serial REPL (`115200` baud; protected) |
| **Native USB** | USB Serial / JTAG | **GPIO 19 (D-), GPIO 20 (D+)** | High-speed `idf.py flash` (protected) |

> **Hardware Safety**: LLM-callable GPIO tools (`gpio_write`, `gpio_read`, `gpio_read_all`) are strictly constrained to allowlisted safe pin (`41`), protecting Octal Flash/PSRAM, USB JTAG, audio clocks, OLED I2C, and camera buses.

---

## <img src="./docs/assets/icons/terminal.svg" alt="" width="20" height="20" align="absmiddle" /> Quick Start

### Prerequisites
- **Hardware**: `ESP32-S3-WROOM-1-N16R8` (16 MB Flash / 8 MB Octal PSRAM) wired per the pinout table above
- **Firmware Toolchain**: [ESP-IDF v5.5.4](https://docs.espressif.com/projects/esp-idf/en/v5.5.4/esp32s3/get-started/) (`v5.5.4`)
- **Backend Runtime**: Python `3.11+` (Node.js `18+` optional if rebuilding frontend assets under `espet-backend/src/`)

### 1. Start the Companion Backend

```bash
cd espet-backend

# Create virtual environment and install dependencies
python -m venv venv
# Windows: venv\Scripts\activate
source venv/bin/activate
pip install -r requirements.txt

# Configure environment variables (never commit .env!)
# Set DASHBOARD_MASTER_PASSWORD, DEVICE_API_KEY, and optional LLM/Google/Groq/Telegram keys
cp .env.example .env

# Run the FastAPI server on LAN (port 8000) with mDNS advertisement
uvicorn main:app --host 0.0.0.0 --port 8000
```

Open the Web Control Center at `http://localhost:8000` (or `http://<YOUR_LAN_IP>:8000`).

### 2. Configure & Flash Firmware (ESP32-S3)

CMake automatically detects your workstation LAN IP (`HOST_IP` / `BACKEND_IP`) as a fallback while mDNS (`_espet._tcp`) handles runtime LAN discovery. Set your `ESPET_BACKEND_API_KEY` locally in `sdkconfig` (gitignored) to match `DEVICE_API_KEY` in `espet-backend/.env`:

```bash
# Activate ESP-IDF v5.5.4 environment first
idf.py set-target esp32s3

# Set CONFIG_ESPET_BACKEND_API_KEY under "ESPET Configuration" (matches backend DEVICE_API_KEY)
idf.py menuconfig

# Full clean & build (mandatory after partition or sdkconfig changes)
idf.py fullclean && idf.py build

# Flash over Native USB JTAG / UART port
idf.py -p <PORT> flash monitor
```

### 3. Wireless Provisioning (BLE) or Serial CLI Setup

- **Wireless BLE Provisioning**: While unprovisioned (or after running `wifi_prov` / `backend_ble`), open `http://localhost:8000/static/ble_prov.html` in Chrome/Edge over Web Bluetooth to pair with `PROV_ESPET_XXXX` and store your Wi-Fi credentials + backend URL directly in **NVS**.
- **UART Serial Console (`115200` baud on COM port)**:

```text
espet> set_wifi <YOUR_SSID> <YOUR_PASSWORD>
espet> set_backend http://<YOUR_LAN_IP>:8000
espet> config_show
espet> wifi_status
```

### 4. Hardware Smoke Tests

```text
espet> tool_exec gpio_read '{"pin":41}'              # Read Green Push Button state
espet> tool_exec audio_play_tone "{}"                # Test speaker (440 Hz sine wave)
espet> tool_exec audio_record_test "{}"              # Test INMP441 microphone capture
espet> heap_info                                     # Inspect SRAM & PSRAM headroom
```

For isolated microphone and speaker diagnostics, visit `http://localhost:8000/stt` in your browser.

---

## <img src="./docs/assets/icons/file-text.svg" alt="" width="20" height="20" align="absmiddle" /> Documentation

| Document | Description |
|---|---|
| [`AGENTS.md`](./AGENTS.md) | Canonical repo rules, FreeRTOS task layout, conventions & pinout |
| [`docs/SYSTEM_OVERVIEW.md`](./docs/SYSTEM_OVERVIEW.md) | Detailed subsystem architecture & chronological change log |
| [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) | Firmware internals, SPIFFS memory layout & gateway protocol |
| [`docs/WIFI_BLE_PROVISIONING.md`](./docs/WIFI_BLE_PROVISIONING.md) | BLE Wi-Fi & backend provisioning guide (`PROV_ESPET_XXXX`, `ble_prov.html`) |
| [`docs/CRON_ARCHITECTURE_DECISIONS.md`](./docs/CRON_ARCHITECTURE_DECISIONS.md) | Backend cron scheduler, quiet hours & delivery design |
| [`docs/long_term_memory_accuracy.md`](./docs/long_term_memory_accuracy.md) | Hybrid & semantic vector memory accuracy benchmarks |
| [`docs/telegram_hardware_testing.md`](./docs/telegram_hardware_testing.md) | Physical button, Telegram & hardware end-to-end verification runbook |

---

## <img src="./docs/assets/icons/users.svg" alt="" width="20" height="20" align="absmiddle" /> Project Team

| Contributor | GitHub |
|---|---|
| **Cham Herman** | [@ChamHerman](https://github.com/ChamHerman) |
| **Jeff Wong** | [@jeffwgg](https://github.com/jeffwgg) |

---

## <img src="./docs/assets/icons/award.svg" alt="" width="20" height="20" align="absmiddle" /> Acknowledgments

ESPET is built upon and gratefully credits the open-source foundation of:
- **[MimiClaw](https://github.com/memovai/mimiclaw)** — for pioneering the pure-C ESP32-S3 ReAct agent loop, FreeRTOS message bus, and SPIFFS markdown memory architecture that sparked this project.
- **[OpenClaw](https://openclaw.ai)** — for inspiring the local-first autonomous assistant & tool-calling philosophy.
- **[Espressif ESP-IDF & ESP-SR](https://github.com/espressif/esp-idf)**, **[FastAPI](https://fastapi.tiangolo.com/)**, **[Model Context Protocol](https://modelcontextprotocol.io/)**, **[InsightFace](https://github.com/deepinsight/insightface)**, **[MediaPipe](https://developers.google.com/mediapipe)**, and **[LobeHub UI](https://github.com/lobehub/lobe-ui)** for the underlying embedded, AI, and web tooling.

---

## <img src="./docs/assets/icons/scale.svg" alt="" width="20" height="20" align="absmiddle" /> License

Distributed under the **MIT License**. See [`LICENSE`](./LICENSE) for full details.
