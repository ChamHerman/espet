# ESPET Backend Production Architecture & Deployment Plan (Oracle Cloud SG + Kiri + Caddy)

## [Goal Description]

Migrate `espet-backend` from **InstaBox (free tier)** to a dedicated **24/7, ultra-low-latency** deployment on **Oracle Cloud Infrastructure (OCI) Always Free** in **Singapore (`ap-singapore-1` — SG Kampong Loyang)**.

### Why This Stack Achieves the Lowest Possible Latency
1. **Direct Malaysia → Singapore Path (~5–15 ms RTT)**: Replacing InstaBox eliminates microVM auto-pause cold starts and global proxy relays.
2. **Cloudflare DNS-Only (Grey Cloud) + Host Caddy TLS (No Tunnel Hop)**:
   - **Answering "Is Cloudflare Tunnel needed / does it add latency?"**:
     - **Not needed** when your VPS already has a static public IPv4 (like Oracle Cloud). Cloudflare Tunnel (`cloudflared`) routes every packet through an extra `Client → Cloudflare Edge → Encrypted Tunnel → Origin` hop, adding **~5–20 ms** of extra round-trip overhead and an extra daemon process.
     - Instead, using **Cloudflare DNS-only (Grey Cloud ☁️)** on your existing Cloudflare domain + **Host Caddy** directly on the Oracle VM gives you **valid Let's Encrypt HTTPS/WSS** (required by Google OAuth) with **zero middleman proxy hop**.
     - *(If you ever need hidden origin IP / DDoS mitigation later, you can flip the DNS record from Grey Cloud to Orange Cloud or swap in `cloudflared` without touching the backend code.)*
3. **Kiri Container Runtime (`libracoder/kiri`)**:
   - Written in Rust; runs containers **directly on the Linux host kernel** (`systemd` service `kiri.service` + `/run/kiri/docker.sock`) with ~15 MB daemon memory—far lighter than `dockerd` + `containerd` + `runc` while keeping 100% Docker Engine API / Compose compatibility (`kiri compose up -d --build`).
   - Runs **only 1 container** (`espet-backend`). Caddy runs natively on the host for zero container-NAT overhead on TLS/WebSockets.
4. **2 OCPU / 8 GB RAM (`aarch64` Neoverse-N1)**:
   - Plenty of CPU/RAM headroom to run `faster-whisper` (`base` model, `int8`) + `fastembed` (`BAAI/bge-small-en-v1.5`) + `uvicorn` + `sqlite-vec` without downgrading models or starving the WebSocket gateway.

---

## System Architecture

### 1. Network, Ingress & Runtime Architecture

```mermaid
flowchart LR
    subgraph MY["Malaysia (Client Side)"]
        ESP["ESP32-S3 Firmware\n(WSS / HTTPS / Voice / Cam)"]
        WEB["Owner Browser\n(Dashboard & OAuth)"]
    end

    subgraph CF["Cloudflare DNS (Grey Cloud - DNS Only)"]
        DNS["A Record: espet.yourdomain.com\nResolves directly to Oracle Public IP"]
    end

    subgraph OCI["Oracle Cloud Always Free VPS (Singapore - 2 OCPU / 8 GB ARM64)"]
        FW["VCN Security List + UFW\nPorts: 22 (SSH), 80 (HTTP), 443 (HTTPS/WSS)"]
        CADDY["Host Caddy (systemd)\nAuto Let's Encrypt TLS\nReverse Proxy to 127.0.0.1:8000"]

        subgraph KIRI["Kiri Rust Container Runtime (kiri.service)"]
            APP["Container: espet-backend\nFastAPI + Uvicorn + MCP Client\nfaster-whisper (base) + fastembed"]
        end

        subgraph VOL["Persistent Host Storage"]
            DB["./db (espet.db, tokens.db)"]
            DATA["./data (Memory & Config)"]
            ENV[".env (Secrets & Keys)"]
            CACHE["./.cache (Whisper & FastEmbed Weights)"]
        end
    end

    subgraph EXT["External Upstream APIs"]
        TG["Telegram Bot API"]
        LLM["LLM Provider API"]
        GMCP["Google MCP Servers\n(Gmail, Calendar, Drive)"]
    end

    ESP -. "DNS Lookup" .-> DNS
    WEB -. "DNS Lookup" .-> DNS
    ESP -- "Direct TLS / WSS (5-15ms)" --> FW
    WEB -- "Direct HTTPS" --> FW
    FW --> CADDY
    CADDY -- "Loopback HTTP/WS 127.0.0.1:8000" --> APP
    APP <--> DB
    APP <--> DATA
    APP <--> ENV
    APP <--> CACHE
    APP <--> TG
    APP <--> LLM
    APP <--> GMCP
```

