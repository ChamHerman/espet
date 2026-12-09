import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.testclient import TestClient

import config_store as store
from api import camera_router, cloud_router
from api.config_router import router as config_router
from config import settings
from services import camera_processor as cam_proc
from services.quiet_hours import (
    is_quiet_hours_active,
    normalize_quiet_hours,
    quiet_hours_status,
    validate_hhmm,
)


def _kl_epoch(year: int, month: int, day: int, hour: int, minute: int) -> int:
    return int(datetime(year, month, day, hour, minute, 0, tzinfo=ZoneInfo("Asia/Kuala_Lumpur")).timestamp())


class TestQuietHoursHelpers(unittest.TestCase):
    def test_validate_hhmm_and_normalize_defaults(self):
        self.assertEqual(validate_hhmm("23:00"), "23:00")
        self.assertEqual(validate_hhmm(" 07:30 "), "07:30")
        self.assertIsNone(validate_hhmm("24:00"))
        self.assertIsNone(validate_hhmm("7:00"))
        self.assertIsNone(validate_hhmm("12:60"))
        self.assertIsNone(validate_hhmm(None))
        self.assertIsNone(validate_hhmm(2300))

        norm = normalize_quiet_hours({"quiet_hours_start": "bad", "quiet_hours_mode": "unknown"})
        self.assertEqual(norm["enabled"], False)
        self.assertEqual(norm["start"], "23:00")
        self.assertEqual(norm["end"], "07:00")
        self.assertEqual(norm["mode"], "suppress")
        self.assertEqual(norm["timezone"], "Asia/Kuala_Lumpur")

    def test_same_day_window_boundaries(self):
        dev = {
            "quiet_hours_enabled": True,
            "quiet_hours_start": "13:00",
            "quiet_hours_end": "15:00",
            "timezone": "Asia/Kuala_Lumpur",
        }
        self.assertFalse(is_quiet_hours_active(dev, _kl_epoch(2026, 12, 7, 12, 59)))
        self.assertTrue(is_quiet_hours_active(dev, _kl_epoch(2026, 12, 7, 13, 0)))
        self.assertTrue(is_quiet_hours_active(dev, _kl_epoch(2026, 12, 7, 14, 59)))
        self.assertFalse(is_quiet_hours_active(dev, _kl_epoch(2026, 12, 7, 15, 0)))

    def test_overnight_wrap_around_and_equal_bounds_and_disabled(self):
        dev = {
            "quiet_hours_enabled": True,
            "quiet_hours_start": "23:00",
            "quiet_hours_end": "07:00",
            "timezone": "Asia/Kuala_Lumpur",
        }
        self.assertFalse(is_quiet_hours_active(dev, _kl_epoch(2026, 12, 7, 22, 59)))
        self.assertTrue(is_quiet_hours_active(dev, _kl_epoch(2026, 12, 7, 23, 0)))
        self.assertTrue(is_quiet_hours_active(dev, _kl_epoch(2026, 12, 8, 0, 30)))
        self.assertTrue(is_quiet_hours_active(dev, _kl_epoch(2026, 12, 8, 6, 59)))
        self.assertFalse(is_quiet_hours_active(dev, _kl_epoch(2026, 12, 8, 7, 0)))

        # Disabled always returns False
        self.assertFalse(is_quiet_hours_active({**dev, "quiet_hours_enabled": False}, _kl_epoch(2026, 12, 8, 1, 0)))
        # Start == End returns False
        self.assertFalse(
            is_quiet_hours_active({**dev, "quiet_hours_start": "23:00", "quiet_hours_end": "23:00"}, _kl_epoch(2026, 12, 7, 23, 0))
        )

    def test_timezone_evaluation(self):
        # 2026-12-07 15:30 UTC is 23:30 Asia/Kuala_Lumpur
        utc_ts = int(datetime(2026, 12, 7, 15, 30, 0, tzinfo=ZoneInfo("UTC")).timestamp())
        kl_dev = {
            "quiet_hours_enabled": True,
            "quiet_hours_start": "23:00",
            "quiet_hours_end": "07:00",
            "timezone": "Asia/Kuala_Lumpur",
        }
        utc_dev = {**kl_dev, "timezone": "UTC"}
        self.assertTrue(is_quiet_hours_active(kl_dev, utc_ts))
        self.assertFalse(is_quiet_hours_active(utc_dev, utc_ts))


