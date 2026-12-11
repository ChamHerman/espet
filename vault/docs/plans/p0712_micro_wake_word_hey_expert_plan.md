# Custom `"Hey Expert"` On-Chip Wake-Word Plan (`microWakeWord` + `ESP-TFLite-Micro`)

## Goal Description

Replace ESPET's fixed pre-bundled `esp-sr` WakeNet10 model (`"Hey Nova"`, `wn10_heynova`) with a custom-trained, ultra-lightweight **INT8 streaming `microWakeWord` (`.tflite`)** model listening for **`"Hey Expert"`** (matching **ESPET** — *Embodied ESP32 Pet*, pronounced **"Expert"**).

This plan is written both as a **first-time model training tutorial** (Google Colab + Piper TTS + TensorFlow) and a **complete ESP-IDF `v5.5.4` firmware integration specification** tailored to ESPET's `ESP32-S3-WROOM-1-N16R8` (16 MB Flash, 8 MB Octal PSRAM) memory and real-time audio constraints.

---

## Why `microWakeWord` (Option 2) Instead of `MultiNet` or `WakeNet`?

Espressif's `WakeNet` training pipeline is closed-source, leaving three realistic ways to get `"Hey Expert"` on an ESP32-S3. Evaluating them against ESPET's actual build artifacts (`build/mimiclaw.bin` = `2.08 MB`, `build/srmodels/srmodels.bin` = `465 KB`) and runtime heap limits makes `microWakeWord` the clear winner:

| Metric / Constraint | Current: `WakeNet10` (`"Hey Nova"`) | Rejected: `MultiNet7` (`mn7_en` Always-On) | Chosen: `microWakeWord` (`"Hey Expert"` `.tflite`) | Impact on ESPET (`ESP32-S3 N16R8`) |
| :--- | :--- | :--- | :--- | :--- |
| **Custom Phrase Training** | Closed-source (impossible locally) | Zero training (on-device `flite_g2p`) | **Open-source Colab GPU (~1.5–2 hrs)** | Full control over `"Hey Expert"` & Malaysian English accents |
| **Model Flash Size** | `465 KB` (`srmodels.bin`) | `~2.95 MB` (`mn7_en` + `fst`) | **`~55–65 KB`** (C header or SPIFFS) | **8× smaller than WakeNet10**; no `partitions.csv` resize required |
| **PSRAM Footprint (8 MB total)** | `~200 KB` | `~3.2–3.8 MB` (`~1.3 MB` flash mode) | **`~50–64 KB`** (Tensor Arena in PSRAM) | Preserves the **contiguous `4.0 MB` PSRAM block** required by `VID_AVI_MAX_BYTES` in [`tool_camera.c`](../../../main/tools/tool_camera.c) |
| **Internal SRAM Footprint** | `~15 KB` | `~35–50 KB` | **`< 4 KB`** (control structs only) | Protects ESPET's tight internal SRAM (Wi-Fi + NimBLE internal mode + camera/I2S DMA + `agent_loop` / `snap_proc` stacks) |
| **ESP32-S3 CPU Load** | `~6–8%` (1 core) | `~25–35%` (1 core) | **`~3–5%`** (1 core w/ `esp-nn` SIMD) | Runs ~1 ms every 30 ms on Core 0 without starving TLS or audio DMA |

> [!IMPORTANT]
> **Why `MultiNet7` Was Ruled Out**:
> Loading `mn7_en` consumes >3 MB of PSRAM and ~40 KB of internal DRAM, which breaks ESPET's 4 MB MJPEG AVI video capture buffer (`tool_camera_video_start()`), overflows the 2 MB `model` flash partition in [`partitions.csv`](../../../partitions.csv), and risks internal-SRAM starvation during concurrent HTTPS/TLS + BLE + camera operations.

---

## Architecture Overview