---

### 2. Request & Latency Path Comparison

```mermaid
sequenceDiagram
    participant ESP as ESP32-S3 (Malaysia)
    participant Caddy as Host Caddy (Oracle SG :443)
    participant App as espet-backend in Kiri (:8000)
    participant AI as Whisper / FastEmbed / MCP

    Note over ESP,Caddy: Direct TCP/TLS connection (~5-15ms RTT, no tunnel hop)
    ESP->>Caddy: WSS /api/cloud/ws/device (persistent socket)
    ESP->>Caddy: HTTPS POST /api/voice/transcribe (16kHz PCM)
    Caddy->>App: HTTP/1.1 Loopback 127.0.0.1:8000
    App->>AI: Local int8 inference (2 vCPU ARM64)
    AI-->>App: Transcript + RAG context
    App-->>Caddy: JSON Response
    Caddy-->>ESP: HTTPS 200 OK
```

---

### 3. Automated Commit-to-Deploy Flow (GitHub Actions + Kiri)

```mermaid
flowchart TD
    DEV["Developer pushes commit to main\n(changes in espet-backend/**)"] --> GHA["GitHub Actions Workflow\n(.github/workflows/deploy-backend.yml)"]
    GHA --> SSH["SSH into Oracle SG VPS\n(Secrets: HOST, USER, SSH_KEY)"]
    SSH --> PULL["git fetch origin main\ngit reset --hard origin/main"]
    PULL --> BUILD["kiri compose up -d --build\n(Reuses cached pip/apt layers)"]
    BUILD --> SWAP["Zero-downtime container recreate\n(Mounts ./db, ./data, ./.cache, .env)"]
    SWAP --> HC["Health Check: curl -sf http://127.0.0.1:8000/health"]
    HC -- "200 OK" --> DONE["Deployment Live"]
    HC -- "Failure" --> LOGS["kiri logs espet-backend --tail 50 & Exit 1"]
```

---

## Cloudflare Tunnel vs. Host Caddy + Cloudflare DNS-Only

| Dimension | Host Caddy + Cloudflare DNS-Only (Chosen) | Cloudflare Tunnel (`cloudflared`) |
|---|---|---|
| **Latency (MY → SG)** | **Lowest (~5–15 ms direct)** | Slightly higher (~10–35 ms; extra edge + tunnel hop) |
| **Extra Container / Daemon** | Host `caddy` (~15 MB RAM, native socket) | `cloudflared` container (~40–60 MB RAM) |
| **Firewall Ports** | Open TCP `80` and `443` on Oracle VCN | Zero inbound ports needed (outbound tunnel) |
| **TLS / HTTPS / WSS** | Automatic Let's Encrypt via Caddy | Automatic Cloudflare Edge SSL |
| **Google OAuth Compatible** | Yes (`https://espet.yourdomain.com/auth/google/callback`) | Yes (`https://espet.yourdomain.com/auth/google/callback`) |
| **Origin IP Privacy / DDoS** | Origin IP visible in DNS (can toggle Orange Cloud anytime) | Origin IP hidden behind Cloudflare |

---

## User Review Required

> [!IMPORTANT]
> **Kiri on Ubuntu 26.04 LTS (`aarch64` / Kernel 7.0)**:
> Ubuntu 26.04 is a very recent release (`7.0.0-1015-oracle`), and Kiri is an actively evolving Rust runtime. During initial VPS provisioning, verify `kiri compose up -d` works cleanly on your VM. Because the `Dockerfile` and `docker-compose.yml` strictly follow the open Docker/OCI Compose standard, if Kiri ever hits an OS-level quirk you can drop in standard Docker CE (`apt install docker.io docker-compose-v2`) with zero changes to any repository files.

