# ESPET performance evaluation log

## 2026-12-03 — Pilot 01 — ESP32 to deployed backend

**Objective.** Check that the ESP32 can complete a tool-directory request against its configured backend and obtain a first round-trip latency sample.

**Setup.** ESP32-S3 connected by UART to a Mac at 115,200 baud. The ESP32 reported that Wi-Fi was connected before the diagnostic retry and after the observed reboot. The Mac ran the benchmark from repository commit `034d122` with local benchmark files. The flashed firmware and deployed backend versions were unverified.

**Test case.** Run `benchmark_espet.py 5 --port <UART> --tools device_backend --count 1`. The ESP32 executes `mcp_find_tools` with `{"query":"drive"}` and uses its configured `POST /api/mcp/execute` route. This is a backend tool-directory lookup. The expected outcome is an `ESP_OK` console status within the 60-second capture window. The intended latency is measured from the Mac sending the serial command to receiving the tool status.

| Attempt | Outcome | Timing | Evidence |
| --- | --- | --- | --- |
| 1. Benchmark | Fail — UART timeout | 60,000 ms capture window | The console did not return a tool status by 23:04:27 MYT. |
| 2. Diagnostic retry | Fail — ESP32 rebooted during the call | Dispatch logged at 203 ms; backtrace at 2,724 ms; ROM boot marker at 2,738 ms | The UART showed remote tool dispatch, a backtrace marked `CORRUPTED`, and then `ESP-ROM:esp32s3-20210327`. No tool status was captured. |

**Result.** Zero successful calls across the two attempts. Successful latency, p50 and p95 are unavailable. The first timing represents the host timeout, and the second set represents diagnostic events measured from command send. The backend's receipt of the requests and the firmware panic cause are unverified.

**Follow-up.** Capture the full panic line and match the backtrace against the ELF for the flashed firmware. After the device can complete this test reliably, repeat the same command and record the flashed firmware and deployed backend versions before collecting baseline latency samples.

### Pilot 01 diagnostic follow-up

- The board's serial `config_show` reported `https://espet.herman.qzz.io` as its backend URL.
- A separate Mac request to that backend's `/health` returned HTTP 200 with status `healthy` in 2,123 ms. This timed the Mac-to-backend path.
- Decoding the captured backtrace against the local `build/mimiclaw.elf` resolved a frame to FreeRTOS's `vApplicationStackOverflowHook`. This suggests a firmware task stack overflow during the serial-triggered call. The exact task and the match between the local ELF and flashed binary remain unverified.