```mermaid
flowchart TD
    subgraph Colab["Phase 1: Offline Training (Google Colab T4 GPU)"]
        TTS["Piper TTS Generator<br/>10,000–20,000 clips of 'hey expert'"]
        REAL["Optional: 20–30 Real WAVs<br/>Herman & Jeff (16 kHz mono)"]
        AUG["Augmentation & Negatives<br/>MIT Room Reverb + AudioSet + Speech/Music"]
        FE_OFF["Microfrontend Spectrograms<br/>16 kHz · 30 ms window · 10 ms step · 40 mel bins"]
        TRAIN["MixedNet Training & Quantization<br/>Streaming INT8 Export"]
        OUT["Artifacts:<br/>hey_expert.tflite (~60 KB)<br/>hey_expert.json (cutoff & window)"]

        TTS --> AUG
        REAL --> AUG
        AUG --> FE_OFF --> TRAIN --> OUT
    end

    subgraph ESP32["Phase 2: On-Device Streaming Inference (ESP32-S3 Core 0)"]
        MIC["INMP441 I2S Mic (GPIO 38/39/40)<br/>16 kHz 16-bit Mono Ring Buffer"]
        MFE["esp-micro-speech-features<br/>10 ms stride -> 40 uint8/int8 mel bins"]
        TFLM["esp-tflite-micro + esp-nn SIMD<br/>64 KB Tensor Arena in PSRAM<br/>MicroResourceVariables (stateful memory)"]
        SW["Sliding Window Filter<br/>Mean of last N probs >= cutoff (e.g. 0.85)"]
        WAKE["Wake Triggered!<br/>1. Reset streaming state<br/>2. Abort active turn (barge-in)<br/>3. Play cached 'Yes?' ack<br/>4. Capture command -> Whisper STT -> ReAct Loop"]

        MIC -->|"480 samples (30 ms)"| MFE
        MFE -->|"[1, 3, 40] tensor"| TFLM
        OUT -.->|"Embedded C array"| TFLM
        TFLM -->|"prob 0.00..1.00"| SW
        SW -->|"Triggered"| WAKE
    end
```

---

## Phase 1: Step-by-Step Model Training Guide (First-Timer Runbook)

You do **not** need a local Linux GPU machine. Everything in Phase 1 runs in your browser on a free **Google Colab T4 GPU** in roughly **1.5–2 hours** (mostly unattended downloads and training).

### Step 1.1 — Open the Colab Training Environment
1. Open either:
   - **Official Notebook**: `kahrendt/microWakeWord` → `notebooks/basic_training_notebook.ipynb` in Google Colab, **or**
   - **Turnkey Wrapper Notebook**: `pafernanr/custom-microwakeword-training-colab` (pre-fixes Python/Colab package version pins).
2. In the Colab menu bar, select **Runtime → Change runtime type → Hardware accelerator: `T4 GPU` → Save**.
3. Verify the GPU is active by running `!nvidia-smi` in the first cell.

### Step 1.2 — Configure `"Hey Expert"` & Verify TTS Pronunciation
Configure the target word and slight punctuation variants so Piper TTS generates natural cadence variations:

```python
target_word = "hey_expert"
phrases = [
    "hey expert",
    "hey, expert",
]
```

1. Run the **Sample Preview** cell in Colab and **listen to the generated `.wav` clips** in the browser audio player.
2. Confirm Piper pronounces `"expert"` cleanly as `/ˈɛkspɜːrt/` (matching how you pronounce **ESPET**).
   - *Tip*: Avoid adding completely different words (like `"hi expert"`) unless you actually want `"Hi Expert"` to wake the device too, because a single crisp phonetic target yields a sharper decision boundary and fewer false triggers.

### Step 1.3 — (Recommended) Record 20–30 Real Voice Clips for Accent & Mic Matching
Synthetic TTS gets you 90% of the way there, but adding **20–30 real recordings** of Herman and Jeff saying `"Hey Expert"` dramatically improves recall for Malaysian English intonation and room acoustics:
1. Record **15 clips from Herman** + **15 clips from Jeff**:
   - Format: **16,000 Hz, 16-bit, Mono PCM `.wav`**, **~1.5 to 2.0 seconds** each.
   - Vary distance and tone slightly: 0.5 m desk distance, 1.5 m across the room, normal voice, slightly fast voice.
