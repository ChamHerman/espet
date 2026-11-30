<div align="center">

<a href="./espet-backend/static/brand/espet_logo.jpg">
  <img src="./espet-backend/static/brand/espet_logo.jpg" alt="ESPET Logo" width="110" height="110" />
</a>

<br />

<a href="https://git.io/typing-svg">
  <img src="https://readme-typing-svg.herokuapp.com?font=Fira+Code&weight=700&size=28&duration=3000&pause=1000&color=38BDF8&center=true&vCenter=true&width=720&lines=ESPET+(ESPet)+%E2%80%94+Embodied+ESP32+Pet;Pronounced+%22Expert%22+%E2%80%A2+Edge+AI+Companion;ESP32-S3+Firmware+%2B+FastAPI+MCP+Host;Voice+%E2%80%A2+Vision+%E2%80%A2+OLED+Eyes+%E2%80%A2+Google+Workspace" alt="Typing SVG" />
</a>

### **Embodied ESP32 Pet** *(pronounced **"Expert"**)* — A Physical Personal AI Assistant

An embodied, edge-cloud hybrid personal AI companion running pure-C FreeRTOS firmware on **ESP32-S3-N16R8**, paired with an asynchronous **FastAPI MCP Host**, local **Faster-Whisper / Edge-TTS** voice pipeline, **OV2640** vision intelligence, and a **React 19 + 3D Avatar** Control Center.

<br />

