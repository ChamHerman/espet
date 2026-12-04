#!/usr/bin/env python3
"""Run one ESPET evaluation scenario and write timestamped CSV samples."""

import argparse
import csv
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import uuid4


PROMPTS = {
    "chat": "Reply with the benchmark code {code}. Do not call tools.",
    "one_tool": "Use oled_print to display BENCH. Then include {code} in your reply.",
    "two_tools": (
        "Use oled_print to display BENCH A, then use oled_print to display BENCH B. "
        "After both calls include {code} in your reply."
    ),
}
WORKING = "ESPETing..."
AGENT_ERROR = "Sorry, I encountered an error."
FIELDS = (
    "timestamp_utc", "case", "sample", "status", "elapsed_ms",
    "internal_free_bytes", "psram_free_bytes", "minimum_observed_internal_bytes",
    "minimum_observed_psram_bytes", "observed_reboots", "detail",
)


class Results:
    def __init__(self, file):
        self.csv = csv.DictWriter(file, fieldnames=FIELDS)
        self.csv.writeheader()
        self.file = file
        self.samples = {}

    def add(self, case, status, seconds, detail="", **metrics):
        samples = self.samples.setdefault(case, [])
        samples.append((status, seconds))
        self.csv.writerow(dict(
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            case=case, sample=len(samples), status=status,
            elapsed_ms=round(seconds * 1000, 2), detail=detail, **metrics,
        ))
        self.file.flush()
        print(f"{case} #{len(samples)}: {status} ({seconds * 1000:.0f} ms)", flush=True)

    def summary(self):
        for case, samples in self.samples.items():
            times = sorted(seconds * 1000 for status, seconds in samples if status == "ok")
            info = f"{case}: {len(times)}/{len(samples)} successful"
            if times:
                for p in (50, 95):
                    info += f", p{p}={times[math.ceil(len(times) * p / 100) - 1]:.0f} ms"
            print(info)


class DeviceSocket:
    def __init__(self, url, timeout):
        import websocket
        self.api = websocket
        self.connection = websocket.create_connection(url, timeout=timeout)
        self.chat_id = "bench_" + uuid4().hex[:16]

    def close(self):
        self.connection.close(timeout=1)

    def send(self, prompt):
        self.connection.send(json.dumps({
            "type": "message", "chat_id": self.chat_id, "content": prompt,
        }))

    def receive(self, timeout):
        self.connection.settimeout(timeout)
        try:
            raw = self.connection.recv()
        except (self.api.WebSocketTimeoutException, TimeoutError):
            return None
        if not raw:
            raise ConnectionError("ESPET WebSocket closed")
        try:
            frame = json.loads(raw)
        except (ValueError, UnicodeError):
            return ""
        if (isinstance(frame, dict) and frame.get("type") == "response"
                and frame.get("chat_id") == self.chat_id):
            content = frame.get("content")
            if isinstance(content, str) and content.strip() != WORKING:
                return content
        return ""


def request_batch(ws, results, case, prompt, count, interval, timeout):
    """Use unique reply codes because the firmware returns one chat ID per socket."""
    pending = {}
    sent = matched = 0
    started = next_send = time.monotonic()
    try:
        while sent < count or pending:
            now = time.monotonic()
            for code, stamp in list(pending.items()):
                if now - stamp >= timeout:
                    results.add(case, "timeout", now - stamp, detail=code)
                    del pending[code]
            if sent < count and now >= next_send:
                code = "BENCH-" + uuid4().hex[:10].upper()
                ws.send(prompt.format(code=code))
                pending[code] = now
                sent += 1
                next_send = now + interval
                if interval == 0:
                    continue
            deadlines = [stamp + timeout for stamp in pending.values()]
            if sent < count:
                deadlines.append(next_send)
            if not deadlines:
                break
            reply = ws.receive(max(0.01, min(deadlines) - time.monotonic()))
            if not reply:
                continue
            now = time.monotonic()
            codes = set(re.findall(r"\bBENCH-[A-F0-9]{10}\b", reply.upper())) & pending.keys()
            if len(codes) == 1:
                code = codes.pop()
                stamp = pending.pop(code)
                status = "ok" if now - stamp <= timeout else "timeout"
                results.add(case, status, now - stamp, detail=code)
                matched += status == "ok"
            elif len(pending) == 1 and reply.strip() == AGENT_ERROR:
                code, stamp = pending.popitem()
                results.add(case, "agent_error", now - stamp, detail=code)
    except (OSError, ws.api.WebSocketException) as exc:
        now = time.monotonic()
        for code, stamp in pending.items():
            results.add(case, "disconnected", now - stamp, detail=code)
        raise ConnectionError(f"WebSocket interrupted after {sent}/{count} sends") from exc
    return matched, time.monotonic() - started