2. Upload those `.wav` files into Colab's positive custom samples folder (or mix them into the positive training/validation directory before feature generation).

### Step 1.4 — Generate Synthetic Clips & Download Negative Datasets (~35–45 mins)
Run the dataset preparation cells sequentially. Colab will automatically:
1. **Synthesize Positives**: Generate `10,000–20,000` positive `"hey expert"` clips across hundreds of speaker embeddings, speaking rates, and pitch shifts.
2. **Download Acoustic Augmentations**: Pull MIT Room Impulse Responses (RIRs) to simulate room reverb and speaker-to-wall reflections.
3. **Download Negative Spectrograms**: Pull pre-computed negative feature sets from Hugging Face (`kahrendt/microwakeword`), covering:
   - Conversational English speech (crucial so near-misses like *"expect"*, *"export"*, *"extra"*, *"hey"* do **not** false-trigger),
   - Background fans, TV, music, household noise, and silence.
4. **Extract Microfrontend Features**: Convert audio clips into **16 kHz, 40-bin mel-filterbank features** (`30 ms` window, `10 ms` stride).

### Step 1.5 — Train `MixedNet` & Export Streaming INT8 `.tflite` (~20–30 mins)
1. Run the `MixedNet` training cell (default `~10,000–20,000` steps, batch training with SpecAugment).
2. Run the **Streaming INT8 Quantization & Export** cell.
   - During export, `microWakeWord` converts standard temporal convolutions into **stateful streaming layers** backed by TFLite `VAR_HANDLE` / `READ_VARIABLE` / `ASSIGN_VARIABLE` ops so the ESP32 only processes **new 10 ms slices** instead of re-computing a full 1.5-second window every tick.
3. Download the two exported artifacts from Colab's `trained_models/hey_expert/` directory:
   - `tflite_stream_state_internal_quant/stream_state_internal_quant.tflite` → rename to **`hey_expert.tflite`** (expected size: **~55–65 KB**).
   - **`hey_expert.json`** → manifest containing the model's exact runtime parameters:
     ```json
     {
       "type": "micro",
       "wake_word": "Hey Expert",
       "author": "ESPET",
       "version": 2,
       "model": "hey_expert.tflite",
       "micro": {
         "probability_cutoff": 0.85,
         "sliding_window_size": 5,
         "feature_step_size": 10,
         "tensor_arena_size": 32768,
         "minimum_esphome_version": "2024.7.0"
       }
     }
     ```

### Step 1.6 — Sanity-Check the `.tflite` File Locally Before Flashing
Before compiling firmware, inspect the `.tflite` input/output tensors with a quick Python one-liner on your laptop (or in Colab) to record three exact constants for our C++ header:

```python
import tensorflow as tf

interp = tf.lite.Interpreter(model_path="hey_expert.tflite")
interp.allocate_tensors()
inp = interp.get_input_details()[0]
out = interp.get_output_details()[0]
print("Input shape:", inp["shape"], "dtype:", inp["dtype"], "quant:", inp["quantization"])
print("Output shape:", out["shape"], "dtype:", out["dtype"], "quant:", out["quantization"])
```

Record:
1. **`STRIDE_SLICES`** = `inp["shape"][1]` (typically `3`, meaning `3 × 10 ms = 30 ms` = `480` PCM samples per `Invoke()`, or `1` = `160` PCM samples).
2. **Input quantization** (`scale`, `zero_point`, `int8` vs `uint8`) so mel features (`0..255` `uint8` from `microfrontend`) are shifted (`val - 128` for `int8`) accurately if `inp["dtype"] == int8`.
3. **Output quantization** (`scale`, `zero_point`) to convert the output integer back to `float probability` in `0.0f .. 1.0f`.

---

## Phase 2: ESP32-S3 Firmware Implementation Plan (`main/`)