> [!NOTE]
> **Persistent Model Cache (`./.cache`)**:
> `espet-backend` downloads `faster-whisper` (`base`, ~145 MB) and `fastembed` (`BAAI/bge-small-en-v1.5`, ~130 MB) on first use. Mounting `./.cache:/root/.cache` ensures container rebuilds **never** re-download AI weights and startup stays fast.

> [!NOTE]
> **Scope of Changes**:
> Per your confirmation, **only server containerization, Caddy config, and CI/CD files** will be created in the repository right now. Domain DNS, Google OAuth URI updates, and ESP32 firmware URL (`MIMI_BACKEND_URL` / Serial CLI `set_backend_url`) will be configured by you afterwards using the runbook below.

---

## Proposed Changes

### Component 1: Containerization (`espet-backend/`)

#### [NEW] `espet-backend/Dockerfile`
- ARM64-native (`python:3.11-slim-bookworm`) image optimized for layer caching (`requirements.txt` installed before copying source code, so code-only commits rebuild in seconds).
- Includes `ffmpeg`, `libsm6`, `libxext6`, and `curl` (needed for voice audio conversion via PyAV/edge-tts and container health checks).
- Sets `OMP_NUM_THREADS=2` and `CT2_NUM_THREADS=2` to match the 2-OCPU Oracle VM cleanly.

```dockerfile
FROM python:3.11-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive \
    OMP_NUM_THREADS=2 \
    CT2_NUM_THREADS=2

WORKDIR /app

# System dependencies for voice pipeline (ffmpeg, PyAV) & healthchecks
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ffmpeg \
    libsm6 \
    libxext6 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first (cached across code-only commits)
COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install -r requirements.txt

# Copy backend source & pre-built static dashboard
COPY . .

# Ensure persistent mount points exist
RUN mkdir -p /app/data /app/db /app/static /root/.cache

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "127.0.0.1"]
```

> *Note on `--proxy-headers --forwarded-allow-ips 127.0.0.1`*: Allows `uvicorn` to trust `X-Forwarded-Proto` / `X-Forwarded-For` from Host Caddy so redirects and logs report accurate HTTPS schemes and client IPs.

---

#### [NEW] `espet-backend/docker-compose.yml`
- Defines **a single lightweight container** (`espet-backend`) bound strictly to `127.0.0.1:8000` (never exposed raw on `0.0.0.0:8000` to the internet; Host Caddy fronts it via TLS).
- Mounts `./data`, `./db`, `./.env`, and `./.cache` so SQLite databases, OAuth tokens, memory files, and Whisper/FastEmbed model weights persist across rebuilds.

```yaml
services:
  backend:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: espet-backend
    restart: unless-stopped
    env_file:
      - .env
    volumes:
      - ./data:/app/data
      - ./db:/app/db
      - ./.env:/app/.env
      - ./.cache:/root/.cache
    ports:
      - "127.0.0.1:8000:8000"
    healthcheck:
      test: ["CMD", "curl", "-sf", "http://127.0.0.1:8000/health"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 30s
```

---

#### [NEW] `espet-backend/.dockerignore`
Prevents local Windows/macOS virtualenvs, `node_modules`, git history, local SQLite DBs, and `.env` from polluting the container build context.

```dockerignore
__pycache__/
*.pyc
*.pyo
*.pyd
.pytest_cache/
venv/
.venv/
node_modules/
tests/
.git/
.gitignore
.env
db/*.db
db/*.db-shm
db/*.db-wal
data/
.cache/
```

---

### Component 2: Reverse Proxy Configuration (`espet-backend/deploy/`)

#### [NEW] `espet-backend/deploy/Caddyfile`
Template configuration for Host Caddy (`/etc/caddy/Caddyfile`). Handles automatic Let's Encrypt HTTPS, HTTP/1.1 + WebSocket upgrades (`/ws/device`, `/api/cloud/ws/device`, `/api/camera/ws/device`), and zero-buffering streaming for voice/camera payloads.