[![Target](https://img.shields.io/badge/Target-ESP32--S3%20N16R8-E7352C?style=for-the-badge&logo=espressif&logoColor=white)](./main/mimi_config.h)
[![ESP-IDF](https://img.shields.io/badge/ESP--IDF-v5.5%2B-00979D?style=for-the-badge&logo=espressif&logoColor=white)](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/)
[![Backend](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=for-the-badge&logo=fastapi&logoColor=white)](./espet-backend/main.py)
[![Frontend](https://img.shields.io/badge/React-19%20%2B%20LobeUI-61DAFB?style=for-the-badge&logo=react&logoColor=black)](./espet-backend/src/App.tsx)
[![MCP](https://img.shields.io/badge/MCP-Google%20Workspace-4285F4?style=for-the-badge&logo=google&logoColor=white)](./espet-backend/mcp)
[![License](https://img.shields.io/badge/License-MIT-green.svg?style=for-the-badge)](./LICENSE)

</div>

---

## <img src="./docs/assets/icons/book-open.svg" alt="" width="20" height="20" align="absmiddle" /> Executive Summary

**ESPET** (**ESPet** — **Embodied ESP32 Pet**, pronounced **"Expert"** in English) transforms a palm-sized **ESP32-S3 (16 MB Flash, 8 MB Octal PSRAM)** hardware node into an expressive, proactive physical assistant. Built upon the foundational **MimiClaw / OpenClaw** microcontroller agent architecture for our **TAR UMT Final Year Project**, ESPET separates real-time embedded hardware execution from heavy AI/OAuth workloads across a strict edge-cloud boundary:

- **Real-Time Embedded Edge**: Dual-core Xtensa LX7 FreeRTOS firmware drives an **SSD1306 OLED** animated face, full-duplex **I2S** microphone & amplifier, **OV2640 DVP camera**, tactile push-button trigger, local SPIFFS memory, and an on-device **ReAct tool-calling loop**.
- **Asynchronous Companion Backend**: A local-network **FastAPI** server acts as an **MCP (Model Context Protocol)** host, OAuth credential vault, **Cloud Link** gateway (Telegram + server-side LLM relay), **Faster-Whisper STT / Edge-TTS** engine, and **sqlite-vec** semantic memory store.

### Core Architectural Pillars

1. <img src="./docs/assets/icons/mic.svg" alt="" width="16" height="16" align="absmiddle" /> **Hands-Free Full-Duplex Voice & Generation-Scoped Barge-In**: Continuous offline **"Hi ESP"** (`ESP-SR` WakeNet) detection over full-duplex I2S0 with DC-blocking high-pass filtering, adaptive noise-floor VAD, preemptible background capture, and monotonic `turn_gen` tracking so new wake commands cleanly interrupt active speech without audio lockouts.
2. <img src="./docs/assets/icons/camera.svg" alt="" width="16" height="16" align="absmiddle" /> **Embodied Vision & Expressive OLED Personality**: Hardware button capture + multimodal **SenseNova / OpenAI-compatible** vision queries, live **MJPEG / JPEG** LAN camera relay, optional **InsightFace** owner recognition, and autonomous **SSD1306** eye animations synchronized to listening, thinking, and speaking states.
3. <img src="./docs/assets/icons/plug.svg" alt="" width="16" height="16" align="absmiddle" /> **Hybrid Cloud Link & Google Workspace MCP**: Routes Telegram polling, encrypted Google OAuth 2.0 tokens (`Gmail`, `Google Calendar`, `Google Drive`, `Google Docs`), small-LLM parameter normalization, and SQLite vector RAG through `espet-backend` while preserving local hardware GPIO/OLED/audio/camera tool dispatch on-device.
4. <img src="./docs/assets/icons/shield.svg" alt="" width="16" height="16" align="absmiddle" /> **Zero-Config Provisioning & Hardware Safety**: Provision Wi-Fi and backend URLs wirelessly over **BLE GATT** (`ble_prov.html`) or Serial CLI with loopback URL protection, **mDNS** (`_espet._tcp`) + `HOST_IP`/`BACKEND_IP` discovery, and strict **GPIO safety allowlisting** (`GPIO 41, 42`) protecting flash, USB, I2C, I2S, and camera buses.

---

## <img src="./docs/assets/icons/wrench.svg" alt="" width="20" height="20" align="absmiddle" /> Technology Stack

### Embedded Firmware & Hardware (`main/`)
| Layer | Technologies |
|---|---|
| **MCU & OS** | ![ESP32-S3](https://img.shields.io/badge/ESP32--S3--N16R8-16MB%20Flash%20%2F%208MB%20PSRAM-E7352C?style=flat-square&logo=espressif&logoColor=white) ![FreeRTOS](https://img.shields.io/badge/FreeRTOS-Dual%20Core%20SMP-007ACC?style=flat-square) ![ESP-IDF](https://img.shields.io/badge/ESP--IDF-v5.5%2B-00979D?style=flat-square) |
| **Voice & Audio** | ![ESP-SR](https://img.shields.io/badge/ESP--SR-WakeNet%20%22Hi%20ESP%22-FF6F00?style=flat-square) ![I2S](https://img.shields.io/badge/I2S0-Full--Duplex%2016kHz-555555?style=flat-square) INMP441 MEMS Mic · MAX98357A Class-D Amp |
| **Vision & Display** | ![OV2640](https://img.shields.io/badge/OV2640-DVP%20Camera-2E7D32?style=flat-square) ![SSD1306](https://img.shields.io/badge/SSD1306-128x64%20I2C%20OLED-000000?style=flat-square) |
| **Connectivity & Storage** | Wi-Fi STA · NimBLE GATT · mDNS (`_espet._tcp`) · WebSocket · NVS Flash · SPIFFS (`SOUL.md`, `USER.md`, `MEMORY.md`, JSONL sessions) |

### Companion Backend & Control Center (`espet-backend/`)
| Layer | Technologies |
|---|---|
| **API & Runtime** | ![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=flat-square&logo=fastapi&logoColor=white) ![Uvicorn](https://img.shields.io/badge/Uvicorn-ASGI%20%2B%20WebSockets-499848?style=flat-square) `httpx` · `zeroconf` |
| **AI, Voice & Memory** | `faster-whisper` (STT) · `edge-tts` (TTS) · `sqlite-vec` · `fastembed` · `aiosqlite` · Optional `insightface` + `onnxruntime` |
| **MCP & Security** | ![MCP](https://img.shields.io/badge/MCP%20SDK-2.0%2B-111111?style=flat-square) Google OAuth 2.0 (`cryptography` encrypted SQLite token store) · Device Bearer Auth |
| **Web Dashboard** | ![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black) ![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?style=flat-square&logo=typescript&logoColor=white) ![Ant Design](https://img.shields.io/badge/Ant%20Design-6.x-0170FE?style=flat-square&logo=antdesign&logoColor=white) `@lobehub/ui` · `motion` · `three.js` · `esbuild` |

---

## <img src="./docs/assets/icons/layers.svg" alt="" width="20" height="20" align="absmiddle" /> Core System Modules & Features

1. **Dual-Core ReAct Agent Engine (`main/agent/`)**
   Runs up to 10 ReAct reasoning iterations on Core 1 while Core 0 handles Wi-Fi, Telegram/Feishu channels, backend config sync (`GET /api/config`), and outbound message dispatch over FreeRTOS queues (`s_inbound_queue` / `s_outbound_queue`), isolating large JSON ASTs and LLM context buffers in 8 MB Octal PSRAM.

2. **Full-Duplex Voice Pipeline & Voice Debug Bench (`main/voice/`, `main/tools/tool_audio.c`, `/stt`)**
   Unifies `INMP441` RX and `MAX98357A` TX onto full-duplex 16 kHz I2S0 with reference-counted speaker session locking, TX silence drain, preemptible background WakeNet/VAD capture, adaptive noise-floor tracking, and generation-scoped (`turn_gen`) barge-in. Includes an interactive `/stt` **Voice & Speaker Debug Bench** for isolated capture diagnostics, TTS-to-STT loopback, and automated acoustic regression checks.

3. **Multimodal Camera Vision & Expressive OLED (`main/tools/tool_camera.c`, `main/display/`)**
   Supports short-click snapshot capture and hold-to-ask multimodal voice+vision queries (`POST /api/camera/vision-query`), live camera polling from the dashboard, optional local **Owner Face** enrollment/detection (`owner_face_service.py`), and smooth SSD1306 eye animations + keyword summarization.

4. **MCP Host & Small-LLM Parameter Normalizer (`espet-backend/mcp/`, `api/mcp_normalizer.py`)**
   Maintains persistent connections to Google Workspace MCP servers (`Gmail`, `Calendar`, `Drive`, `Docs`), auto-discovers tools for the ESP32 on boot (`GET /api/tools`), and automatically repairs common small-LLM argument schema mismatches (`snake_case` → `camelCase`, field aliases) before execution.

5. **Cloud Link Hybrid Gateway & Semantic Vector Memory (`main/channels/cloud_link/`, `services/rag_service.py`)**
   Maintains a persistent `/ws/device` WebSocket connection to offload Telegram bot polling, server-side LLM relay, remote TTS triggers (`POST /api/cloud/tts-say`), and **sqlite-vec** + **fastembed** semantic long-term memory retrieval across conversations.

6. **React 19 + 3D Avatar Control Center (`espet-backend/src/`)**
   Single-page Glass UI featuring **Home**, **Cloud**, **Chat**, **Camera**, **Assistant** (`SOUL.md`, `USER.md`, `MEMORY.md`, semantic memory, skills, cron), and **System** (device, Google OAuth, logs) views alongside a live **Three.js** 3D avatar viewer (`toy.bundle.js`).

7. **BLE Provisioning, mDNS Discovery & Runtime NVS Configuration (`main/onboard/`, `main/sync/`, `main/cli/`)**
   Replaces static compile-time secrets with pure runtime **NVS** configuration via **Web Bluetooth** (`ble_prov.html`) or UART Serial REPL (`wifi_set`, `wifi_prov`, `set_backend`, `set_api_key`, `config_show`), automatically ignoring loopback URLs (`127.0.0.1` / `localhost`) during LAN discovery.

---

## <img src="./docs/assets/icons/server.svg" alt="" width="20" height="20" align="absmiddle" /> System Architecture

```text
                    [ User Voice / Button / Telegram / Feishu / Web UI ]
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                           ESP32-S3 FIRMWARE (FreeRTOS Dual-Core)                       │
│                                                                                        │
│   Core 0 (Networking & I/O)                     Core 1 (Compute & Real-Time Audio)     │
│   ├─ Wi-Fi / BLE GATT / mDNS Discovery          ├─ I2S0 Audio Capture (INMP441)        │
│   ├─ Cloud Link (/ws/device) & Gateway (:18789) ├─ ESP-SR WakeNet ("Hi ESP") & VAD     │
│   ├─ Telegram / Feishu / Serial REPL CLI        └─ ReAct Agent Loop (agent_loop_task)  │
│   ├─ Config Sync & Outbound Dispatcher               ├─ Context: SOUL/USER/MEMORY/SKILLS│
│   └─ FreeRTOS Message Bus ◄──────────────────────────┴─ Tool Registry (Local & MCP)    │
└──────────────────────────┬──────────────────────────────────┬──────────────────────────┘
                           │ Local C Tools                    │ HTTP / WebSocket (LAN)
                           ▼                                  ▼
         ┌──────────────────────────────────┐   ┌────────────────────────────────────────┐
         │      ESP32-S3 PERIPHERALS        │   │      FASTAPI COMPANION BACKEND (:8000) │
         │  • SSD1306 I2C OLED Display      │   │  • MCP Host (Gmail, Calendar, Drive)   │
         │  • MAX98357A Speaker / INMP441   │   │  • Faster-Whisper STT & Edge-TTS       │
         │  • OV2640 Camera (DVP)           │   │  • Vision LLM Relay & Face Detection   │
         │  • GPIO 41 Button · GPIO 42 LED  │   │  • sqlite-vec + fastembed RAG Memory   │
         └──────────────────────────────────┘   │  • React 19 + 3D Avatar Dashboard UI    │
                                                └────────────────────────────────────────┘
```

### Repository Structure

```text
espet/
├── main/                          # Pure C ESP-IDF v5.5+ firmware (ESP32-S3)
│   ├── mimi.c                     # Boot sequence, NVS/SPIFFS init, button & task wiring
│   ├── mimi_config.h              # Pinout constants, FreeRTOS stacks/priorities, defaults
│   ├── agent/                     # ReAct execution loop & system context builder
│   ├── voice/                     # "Hi ESP" WakeNet + adaptive VAD + STT/TTS client
│   ├── tools/                     # GPIO policy, OLED, full-duplex I2S audio, OV2640 camera, web
│   ├── display/                   # SSD1306 expressive eye animations & status driver
│   ├── channels/                  # Cloud Link (/ws/device), Telegram, Feishu adapters
│   ├── onboard/                   # BLE GATT Wi-Fi & backend provisioning (`wifi_onboard_ble.c`)
│   ├── sync/                      # mDNS + NVS backend discovery & periodic config sync
│   └── cli/                       # Interactive UART Serial REPL console (115200 baud)
├── spiffs_data/                   # Default persona, user profile, memory & markdown skills
│   ├── config/                    # SOUL.md, USER.md
│   ├── memory/                    # MEMORY.md
│   └── skills/                    # daily-briefing.md, gpio-control.md, weather.md, ...
├── espet-backend/                 # Async Python 3.11+ FastAPI companion backend
│   ├── main.py                    # App entrypoint, mDNS advertisement & MCP lifespan
│   ├── api/                       # /api/mcp, /api/voice, /api/camera, /api/cloud, /api/memory
│   ├── auth/                      # Device bearer auth & encrypted SQLite Google OAuth store
│   ├── mcp/                       # Multi-server MCP client & tool registry
│   ├── services/                  # RAG, OLED summarizer, Telegram gateway, owner face detection
│   ├── src/                       # Dashboard SPA (React 19 + Ant Design 6 + @lobehub/ui)
│   └── static/                    # Compiled SPA bundle, 3D avatar assets, /stt & /ble_prov.html
├── docs/                          # Hardware runbooks, architecture notes & integration guides
├── partitions.csv                 # 16 MB Flash partition table (OTA_0, OTA_1, 11.8 MB SPIFFS)
└── AGENTS.md                      # Canonical repository development guidelines
```

---

## <img src="./docs/assets/icons/cpu.svg" alt="" width="20" height="20" align="absmiddle" /> Hardware Pinout Reference

Configured in [`main/mimi_config.h`](./main/mimi_config.h) and [`main/tools/gpio_policy.h`](./main/tools/gpio_policy.h) for **ESP32-S3-WROOM-1-N16R8**:

| Peripheral | Component | GPIO Pin(s) | Protocol / Policy Notes |
|---|---|---|---|
| **OLED Display** | SSD1306 (128x64) | **GPIO 1 (SDA), GPIO 2 (SCL)** | I2C0 (400 kHz, internal pull-up; protected) |
| **Camera Sensor** | OV2640 DVP | **GPIO 4–13, 15–18** | DVP parallel bus & SCCB (protected) |
| **Audio I2S Clock** | INMP441 / MAX98357A | **GPIO 38 (BCLK), GPIO 39 (WS)** | Shared full-duplex I2S0 master clocks (protected) |
| **Audio Data** | INMP441 / MAX98357A | **GPIO 40 (Mic IN), GPIO 21 (Spk OUT)** | Full-duplex 16 kHz I2S0 audio (protected) |
| **Tactile Button** | Green Push Button | **GPIO 41** | Input pull-up; short click = snapshot, hold = voice query |
| **Status LED** | Discrete White LED | **GPIO 42** | Digital output (`1` = ON, `0` = OFF; LLM-controllable) |
| **UART Console** | CP2102 / CH340 Bridge | **GPIO 43 (TX), GPIO 44 (RX)** | Interactive Serial REPL (`115200` baud; protected) |
| **Native USB** | USB Serial / JTAG | **GPIO 19 (D-), GPIO 20 (D+)** | High-speed `idf.py flash` (protected) |

> **Hardware Safety**: LLM-callable GPIO tools (`gpio_write`, `gpio_read`, `gpio_read_all`) are strictly constrained to allowlisted safe pins (`41, 42`), preventing accidental interference with Octal PSRAM/Flash (`GPIO 33–37`), audio clocks, OLED I2C, or camera lines.

---

## <img src="./docs/assets/icons/terminal.svg" alt="" width="20" height="20" align="absmiddle" /> Quick Start

### Prerequisites
- **Hardware**: `ESP32-S3-WROOM-1-N16R8` (16 MB Flash / 8 MB Octal PSRAM) wired per the pinout table above
- **Firmware Toolchain**: [ESP-IDF v5.5+](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/get-started/) (`>=5.5.0, <5.6.0`)
- **Backend Runtime**: Python `3.11+` (Node.js `18+` optional if rebuilding frontend assets under `espet-backend/src/`)

### 1. Start the Companion Backend

```bash
cd espet-backend

# Create virtual environment and install Python dependencies
python -m venv venv
# Windows: venv\Scripts\activate
source venv/bin/activate
pip install -r requirements.txt

# Configure environment variables (DEVICE_API_KEY, LLM keys, Google OAuth, Telegram)
cp .env.example .env

# Run the FastAPI server on LAN (port 8000) with mDNS advertisement
uvicorn main:app --host 0.0.0.0 --port 8000
```

Open the Web Control Center at `http://localhost:8000` (or `http://<YOUR_LAN_IP>:8000`).

### 2. Build & Flash Firmware (ESP32-S3)

CMake automatically detects your workstation LAN IP (`HOST_IP` / `BACKEND_IP`) during configuration, and all credentials are stored dynamically in **NVS**—no compile-time secret header setup required.

```bash
# Activate ESP-IDF v5.5+ environment first
idf.py set-target esp32s3
idf.py fullclean && idf.py build

# Flash over Native USB JTAG / UART port
idf.py -p <PORT> flash monitor
```

### 3. Wireless Provisioning (BLE) or Serial CLI Setup

- **Wireless BLE Provisioning**: While unprovisioned (or after holding/resetting Wi-Fi credentials), open `http://localhost:8000/static/ble_prov.html` in Chrome/Edge over Web Bluetooth to pair with ESPET and save your Wi-Fi SSID/password + backend LAN URL (`http://<LAN_IP>:8000`) directly into NVS.
- **UART Serial Console (`115200` baud on COM port)**:

```text
espet> wifi_set YourWiFiSSID YourWiFiPassword
espet> set_backend http://192.168.1.50:8000
espet> config_show
espet> wifi_status
```

### 4. Hardware Smoke Tests

```text
espet> tool_exec gpio_write '{"pin":42,"state":1}'   # Turn ON white status LED
espet> tool_exec audio_play_tone "{}"                # Test speaker (440 Hz sine wave)
espet> tool_exec audio_record_test "{}"              # Test INMP441 microphone capture
espet> heap_info                                     # Inspect SRAM & PSRAM headroom
```

---

## <img src="./docs/assets/icons/file-text.svg" alt="" width="20" height="20" align="absmiddle" /> Documentation

| Document | Description |
|---|---|
| [`AGENTS.md`](./AGENTS.md) | Canonical repo rules, FreeRTOS task layout, conventions & pinout |
| [`.agent/SYSTEM_OVERVIEW.md`](./.agent/SYSTEM_OVERVIEW.md) | Detailed subsystem architecture & chronological change log |
| [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) | Firmware internals, SPIFFS memory layout & gateway protocol |
| [`docs/telegram_hardware_testing.md`](./docs/telegram_hardware_testing.md) | Physical button, Telegram & hardware end-to-end verification runbook |
| [`docs/WIFI_BLE_PROVISIONING.md`](./docs/WIFI_BLE_PROVISIONING.md) | BLE Wi-Fi & backend provisioning guide (`PROV_ESPET_XXXX`, `ble_prov.html`) |
| [`CONTRIBUTING.md`](./CONTRIBUTING.md) | Branching, commit conventions & contribution guidelines |

---

## <img src="./docs/assets/icons/users.svg" alt="" width="20" height="20" align="absmiddle" /> Project Team

Developed as a **Final Year Project (TAR UMT — Tunku Abdul Rahman University of Management and Technology)** by:

| Contributor | Role & Focus | GitHub |
|---|---|---|
| **Cham Herman** | Firmware Voice Pipeline, Full-Duplex Audio, Companion FastAPI Backend, Cloud Link, BLE/mDNS Discovery & System Architecture | [@ChamHerman](https://github.com/ChamHerman) |
| **Jeff Wong** | OV2640 Vision Pipeline, OLED Expressive Animations, Hardware Integration, React 19 + 3D Control Center & Debug Tooling | Contributor |

---

## <img src="./docs/assets/icons/award.svg" alt="" width="20" height="20" align="absmiddle" /> Acknowledgments

ESPET is built upon and gratefully credits the open-source foundation of:
- **[MimiClaw](https://github.com/memovai/mimiclaw)** — for pioneering the pure-C ESP32-S3 ReAct agent loop, FreeRTOS message bus, and SPIFFS markdown memory architecture that sparked this project.
- **[OpenClaw](https://openclaw.ai)** — for inspiring the local-first autonomous assistant & tool-calling philosophy.
- **[Espressif ESP-IDF & ESP-SR](https://github.com/espressif/esp-idf)**, **[FastAPI](https://fastapi.tiangolo.com/)**, **[Model Context Protocol](https://modelcontextprotocol.io/)**, and **[LobeHub UI](https://github.com/lobehub/lobe-ui)** for the underlying embedded and web tooling.

---

## <img src="./docs/assets/icons/scale.svg" alt="" width="20" height="20" align="absmiddle" /> License

Distributed under the **MIT License**. See [`LICENSE`](./LICENSE) for full details.
