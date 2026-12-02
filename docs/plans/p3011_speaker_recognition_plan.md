# ESPET Speaker Recognition (Voiceprint ID & Owner Gate) — Implementation Plan

## Goal Description

Add **multi-speaker voiceprint recognition** to ESPET so the assistant identifies *who* is talking (`Herman`, `Jeff`, etc. vs. `Unknown`), personalizes its replies, displays the recognized speaker across Telegram/Web Chat/OLED, and enforces a **role-based Owner Gate** for sensitive actions — **with ~0 ms added critical-path I/O latency**.

Rather than running audio models on the ESP32-S3 or uploading audio twice, the backend extracts speaker voiceprint embeddings using `onnxruntime` + `numpy` (both already installed in `espet-backend/venv`) **in parallel with `faster-whisper`** on the exact 16 kHz mono PCM payload the ESP32 already sends to `POST /api/voice/transcribe`.

---

## Locked Design Decisions (from `/grill-me`)

1. **Goal & Security Model (Q1)**: **Identify + Personalize + Owner Gate** — tag known speakers (`[Speaker: Herman]`) and guests (`[Speaker: Unknown]`), personalize responses, and block sensitive tools when spoken by non-owners/guests.
2. **Permission Tiers (Q2)**: **Role-based** (`owner` = full access; `member` = personalized chat + safe local utilities; `unknown` / `unverified` = safe conversational chat + basic read-only utilities).
3. **Enrollment UX (Q3)**: **ESP32 Mic First + Dashboard Upload Backup** — enroll primarily from recent ESP32 INMP441 voice captures (or live "Capture from ESPET") so voiceprints match exact hardware acoustics, with browser-mic recording / WAV upload as backup.
4. **Trigger Scope (Q4)**: **Command, One-Shot Wake+Command, and Camera+Voice PTT** — short passive wake-only noise checks are excluded; utterances with `< 0.9s` of voiced speech resolve safely as `unverified` instead of misidentifying.
5. **Gate Enforcement & Fallback (Q5)**: **Hard Code Gate + LLM Prompt Hint** inside both `agent_loop.c` and backend `mcp_router.py`, **automatically bypassed until at least one `owner` speaker is enrolled**.
6. **UX Visibility & Dashboard Location (Q6)**: Show recognized speaker in **Telegram / Web Chat** (`🗣️ Herman: "..."`) and briefly on **OLED**, and place Voiceprint management inside **Assistant → Profile** (plus capture tagging).

---

## User Review Required

> [!IMPORTANT]
> **Please confirm these three implementation details before execution begins:**
> 1. **Speaker Embedding Model**: Default to a bilingual EN+ZH WeSpeaker/CAM++ ONNX model (e.g. `wespeaker` ResNet34-LM or CAM++ EN+ZH ~25–30 MB ONNX, lazy-cached to `data/models/speaker/` on first use and pre-warmed on backend startup) using pure `numpy` 80-bin Log-Mel Filterbank (`fbank`) extraction — zero `torch`, `torchaudio`, or `librosa` dependencies required.
> 2. **Member vs. Owner Tool Boundary**: Proposed default split below — confirm if any tool (such as `take_photo` or `cron_add`) should move between tiers:
>    - **`owner`** (and non-voice authenticated channels: Telegram / Web Chat / CLI): **All tools**.
>    - **`member`**: `web_search`, `get_current_time`, `oled_print`, `get_device_status`, `gpio_read`, `gpio_read_all`, `take_photo`, `memory_search`, `memory_list`, `list_events` (read-only). **Blocked**: `gmail_*`, `drive_*`, `docs_*`, `create_event`, `delete_event`, `memory_save`, `memory_update`, `memory_forget`, `manage_*`, `update_*`, `gpio_write`, `write_file`, `edit_file`, `read_file`, `list_dir`, `cron_add`, `cron_remove`, `restart_device`, `forget_wifi`.
>    - **`unknown` / `unverified`** (only when `>= 1` Owner is enrolled): `web_search`, `get_current_time`, `oled_print`, `get_device_status` only. **Blocked**: all personal data, memory, camera, GPIO, filesystem, cron, and device control.
> 3. **Cosine Similarity Thresholds (Tunable in `config.py`)**: Proposed defaults `verify_threshold = 0.58` (match accepted) and `unknown_floor = 0.45`, plus minimum voiced duration `0.9s` (below that -> `unverified` rather than `unknown`). We will expose live similarity scores on the capture test bench so you can tune this on your real INMP441 mic in room noise.