class UART:
    def __init__(self, port, baud):
        import serial
        self.connection = serial.Serial(port, baud, timeout=0.1, write_timeout=3, exclusive=True)
        self.buffer = b""
        self.reboots = 0

    def close(self):
        self.connection.close()

    def wait(self, pattern, deadline):
        while time.monotonic() < deadline:
            incoming = self.connection.read(self.connection.in_waiting or 1)
            self.reboots += (self.buffer[-6:] + incoming).count(b"ESP-ROM")
            self.buffer += incoming
            if match := re.search(pattern, self.buffer):
                self.buffer = self.buffer[match.end():]
                return match
            self.buffer = self.buffer[-8192:]
        raise TimeoutError("UART marker timed out")

    def ready(self):
        self.wait(rb"(?:espet|mimi)>", time.monotonic() + 5)

    def command(self, command, pattern, timeout):
        self.connection.write(command.encode("ascii") + b"\r")
        return self.wait(pattern, time.monotonic() + timeout)

    def sync(self):
        self.connection.reset_input_buffer()
        self.buffer = b""
        self.command("", rb"(?:espet|mimi)>", 5)

    def tool(self, name, arguments, timeout):
        encoded = json.dumps(arguments, separators=(",", ":"))
        escaped = encoded.replace("\\", "\\\\").replace('"', '\\"')
        start = time.monotonic()
        reply = self.command(
            f'tool_exec {name} "{escaped}"',
            rb"tool_exec status: (ESP_[A-Z0-9_]+)\r?\n", timeout,
        )
        elapsed = time.monotonic() - start
        self.ready()
        status = reply[1].decode()
        return ("ok" if status == "ESP_OK" else status), elapsed

    def heap(self):
        match = self.command(
            "heap_info", rb"Internal free:\s+(\d+) bytes\r?\nPSRAM free:\s+(\d+) bytes", 5
        )
        self.ready()
        return int(match[1]), int(match[2])


TOOLS = {
    "oled": ("oled_print", {"text": "BENCH"}),
    "device_backend": ("mcp_find_tools", {"query": "drive"}),
    "drive": ("list_recent_files", {"limit": 1}),
}


def http_probe(url, timeout, mode):
    started = time.monotonic()
    try:
        with urlopen(url, timeout=timeout) as response:
            data = json.load(response)
        valid = isinstance(data, dict) and (
            data.get("status") == "healthy" if mode == "health"
            else data.get("kind") == "customsearch#search" and "error" not in data
        )
        status = "ok" if valid else "unexpected_response"
    except HTTPError as exc:
        exc.close()
        status = f"http_{exc.code}"
    except TimeoutError:
        status = "timeout"
    except URLError as exc:
        status = "timeout" if isinstance(exc.reason, TimeoutError) else "network_error"
    except (OSError, ValueError):
        status = "invalid_or_incomplete_response"
    return status, time.monotonic() - started