class TestQuietHoursApiAndPersistence(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_data = store._DATA_DIR
        self._orig_cfg = store._CONFIG_FILE
        store._DATA_DIR = Path(self._tmp.name)
        store._CONFIG_FILE = store._DATA_DIR / "config.json"

    def tearDown(self):
        store._DATA_DIR = self._orig_data
        store._CONFIG_FILE = self._orig_cfg
        self._tmp.cleanup()

    def test_device_api_validation_persistence_and_readonly_no_write(self):
        app = FastAPI()
        app.include_router(config_router)
        client = TestClient(app)
        headers = {"Authorization": "Bearer qh-test-key"}
        did = "ESP-QH-API"

        with (
            patch.object(settings, "device_api_key", "qh-test-key"),
            patch("api.config_router.notify_device_sync", new_callable=AsyncMock),
        ):
            # Read-only lookup for non-existent device must not create a file
            ro = store.get_device_settings_readonly("NON_EXISTENT_DEV")
            self.assertFalse(ro["quiet_hours_enabled"])
            self.assertFalse((Path(self._tmp.name) / "config_NON_EXISTENT_DEV.json").exists())

            cfg_res = client.get(f"/api/config?device_id={did}", headers=headers)
            self.assertEqual(cfg_res.status_code, 200)
            dev = cfg_res.json()["device"]
            self.assertFalse(dev["quiet_hours_enabled"])
            self.assertEqual(dev["quiet_hours_start"], "23:00")
            self.assertEqual(dev["quiet_hours_end"], "07:00")
            self.assertEqual(dev["quiet_hours_mode"], "suppress")

            # Validation errors
            for bad_payload in (
                {"quiet_hours_start": "25:00"},
                {"quiet_hours_end": "9:00"},
                {"quiet_hours_start": "22:00", "quiet_hours_end": "22:00"},
                {"quiet_hours_mode": "loud"},
                {"quiet_hours_enabled": "yes"},
            ):
                resp = client.put(f"/api/ui/device?device_id={did}", json=bad_payload, headers=headers)
                self.assertEqual(resp.status_code, 422, f"Expected 422 for {bad_payload}, got {resp.text}")

            # Valid update persists
            ok_resp = client.put(
                f"/api/ui/device?device_id={did}",
                json={
                    "quiet_hours_enabled": True,
                    "quiet_hours_start": "22:30",
                    "quiet_hours_end": "06:45",
                    "quiet_hours_mode": "silent",
                },
                headers=headers,
            )
            self.assertEqual(ok_resp.status_code, 200, ok_resp.text)

            saved = client.get(f"/api/config?device_id={did}", headers=headers).json()["device"]
            self.assertTrue(saved["quiet_hours_enabled"])
            self.assertEqual(saved["quiet_hours_start"], "22:30")
            self.assertEqual(saved["quiet_hours_end"], "06:45")
            self.assertEqual(saved["quiet_hours_mode"], "silent")


class TestQuietHoursProactiveEngines(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_data = store._DATA_DIR
        self._orig_cfg = store._CONFIG_FILE
        store._DATA_DIR = Path(self._tmp.name)
        store._CONFIG_FILE = store._DATA_DIR / "config.json"

    def tearDown(self):
        store._DATA_DIR = self._orig_data
        store._CONFIG_FILE = self._orig_cfg
        self._tmp.cleanup()

    def test_scheduler_suppress_mode_skips_all_jobs_and_preserves_budget(self):
        did = "ESP-QH-SUPPRESS"
        now_quiet = _kl_epoch(2026, 12, 8, 1, 30)  # 01:30 MYT inside 23:00-07:00
        store.update_device_settings(
            name="ESPET",
            timezone_iana="Asia/Kuala_Lumpur",
            sync_interval_s=300,
            quiet_hours_enabled=True,
            quiet_hours_start="23:00",
            quiet_hours_end="07:00",
            quiet_hours_mode="suppress",
            device_id=did,
        )
        # 1) every job
        store.add_job({
            "name": "Hydrate",
            "kind": "every",
            "interval_s": 300,
            "message": "Drink water",
            "channel": "both",
            "chat_id": "123",
            "max_runs": 5,
        }, device_id=did)
        # 2) cron job
        store.add_job({
            "name": "Night check",
            "kind": "cron",
            "cron_expr": "30 1 * * *",
            "message": "Nightly check",
            "channel": "telegram",
            "chat_id": "123",
            "max_runs": 3,
        }, device_id=did)
        # 3) at job (keep)
        store.add_job({
            "name": "One-shot",
            "kind": "at",
            "at_epoch": now_quiet - 30,
            "message": "Ping",
            "channel": "system",
            "chat_id": "cron",
        }, device_id=did)
        # 4) at job (delete_after_run)
        store.add_job({
            "name": "One-shot ephemeral",
            "kind": "at",
            "at_epoch": now_quiet - 30,
            "message": "Temp ping",
            "channel": "system",
            "chat_id": "cron",
            "delete_after_run": True,
        }, device_id=did)

        # Force due timestamps on every/cron
        with store._lock:
            cfg = store._load_unlocked(did)
            cfg["jobs"][0]["next_run"] = now_quiet - 10
            cfg["jobs"][1]["next_run"] = now_quiet - 10
            store._save_unlocked(cfg, did)

        due, changed = store.pop_due_jobs(did, now_quiet, online=True)
        self.assertEqual(due, [])
        self.assertTrue(changed)

        after = store.get_config(did)["jobs"]
        self.assertEqual(len(after), 3)  # ephemeral 'at' deleted
        every_job, cron_job, at_job = after[0], after[1], after[2]
        self.assertEqual(every_job["run_count"], 0)
        self.assertEqual(every_job["next_run"], now_quiet + 300)
        self.assertEqual(every_job["last_result"], "suppressed (quiet hours)")

        self.assertEqual(cron_job["run_count"], 0)
        self.assertGreater(cron_job["next_run"], now_quiet)
        self.assertEqual(cron_job["last_result"], "suppressed (quiet hours)")

        self.assertFalse(at_job["enabled"])
        self.assertEqual(at_job["run_count"], 0)
        self.assertEqual(at_job["last_result"], "suppressed (quiet hours)")

    async def test_scheduler_silent_mode_mutes_speaker_allows_telegram_and_resumes_daytime(self):
        did = "ESP-QH-SILENT"
        now_quiet = _kl_epoch(2026, 12, 8, 2, 0)
        now_day = _kl_epoch(2026, 12, 8, 10, 0)
        store.update_device_settings(
            name="ESPET",
            timezone_iana="Asia/Kuala_Lumpur",
            sync_interval_s=300,
            quiet_hours_enabled=True,
            quiet_hours_start="23:00",
            quiet_hours_end="07:00",
            quiet_hours_mode="silent",
            device_id=did,
        )
        # Job A: system only -> suppressed in silent mode
        store.add_job({
            "name": "Speaker only",
            "kind": "every",
            "interval_s": 300,
            "execution_mode": "direct",
            "message": "Speak aloud",
            "channel": "system",
            "chat_id": "cron",
        }, device_id=did)
        # Job B: direct + both -> Telegram delivered, speaker tts_say muted
        store.add_job({
            "name": "Both direct",
            "kind": "every",
            "interval_s": 300,
            "execution_mode": "direct",
            "message": "Silent telegram notice",
            "channel": "both",
            "chat_id": "555",
        }, device_id=did)
        # Job C: agent + both + non-hardware -> backend fallback to Telegram, no cron_fire to ESP32
        store.add_job({
            "name": "Agent telegram",
            "kind": "every",
            "interval_s": 300,
            "execution_mode": "agent",
            "message": "Summarize my agenda",
            "channel": "both",
            "chat_id": "555",
        }, device_id=did)
        # Job D: agent + both + hardware -> suppressed in silent mode
        store.add_job({
            "name": "Hardware agent",
            "kind": "every",
            "interval_s": 300,
            "execution_mode": "agent",
            "message": "Take a photo with the camera",
            "channel": "both",
            "chat_id": "555",
        }, device_id=did)

        with store._lock:
            cfg = store._load_unlocked(did)
            for j in cfg["jobs"]:
                j["next_run"] = now_quiet - 5
            store._save_unlocked(cfg, did)

        fake_ws = MagicMock()
        fake_ws.send_text = AsyncMock()
        fake_gw = MagicMock()
        fake_gw.send_text = AsyncMock()

        with (
            patch.object(cloud_router, "get_gateway", return_value=fake_gw),
            patch.object(cloud_router, "_run_backend_agent_cron_fallback", AsyncMock(return_value="Agenda clear")),
            patch.object(cloud_router, "broadcast_config_updated", AsyncMock()),
            patch.dict(cloud_router.registry.connections, {did: fake_ws}, clear=True),
        ):
            fired = await cloud_router.run_cron_scheduler_tick(now_epoch=now_quiet)

        self.assertEqual(fired, 2)  # Job B + Job C
        self.assertEqual(fake_gw.send_text.await_count, 2)
        ws_frames = [json.loads(call.args[0]) for call in fake_ws.send_text.await_args_list]
        self.assertFalse(any(f.get("type") in ("tts_say", "cron_fire") for f in ws_frames))
        self.assertTrue(any(f.get("type") == "sync_now" for f in ws_frames))

        jobs_after = store.get_config(did)["jobs"]
        self.assertEqual(jobs_after[0]["last_result"], "suppressed (quiet hours)")
        self.assertIn("speaker muted: quiet hours", jobs_after[1]["last_result"])
        self.assertIn("speaker muted: quiet hours", jobs_after[2]["last_result"])
        self.assertEqual(jobs_after[3]["last_result"], "suppressed (quiet hours)")

        # Outside quiet hours (10:00 MYT), normal delivery resumes including tts_say/cron_fire
        fake_ws.send_text.reset_mock()
        fake_gw.send_text.reset_mock()
        with store._lock:
            cfg = store._load_unlocked(did)
            for j in cfg["jobs"]:
                j["next_run"] = now_day - 5
            store._save_unlocked(cfg, did)

        with (
            patch.object(cloud_router, "get_gateway", return_value=fake_gw),
            patch.object(cloud_router, "broadcast_config_updated", AsyncMock()),
            patch.dict(cloud_router.registry.connections, {did: fake_ws}, clear=True),
        ):
            fired_day = await cloud_router.run_cron_scheduler_tick(now_epoch=now_day)

        self.assertEqual(fired_day, 4)
        ws_frames_day = [json.loads(call.args[0]) for call in fake_ws.send_text.await_args_list]
        self.assertTrue(any(f.get("type") == "tts_say" for f in ws_frames_day))
        self.assertTrue(any(f.get("type") == "cron_fire" for f in ws_frames_day))

    async def test_heartbeat_suppressed_during_quiet_hours_while_chat_works(self):
        did = "ESP-QH-HB"
        store.update_device_settings(
            name="ESPET",
            timezone_iana="Asia/Kuala_Lumpur",
            sync_interval_s=300,
            quiet_hours_enabled=True,
            quiet_hours_start="23:00",
            quiet_hours_end="07:00",
            quiet_hours_mode="suppress",
            device_id=did,
        )
        ws = MagicMock()
        ws.send_text = AsyncMock()
        hb_body = json.dumps({
            "messages": [
                {"role": "system", "content": "System"},
                {
                    "role": "user",
                    "content": "Read /spiffs/HEARTBEAT.md and follow any instructions or tasks listed there. If nothing needs attention, reply with just: HEARTBEAT_OK",
                },
            ]
        })
        chat_body = json.dumps({
            "messages": [
                {"role": "system", "content": "System"},
                {"role": "user", "content": "What time is it?"},
            ]
        })
        fake_http_resp = MagicMock(
            status_code=200,
            text=json.dumps({
                "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "It is 1 AM."}}]
            }),
        )
        mock_post = AsyncMock(return_value=fake_http_resp)

        with (
            patch.object(cloud_router.gateway_settings, "llm_config", return_value={"api_key": "k", "base_url": "https://llm.test/v1", "model": "m"}),
            patch("api.cloud_router.is_quiet_hours_active", return_value=True),
            patch("httpx.AsyncClient.post", mock_post),
        ):
            await cloud_router._llm_relay(ws, "req-hb", hb_body, device_id=did)
            mock_post.assert_not_awaited()
            hb_frame = json.loads(ws.send_text.await_args.args[0])
            self.assertTrue(hb_frame["ok"])
            self.assertEqual(json.loads(hb_frame["body"])["choices"][0]["message"]["content"], "HEARTBEAT_OK")

            ws.send_text.reset_mock()
            await cloud_router._llm_relay(ws, "req-chat", chat_body, device_id=did)
            mock_post.assert_awaited_once()
            chat_frame = json.loads(ws.send_text.await_args.args[0])
            self.assertEqual(json.loads(chat_frame["body"])["choices"][0]["message"]["content"], "It is 1 AM.")

    async def test_proactive_vision_owner_welcome_and_stranger_alert_quiet_hours(self):
        did = "ESP-QH-CAM"
        now_quiet = _kl_epoch(2026, 12, 8, 1, 0)
        store.update_device_settings(
            name="ESPET",
            timezone_iana="Asia/Kuala_Lumpur",
            sync_interval_s=300,
            quiet_hours_enabled=True,
            quiet_hours_start="23:00",
            quiet_hours_end="07:00",
            quiet_hours_mode="suppress",
            device_id=did,
        )
        state = cam_proc.CameraStreamState(did)
        state.owner_face_enrolled = True
        state._owner_confirm_count = 3
        state._owner_return_pending = True
        state.latest_detections = [{"label": "Unknown Face", "confidence": 0.9}]

        welcome_cb = AsyncMock(return_value=True)
        stranger_cb = AsyncMock(return_value=True)

        with (
            patch.object(cam_proc, "_owner_welcome_callback", welcome_cb),
            patch.object(cam_proc, "_stranger_alert_callback", stranger_cb),
            patch("services.camera_processor.settings.camera_owner_welcome_enabled", True),
            patch("services.camera_processor.time.time", return_value=float(now_quiet)),
        ):
            # Suppress mode: both owner welcome and stranger alert suppressed
            await state._maybe_trigger_owner_welcome(float(now_quiet), {"confirm_count": 2, "cooldown_s": 0})
            welcome_cb.assert_not_awaited()
            await state._maybe_trigger_stranger_alert(float(now_quiet), b"jpg", {"stranger_alert": True, "stranger_confirm_count": 1, "stranger_cooldown_s": 120})
            stranger_cb.assert_not_awaited()

            st_snap = state.status()
            self.assertFalse(st_snap["welcome_ready"])
            self.assertTrue(st_snap["quiet_hours_active"])

            # Silent mode: owner welcome still suppressed, stranger alert callback fires,
            # and _handle_stranger_alert delivers Telegram without TTS alarm
            store.update_device_settings(
                name="ESPET",
                timezone_iana="Asia/Kuala_Lumpur",
                sync_interval_s=300,
                quiet_hours_mode="silent",
                device_id=did,
            )
            await state._maybe_trigger_owner_welcome(float(now_quiet), {"confirm_count": 2, "cooldown_s": 0})
            welcome_cb.assert_not_awaited()
            await state._maybe_trigger_stranger_alert(float(now_quiet), b"jpg", {"stranger_alert": True, "stranger_confirm_count": 1, "stranger_cooldown_s": 120})
            stranger_cb.assert_awaited_once()

        with (
            patch("api.camera_router._publish_snap_to_telegram", AsyncMock(return_value=True)) as tg_mock,
            patch("api.camera_router._send_tts_say", AsyncMock(return_value=True)) as tts_mock,
            patch("services.quiet_hours.time.time", return_value=float(now_quiet)),
        ):
            res_silent = await camera_router._handle_stranger_alert(did, b"jpg", 1)
            self.assertTrue(res_silent)
            tg_mock.assert_awaited_once()
            tts_mock.assert_not_awaited()

            store.update_device_settings(
                name="ESPET",
                timezone_iana="Asia/Kuala_Lumpur",
                sync_interval_s=300,
                quiet_hours_mode="suppress",
                device_id=did,
            )
            tg_mock.reset_mock()
            res_suppress = await camera_router._handle_stranger_alert(did, b"jpg", 1)
            self.assertFalse(res_suppress)
            tg_mock.assert_not_awaited()
            tts_mock.assert_not_awaited()

    async def test_active_voice_turn_mutes_stranger_alert_and_welcome_tts(self):
        did = "ESP-VOICEBUSY"
        store.update_device_settings(
            name="ESPET",
            timezone_iana="Asia/Kuala_Lumpur",
            sync_interval_s=300,
            quiet_hours_enabled=False,
            device_id=did,
        )
        with (
            patch("api.camera_router._publish_snap_to_telegram", AsyncMock(return_value=True)) as tg_mock,
            patch("api.camera_router._send_tts_say", AsyncMock(return_value=True)) as tts_mock,
            patch.dict(cloud_router._active_llm_relays, {did: 1}),
        ):
            res_stranger = await camera_router._handle_stranger_alert(did, b"jpg", 1)
            self.assertTrue(res_stranger)
            tg_mock.assert_awaited_once()
            tts_mock.assert_not_awaited()

            res_welcome = await camera_router._send_owner_welcome(did, "Welcome back!")
            self.assertFalse(res_welcome)
            tts_mock.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
