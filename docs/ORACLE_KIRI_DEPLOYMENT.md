# ESPET Backend Production Deployment Runbook (Oracle Cloud SG + Kiri + Host Caddy)

Production deployment guide for running `espet-backend` 24/7 with minimal Malaysia → Singapore latency (~5–15 ms RTT) on an **Oracle Cloud Always Free ARM64 VPS** (`ap-singapore-1`, 2 OCPU / 8 GB RAM), using **Kiri** (`libracoder/kiri`) for single-container execution, **Host Caddy** for automatic Let's Encrypt HTTPS/WSS, **Cloudflare DNS-only (Grey Cloud)**, and **GitHub Actions** SSH auto-deploy.

---

## 1. Architecture Overview

### Network, Ingress & Runtime Topology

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
        FW["VCN Security List + iptables\nPorts: 22 (SSH), 80 (HTTP), 443 (HTTPS/WSS)"]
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

### Request & Latency Path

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

### Automated Commit-to-Deploy Flow

```mermaid
flowchart TD
    DEV["Developer pushes commit to main\n(changes in espet-backend/**)"] --> GHA["GitHub Actions Workflow\n(.github/workflows/deploy-backend.yml)"]
    GHA --> SSH["SSH into Oracle SG VPS\n(Secrets: HOST, USER, SSH_KEY)"]
    SSH --> PULL["git fetch origin main\ngit reset --hard origin/main"]
    PULL --> BUILD["kiri compose up -d --build\n(Reuses cached pip/apt layers)"]
    BUILD --> SWAP["Container recreate\n(Mounts ./db, ./data, ./.cache, .env)"]
    SWAP --> HC["Health Check: curl -sf http://127.0.0.1:8000/health"]
    HC -- "200 OK" --> DONE["Deployment Live"]
    HC -- "Failure" --> LOGS["kiri logs espet-backend --tail 50 & Exit 1"]
```

---

## 2. Why Direct Cloudflare DNS-Only + Host Caddy Beats Cloudflare Tunnel

| Dimension | Host Caddy + Cloudflare DNS-Only (Chosen) | Cloudflare Tunnel (`cloudflared`) |
|---|---|---|
| **Latency (MY → SG)** | **Lowest (~5–15 ms direct)** | Higher (~10–35 ms; extra Cloudflare Edge + tunnel hop) |
| **Extra Daemon / Hop** | Native Host `caddy` (~15 MB RAM, direct loopback) | Extra `cloudflared` daemon/container (~40–60 MB RAM) |
| **Firewall Ports** | Open TCP `80` and `443` on Oracle VCN | Zero inbound ports needed (outbound tunnel) |
| **TLS / HTTPS / WSS** | Automatic Let's Encrypt via Caddy | Automatic Cloudflare Edge SSL |
| **Google OAuth** | Works (`https://espet.yourdomain.com/auth/google/callback`) | Works (`https://espet.yourdomain.com/auth/google/callback`) |
| **Origin IP Privacy** | Origin IP visible in DNS (can switch to Proxied / Tunnel later if DDoS protection is needed) | Origin IP hidden behind Cloudflare |

---

## 3. Step-by-Step Oracle VPS & Cloudflare Cutover

### Step 1: Oracle VCN Firewall, Host `iptables`, and 2 GB Swap

1. **Oracle Cloud Console (VCN Security List)**:
   - Navigate to **Networking → Virtual Cloud Networks → `<Your VCN>` → Public Subnet → Default Security List**.
   - Add **Ingress Rules**:
     - Source CIDR `0.0.0.0/0`, IP Protocol `TCP`, Destination Port `80` (ACME HTTP-01 challenge + HTTP→HTTPS redirect)
     - Source CIDR `0.0.0.0/0`, IP Protocol `TCP`, Destination Port `443` (HTTPS / WSS traffic)

2. **SSH into the Oracle VPS and open host firewall + add 2 GB swap**:
   *(Oracle Ubuntu images enforce restrictive `iptables` rules by default alongside `ufw`.)*
   ```bash
   # Open ports 80 and 443 in host iptables
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
   sudo netfilter-persistent save || true

   # Add 2 GB swap as safety net for pip builds & ML model loading
   sudo fallocate -l 2G /swapfile
   sudo chmod 600 /swapfile
   sudo mkswap /swapfile
   sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   ```

---

### Step 2: Install Kiri (`aarch64`) & Host Caddy

1. **Install Kiri**:
   ```bash
   curl -fsSL https://runkiri.com/install.sh | bash
   sudo kiri host-access $USER
   newgrp kiri
   kiri --version
   ```
   > **Fallback note**: If Ubuntu 26.04 (`aarch64` / Kernel 7.0) hits an early Kiri compatibility issue, install standard Docker Engine + Compose v2 (`sudo apt update && sudo apt install -y docker.io docker-compose-v2 && sudo usermod -aG docker $USER`)—the repository `Dockerfile` and `docker-compose.yml` work identically without modification.

2. **Install Host Caddy & Git**:
   ```bash
   sudo apt update && sudo apt install -y caddy git curl
   ```

---

### Step 3: Configure Cloudflare DNS-Only (Grey Cloud) & Host Caddy

