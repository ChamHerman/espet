# ESPET Backend Production Deployment Guide (Oracle Cloud SG + Kiri + Host Caddy)

Complete, end-to-end production deployment documentation for running `espet-backend` 24/7 with minimal Malaysia → Singapore latency (~5–15 ms RTT) on **Oracle Cloud Infrastructure (OCI) Always Free** (`ap-singapore-1`, 2 ARM64 OCPUs / 8 GB RAM), using **Kiri** (`libracoder/kiri`), **Host Caddy**, **Cloudflare DNS-only (Grey Cloud)**, and **GitHub Actions** SSH auto-deploy.

---

## 1. Architecture & Design Decisions

### Why This Stack? (Hosting Comparison)

| Option | Verdict | Why |
|---|---|---|
| **Oracle Cloud Always Free (Singapore `ap-singapore-1`)** | **Chosen** | 24/7 uptime, static public IPv4, ~5–15 ms ping from Malaysia, up to 4 ARM64 OCPUs / 24 GB RAM free, native SQLite + Python C-extensions support. |
| **InstaBox (Free Plan)** | Retired | MicroVMs auto-pause after ~30 min inactivity (cold starts) and route through global proxy gateways, causing high latency. |
| **Cloudflare Workers (Free Plan)** | Infeasible | Cannot run `faster-whisper`, `sqlite-vec`, `fastembed`, persistent WebSockets (`/ws/device`), or local SQLite disk storage. |

### Why Direct Cloudflare DNS-Only + Host Caddy Instead of Cloudflare Tunnel?

- **Does Cloudflare Tunnel add latency?** Yes. `cloudflared` routes traffic through `ESP32 → Cloudflare Edge → Encrypted Tunnel → Origin`, adding ~5–20 ms of extra proxy overhead and an extra daemon (~40–60 MB RAM).
- **Is Cloudflare Tunnel needed?** Only if you cannot open inbound ports `80`/`443` or need your origin IP hidden behind Cloudflare DDoS protection.
- **Our Choice**: Use **Cloudflare DNS-only (Grey Cloud)** pointing directly to the Oracle VPS + **Host Caddy** on ports `80`/`443`:
  - Lowest possible latency (~5–15 ms direct Malaysia → Singapore).
  - Automatic Let's Encrypt HTTPS/WSS (required by Google OAuth callbacks).
  - Immediate streaming (`flush_interval -1`) for WebSockets, TTS audio, and MJPEG camera frames.
  - Zero lock-in: you can toggle Orange Cloud / `cloudflared` later without changing backend code.

### Why Kiri + Single-Container Setup + GitHub Actions?

- **Kiri (`libracoder/kiri`)**: Rust-based container runtime implementing the Docker Engine API (~15 MB daemon, runs containers directly on the Linux host kernel via `kiri.service` without `dockerd` + `containerd` + `runc` overhead).
- **Single Container (`espet-backend`)**: Host Caddy runs natively via `apt` (`systemd`) on `127.0.0.1:8000` to avoid container-NAT overhead. `Dockerfile` and `docker-compose.yml` remain 100% standard OCI/Compose compatible.
- **VM Sizing (2 OCPU / 8 GB RAM `aarch64` Neoverse-N1)**: Upgraded from 1 OCPU / 5.9 GB RAM so `faster-whisper` (`base`, `int8`, `OMP_NUM_THREADS=2`, `CT2_NUM_THREADS=2`) and `fastembed` (`BAAI/bge-small-en-v1.5`) run smoothly without downgrading STT accuracy or starving WebSockets.
- **Commit-to-Deploy**: Neither Kiri nor Docker watches git commits automatically; **GitHub Actions** (`appleboy/ssh-action`) SSHs into the VPS on push to `main` and runs `kiri compose up -d --build`.

---