def ptt(args, uart, results):
    for _ in range(args.count):
        print("Hold the green button, say the same question aloud, then release.", flush=True)
        began = time.monotonic()
        try:
            uart.wait(rb"\[CAM BTN\] Up:[^\n]*\n", began + args.timeout)
        except TimeoutError:
            results.add("ptt_release", "timeout", time.monotonic() - began)
            return
        released = time.monotonic()
        try:
            outcome = uart.wait(
                rb"(?P<voice>Multimodal query:)|(?P<snap>Rule-based snap)|"
                rb"(?P<failure>\[SNAP-TASK\] Invalid frame buffer)",
                released + args.timeout,
            ).lastgroup
            if outcome != "failure":
                end = uart.wait(
                    rb"(?P<reply>Vision response:)|(?P<failure>Vision query returned no reply or failed)",
                    released + args.timeout,
                ).lastgroup
            else:
                end = "failure"
            status = "ok" if outcome == "voice" and end == "reply" else (
                "photo_only" if end == "reply" else "vision_failed"
            )
        except TimeoutError:
            status = "timeout"
        results.add("ptt_release_to_vision", status, time.monotonic() - released)
        if status == "timeout":
            return
        try:
            uart.wait(rb"Camera buffer returned successfully", time.monotonic() + args.timeout)
        except TimeoutError:
            return
        time.sleep(1.6)


def tool_sample(uart, results, mode, timeout):
    try:
        status, elapsed = uart.tool(*TOOLS[mode], timeout)
    except TimeoutError:
        results.add(mode, "uart_timeout", timeout)
        raise
    results.add(mode, status, elapsed)
    return status


def stability(args, uart, results):
    started = time.monotonic()
    end = started + args.duration
    low_internal = low_psram = math.inf
    import websocket

    while time.monotonic() < end:
        sampled = time.monotonic()
        try:
            internal, psram = uart.heap()
            low_internal = min(low_internal, internal)
            low_psram = min(low_psram, psram)
            results.add(
                "heap", "ok", time.monotonic() - sampled,
                internal_free_bytes=internal, psram_free_bytes=psram,
                minimum_observed_internal_bytes=low_internal,
                minimum_observed_psram_bytes=low_psram, observed_reboots=uart.reboots,
                detail=f"run_seconds={sampled - started:.2f}",
            )
        except TimeoutError:
            results.add("heap", "uart_timeout", time.monotonic() - sampled,
                        observed_reboots=uart.reboots)
        try:
            connection_started = time.monotonic()
            ws = DeviceSocket(args.ws, min(args.timeout, 5))
            try:
                request_batch(ws, results, "stability_chat", PROMPTS["chat"], 1, 0, args.timeout)
            finally:
                ws.close()
        except (OSError, websocket.WebSocketException):
            results.add("stability_connection", "disconnected", time.monotonic() - connection_started)
        try:
            tool_sample(uart, results, "device_backend", args.timeout)
            tool_sample(uart, results, "oled", args.timeout)
        except TimeoutError:
            try:
                uart.sync()
            except TimeoutError:
                pass
        time.sleep(max(0, min(end, sampled + args.interval) - time.monotonic()))


def recovery(args, uart, results):
    if tool_sample(uart, results, "device_backend", args.timeout) != "ok":
        raise RuntimeError("The pre-outage board-to-backend probe failed")
    input("Interrupt the Wi-Fi or test backend, then press Enter here. ")
    interrupted = time.monotonic()
    try:
        status = tool_sample(uart, results, "device_backend", args.timeout)
        results.add("outage", "confirmed" if status != "ok" else "still_reachable",
                    time.monotonic() - interrupted, detail=status)
    except TimeoutError:
        results.add("outage", "unverified", time.monotonic() - interrupted)
    input("Restore the Wi-Fi or backend, then immediately press Enter here. ")
    restored = time.monotonic()
    deadline = restored + args.duration
    while (remaining := deadline - time.monotonic()) >= 6:
        try:
            uart.sync()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            if tool_sample(uart, results, "device_backend", min(args.timeout, remaining)) == "ok":
                elapsed = time.monotonic() - restored
                results.add("recovery", "ok" if elapsed <= args.duration else "timeout", elapsed)
                return
        except TimeoutError:
            pass
        time.sleep(min(args.interval, max(0, deadline - time.monotonic())))
    results.add("recovery", "timeout", time.monotonic() - restored)