```caddyfile
# Replace with your Cloudflare-managed subdomain (Grey Cloud / DNS-only)
espet.yourdomain.com {
    encode zstd gzip

    reverse_proxy 127.0.0.1:8000 {
        # Flush immediately for WebSockets, TTS audio streams, and MJPEG
        flush_interval -1
        header_up X-Real-IP {remote_host}
    }
}
```

---

### Component 3: Automated CI/CD Pipeline (`.github/workflows/`)

#### [NEW] `.github/workflows/deploy-backend.yml`
Runs automatically whenever commits affecting `espet-backend/**` (or the workflow itself) are pushed to `main` (and supports manual triggers via `workflow_dispatch`).

```yaml
name: Deploy ESPET Backend (Oracle SG + Kiri)

on:
  push:
    branches:
      - main
    paths:
      - 'espet-backend/**'
      - '.github/workflows/deploy-backend.yml'
  workflow_dispatch:

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - name: Deploy to Oracle SG VPS via SSH (Kiri)
        uses: appleboy/ssh-action@v1.2.0
        with:
          host: ${{ secrets.ORACLE_VM_HOST }}
          username: ${{ secrets.ORACLE_VM_USER }}
          key: ${{ secrets.ORACLE_VM_SSH_KEY }}
          script: |
            set -euo pipefail
            echo "[+] Syncing repository on Oracle SG VPS..."
            cd ~/espet
            git fetch origin main
            git reset --hard origin/main

            cd ~/espet/espet-backend
            mkdir -p data db .cache

            echo "[+] Building & restarting espet-backend via Kiri..."
            kiri compose up -d --build

            echo "[+] Waiting for healthcheck..."
            for i in $(seq 1 20); do
              if curl -sf http://127.0.0.1:8000/health > /dev/null; then
                echo "[+] Backend healthy!"
                kiri ps
                exit 0
              fi
              sleep 2
            done

            echo "[!] Healthcheck failed — recent container logs:"
            kiri logs espet-backend --tail 50 || true
            exit 1
```

---

## Step-by-Step Oracle VPS & Cloudflare Setup Runbook (Post-Approval)

### Step 1: Oracle Cloud Firewall & OS Preparation (SSH into VPS)
1. **Oracle Cloud Console (VCN Security List)**:
   - Open **Networking → Virtual Cloud Networks → Your VCN → Public Subnet → Default Security List**.
   - Add **Ingress Rules**:
     - Source `0.0.0.0/0`, TCP Destination Port `80` (ACME HTTP-01 TLS cert challenge + redirect)
     - Source `0.0.0.0/0`, TCP Destination Port `443` (HTTPS / WSS traffic)
2. **Ubuntu Host Firewall (`iptables` / `ufw`) & 2 GB Swap Safety Net**:
   *(Oracle Ubuntu images ship with restrictive `iptables` rules by default alongside `ufw`)*
   ```bash
   # Open ports 80 and 443 on host firewall
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
   sudo netfilter-persistent save || true

   # Add 2 GB swap as safety net for pip builds & ML model loads
   sudo fallocate -l 2G /swapfile
   sudo chmod 600 /swapfile
   sudo mkswap /swapfile
   sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   ```