> [!NOTE]
> **A/B Safety Strategy**:
> Keep the trained model embedded as a `const unsigned char[]` C header (`main/voice/hey_expert_model.h`, ~60 KB in Flash `.rodata`). Unlike `esp_srmodel_init("model")`, a C array in `.rodata` requires **zero `esp_partition_mmap` calls**, cannot panic when accessed from PSRAM-backed task stacks, and leaves the existing 2 MB `model` partition untouched (or reclaimable later for SPIFFS/OTA).

### 1. Component Dependencies

#### [MODIFY] [idf_component.yml](../../../main/idf_component.yml)
Add official ESP32-S3 SIMD-accelerated TensorFlow Lite Micro and the microfrontend feature extractor, and retire `espressif/esp-sr` once `hey_expert.tflite` is verified:

```yaml
  # On-chip microWakeWord ("Hey Expert") — INT8 streaming TFLite Micro + 40-bin mel frontend
  espressif/esp-tflite-micro: "*"
  esphome/esp-micro-speech-features: "*"
```

*(Note: If `esphome/esp-micro-speech-features` is hosted via Git rather than the Espressif registry, pin its Git URL `git: https://github.com/esphome/esp-micro-speech-features.git` directly in `idf_component.yml`.)*

---

### 2. Model Header & Build Registration

#### [NEW] `main/voice/hey_expert_model.h`
Convert `hey_expert.tflite` into a 16-byte-aligned C byte array (`alignas(16)` is required by TFLite Micro flatbuffer readers):

```bash
python -c "
data = open('hey_expert.tflite', 'rb').read()
hex_bytes = ', '.join(f'0x{b:02x}' for b in data)
open('main/voice/hey_expert_model.h', 'w').write(
    '#pragma once\n#include <stddef.h>\n#include <stdint.h>\n'
    f'alignas(16) static const uint8_t g_hey_expert_model_data[{len(data)}] = {{{hex_bytes}}};\n'
    f'static const size_t g_hey_expert_model_len = {len(data)};\n'
)
"
```

#### [MODIFY] [CMakeLists.txt](../../../main/CMakeLists.txt)
1. Add `"voice/micro_wake.cpp"` to `SRCS`.
2. Remove the WakeNet10 `esp-dl-wakenet10.yml` custom kernel block (lines 59–69) and delete `main/esp-dl-wakenet10.yml` once `esp-sr` is removed.

---

### 3. Streaming C++ Wrapper (`micro_wake`)

#### [NEW] `main/voice/micro_wake.h`
Clean C-compatible interface called by [`voice_client.c`](../../../main/voice/voice_client.c):

```c
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief Initialize the microfrontend + TFLite Micro streaming interpreter in PSRAM.
 */
esp_err_t micro_wake_init(void);

/**
 * @brief Number of 16 kHz mono int16 PCM samples required per micro_wake_detect() call
 *        (e.g. 480 samples = 30 ms when model stride = 3 x 10 ms slices).
 */
size_t micro_wake_chunk_samples(void);

/**
 * @brief Feed one chunk of 16 kHz int16 PCM samples and evaluate wake-word detection.
 * @return true when the sliding-window average probability crosses the wake cutoff.
 */
bool micro_wake_detect(const int16_t *pcm_chunk);

/**
 * @brief Reset frontend state, TFLite VAR_HANDLE streaming buffers, and sliding window.
 *        Must be called on wake trigger and after any TTS/speaker echo guard pause.
 */
void micro_wake_reset(void);

/**
 * @brief Human-readable wake phrase name ("Hey Expert").
 */
const char *micro_wake_name(void);

#ifdef __cplusplus
}
#endif
```

#### [NEW] `main/voice/micro_wake.cpp`
Key implementation responsibilities:
1. **PSRAM-Only Tensor Arena (`64 KB`)**:
   - Allocate `s_tensor_arena = (uint8_t *)heap_caps_aligned_alloc(16, 64 * 1024, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT)`.
   - Zero internal DRAM bloat.