---

## Open Questions

> [!NOTE]
> No unresolved design-tree branches remain from `/grill-me`. Confirm the 3 defaults in **User Review Required** above (or tell me any tool permission changes you want), and reply to approve the plan when ready to implement.

---

## Architecture & Zero-Latency Parallel Flow

```mermaid
sequenceDiagram
    participant Mic as ESP32 INMP441 Mic
    participant VC as voice_client.c (Core 0)
    participant VR as Backend /api/voice/transcribe
    participant STT as Thread 1: faster-whisper (~200-600 ms)
    participant SID as Thread 2: ONNX Speaker ID (~15-35 ms)
    participant Bus as agent_loop.c (Core 1)
    participant Out as Telegram + WebChat + OLED + TTS (Parallel)

    Mic->>VC: 16 kHz mono PCM (wake+cmd / command / PTT)
    VC->>VR: POST raw PCM + X-STT-Mode
    par Parallel Execution (Zero Added Latency)
        VR->>STT: Denoised 16k PCM -> Transcript + Wake Match
    and
        VR->>SID: Denoised 16k PCM -> 80-fbank -> ONNX Embedding -> Cosine vs Enrolled
    end
    Note over VR: Total HTTP time = max(Whisper, SpeakerID) ≈ Whisper time!
    alt Passive wake failed OR wake-only ("Mimi")
        VR-->>VC: Return wake_matched without speaker gate trigger
    else Command / One-Shot / PTT
        VR-->>VC: {text, speaker_name, speaker_role, confidence, verified}
    end
    VC->>Bus: message_bus_push_inbound(content + speaker_name + speaker_role)
    VC-->>Out: "🗣️ Herman: ..." (Telegram + OLED speaker badge)
    Bus->>Bus: Prepend [Speaker: Herman | role=owner] + Hard Tool Gate
    Bus-->>Out: Parallel OLED + TTS + Telegram reply
```

**Why this adds ~0 ms I/O latency:**
1. **Same HTTP Upload**: `/api/voice/transcribe` already uploads the raw 16 kHz mono PCM once. No extra endpoint call is made from the ESP32.
2. **Parallel Inference**: Inside `POST /api/voice/transcribe`, `asyncio.gather(asyncio.to_thread(_transcribe_pcm_impl, ...), asyncio.to_thread(speaker_id_service.identify_pcm, ...))` runs Speaker ID (~15–35 ms on CPU via `onnxruntime`) alongside `faster-whisper` (~200–600 ms). Speaker ID completes long before Whisper finishes.
3. **Single JSON Response**: Speaker fields (`speaker_id`, `speaker_name`, `speaker_role`, `speaker_confidence`, `speaker_verified`) travel inside the existing `/api/voice/transcribe` JSON payload (~100 bytes).
4. **Local Firmware Gate**: `mimi_msg_t` carries `speaker_name[32]` + `speaker_role[16]` directly in RAM, so `agent_loop.c` enforces tool permissions synchronously in microseconds with zero network lookups.

---

## Proposed Changes

### 1. Backend Speaker Recognition Engine & Storage (`espet-backend/services/` & `config.py`)

#### [MODIFY] [config.py](file:///c:/repository/espet/espet-backend/config.py)
Add speaker-recognition settings (with safe defaults and `env` overrides):
- `speaker_id_enabled: bool = True`
- `speaker_id_model: str = "wespeaker-campplus-en-zh"` (or configurable ONNX path/id)
- `speaker_id_threshold: float = 0.58`
- `speaker_id_min_voiced_s: float = 0.9`
- `speaker_id_margin: float = 0.06` (minimum gap between top-1 and top-2 enrolled speakers to avoid ambiguous misattribution)

