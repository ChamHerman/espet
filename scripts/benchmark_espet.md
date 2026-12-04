# ESPET evaluation

Run from the repository root on the Mac. Use the ESP32 IP reported by its
`wifi_status` command. The board must be on a network the Mac can reach.
Use the UART/COM USB port for serial tests and close any serial monitor
holding that port.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install pyserial websocket-client
ls /dev/cu.usbserial*
WS='ws://192.168.1.25:18789/'
PORT='/dev/cu.usbserial-0001'
BACKEND='https://your-deployed-backend.example'
```

| # | Run | Measurement |
| --- | --- | --- |
| 1 | `python scripts/benchmark_espet.py 1 --ws "$WS" --count 1` | WebSocket send to final reply, for chat and prompts requesting one or two OLED calls. Confirm actual tool counts in firmware logs if reporting measured tool-call categories. |
| 2 | `python scripts/benchmark_espet.py 2 --ws "$WS" --bursts 1,5,10,16,20` | Matched replies, timeouts, batch completion window and a post-burst probe. The script stops escalating if a stage misses replies. |
| 3 | `python scripts/benchmark_espet.py 3 --ws "$WS" --rates 2,5,10 --duration 60` | Paced sends, per-request outcomes and completed requests per minute across the send and drain window. |
| 4 | `python scripts/benchmark_espet.py 4 --port "$PORT" --count 3` | Green-button release log to vision reply log. Hold the button, speak the same sentence, then release when prompted. Photo-only fallback is recorded separately. |
| 5 | `python scripts/benchmark_espet.py 5 --port "$PORT" --backend "$BACKEND" --count 1` | Serial-triggered OLED, ESP32-to-backend tool directory, Google Drive via the backend tool endpoint, and optional Mac-to-backend health. Drive needs deployed Google OAuth. |
| 6 | `python scripts/benchmark_espet.py 6 --ws "$WS" --port "$PORT" --history 0,10,30 --clear-history` | Fresh chat versus seeded chat histories, with optional pre-probe heap snapshots. **Use a disposable device session. This clears the shared chat history before each case.** |
| 7 | `python scripts/benchmark_espet.py 7 --ws "$WS" --port "$PORT" --duration 3600 --interval 15` | Periodic chat, backend directory and OLED workload, sampled DRAM/PSRAM and observed ROM boot markers. Use a short duration for a first check. |
| 8 | `python scripts/benchmark_espet.py 8 --port "$PORT" --duration 180` | ESP32-to-backend recovery. The script establishes a baseline, prompts you to interrupt Wi-Fi or the test backend, checks it, then prompts you to restore service. |

For a first device-to-backend sample without Google OAuth, run:

```sh
python scripts/benchmark_espet.py 5 --port "$PORT" --tools device_backend --count 1
```

For Google Custom Search JSON API, set `GOOGLE_CSE_API_KEY` and
`GOOGLE_CSE_ID` in the environment and run:

```sh
python scripts/benchmark_espet.py 5 --google-query 'ESP32-S3 ESP-IDF' --count 1
```

This probe runs on the Mac and requires existing Google Custom Search API access.
The equivalent board-side baseline uses `mcp_find_tools` through the configured
backend. The Drive probe goes through the same endpoint and includes the external
Drive API. Serial timing includes UART command and status delivery.

Each invocation writes a new `benchmark-N-TIMESTAMP.csv` or the path supplied
with `--output`. The file contains statuses and timings without reply bodies,
Drive filenames or credentials. p50/p95 use nearest-rank successful samples.
Increase the sample count for report measurements and record the firmware build,
model, network and backend region with the results.

WebSocket replies are matched by a code requested in the prompt. A missing code
counts as an unmatched request, which may reflect model behavior or a transport
failure. The device keeps one shared conversation across WebSocket channels, so
run without unrelated conversations during measurement. In #6 the numbers are
turns seeded onto the device. The current firmware only keeps up to 20 messages
in the WebSocket prompt history. #4 measures vision reply arrival before speech
playback. #7 reports sampled minima and observed reboots. #8 measures from your
restore confirmation to the first successful probe.