def run(args, results, ws=None, uart=None):
    if args.test == 1:
        for case, prompt in PROMPTS.items():
            for _ in range(args.count):
                request_batch(ws, results, case, prompt, 1, 0, args.timeout)
    elif args.test == 2:
        for size in args.bursts:
            case = f"burst_{size}"
            completed, elapsed = request_batch(ws, results, case, PROMPTS["chat"], size, 0, args.timeout)
            results.add(case + "_window", "measured", elapsed,
                        detail=f"sent={size}; matched={completed}")
            time.sleep(args.interval)
            recovered, recovery_elapsed = request_batch(
                ws, results, case + "_post_burst_probe", PROMPTS["chat"], 1, 0, args.timeout
            )
            results.add(case + "_post_burst_window", "ok" if recovered else "timeout",
                        args.interval + recovery_elapsed)
            if completed < size or not recovered:
                print("Some replies were missing. Ending burst escalation so queued work can drain.")
                break
    elif args.test == 3:
        for rpm in args.rates:
            count = max(1, math.ceil(rpm * args.duration / 60))
            case = f"load_{rpm:g}_rpm"
            completed, elapsed = request_batch(
                ws, results, case, PROMPTS["chat"], count, 60 / rpm, args.timeout
            )
            results.add(case + "_throughput", "measured", elapsed,
                        detail=f"sent={count}; matched={completed}; completed_per_minute={60 * completed / elapsed:.2f}")
            if completed < count:
                print("Some replies were missing. Ending load escalation so queued work can drain.")
                break
            time.sleep(args.interval)
    elif args.test == 4:
        ptt(args, uart, results)
    elif args.test == 5:
        for i in range(args.count):
            if uart:
                for mode in args.tools or TOOLS:
                    tool_sample(uart, results, mode, args.timeout)
            if args.health_url:
                results.add("mac_backend_health", *http_probe(args.health_url, args.timeout, "health"))
            if args.google_url:
                results.add("mac_google_search", *http_probe(args.google_url, args.timeout, "google"))
            if i + 1 < args.count:
                time.sleep(args.interval)
    elif args.test == 6:
        for turns in args.history:
            ws.send("/clear")
            deadline = time.monotonic() + args.timeout
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("ESPET did not acknowledge the session clear")
                reply = ws.receive(remaining)
                if reply and reply.startswith("Chat memory cleared!"):
                    break
            seeded = 0
            for _ in range(turns):
                matched, _ = request_batch(ws, results, "history_setup", PROMPTS["chat"], 1, 0, args.timeout)
                if not matched:
                    raise RuntimeError(f"History setup stopped after {seeded}/{turns} successful turns")
                seeded += 1
            case = f"history_{turns}_turns"
            if uart:
                sampled = time.monotonic()
                internal, psram = uart.heap()
                results.add(case + "_heap_before", "ok", time.monotonic() - sampled,
                            internal_free_bytes=internal, psram_free_bytes=psram)
            request_batch(ws, results, case, PROMPTS["chat"], 1, 0, args.timeout)
    elif args.test == 7:
        stability(args, uart, results)
    elif args.test == 8:
        recovery(args, uart, results)