#### [NEW] [speaker_id_service.py](file:///c:/repository/espet/espet-backend/services/speaker_id_service.py)
Mirror the clean singleton architecture of `owner_face_service.py`:
- **Audio Preprocessing & Feature Extraction (pure `numpy`)**:
  - Trim leading/trailing silence using frame RMS gating (`voiced_duration_s` calculated directly). If `voiced_duration_s < settings.speaker_id_min_voiced_s`, return `verified=False, role="unverified", reason="too_short"`.
  - Compute 80-bin Log Mel-Filterbank (`fbank`, 25 ms Hann/Hamming window, 10 ms hop, 16 kHz, `20 Hz – 7600 Hz`, mean-normalized CMVN) purely in `numpy` — zero heavy audio library dependencies (`librosa`/`torchaudio` not required).
- **ONNX Runtime Inference**:
  - Lazy-load (and startup warm-up) `onnxruntime.InferenceSession` from `data/models/speaker/<model>.onnx` (auto-downloaded once on startup/first use if missing, graceful degradation with `installed/error` diagnostics if offline/unavailable).
  - Run `session.run(...)` -> L2-normalize embedding vector (`float32`).
- **Profile Persistence (`data/speakers/{device_id}.json`)**:
  - Thread-safe atomic JSON writes (`os.replace` under `threading.Lock()`).
  - Schema per speaker:
    ```json
    {
      "id": "spk_a1b2c3d4",
      "name": "Herman",
      "role": "owner",
      "sample_count": 3,
      "samples": [
        {"sample_id": "s1", "source": "esp32_capture", "duration_s": 2.4, "embedding": [...], "created_at": 1796030000}
      ],
      "centroid": [...],
      "created_at": 1796030000,
      "updated_at": 1796030000
    }
    ```
  - Keeping individual sample embeddings (up to 6 per speaker) allows adding/removing samples cleanly and recomputing the L2-normalized `centroid` without re-recording everything.
- **Identification & Policy Helper**:
  - `has_enrolled_owner(device_id: str) -> bool`: Controls whether the Owner Gate is active (`False` when 0 owners enrolled).
  - `identify_pcm(pcm16: np.ndarray, device_id: str = "espet_s3_01") -> dict`: Returns:
    - If `!has_enrolled_owner` and no speakers enrolled -> `{"enabled": True, "gate_active": False, "speaker_name": "", "speaker_role": "owner", "confidence": 0.0, "verified": False, "reason": "no_enrolled_speakers"}` (preserves out-of-the-box functionality).
    - Otherwise compares cosine similarity against all enrolled centroids + margin check (`best - second >= margin` if multiple speakers), returning `speaker_id`, `speaker_name`, `speaker_role` (`owner` | `member` | `unknown` | `unverified`), `confidence`, `verified`, `gate_active`, `voiced_s`, `scores`.

---

### 2. Backend Parallel Voice Endpoint & Speaker Management API (`espet-backend/api/`)