## 2. Architecture Diagrams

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
    GHA --> SSH["SSH into Oracle SG VPS\n(Secrets: ORACLE_VM_HOST, ORACLE_VM_USER, ORACLE_VM_SSH_KEY)"]
    SSH --> PULL["cd ~/espet\ngit fetch origin main && git reset --hard origin/main"]
    PULL --> BUILD["cd ~/espet/espet-backend\nkiri compose up -d --build"]
    BUILD --> SWAP["Container recreate\n(Mounts ./db, ./data, ./.cache, .env:ro)"]
    SWAP --> HC["Health Check: curl -sf http://127.0.0.1:8000/health"]
    HC -- "200 OK" --> DONE["Deployment Live"]
    HC -- "Failure" --> LOGS["kiri logs espet-backend --tail 50 & Exit 1"]
```

---

## 3. Repository Deployment Files

| File | Purpose |
|---|---|
| `espet-backend/Dockerfile` | ARM64 `python:3.11-slim-bookworm` image with `ffmpeg`, `curl`, cached `requirements.txt` layer, `OMP_NUM_THREADS=2`, `CT2_NUM_THREADS=2`, `HF_HOME=/root/.cache/huggingface`, `FASTEMBED_CACHE_PATH=/root/.cache/fastembed`, and `uvicorn --proxy-headers --forwarded-allow-ips *`. |
| `espet-backend/docker-compose.yml` | Single `backend` service (`espet-backend`) bound to `127.0.0.1:8000:8000`, mounting `./data`, `./db`, `./.env:ro`, and `./.cache`, with `/health` healthcheck. |
| `espet-backend/.dockerignore` | Excludes `.env`, `venv/`, `node_modules/`, `tests/`, `db/*.db*`, `data/`, and `.cache/` from the image build context. |
| `espet-backend/deploy/Caddyfile` | Host Caddy reverse proxy template (`encode zstd gzip`, `flush_interval -1`, `X-Real-IP`). |
| `.github/workflows/deploy-backend.yml` | GitHub Actions SSH auto-deploy on `main` (`espet-backend/**`) and `workflow_dispatch`. |

---

## 4. End-to-End Setup Runbook

### Step 1: Oracle Cloud Firewall, Host `iptables`, and 2 GB Swap

1. **Oracle Cloud Console (VCN Security List)**:
   - Open **Networking → Virtual Cloud Networks → `<Your VCN>` → Public Subnet → Default Security List**.
   - Add **Ingress Rules**:
     - Source `0.0.0.0/0`, TCP Port `80` (ACME HTTP-01 TLS challenge + redirect)
     - Source `0.0.0.0/0`, TCP Port `443` (HTTPS / WSS traffic)

2. **SSH into the Oracle VPS as `ubuntu` and configure host firewall + swap**:
   *(Oracle Ubuntu images ship with a default `iptables` `REJECT --reject-with icmp-host-prohibited` rule that blocks both external HTTP/HTTPS and container-to-host bridge traffic.)*
   ```bash
   # Allow public HTTP (80) and HTTPS (443)
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT

   # Allow Kiri/Docker container bridge traffic (172.16.0.0/12) to host & internet
   sudo iptables -I INPUT 1 -s 172.16.0.0/12 -j ACCEPT
   sudo iptables -I FORWARD 1 -s 172.16.0.0/12 -j ACCEPT
   sudo iptables -I FORWARD 1 -d 172.16.0.0/12 -j ACCEPT
   sudo netfilter-persistent save || true

   # Add 2 GB swap as safety net for pip builds & ML model loading
   sudo fallocate -l 2G /swapfile
   sudo chmod 600 /swapfile
   sudo mkswap /swapfile
   sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   ```
   *(If `ufw` is enabled, also run `sudo ufw allow 80/tcp && sudo ufw allow 443/tcp && sudo ufw allow in from 172.16.0.0/12`.)*

---

### Step 2: Install Kiri (`aarch64`) & Host Caddy

1. **Install Kiri**:
   ```bash
   curl -fsSL https://runkiri.com/install.sh | bash
   sudo kiri host-access ubuntu
   newgrp kiri
   kiri --version
   ```
   > **Fallback**: If Kiri ever hits an OS-level quirk on Ubuntu 26.04 (`Kernel 7.0`), install standard Docker (`sudo apt update && sudo apt install -y docker.io docker-compose-v2 && sudo usermod -aG docker ubuntu`)—all repository files work identically.

2. **Install Host Caddy & Git**:
   ```bash
   sudo apt update && sudo apt install -y caddy git curl
   ```

---

### Step 3: Clone Repo as `ubuntu`, Configure Cloudflare DNS & Host Caddy

> **Important**: Always clone into `/home/ubuntu/espet` as user `ubuntu` (not `/root/espet`), because GitHub Actions SSHs in as `ubuntu` and runs `cd ~/espet`.

1. **Cloudflare DNS**:
   - In **Cloudflare Dashboard → `<Your Domain>` → DNS → Records → Add Record**:
     - **Type**: `A`
     - **Name**: `espet` *(creates `espet.yourdomain.com`)*
     - **IPv4 address**: `<YOUR_ORACLE_VPS_PUBLIC_IP>`
     - **Proxy status**: **DNS only (Grey Cloud)**
     - **TTL**: Auto

2. **Clone & Configure Caddy**:
   ```bash
   cd /home/ubuntu
   git clone https://github.com/ChamHerman/espet.git
   sudo cp /home/ubuntu/espet/espet-backend/deploy/Caddyfile /etc/caddy/Caddyfile
   # Replace espet.yourdomain.com with your real subdomain:
   sudo nano /etc/caddy/Caddyfile

   sudo caddy validate --config /etc/caddy/Caddyfile
   sudo systemctl enable --now caddy
   sudo systemctl reload caddy
   ```

---

### Step 4: Configure `.env` & Launch Container

```bash
cd /home/ubuntu/espet/espet-backend
mkdir -p data db .cache
cp .env.example .env
nano .env
```

Set these production values in `.env`:
- `DEVICE_API_KEY=<random-secret-matching-firmware>`
- `GOOGLE_CLIENT_ID=<your-google-client-id>`
- `GOOGLE_CLIENT_SECRET=<your-google-client-secret>`
- `GOOGLE_REDIRECT_URI=https://espet.yourdomain.com/auth/google/callback`
- `VOICE_STT_MODEL=base`
- `VOICE_STT_DEVICE=cpu`
- `VOICE_STT_COMPUTE_TYPE=int8`
- `CLOUD_GATEWAY_ENABLED=true` *(if using hybrid Telegram gateway)* + `TELEGRAM_BOT_TOKEN` + `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL`

Launch with one command:
```bash
kiri compose up -d --build
```

---

### Step 5: Configure GitHub Actions Auto-Deploy

In GitHub Repository → **Settings → Secrets and variables → Actions → New repository secret**, add:
- `ORACLE_VM_HOST`: `<YOUR_ORACLE_VPS_PUBLIC_IP>`
- `ORACLE_VM_USER`: `ubuntu`
- `ORACLE_VM_SSH_KEY`: Full contents of your Oracle SSH private key (`.key` / `.pem`)

Every push to `main` touching `espet-backend/**` (or manual **Run workflow** via `workflow_dispatch`) deploys automatically and verifies `http://127.0.0.1:8000/health`.

---

### Step 6: Cut Over Google OAuth & ESP32-S3

1. **Google Cloud Console**:
   - Under **APIs & Services → Credentials → OAuth 2.0 Client IDs**, add `https://espet.yourdomain.com/auth/google/callback` to **Authorized redirect URIs**.
   - Open `https://espet.yourdomain.com/auth/google` (or click **Login with Google** in the dashboard) once to authorize Gmail, Calendar, and Drive.

2. **ESP32-S3 Firmware (No Re-flash Required)**:
   - Via **UART Serial CLI** (115200 baud):
     ```text
     espet> set_backend https://espet.yourdomain.com
     ```
   - Or via **Web Bluetooth Provisioning** (`ble_prov.html` / `/static/ble_prov.html`) in the **Backend Server URL** field.
   - All firmware clients (`cloud_link.c`, `tool_camera.c`, `tool_registry.c`, `config_sync.c`, `voice_client.c`) attach `esp_crt_bundle_attach` and map `https://` → `wss://` automatically.

---

## 5. Verification & Latency Checks

### On the Oracle VPS
```bash
kiri ps
curl -sf http://127.0.0.1:8000/health
sudo systemctl status caddy --no-pager
```

### From Malaysia (Local Workstation)
```bash
# Verify HTTPS + HTTP/2 + health payload
curl -i https://espet.yourdomain.com/health

# Measure DNS, TLS, TTFB, and total round-trip latency
curl -o /dev/null -s -w "DNS: %{time_namelookup}s | TLS: %{time_appconnect}s | TTFB: %{time_starttransfer}s | Total: %{time_total}s\n" https://espet.yourdomain.com/health
```
On the ESP32 Serial Monitor (`idf.py monitor`), confirm `cloud: connected to cloud gateway` over `wss://`.

---

## 6. Troubleshooting Log (Real Issues & Fixes)

### Issue A: `dial tcp 172.17.0.1:47391: connect: no route to host` during `kiri compose up -d --build`
- **Symptom**: BuildKit fails immediately on `FROM python:3.11-slim-bookworm` trying to reach Kiri's host image proxy at `172.17.0.1:<port>`.
- **Cause**: Oracle Cloud Ubuntu's default `iptables` `REJECT --reject-with icmp-host-prohibited` rule drops traffic from the container bridge (`172.17.0.0/16`) to the host.
- **Fix**:
  ```bash
  sudo iptables -I INPUT 1 -s 172.16.0.0/12 -j ACCEPT
  sudo iptables -I FORWARD 1 -s 172.16.0.0/12 -j ACCEPT
  sudo iptables -I FORWARD 1 -d 172.16.0.0/12 -j ACCEPT
  sudo netfilter-persistent save || true
  ```

### Issue B: GitHub Actions fails with `cd: /home/***/espet: No such file or directory`
- **Symptom**: SSH deploy workflow fails on `cd ~/espet` when `ORACLE_VM_USER=ubuntu`.
- **Cause**: The repository was initially cloned and started as `root` under `/root/espet`, whereas GitHub Actions logs in as `ubuntu` (`/home/ubuntu/espet`).
- **Fix**: Move the directory (preserving `.env`, `db/`, `data/`, `.cache/`) to `/home/ubuntu/espet`:
  ```bash
  cd /root/espet/espet-backend && kiri compose down
  mv /root/espet /home/ubuntu/espet
  chown -R ubuntu:ubuntu /home/ubuntu/espet
  kiri host-access ubuntu
  su - ubuntu -c "cd ~/espet/espet-backend && kiri compose up -d"
  ```

### Issue C: FastEmbed re-downloads weights on container rebuild
- **Cause**: `fastembed` caches models to `/tmp/fastembed_cache` by default instead of `/root/.cache`.
- **Fix**: `espet-backend/Dockerfile` sets `FASTEMBED_CACHE_PATH=/root/.cache/fastembed` and `HF_HOME=/root/.cache/huggingface`, both backed by `./.cache:/root/.cache`.

### Issue D: Uvicorn ignores `X-Forwarded-Proto` / `X-Forwarded-For` from Host Caddy
- **Cause**: Inside a bridged container, Uvicorn sees the bridge gateway IP (`172.17.0.1`) instead of `127.0.0.1`.
- **Fix**: `espet-backend/Dockerfile` passes `--proxy-headers --forwarded-allow-ips *`, which is safe because `docker-compose.yml` binds port `8000` strictly to `127.0.0.1:8000:8000`.
