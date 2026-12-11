# ESPET Hardware & Telegram Bot Manual Testing Guide

This guide provides step-by-step instructions to test every connected hardware component using physical button gestures and Telegram bot commands.

---

## Wiring

Use the [ESP32-S3 hardware pin map](ESPET_PINS.MD). Only the green button
(GPIO 41, active low) is assigned; GPIO 38 and 39 are shared audio clocks.

---

## 🧪 1. Physical Hardware Button Tests

Test while the speaker is idle. Watch the UART log for `Camera Button (GPIO 41): Press Down`
and `Press Released (hold … ms)`.

1. **Snapshot:** Press the green button for 80–399 ms and release. Check for a camera snapshot.
2. **Push-to-talk:** Hold the same button for at least 400 ms, speak a question, then release. Check that the device submits the voice query with the captured image.

---

## 🤖 2. Telegram Bot Command Tests

Connect to your Telegram bot channel and send the following prompts:

### A. SSD1306 OLED Display Test
- **Send Prompt**: `"Display 'Hello ESPET' on the OLED screen"`
  - *Expected Reply*: Confirmation message from `oled_print`; text appears on physical 0.96" OLED screen.

### B. MAX98357A Speaker Test
- **Send Prompt**: `"Play audio test tone on speaker"`
  - *Expected result*: `audio_play_tone` runs and a tone is audible.

### C. INMP441 Microphone Test
- **Send Prompt**: `"Test microphone recording"`
  - *Expected Reply*: Json output with sample count and non-zero `rms_level` verifying microphone audio capture.

### D. Check All GPIO Pin States
- **Send Prompt**: `"Read all GPIO pins"`
  - *Expected result*: Only the allowed GPIO (41) is reported. It reads HIGH when released and LOW when pressed.

---

## 🔄 3. Offline → Online Config Sync Runbook

Proves that settings edited in the dashboard while ESPET was powered off or
offline are pulled on the next successful connection, before the device pushes
anything back.

**Scenario A — dashboard edit while the device is off**
1. Power ESPET off (or stop its Wi-Fi).
2. In the dashboard, edit `SOUL.md` / `USER.md` / `MEMORY.md` and save.
3. Power ESPET on and watch the serial monitor.
   - On boot the device pulls once before starting services; expect
     `config_sync: applied soul=v<n+1>` (and any other changed section) logged
     **before** `All services started!`.
4. Connect Telegram and confirm the new persona/profile text is in effect.

**Scenario B — dashboard edit during a live Wi-Fi drop**
1. With ESPET running, drop the Wi-Fi (router off or `wifi down`), then edit
   `MEMORY.md` (or persona) in the dashboard while the device is offline.
2. Restore Wi-Fi; wait for the cloud link to reconnect.
   - Expect `cloud_link: backend config is ahead of this device; pulling now`
     followed by `config_sync: applied memory=v<n+1>` within a few seconds,
     not after the 300 s background interval.
3. Verify the dashboard text was not overwritten by the device's stale copy.
   - Expect `stale device memory ignored` in the backend log if a stale report
     raced the pull.