#### [MODIFY] [voice_router.py](file:///c:/repository/espet/espet-backend/api/voice_router.py)
- Inside `transcribe_audio(...)` (`POST /api/voice/transcribe`):
  - Accept optional `X-Device-Id` header (default `"espet_s3_01"`).
  - Run `_transcribe_pcm_impl(...)` **and** `speaker_id_service.identify_pcm(denoised_or_raw_pcm, device_id)` concurrently via `asyncio.gather`:
    - Note: apply the exact same `denoise_and_boost_audio` (high-pass 80 Hz + OLED 169 Hz harmonic notch) once before passing to both Whisper and Speaker ID so Whisper doesn't duplicate denoising!
    - For `stt_mode == "wake"`: run Speaker ID in parallel (takes ~15–35 ms inside Whisper's 200–600 ms window -> 0 ms added delay), and only attach its output if `wake_matched and cmd.strip()`. If `!wake_matched` or wake-only (`"Mimi"`), return empty speaker fields so room noise never logs bogus guest hits.
    - For `stt_mode == "command"` (follow-up command & Camera+Voice PTT): always attach the Speaker ID result.
  - Record `speaker_id`, `speaker_name`, `speaker_role`, `speaker_confidence`, `speaker_verified`, `speaker_gate_active` in `_store_debug_capture` metadata so recent captures in `/api/voice/captures/{capture_id}` & `/api/voice/debug/last-result` expose who spoke.
  - Extend `/api/voice/transcribe` response JSON (strictly backwards-compatible additions):
    ```json
    {
      "text": "check my inbox",
      "raw_text": "check my inbox",
      "wake_matched": false,
      "wake_word": "",
      "speaker_id": "spk_a1b2c3d4",
      "speaker_name": "Herman",
      "speaker_role": "owner",
      "speaker_confidence": 0.74,
      "speaker_verified": true,
      "gate_active": true
    }
    ```

#### [NEW] [speaker_router.py](file:///c:/repository/espet/espet-backend/api/speaker_router.py)
Device-key authenticated REST endpoints under `/api/speakers`:
- `GET /api/speakers?device_id=...`: Model readiness status, `gate_active` boolean, configured threshold, list of enrolled profiles (without huge embedding arrays), and **recent ESP32 voice captures** (`capture_id`, `raw_text`, `duration_s`, `audio_url`, `predicted_speaker`, `confidence`) from `voice_router` ring buffer for one-click enrollment!
- `POST /api/speakers/enroll-capture`: `{device_id, capture_id, name, role, speaker_id?}` — extracts embedding directly from the exact ESP32 INMP441 WAV stored in the capture ring and creates a profile or appends a sample to `speaker_id`.
- `POST /api/speakers/enroll-upload`: Multipart WAV/PCM upload (`16 kHz` resampled automatically via existing `resample_to_16k` if browser sends 44.1/48 kHz WAV!) for browser-mic recording or file upload fallback.
- `POST /api/speakers/capture-live`: Triggers `voice_record_start` / listens on the connected ESP32 WebSocket if online (reusing existing manual record WS frames or instructing user to hold PTT / speak wake command) — cleanly integrates with existing ring captures.
- `PATCH /api/speakers/{speaker_id}`: Update `name`, `role` (`owner` / `member`).
- `DELETE /api/speakers/{speaker_id}` (and `DELETE /api/speakers/{speaker_id}/samples/{sample_id}`): Remove a speaker or individual bad sample.
- `POST /api/speakers/test-capture/{capture_id}`: Re-run similarity scoring against a capture for dashboard tuning/debugging.

#### [MODIFY] [main.py](file:///c:/repository/espet/espet-backend/main.py)
- Mount `speaker_router`.
- Warm up `speaker_id_service` inside lifespan startup alongside STT preloading (non-blocking if model download is disabled/unavailable).

---

### 3. Backend Tool Policy Gate & Query Normalization (`espet-backend/api/`)

#### [NEW] [speaker_policy.py](file:///c:/repository/espet/espet-backend/services/speaker_policy.py)
Single canonical role-policy table shared across backend checks (mirrors the firmware C allowlist):
- `OWNER_TOOLS` vs `MEMBER_SAFE_TOOLS` vs `UNKNOWN_SAFE_TOOLS`.
- `is_tool_allowed(tool_name: str, speaker_role: str, gate_active: bool) -> tuple[bool, str]`

#### [MODIFY] [mcp_router.py](file:///c:/repository/espet/espet-backend/api/mcp_router.py)
- Read optional `x_speaker_role: str | None = Header(None, alias="X-Speaker-Role")` and `x_speaker_name: str | None = Header(None, alias="X-Speaker-Name")`.
- Before invoking `CUSTOM_TOOLS` or `mcp_client_manager.call_tool(...)`:
  - Check `gate_active = speaker_id_service.has_enrolled_owner(did)`.
  - If `gate_active` and `x_speaker_role` is present and `is_tool_allowed(request.tool_name, x_speaker_role, gate_active)` is `False`:
    - Return `MCPExecuteResponse(success=False, error=f"Permission denied: '{request.tool_name}' requires an Owner voice (current speaker: {x_speaker_name or 'Unknown'}, role={x_speaker_role}).")`.

#### [MODIFY] [cloud_router.py](file:///c:/repository/espet/espet-backend/api/cloud_router.py) & [camera_router.py](file:///c:/repository/espet/espet-backend/api/camera_router.py)
- `cloud_router.py`: Update `_extract_query_and_rag_inputs()` regex to also strip leading `[Speaker: <name> | role=<role> ...]` prefix before RAG vector lookup and STT-correction hint generation (so vector search queries aren't polluted by speaker metadata).
- `camera_router.py`: Accept optional `X-Speaker-Name` / `X-Speaker-Role` on `/api/camera/vision-query`; prepend speaker identity to the vision prompt context and format Telegram/WebChat echo as `🗣️ {speaker_name}: "{query}"` when known.

---

### 4. ESP32-S3 Firmware Changes (`main/`)

#### [MODIFY] [message_bus.h](file:///c:/repository/espet/main/bus/message_bus.h)
Add compact speaker attribution fields to `mimi_msg_t`:
```c
typedef struct {
    char channel[16];        /* "telegram", "websocket", "cli", "system" */
    char chat_id[96];        /* Telegram/Feishu chat_id, "voice", "camera" */
    char speaker_name[32];   /* e.g. "Herman", "Unknown", or "" (authenticated text channel) */
    char speaker_role[16];   /* "owner", "member", "unknown", "unverified", or "" */
    char *content;           /* Heap-allocated message text (caller must free) */
    uint32_t turn_gen;       /* 0 = non-cancellable; >0 = monotonic turn generation */
} mimi_msg_t;
```
*(Memory impact: +48 bytes per queue slot * 16 slots = 768 bytes DRAM — negligible.)*

#### [MODIFY] [voice_client.h](file:///c:/repository/espet/main/voice/voice_client.h) & [voice_client.c](file:///c:/repository/espet/main/voice/voice_client.c)
- Extend `voice_stt_result_t`:
  ```c
  typedef struct {
      bool  wake_matched;
      char *text;
      char *raw_text;
      char *wake_word;
      char *speaker_name;      /* "Herman", "Unknown", or NULL */
      char *speaker_role;      /* "owner", "member", "unknown", "unverified", or NULL */
      float speaker_confidence;
      bool  speaker_verified;
      bool  gate_active;
  } voice_stt_result_t;
  ```
- In `voice_client_transcribe_with_mode()`: send `X-Device-Id` (or use default) and parse `speaker_name`, `speaker_role`, `speaker_confidence`, `gate_active` from `/api/voice/transcribe` JSON.
- Add helper `voice_client_free_stt_result(voice_stt_result_t *res)` so every caller (`voice_run_command`, wake loop, `snap_process_job`) frees all speaker strings cleanly with zero leaks.
- Add `voice_client_transcribe_with_speaker(const int16_t *pcm, size_t samples, voice_stt_result_t *out_res)` for `snap_process_job()` in `main/mimi.c`.
- Format Telegram / Web Chat announcements in both `voice_run_command` and one-shot wake dispatch:
  - When `gate_active` or `speaker_name` is set: `🗣️ Herman: "..."` or `🗣️ Unknown: "..."` (falling back to `🗣️ You: "..."` if no speaker profiles exist).
- Show speaker badge on OLED `display_status_set`: e.g. `display_status_set("Thinking...", speaker_label)` when `speaker_name` is present.
- Populate `msg.speaker_name` and `msg.speaker_role` on `mimi_msg_t` before `message_bus_push_inbound(&msg)`.

#### [MODIFY] [mimi.c](file:///c:/repository/espet/main/mimi.c)
- In `snap_process_job()`: use `voice_client_transcribe_with_speaker()` so Camera+Voice PTT captures speaker identity, displays it on OLED, passes `speaker_name` / `speaker_role` to `/api/camera/vision-query`, and records `[via camera+voice, STT transcript][Speaker: ...]: ...` in the unified session log.

#### [MODIFY] [agent_loop.c](file:///c:/repository/espet/main/agent/agent_loop.c), [context_builder.c](file:///c:/repository/espet/main/agent/context_builder.c), & [tool_registry.h](file:///c:/repository/espet/main/tools/tool_registry.h) / [tool_registry.c](file:///c:/repository/espet/main/tools/tool_registry.c)
- `agent_loop.c`:
  - Update `origin_tag_for_msg(const mimi_msg_t *msg)` to include `[Speaker: <name> | role=<role>] ` when `msg->speaker_role[0] != '\0'` (e.g., `[via voice, STT transcript][Speaker: Herman | role=owner]: ...`).
  - Add `static bool is_tool_allowed_for_msg(const char *tool_name, const mimi_msg_t *msg)`:
    - Authenticated non-voice channels (`msg->speaker_role[0] == '\0'`) -> always allowed.
    - `speaker_role == "owner"` -> always allowed.
    - `speaker_role == "member"` -> allow `web_search`, `get_current_time`, `oled_print`, `get_device_status`, `gpio_read`, `gpio_read_all`, `take_photo`, `memory_search`, `memory_list`, `list_events`; block all others immediately.
    - `speaker_role == "unknown"` or `"unverified"` -> allow `web_search`, `get_current_time`, `oled_print`, `get_device_status`; block all others immediately.
  - Inside `build_tool_results()`: if `!is_tool_allowed_for_msg(call->name, msg)`, **do not execute** the local or remote tool; return structured denial in `tool_output` (`"Permission denied: '<tool>' is restricted to Owner voice (current speaker: <name>, role=<role>)."`) and log a security warning.
  - Pass `msg->speaker_name` and `msg->speaker_role` to `tool_registry_execute_ctx(...)` -> `tool_remote_execute()` so `X-Speaker-Role` and `X-Speaker-Name` headers are sent to `/api/mcp/execute` for backend defense-in-depth.
- `context_builder.c`:
  - Add concise system prompt section explaining `[Speaker: <name> | role=<role>]`:
    - Address recognized speakers naturally by name.
    - Respect role permissions; if `unknown`/`unverified` asks for private Owner actions (email, calendar, drive, memory deletion, GPIO/device control), politely decline and explain that Owner voice verification is required.
    - Never save guest utterances as Owner preferences (`update_user_profile` / `memory_save`).

---

### 5. Dashboard UI & Documentation (`espet-backend/src/`, `DESIGN.MD`, `.agent/SYSTEM_OVERVIEW.md`)

#### [MODIFY] [types.ts](file:///c:/repository/espet/espet-backend/src/types.ts) & [api.ts](file:///c:/repository/espet/espet-backend/src/api.ts)
- Add `SpeakerProfile`, `SpeakerStatusResponse`, `RecentVoiceCapture` types and API client methods (`getSpeakers`, `enrollSpeakerFromCapture`, `enrollSpeakerUpload`, `updateSpeaker`, `deleteSpeaker`, `deleteSpeakerSample`, `testSpeakerCapture`).

#### [NEW] [VoiceprintsPanel.tsx](file:///c:/repository/espet/espet-backend/src/components/VoiceprintsPanel.tsx) & [MODIFY] [Profile.tsx](file:///c:/repository/espet/espet-backend/src/views/Profile.tsx)
Embed a **Voiceprints & Speaker Gate** card cleanly inside `Assistant → Profile` following `DESIGN.MD` rules:
- Status pill (`Owner Gate Active` in mint `#8fd9ae`, or `Gate Open (No Owner Enrolled)` in neutral/yellow `#e6cf94`), model readiness indicator, and enrolled speaker list with role tags (`Owner` dim-blue accent / `Member` neutral glass), sample counts (`2–3 samples recommended`), play/remove sample controls, and role switch.
- **Enroll from Recent ESP32 Captures** panel: lists the latest captures from the backend ring with `<audio>` playback preview + predicted speaker/confidence + one-click **"Tag as New Speaker"** or **"+ Add Sample to <Name>"** — zero acoustic mismatch with the INMP441 mic.
- **Browser Mic / WAV Upload Fallback**: `MediaRecorder` -> 16 kHz mono PCM/WAV encoder (or `.wav` file input) for quick enrollment when away from the board.
- Rebuild frontend SPA via `npm run build:app` (`espet-backend/static/vendor/app/` + `static/index.html` cache-bust).

#### [MODIFY] [DESIGN.MD](file:///c:/repository/espet/DESIGN.MD) & [SYSTEM_OVERVIEW.md](file:///c:/repository/espet/.agent/SYSTEM_OVERVIEW.md)
- Update `DESIGN.MD` if any new speaker role pill/enrollment card pattern is documented, and update `.agent/SYSTEM_OVERVIEW.md` with the speaker recognition pipeline, `/api/speakers` endpoints, `X-Speaker-Role` contract, and Recent Changes entry.

---

## Verification Plan

### Automated Tests
1. **Backend Unit & Timing Tests (`espet-backend/tests/test_speaker_id.py` [NEW])**:
   ```powershell
   espet-backend\venv\Scripts\python.exe -m unittest tests/test_speaker_id.py tests/test_context_engineering.py tests/test_memory_system.py -v
   ```
   - Synthetic two-speaker embeddings verification: same speaker matches `owner`, different speaker matches `member` or `unknown`, short clip (`< 0.9s`) returns `unverified`.
   - Zero-owner bypass test: when 0 owners enrolled, `gate_active == False` and tools remain permitted.
   - `/api/voice/transcribe` mocked parallel timing test: verify Whisper + Speaker ID run concurrently (`asyncio.gather`) and failed wake triggers discard speaker labels.
   - `mcp_router.py` hard gate test: `X-Speaker-Role: unknown` and `member` blocked on `gmail_send_email` / `memory_forget` / `create_event`, allowed on read-only/member-safe tools (`list_events`), bypassed when no owner enrolled.
   - `cloud_router.py` RAG extraction test: `[Speaker: Herman | role=owner]` tag stripped cleanly before vector search.

2. **ESP-IDF `v5.5.4` Firmware Compilation**:
   ```powershell
   . C:\Espressif\tools\Microsoft.v5.5.4.PowerShell_profile.ps1
   idf.py build
   ```
   - Confirm clean build with zero warnings/errors and verify `mimi_msg_t` / DRAM footprint remains healthy.

3. **Dashboard SPA Bundle**:
   ```powershell
   cd espet-backend; npm run build:app
   ```

### Manual Hardware & E2E Verification
1. **Unenrolled Fallback Check**: Before enrolling any voice, say `"Hey Mimi, turn on the LED"` -> confirm ESPET works identically to before (`gate_active: false`).
2. **Enrollment via ESP32 Mic**: Say 2–3 normal sentences to ESPET, open **Dashboard → Assistant → Profile → Voiceprints**, tag those captures as **Herman (`Owner`)**, and verify `Owner Gate Active`.
3. **Zero-Latency + Personalization Check**: Watch backend logs for `STT` latency before/after enabling Speaker ID (should remain within ~200–600 ms Whisper baseline). Ask `"Hey Mimi, who am I?"` -> Telegram/WebChat displays `🗣️ Herman: "who am I?"`, OLED flashes speaker status, and ESPET answers by name.
4. **Owner Gate Security Check**: Have another person (or play a different voice on speaker) say `"Hey Mimi, delete all my memories"` or `"turn off the LED"` -> Telegram shows `🗣️ Unknown: ...`, `agent_loop.c` & `mcp_router.py` block execution with permission denied, and ESPET politely declines.
5. **Camera+Voice PTT Check**: Hold GPIO 41 button as Owner vs Unknown and ask `"What is this?"` -> verify speaker attribution appears cleanly in unified session history.