2. **Stateful Streaming Ops & `MicroResourceVariables`**:
   - Register `MicroMutableOpResolver<20>` covering `MixedNet` + streaming state ops:
     `AddCallOnce`, `AddVarHandle`, `AddReadVariable`, `AddAssignVariable`, `AddConv2D`, `AddDepthwiseConv2D`, `AddFullyConnected`, `AddReshape`, `AddStridedSlice`, `AddConcatenation`, `AddAdd`, `AddMul`, `AddLogistic`, `AddQuantize`, `AddDequantize`, `AddAveragePool2D`, `AddMaxPool2D`, `AddPad`, `AddSplitV`.
   - Create `MicroAllocator *allocator = MicroAllocator::Create(s_tensor_arena, kArenaSize)` and `MicroResourceVariables *vars = MicroResourceVariables::Create(allocator, 32)` (handles the ~22 `VAR_HANDLE` streaming state slots).
3. **16 kHz Mel-Spectrogram Frontend**:
   - Configure `FrontendConfig`: `30 ms` window, `10 ms` step (`160` new samples per slice, `40` filterbank channels, `125 Hz – 7500 Hz`, noise reduction + PCAN / log scaling matching `microWakeWord` v2 training defaults).
   - Every `STRIDE_SLICES` slices (e.g. `3 × 160 = 480` samples = `30 ms`), quantize the `[1, STRIDE_SLICES, 40]` features into `interpreter->input(0)`, call `interpreter->Invoke()`, and dequantize `interpreter->output(0)` to `float prob`.
4. **Sliding-Window Decision & Clean Reset**:
   - Maintain a ring buffer of the last `SLIDING_WINDOW_SIZE` probabilities (from `hey_expert.json`, typically `5`).
   - When `mean(window) >= PROBABILITY_CUTOFF` (typically `0.85f`), immediately call `micro_wake_reset()` (clearing the sliding window, frontend history, and `VAR_HANDLE` tensors via `ResetVariableTensors()`) and return `true`.

---

### 4. Wiring into ESPET's Voice Pipeline

#### [MODIFY] [voice_client.c](../../../main/voice/voice_client.c)
Swap WakeNet calls 1-for-1 with `micro_wake` while keeping ESPET's entire battle-tested voice state machine intact:
1. Replace `#include "esp_wn_iface.h"` / `esp_wn_models.h` / `model_path.h` with `#include "voice/micro_wake.h"`.
2. In `voice_client_start()` (lines 1764–1785):
   - Replace `esp_srmodel_init("model")` + `s_wakenet->create(...)` with `micro_wake_init()` and allocate `s_wn_buf` for `micro_wake_chunk_samples()` (`480` `int16_t` samples in PSRAM).
3. In `voice_task()` (lines 1400–1529):
   - Replace `wakenet->clean(wn_data)` on gesture wake, `was_paused` recovery, follow-up exit, and wake trigger with `micro_wake_reset()`.
   - Replace `wakenet->detect(wn_data, wn_buf) == WAKENET_DETECTED` with `micro_wake_detect(wn_buf)`.
   - Update `queue_wake_notification(...)` from `"🎤 Hey Nova! Listening for your command..."` to `"🎤 Hey Expert! Listening for your command..."`.
4. **Preserved Safeguards**:
   - `ECHO_GUARD_MS` (`700 ms` post-TTS deafening) + `was_paused -> micro_wake_reset()` prevents speaker tail reverb from priming the `"hey"` state variables.
   - Barge-in (`voice_abort_if_turn_active()`), camera stream pause (`tool_camera_stream_pause_for_voice()`), cached `"Yes?"` ack (`ack_play()`), and `FOLLOWUP_LEAD_MS` (`6000 ms`) multi-turn conversation remain 100% unchanged.

#### [MODIFY] [sdkconfig.defaults.esp32s3](../../../sdkconfig.defaults.esp32s3)
Remove `CONFIG_SR_WN_WN10_HEYNOVA=y` (lines 52–54) and run `idf.py fullclean && idf.py build`.

---

## Phase 3: Dashboard UI & Session Memory Sync

Per repository rules in [`AGENTS.md`](../../../AGENTS.md):