def number_list(value, convert, minimum, maximum):
    try:
        values = [convert(item) for item in value.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected comma-separated numbers") from exc
    if not all(minimum <= number <= maximum for number in values):
        raise argparse.ArgumentTypeError(f"each value must be between {minimum} and {maximum}")
    return values


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("test", type=int, choices=range(1, 9), help=(
        "1 latency, 2 burst, 3 load, 4 voice/camera, 5 tools, 6 history, 7 stability, 8 recovery"
    ))
    parser.add_argument("--ws", help="ESP32 WebSocket, e.g. ws://192.168.1.25:18789/")
    parser.add_argument("--port", help="ESP32 UART/COM device, e.g. /dev/cu.usbserial-0001")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--count", type=int, default=1, help="samples per #1 category or #4/#5 mode (default 1)")
    parser.add_argument("--timeout", type=float, default=60, help="per-probe timeout in seconds")
    parser.add_argument("--interval", type=float, default=5, help="interval/cooldown in seconds")
    parser.add_argument("--duration", type=float, help="#3 seconds per stage, #7 run time, #8 recovery window")
    parser.add_argument("--bursts", type=lambda s: number_list(s, int, 1, 100), default=[1, 5, 10, 16, 20])
    parser.add_argument("--rates", type=lambda s: number_list(s, float, 0.1, 120), default=[2, 5, 10])
    parser.add_argument("--history", type=lambda s: number_list(s, int, 0, 60), default=[0, 10, 30])
    parser.add_argument("--clear-history", action="store_true", help="allow #6 to erase ESPET's shared chat history")
    parser.add_argument("--tools", nargs="+", choices=TOOLS, help="#5 UART probes (default all three)")
    parser.add_argument("--backend", help="deployed backend base URL for the #5 Mac /health probe")
    parser.add_argument("--google-query", help="#5 Mac Google probe; needs GOOGLE_CSE_API_KEY and GOOGLE_CSE_ID")
    parser.add_argument("--output", type=Path, help="new CSV path; defaults to benchmark-N-TIMESTAMP.csv")
    args = parser.parse_args()
    if args.duration is None:
        args.duration = {3: 60, 7: 3600, 8: 180}.get(args.test, 60)
    if (args.count < 1 or args.baud < 1 or
            not all(math.isfinite(v) and v > 0 for v in (args.duration, args.timeout, args.interval))):
        parser.error("count, baud, duration, timeout, and interval must be positive")
    if args.test in (1, 2, 3, 6, 7) and not args.ws:
        parser.error("this test requires --ws")
    if args.test in (4, 7, 8) and not args.port:
        parser.error("this test requires --port")
    if args.test == 6 and not args.clear_history:
        parser.error("#6 needs --clear-history because WebSocket uses the device's shared session")
    if args.tools and (args.test != 5 or not args.port):
        parser.error("--tools requires test #5 and --port")
    if args.test == 5 and not any((args.port, args.backend, args.google_query)):
        parser.error("#5 requires --port, --backend, or --google-query")
    args.health_url = args.backend.rstrip("/") + "/health" if args.backend else None
    args.google_url = None
    if args.test == 5 and args.google_query:
        key, engine = os.getenv("GOOGLE_CSE_API_KEY"), os.getenv("GOOGLE_CSE_ID")
        if not key or not engine:
            parser.error("set GOOGLE_CSE_API_KEY and GOOGLE_CSE_ID before running the Google probe")
        params = urlencode(dict(key=key, cx=engine, q=args.google_query, num=1))
        args.google_url = "https://customsearch.googleapis.com/customsearch/v1?" + params
    if args.output is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        args.output = Path(f"benchmark-{args.test}-{stamp}.csv")
    return args


def main():
    args = parse_args()
    ws = uart = None
    try:
        if args.test in (1, 2, 3, 6):
            ws = DeviceSocket(args.ws, args.timeout)
        if args.port and args.test in (4, 5, 6, 7, 8):
            uart = UART(args.port, args.baud)
            uart.sync()
        with args.output.open("x", newline="", encoding="utf-8") as file:
            results = Results(file)
            print(f"Writing samples to {args.output}")
            try:
                run(args, results, ws, uart)
            finally:
                results.summary()
            expected_failures = {"outage", "device_backend"} if args.test == 8 else set()
            failed = any(
                status not in {"ok", "measured"} for case, samples in results.samples.items()
                if case not in expected_failures for status, _ in samples
            )
            if args.test == 8:
                failed = failed or results.samples.get("outage", [("", 0)])[0][0] != "confirmed"
            return int(failed)
    except ImportError as exc:
        print(f"Missing dependency: {exc}. Install pyserial and websocket-client.", file=os.sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"Benchmark stopped: {exc}", file=os.sys.stderr)
        return 2
    finally:
        if ws:
            ws.close()
        if uart:
            uart.close()


if __name__ == "__main__":
    raise SystemExit(main())