### Step 2: Install Kiri (`aarch64` Linux) & Host Caddy
1. **Install Kiri**:
   ```bash
   curl -fsSL https://runkiri.com/install.sh | bash
   sudo kiri host-access $USER
   # Log out and back in (or run: newgrp kiri) then verify:
   kiri --version
   ```
   *(If Ubuntu 26.04 has any `.deb` install friction, check [runkiri.com/releases](https://runkiri.com/releases) for the `arm64.deb`, or fall back to `sudo apt install -y docker.io docker-compose-v2`.)*
2. **Install Host Caddy**:
   ```bash
   sudo apt update && sudo apt install -y caddy git curl
   ```

### Step 3: Configure Cloudflare DNS (Grey Cloud / DNS-Only)
1. Log in to **Cloudflare Dashboard → Select Domain → DNS → Records → Add Record**:
   - **Type**: `A`
   - **Name**: `espet` (creates `espet.yourdomain.com`)
   - **IPv4 address**: `<YOUR_ORACLE_VPS_IP>`
   - **Proxy status**: **DNS only (Grey Cloud ☁️)** — *Critical for lowest latency and direct TLS*.
   - **TTL**: Auto
2. On the Oracle VPS, install the Caddyfile and reload Caddy:
   ```bash
   sudo cp ~/espet/espet-backend/deploy/Caddyfile /etc/caddy/Caddyfile
   # Edit domain in /etc/caddy/Caddyfile:
   sudo nano /etc/caddy/Caddyfile
   sudo systemctl enable --now caddy
   sudo systemctl reload caddy
   ```

### Step 4: Clone Repo, Configure `.env`, & Launch First Build
```bash
cd ~
git clone https://github.com/<YOUR_USER>/espet.git
cd ~/espet/espet-backend
cp .env.example .env
nano .env
```
Set inside `.env`:
- `DEVICE_API_KEY` (must match `MIMI_BACKEND_API_KEY` in firmware)
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
- `GOOGLE_REDIRECT_URI=https://espet.yourdomain.com/auth/google/callback`
- `VOICE_STT_MODEL=base`
- `VOICE_STT_DEVICE=cpu`
- `VOICE_STT_COMPUTE_TYPE=int8`
- `CLOUD_GATEWAY_ENABLED=true` (if using hybrid Telegram mode) + `TELEGRAM_BOT_TOKEN` + `LLM_*`

Launch with **one command**:
```bash
kiri compose up -d --build
```

### Step 5: Configure GitHub Actions Secrets
In GitHub Repo → **Settings → Secrets and variables → Actions → New repository secret**:
- `ORACLE_VM_HOST`: `<YOUR_ORACLE_VPS_IP>`
- `ORACLE_VM_USER`: `ubuntu`
- `ORACLE_VM_SSH_KEY`: Contents of your Oracle SSH private key (`.key` / `.pem`)

### Step 6: Point ESP32 & Google OAuth (When Ready)
1. **Google Cloud Console**: Add `https://espet.yourdomain.com/auth/google/callback` under Authorized Redirect URIs, then visit `https://espet.yourdomain.com/auth/google` once in your browser.
2. **ESP32-S3 Firmware** (no re-flash needed if using Serial CLI NVS override):
   ```text
   mimi> set_backend_url https://espet.yourdomain.com
   ```
   *(All firmware modules—`cloud_link.c`, `tool_camera.c`, `tool_registry.c`, `config_sync.c`, `voice_client.c`—already attach `esp_crt_bundle_attach` and convert `https://` → `wss://` automatically.)*

---

## Verification Plan

### Automated Verification
1. **Local & VPS Build Check**:
   ```bash
   cd espet-backend
   kiri compose build
   kiri compose up -d
   curl -sf http://127.0.0.1:8000/health
   ```
2. **CI/CD Pipeline Verification**:
   - Trigger `Deploy ESPET Backend (Oracle SG + Kiri)` via `workflow_dispatch` (or a small commit inside `espet-backend/`) and confirm GitHub Actions finishes green with `Backend healthy!`.

### Manual Verification (From Malaysia)
1. **TLS & Public Endpoint Check**:
   ```bash
   curl -i https://espet.yourdomain.com/health
   ```
   Expected: `HTTP/2 200`, valid Let's Encrypt certificate, and MCP servers/tools listed.
2. **Latency Measurement (TTFB)**:
   ```bash
   curl -o /dev/null -s -w "DNS: %{time_namelookup}s | TLS: %{time_appconnect}s | Total: %{time_total}s\n" https://espet.yourdomain.com/health
   ```
   Expected: ~10–30 ms warm HTTP response after DNS/TLS handshake.
3. **WebSocket & Voice End-to-End Test**:
   - Point ESP32 via `set_backend_url https://espet.yourdomain.com` and verify `cloud: connected to cloud gateway` (`wss://`) in serial monitor, plus fast voice transcription and Google MCP tool execution.