1. In **Cloudflare Dashboard → `<Your Domain>` → DNS → Records → Add Record**:
   - **Type**: `A`
   - **Name**: `espet` *(creates `espet.yourdomain.com`)*
   - **IPv4 address**: `<YOUR_ORACLE_VPS_PUBLIC_IP>`
   - **Proxy status**: **DNS only (Grey Cloud)** — *mandatory for zero-tunnel direct latency and Let's Encrypt issuance on Host Caddy*.
   - **TTL**: Auto

2. Clone the repo on the VPS and install the Caddy config:
   ```bash
   cd ~
   git clone https://github.com/ChamHerman/espet.git
   sudo cp ~/espet/espet-backend/deploy/Caddyfile /etc/caddy/Caddyfile
   # Replace espet.yourdomain.com with your real subdomain:
   sudo nano /etc/caddy/Caddyfile

   sudo caddy validate --config /etc/caddy/Caddyfile
   sudo systemctl enable --now caddy
   sudo systemctl reload caddy
   ```

---

### Step 4: Configure `.env` & Launch the Backend Container

```bash
cd ~/espet/espet-backend
mkdir -p data db .cache
cp .env.example .env
nano .env
```

Verify these production settings inside `.env`:
- `DEVICE_API_KEY=<random-secret-matching-firmware>`
- `GOOGLE_CLIENT_ID=<your-google-client-id>`
- `GOOGLE_CLIENT_SECRET=<your-google-client-secret>`
- `GOOGLE_REDIRECT_URI=https://espet.yourdomain.com/auth/google/callback`
- `VOICE_STT_MODEL=base`
- `VOICE_STT_DEVICE=cpu`
- `VOICE_STT_COMPUTE_TYPE=int8`
- `CLOUD_GATEWAY_ENABLED=true` *(if using hybrid Telegram gateway)* + `TELEGRAM_BOT_TOKEN` + `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL`

Launch with a single command:
```bash
kiri compose up -d --build
```
*(Persistent mounts `./db`, `./data`, `./.env:ro`, and `./.cache` ensure SQLite databases, OAuth tokens, memory config, and downloaded Whisper `base` / FastEmbed `BAAI/bge-small-en-v1.5` weights survive container rebuilds.)*

---

### Step 5: Configure GitHub Actions Auto-Deploy Secrets

In GitHub Repository → **Settings → Secrets and variables → Actions → New repository secret**, add:
- `ORACLE_VM_HOST`: `<YOUR_ORACLE_VPS_PUBLIC_IP>`
- `ORACLE_VM_USER`: `ubuntu`
- `ORACLE_VM_SSH_KEY`: Full contents of your Oracle SSH private key (`.key` / `.pem`)

Every subsequent push to `main` touching `espet-backend/**` (or manual **Run workflow** via `workflow_dispatch`) will SSH in, reset to `origin/main`, run `kiri compose up -d --build`, and verify `http://127.0.0.1:8000/health`.

---

### Step 6: Update Google OAuth & ESP32 Firmware Endpoint

1. **Google Cloud Console**:
   - Open **APIs & Services → Credentials → OAuth 2.0 Client IDs**.
   - Add `https://espet.yourdomain.com/auth/google/callback` to **Authorized redirect URIs**.
   - Visit `https://espet.yourdomain.com/auth/google` once in your browser (or click **Login with Google** in the dashboard) to authorize Gmail, Calendar, and Drive.

2. **ESP32-S3 Device Cutover (No Re-flash Required)**:
   - Via **Serial CLI** (UART COM port at 115200 baud):
     ```text
     espet> set_backend https://espet.yourdomain.com
     ```
   - Or via **Web Bluetooth Provisioning** (`ble_prov.html` / `/static/ble_prov.html`) by entering `https://espet.yourdomain.com` in the **Backend Server URL** field.
   - All firmware HTTP/WebSocket clients (`cloud_link.c`, `tool_camera.c`, `tool_registry.c`, `config_sync.c`, `voice_client.c`) already attach `esp_crt_bundle_attach` and automatically map `https://` → `wss://`.

---

## 4. Verification & Latency Checks

### On the Oracle VPS
```bash
kiri ps
curl -sf http://127.0.0.1:8000/health
sudo systemctl status caddy --no-pager
```

### From Malaysia (Local Workstation)
1. **Verify TLS & Public Endpoint**:
   ```bash
   curl -i https://espet.yourdomain.com/health
   ```
   Expected: `HTTP/2 200`, valid Let's Encrypt certificate, and JSON health status.

2. **Measure Round-Trip Latency (TTFB)**:
   ```bash
   curl -o /dev/null -s -w "DNS: %{time_namelookup}s | TLS: %{time_appconnect}s | TTFB: %{time_starttransfer}s | Total: %{time_total}s\n" https://espet.yourdomain.com/health
   ```
   Expected: ~10–30 ms warm TTFB/total time after DNS/TLS handshake.

3. **Verify ESP32 Cloud Link & Voice**:
   - In Serial Monitor (`idf.py monitor`), verify `cloud: connected to cloud gateway` over `wss://`.
   - Test a voice query and a Google tool call to confirm low-latency end-to-end execution.