1. **[MODIFY] [Device.tsx](../../../espet-backend/src/views/Device.tsx)** (Line 317):
   - Update the `Device name` field hint from:
     `Display name in the dashboard. Voice wake phrase is fixed to "Hey Nova" (on-chip WakeNet).`
     to:
     `Display name in the dashboard. Voice wake phrase is "Hey Expert" (on-chip microWakeWord).`
   - Follow [`DESIGN.MD`](../../../DESIGN.MD) tokens strictly (no layout/token drift) and rebuild static bundle via `cd espet-backend && npm run build:app`.
2. **[MODIFY] [SYSTEM_OVERVIEW.md](../../../docs/SYSTEM_OVERVIEW.md)**:
   - Update hardware table, §7.1 Voice flow, §10 Known limitations, and append a dated entry under `## Recent Changes`.

---

## Phase 4: Verification, Testing & Threshold Tuning Plan

### 1. Build & Memory Headroom Verification
1. Compile clean firmware:
   ```powershell
   . $env:IDF_PATH\export.ps1
   idf.py fullclean
   idf.py build
   ```
2. Flash and connect serial console (`115200` baud on UART COM port), then run:
   ```text
   mimi> heap_info
   ```
   - **Pass Criteria**:
     - Free internal DRAM is **equal to or higher than** the WakeNet10 baseline (confirming `< 4 KB` internal RAM usage).
     - Free PSRAM exceeds `~7.0 MB` at idle, ensuring the `4.0 MB` contiguous `VID_AVI_MAX_BYTES` video capture allocation in `tool_camera.c` succeeds without fragmentation.
3. Log per-frame inference time once every 5 seconds inside `[listen] 5s:`:
   - **Pass Criteria**: Each `30 ms` `Invoke()` takes **`< 3.0 ms`** (`< 10%` of single-core real time) on ESP32-S3 at `240 MHz`.

### 2. Acoustic & Coexistence Field Matrix

| Test Scenario | Procedure | Expected Result |
| :--- | :--- | :--- |
| **Near-field Recall (0.5 m – 1.0 m)** | Say `"Hey Expert"` 10 times in normal conversational tone (Herman & Jeff). | `>= 9/10` wakes; `"Yes?"` plays within `< 300 ms`; OLED shows `Listening...`. |
| **Mid-field Recall (2.0 m)** | Say `"Hey Expert"` 10 times across the room with fan running. | `>= 8/10` wakes without shouting. |
| **Phonetic Near-Misses (FAR)** | Speak sentences containing *"I expect so"*, *"export the file"*, *"extra work"*, *"hey Jeff"*, *"expert opinion"* (without `"hey"`). | **0 false wakes**. |
| **Ambient Noise Soak (30 mins)** | Play YouTube dialogue / music near ESPET at normal room volume for 30 minutes. | **0 false wakes**. |
| **TTS Self-Echo Guard** | Trigger ESPET to speak a 3-sentence reply containing the word *"expert"*. | `ECHO_GUARD_MS` + `micro_wake_reset()` prevents any self-wake loop. |
| **Barge-In Interrupt** | While ESPET is speaking a long TTS answer, say `"Hey Expert"` loudly. | Active TTS aborts immediately, `"Yes?"` plays, and new command is captured. |
| **GPIO 41 Camera Button Coexistence** | Say `"Hey Expert"` and verify `ack_play()` speaker burst does not phantom-trigger a camera snapshot on GPIO 41. | Zero phantom camera snaps (`s_audio_busy_until` lockout holds). |

### 3. Quick Tuning Cheat-Sheet (If Needed After First Flash)

Both parameters live in `main/voice/micro_wake.cpp` (no retraining needed!):
- **Too hard to wake (False Rejects)**:
  - Lower `PROBABILITY_CUTOFF` slightly (e.g. `0.85f` → `0.75f`), **or** reduce `SLIDING_WINDOW_SIZE` from `5` → `4` (helps fast talkers).
- **Wakes up accidentally (False Accepts)**:
  - Raise `PROBABILITY_CUTOFF` (e.g. `0.85f` → `0.92f`), **or** increase `SLIDING_WINDOW_SIZE` from `5` → `6`.
