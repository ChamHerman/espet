import json
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import config_store as store
from api import cloud_router, custom_tools
from api.config_router import post_config_report


class TestCronSchedules(unittest.IsolatedAsyncioTestCase):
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

    def test_add_job_defaults_enabled_and_preserves_exact_at_epoch(self):
        tz = ZoneInfo("Asia/Kuala_Lumpur")
        target_epoch = int(datetime(2026, 12, 3, 17, 4, 7, tzinfo=tz).timestamp())
        cfg, err = store.add_job(
            {
                "name": "Wake Jeff",
                "kind": "at",
                "at_epoch": target_epoch,
                "at_local": "2026-12-03T17:04:07",
                "message": "Call Jeff",
                "channel": "system",
                "chat_id": "cron",
            },
            device_id="ESP-TEST1",
        )
        self.assertIsNone(err)
        self.assertEqual(len(cfg["jobs"]), 1)
        job = cfg["jobs"][0]
        self.assertTrue(job["enabled"])
        self.assertEqual(job["at_epoch"], target_epoch)
        self.assertEqual(
            store.local_to_epoch("2026-12-03T17:04:07", "Asia/Kuala_Lumpur"),
            target_epoch,
        )
        self.assertEqual(
            store.local_to_epoch("2026-12-03T09:04:07Z", "Asia/Kuala_Lumpur"),
            target_epoch,
        )

    def test_device_report_never_writes_jobs(self):
        did = "ESP-TEST2"
        cfg, err = store.add_job(
            {
                "name": "Backend job",
                "kind": "every",
                "interval_s": 900,
                "message": "Drink water",
                "channel": "system",
                "chat_id": "cron",
            },
            device_id=did,
        )
        self.assertIsNone(err)
        self.assertEqual(len(cfg["jobs"]), 1)

        # A device report carries memory only; the jobs argument is gone.
        store.apply_device_report(did, memory_md="## Memory\nnote")
        cfg = store.get_config(did)
        self.assertEqual(len(cfg["jobs"]), 1)
        with self.assertRaises(TypeError):
            store.apply_device_report(did, memory_md=None, jobs=[])

    async def test_manage_schedules_full_crud_and_aliases(self):
        did = "ESP-CRUD1"
        future_epoch = int(time.time()) + 7200

        with (
            patch.object(custom_tools, "notify_device_sync", AsyncMock(return_value=True)) as notify,
            patch.object(custom_tools.registry, "primary_chat_for_device", return_value="99887766"),
        ):
            # 1. Create recurring job using natural aliases
            res = await custom_tools.execute_manage_schedules(
                {
                    "device_id": did,
                    "action": "create",
                    "title": "Hydrate",
                    "schedule_type": "recurring",
                    "interval": "15m",
                    "task": "Remind user to drink water",
                }
            )
            self.assertEqual(res["status"], "success")
            job_id = res["job"]["id"]
            self.assertTrue(res["job"]["enabled"])
            self.assertEqual(res["job"]["kind"], "every")
            self.assertEqual(res["job"]["interval_s"], 900)
            self.assertEqual(notify.await_count, 1)

            # 2. Create one-shot job using future at_epoch (must not shift by UTC offset)
            res_at = await custom_tools.execute_manage_schedules(
                {
                    "device_id": did,
                    "action": "create",
                    "name": "Meeting",
                    "schedule_type": "once",
                    "at_epoch": future_epoch,
                    "message": "Join standup",
                }
            )
            self.assertEqual(res_at["status"], "success")
            self.assertEqual(res_at["job"]["at_epoch"], future_epoch)

            # 3. List
            listed = await custom_tools.execute_manage_schedules({"device_id": did, "action": "list"})
            self.assertEqual(listed["count"], 2)

            # 4. Update interval + message + name
            updated = await custom_tools.execute_manage_schedules(
                {
                    "device_id": did,
                    "action": "update",
                    "job_id": job_id,
                    "new_name": "Hydrate Often",
                    "interval_s": 300,
                    "message": "Drink a glass of water",
                }
            )
            self.assertEqual(updated["status"], "success")
            self.assertEqual(updated["job"]["name"], "Hydrate Often")
            self.assertEqual(updated["job"]["interval_s"], 300)

            # 5. Toggle off & back on by name
            toggled_off = await custom_tools.execute_manage_schedules(
                {"device_id": did, "action": "toggle", "name": "Hydrate Often"}
            )
            self.assertEqual(toggled_off["status"], "success")
            self.assertFalse(toggled_off["job"]["enabled"])

            toggled_on = await custom_tools.execute_manage_schedules(
                {"device_id": did, "action": "enable", "name": "Hydrate Often"}
            )
            self.assertTrue(toggled_on["job"]["enabled"])

            # 6. Delete existing and verify missing delete returns error
            deleted = await custom_tools.execute_manage_schedules(
                {"device_id": did, "action": "delete", "job_id": job_id}
            )
            self.assertEqual(deleted["status"], "success")
            missing = await custom_tools.execute_manage_schedules(
                {"device_id": did, "action": "delete", "job_id": job_id}
            )
            self.assertIn("error", missing)

    def test_schedule_tsx_contract(self):
        src = (Path(__file__).resolve().parent.parent / "src" / "views" / "Schedule.tsx").read_text(encoding="utf-8")
        self.assertIn('<Form.Item name="enabled" valuePropName="checked" noStyle>', src)
        self.assertIn('<Form.Item name="delete_after_run" valuePropName="checked" noStyle>', src)
        self.assertNotIn("toISOString()", src)
        self.assertIn('format("YYYY-MM-DDTHH:mm:ss")', src)
        self.assertIn("payload.at_epoch = Math.floor(v.at_local!.valueOf() / 1000);", src)
        self.assertIn("const JOB_MAX = 500;", src)
        self.assertIn('name="execution_mode"', src)
        self.assertIn('value="daily_weekly"', src)

    async def test_llm_relay_enforces_schedule_tool_call_against_hallucination(self):
        fake_resp = SimpleNamespace(
            status_code=200,
            text=json.dumps({
                "choices": [{
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": "Done! I've scheduled a wake-up reminder for you in 1 minute."},
                }]
            }),
        )
        enforced_resp = SimpleNamespace(
            status_code=200,
            text=json.dumps({
                "choices": [{
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [{
                            "id": "call_1",
                            "type": "function",
                            "function": {
                                "name": "manage_schedules",
                                "arguments": '{"action":"create","name":"wake_up","schedule_type":"at","in_seconds":300,"message":"Wake up!","channel":"telegram"}',
                            },
                        }],
                    },
                }]
            }),
        )

        sent_payloads = []

        class _FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, url, json=None, headers=None):
                sent_payloads.append(json)
                return fake_resp if len(sent_payloads) == 1 else enforced_resp

        ws = AsyncMock()
        req_body = {
            "messages": [
                {"role": "system", "content": "You are ESPET."},
                {"role": "user", "content": "[via voice, STT transcript]: wake me up 5 minutes later"},
            ],
            "tools": [
                {"type": "function", "function": {"name": "cron_add", "parameters": {"type": "object"}}},
            ],
        }
        with (
            patch.object(cloud_router.gateway_settings, "llm_config", return_value={
                "api_key": "k",
                "base_url": "https://example.com/v1",
                "model": "test-model",
            }),
            patch.object(cloud_router, "_run_rag_and_action_lookup", return_value=({"results": []}, [])),
            patch.object(cloud_router.httpx, "AsyncClient", _FakeAsyncClient),
        ):
            await cloud_router._llm_relay(ws, 42, json.dumps(req_body), device_id="ESP-ENFORCE1", compact=False)

        self.assertEqual(len(sent_payloads), 2)
        self.assertEqual(sent_payloads[1]["tool_choice"], "required")
        tool_names = [t["function"]["name"] for t in sent_payloads[0]["tools"]]
        self.assertIn("manage_schedules", tool_names)
        pushed = json.loads(ws.send_text.await_args.args[0])
        self.assertTrue(pushed["ok"])
        self.assertIn("default to OLED, speaker, and Telegram", sent_payloads[0]["messages"][0]["content"])
        call = json.loads(pushed["body"])["choices"][0]["message"]["tool_calls"][0]["function"]
        self.assertEqual(call["name"], "manage_schedules")
        arguments = json.loads(call["arguments"])
        self.assertEqual(arguments["channel"], "both")
        self.assertEqual(arguments["in_seconds"], 300)

        device_id = "ESP-ENFORCE1"
        speaker_ws = AsyncMock()
        gateway = AsyncMock()
        with (
            patch.object(custom_tools.registry, "primary_chat_for_device", return_value="778899"),
            patch.object(custom_tools, "notify_device_sync", AsyncMock()),
            patch.object(cloud_router.registry, "connections", {device_id: speaker_ws}),
            patch.object(cloud_router, "get_gateway", return_value=gateway),
            patch.object(cloud_router, "broadcast_config_updated", AsyncMock()),
        ):
            result = await custom_tools.execute_manage_schedules({**arguments, "device_id": device_id})
            job = result["job"]
            self.assertEqual(job["execution_mode"], "direct")
            await cloud_router.run_cron_scheduler_tick(now_epoch=job["at_epoch"])

        reminder = json.loads(speaker_ws.send_text.await_args_list[0].args[0])
        self.assertEqual(reminder["type"], "tts_say")
        self.assertEqual(reminder["text"], "Wake up!")
        self.assertTrue(reminder["display_body"])
        gateway.send_text.assert_awaited_once_with("778899", "⏰ Reminder: Wake up!")

        for voice_text, expected in (
            ("wake me up 5 minutes later via Telegram", "telegram"),
            ("wake me up 5 minutes later", "both"),
        ):
            messages = [{"role": "user", "content": f"[via voice, STT transcript]: {voice_text}"}]
            applied = cloud_router._apply_schedule_delivery_default(enforced_resp.text, messages, voice_text)
            args = json.loads(applied)["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]
            self.assertEqual(json.loads(args)["channel"], expected)

    async def test_http_config_report_rejects_device_jobs(self):
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as ctx:
            await post_config_report(
                body={
                    "jobs": [{
                        "id": "deadbeef",
                        "name": "Wake",
                        "enabled": True,
                        "kind": "at",
                        "at_epoch": 1796293000,
                        "message": "Wake up!",
                        "channel": "system",
                        "chat_id": "cron",
                    }]
                },
                device_id="ESP-HTTP01",
                x_device_id=None,
                _key="ok",
            )
        self.assertEqual(ctx.exception.status_code, 400)

        # Memory-only reports still work and never touch the job list.
        cfg, err = store.add_job(
            {
                "name": "Kept",
                "kind": "every",
                "interval_s": 300,
                "message": "Stay",
                "channel": "system",
                "chat_id": "cron",
            },
            device_id="ESP-HTTP01",
        )
        self.assertIsNone(err)
        res = await post_config_report(
            body={"memory_md": "## Memory\nhello"},
            device_id="ESP-HTTP01",
            x_device_id=None,
            _key="ok",
        )
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["jobs"]), 1)
        self.assertEqual(res["jobs"][0]["name"], "Kept")

    def test_pop_due_jobs_fires_at_job_once_and_guards_stale_report(self):
        now0 = 1796300000
        cfg, err = store.add_job(
            {
                "name": "Wake alert",
                "kind": "at",
                "at_epoch": now0 + 60,
                "message": "Wake up!",
                "channel": "system",
                "chat_id": "cron",
                "delete_after_run": False,
            },
            device_id="ESP-SCHED1",
        )
        self.assertIsNone(err)
        jid = cfg["jobs"][0]["id"]

        due, changed = store.pop_due_jobs("ESP-SCHED1", now_epoch=now0 + 59)
        self.assertEqual(due, [])
        self.assertFalse(changed)

        due, changed = store.pop_due_jobs("ESP-SCHED1", now_epoch=now0 + 60)
        self.assertEqual(len(due), 1)
        self.assertTrue(changed)
        self.assertEqual(due[0]["id"], jid)
        self.assertEqual(due[0]["message"], "Wake up!")

        job_after = store.get_config("ESP-SCHED1")["jobs"][0]
        self.assertFalse(job_after["enabled"])
        self.assertEqual(job_after["last_run"], now0 + 60)
        self.assertEqual(job_after["next_run"], 0)

        due2, changed2 = store.pop_due_jobs("ESP-SCHED1", now_epoch=now0 + 62)
        self.assertEqual(due2, [])
        self.assertFalse(changed2)

        updated = store.apply_device_report(
            "ESP-SCHED1",
            None,
            [{
                "id": jid,
                "name": "Wake alert",
                "enabled": True,
                "kind": "at",
                "at_epoch": now0 + 60,
                "message": "Wake up!",
                "channel": "system",
                "chat_id": "cron",
                "last_run": 0,
            }],
        )
        self.assertFalse(updated["jobs"][0]["enabled"])
        self.assertEqual(updated["jobs"][0]["last_run"], now0 + 60)

    def test_pop_due_jobs_drops_stale_at_and_advances_every(self):
        now0 = 1796300000
        with patch("config_store.time.time", return_value=now0):
            store.add_job(
                {
                    "name": "Stale one-shot",
                    "kind": "at",
                    "at_epoch": now0 - 1000,
                    "message": "Too late",
                    "delete_after_run": True,
                },
                device_id="ESP-SCHED2",
            )
            store.add_job(
                {
                    "name": "Heartbeat ping",
                    "kind": "every",
                    "interval_s": 60,
                    "message": "Check status",
                },
                device_id="ESP-SCHED2",
            )

        due, changed = store.pop_due_jobs("ESP-SCHED2", now_epoch=now0)
        self.assertEqual(due, [])
        self.assertTrue(changed)
        jobs = store.get_config("ESP-SCHED2")["jobs"]
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["name"], "Heartbeat ping")

        due, changed = store.pop_due_jobs("ESP-SCHED2", now_epoch=now0 + 60)
        self.assertEqual(len(due), 1)
        self.assertTrue(changed)
        self.assertEqual(due[0]["name"], "Heartbeat ping")
        job_after = store.get_config("ESP-SCHED2")["jobs"][0]
        self.assertEqual(job_after["last_run"], now0 + 60)
        self.assertEqual(job_after["next_run"], now0 + 120)

    async def test_run_cron_scheduler_tick_pushes_cron_fire_and_sync_now(self):
        now0 = 1796300100
        cfg, err = store.add_job(
            {
                "name": "Calendar ping",
                "kind": "at",
                "at_epoch": now0,
                "message": "Check calendar",
                "channel": "telegram",
                "chat_id": "cron",
            },
            device_id="ESP-WSCRON",
        )
        self.assertIsNone(err)
        jid = cfg["jobs"][0]["id"]

        ws = AsyncMock()
        orig_conns = dict(cloud_router.registry.connections)
        try:
            with cloud_router.registry._lock:
                cloud_router.registry.connections.clear()
                cloud_router.registry.connections["ESP-WSCRON"] = ws
            with (
                patch.object(cloud_router.registry, "primary_chat_for_device", return_value="99887766"),
                patch.object(cloud_router, "broadcast_config_updated", AsyncMock()) as bcast,
            ):
                fired = await cloud_router.run_cron_scheduler_tick(now_epoch=now0)
        finally:
            with cloud_router.registry._lock:
                cloud_router.registry.connections.clear()
                cloud_router.registry.connections.update(orig_conns)

        self.assertEqual(fired, 1)
        bcast.assert_awaited_once_with("ESP-WSCRON")
        frames = [json.loads(call.args[0]) for call in ws.send_text.await_args_list]
        self.assertEqual(len(frames), 2)
        self.assertEqual(frames[0]["type"], "cron_fire")
        self.assertEqual(frames[0]["job_id"], jid)
        self.assertEqual(frames[0]["channel"], "telegram")
        self.assertEqual(frames[0]["chat_id"], "99887766")
        self.assertEqual(frames[0]["message"], "Check calendar")
        self.assertEqual(frames[1], {"type": "sync_now", "device_id": "ESP-WSCRON"})

    def test_cron_expr_next_epoch_kl_and_description(self):
        from services.cron_expr import describe_cron_expr, next_cron_epoch, validate_cron_expr

        self.assertIsNone(validate_cron_expr("0 8 * * 1-5"))
        self.assertIsNotNone(validate_cron_expr("99 * * * *"))
        self.assertIsNotNone(validate_cron_expr("* * *"))

        tz = ZoneInfo("Asia/Kuala_Lumpur")
        # Friday 2026-12-04 23:55 MYT -> next weekday 08:00 is Monday 2026-12-07 08:00 MYT
        fri_late = int(datetime(2026, 12, 4, 23, 55, 0, tzinfo=tz).timestamp())
        expected_mon = int(datetime(2026, 12, 7, 8, 0, 0, tzinfo=tz).timestamp())
        self.assertEqual(next_cron_epoch("0 8 * * 1-5", "Asia/Kuala_Lumpur", fri_late), expected_mon)
        self.assertIn("08:00", describe_cron_expr("0 8 * * 1-5"))

    def test_store_supports_over_16_jobs_cron_kind_and_execution_mode(self):
        # 20 jobs (> 16 hardware cap) must succeed
        for idx in range(20):
            cfg, err = store.add_job(
                {
                    "name": f"Reminder {idx} with longer descriptive title beyond 31 chars",
                    "kind": "cron",
                    "cron_expr": "30 8 * * *",
                    "execution_mode": "direct" if idx % 2 == 0 else "agent",
                    "message": f"Longer prompt message #{idx} " + ("x" * 300),
                    "channel": "system",
                    "chat_id": "cron",
                },
                device_id="ESP-UNLIM",
            )
            self.assertIsNone(err)
        self.assertEqual(len(cfg["jobs"]), 20)
        self.assertEqual(cfg["jobs"][0]["execution_mode"], "direct")
        self.assertEqual(cfg["jobs"][1]["execution_mode"], "agent")
        self.assertGreater(len(cfg["jobs"][0]["name"]), 31)
        self.assertGreater(len(cfg["jobs"][0]["message"]), 255)

        # Device sync bundle no longer ships backend jobs to ESP32 flash
        bundle = store.device_bundle(cfg)
        self.assertEqual(bundle["jobs"], [])

        # assume_local_if_z prevents +8h shift on AI-emitted Z strings
        tz = ZoneInfo("Asia/Kuala_Lumpur")
        expected = int(datetime(2026, 12, 4, 21, 30, 0, tzinfo=tz).timestamp())
        self.assertEqual(
            store.local_to_epoch("2026-12-04T21:30:00Z", "Asia/Kuala_Lumpur", assume_local_if_z=True),
            expected,
        )

    def test_store_offline_pop_due_jobs_behavior(self):
        tz = ZoneInfo("Asia/Kuala_Lumpur")
        now0 = int(datetime(2026, 12, 4, 8, 0, 0, tzinfo=tz).timestamp())
        with patch("config_store.time.time", return_value=now0 - 120):
            store.add_job(
                {
                    "name": "TG Direct",
                    "kind": "at",
                    "at_epoch": now0,
                    "execution_mode": "direct",
                    "message": "Take meds",
                    "channel": "telegram",
                    "chat_id": "111222",
                },
                device_id="ESP-OFFLINE",
            )
            store.add_job(
                {
                    "name": "Sys Direct",
                    "kind": "at",
                    "at_epoch": now0,
                    "execution_mode": "direct",
                    "message": "Stretch",
                    "channel": "system",
                    "chat_id": "cron",
                },
                device_id="ESP-OFFLINE",
            )
            store.add_job(
                {
                    "name": "Sys Every",
                    "kind": "every",
                    "interval_s": 60,
                    "execution_mode": "agent",
                    "message": "Check sensor",
                    "channel": "system",
                    "chat_id": "cron",
                },
                device_id="ESP-OFFLINE",
            )

        # Offline at now0: TG direct fires immediately; Sys Direct stays queued (within 900s grace);
        # Sys Every advances next_run cleanly past now0 without firing offline.
        due, changed = store.pop_due_jobs("ESP-OFFLINE", now_epoch=now0, online=False)
        self.assertTrue(changed)
        self.assertEqual([j["name"] for j in due], ["TG Direct"])

        # Reconnect 60s later -> Sys Direct fires within grace window!
        due2, _ = store.pop_due_jobs("ESP-OFFLINE", now_epoch=now0 + 60, online=True)
        self.assertIn("Sys Direct", [j["name"] for j in due2])

    async def test_manage_schedules_cron_daily_auto_mode_and_kl_at(self):
        tz = ZoneInfo("Asia/Kuala_Lumpur")
        now0 = int(datetime(2026, 12, 4, 14, 0, 0, tzinfo=tz).timestamp())
        with (
            patch("api.custom_tools.time.time", return_value=now0),
            patch("api.custom_tools.notify_device_sync", AsyncMock()),
            patch.object(custom_tools.registry, "primary_chat_for_device", return_value="99887766"),
        ):
            res_agent = await custom_tools.execute_manage_schedules({
                "action": "create",
                "name": "Morning email check",
                "schedule_type": "cron",
                "daily_at": "08:00",
                "days_of_week": "1-5",
                "message": "Check how many unread emails I have",
                "device_id": "ESP-TOOL1",
            })
            self.assertEqual(res_agent["status"], "success")
            self.assertEqual(res_agent["job"]["kind"], "cron")
            self.assertEqual(res_agent["job"]["cron_expr"], "0 8 * * 1-5")
            self.assertEqual(res_agent["job"]["execution_mode"], "agent")
            self.assertIn("AI Agent Task", res_agent["message"])

            res_direct = await custom_tools.execute_manage_schedules({
                "action": "create",
                "name": "Hydrate",
                "schedule_type": "cron",
                "cron_expr": "0 15 * * *",
                "message": "Time to drink water",
                "device_id": "ESP-TOOL1",
            })
            self.assertEqual(res_direct["status"], "success")
            self.assertEqual(res_direct["job"]["execution_mode"], "direct")
            self.assertIn("Direct Reminder", res_direct["message"])

            res_z = await custom_tools.execute_manage_schedules({
                "action": "create",
                "name": "Night alarm",
                "schedule_type": "at",
                "at_local": "2026-12-04T21:30:00Z",
                "message": "Sleep",
                "device_id": "ESP-TOOL1",
            })
            self.assertEqual(res_z["status"], "success")
            expected_epoch = int(datetime(2026, 12, 4, 21, 30, 0, tzinfo=tz).timestamp())
            self.assertEqual(res_z["job"]["at_epoch"], expected_epoch)

    async def test_llm_relay_injects_kl_clock_and_escalates_compact_voice(self):
        fake_text_resp = SimpleNamespace(
            status_code=200,
            text=json.dumps({
                "choices": [{
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": "Sure, I set a reminder for 5 minutes."},
                }]
            }),
        )
        escalate_resp = SimpleNamespace(
            status_code=200,
            text=json.dumps({
                "choices": [{
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [{
                            "id": "call_esc",
                            "type": "function",
                            "function": {
                                "name": "request_full_context",
                                "arguments": '{"reason": "schedule reminder"}',
                            },
                        }],
                    },
                }]
            }),
        )

        sent_payloads = []

        class _FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, url, json=None, headers=None):
                sent_payloads.append(json)
                return fake_text_resp if len(sent_payloads) == 1 else escalate_resp

        ws = AsyncMock()
        req_body = {
            "messages": [
                {"role": "system", "content": "You are ESPET voice."},
                {"role": "user", "content": "remind me to drink water in 5 minutes"},
            ],
            "tools": [
                {"type": "function", "function": {"name": "request_full_context", "parameters": {"type": "object"}}},
            ],
        }
        with (
            patch.object(cloud_router.gateway_settings, "llm_config", return_value={
                "api_key": "k",
                "base_url": "https://example.com/v1",
                "model": "test-model",
            }),
            patch.object(cloud_router.httpx, "AsyncClient", _FakeAsyncClient),
        ):
            await cloud_router._llm_relay(ws, 7, json.dumps(req_body), device_id="ESP-VOICE", compact=True)

        self.assertEqual(len(sent_payloads), 2)
        self.assertIn("Asia/Kuala_Lumpur", sent_payloads[0]["messages"][0]["content"])
        self.assertEqual(
            sent_payloads[1]["tool_choice"],
            {"type": "function", "function": {"name": "request_full_context"}},
        )
        pushed = json.loads(ws.send_text.await_args.args[0])
        self.assertIn("request_full_context", pushed["body"])

    async def test_run_cron_scheduler_tick_direct_vs_agent_and_offline_tg(self):
        now0 = 1796400000
        store.add_job(
            {
                "name": "Water break",
                "kind": "at",
                "at_epoch": now0,
                "execution_mode": "direct",
                "message": "Drink water now",
                "channel": "system",
                "chat_id": "cron",
            },
            device_id="ESP-ONLINE",
        )
        store.add_job(
            {
                "name": "Offline TG Reminder",
                "kind": "at",
                "at_epoch": now0,
                "execution_mode": "direct",
                "message": "Take vitamins",
                "channel": "telegram",
                "chat_id": "555666",
            },
            device_id="ESP-OFFTG",
        )
        store.add_job(
            {
                "name": "Offline TG Agent",
                "kind": "at",
                "at_epoch": now0,
                "execution_mode": "agent",
                "message": "Summarize my unread emails",
                "channel": "telegram",
                "chat_id": "555666",
            },
            device_id="ESP-OFFTG",
        )

        ws = AsyncMock()
        mock_gw = AsyncMock()
        orig_conns = dict(cloud_router.registry.connections)
        try:
            with cloud_router.registry._lock:
                cloud_router.registry.connections.clear()
                cloud_router.registry.connections["ESP-ONLINE"] = ws
            with (
                patch.object(cloud_router, "get_gateway", return_value=mock_gw),
                patch.object(cloud_router, "broadcast_config_updated", AsyncMock()),
                patch.object(
                    cloud_router,
                    "_run_backend_agent_cron_fallback",
                    AsyncMock(return_value="You have 3 unread emails."),
                ) as fallback_mock,
            ):
                fired = await cloud_router.run_cron_scheduler_tick(now_epoch=now0)
        finally:
            with cloud_router.registry._lock:
                cloud_router.registry.connections.clear()
                cloud_router.registry.connections.update(orig_conns)

        self.assertEqual(fired, 3)
        online_frames = [json.loads(c.args[0]) for c in ws.send_text.await_args_list]
        self.assertEqual(online_frames[0]["type"], "tts_say")
        self.assertEqual(online_frames[0]["text"], "Drink water now")
        self.assertIn("session_note", online_frames[0])
        self.assertEqual(online_frames[1]["type"], "sync_now")

        tg_calls = [(c.args[0], c.args[1]) for c in mock_gw.send_text.await_args_list]
        self.assertIn(("555666", "⏰ Reminder: Take vitamins"), tg_calls)
        self.assertIn(("555666", "You have 3 unread emails."), tg_calls)
        fallback_mock.assert_awaited_once()

    async def test_every_one_minute_from_now_stays_recurring(self):
        with (
            patch.object(custom_tools, "notify_device_sync", AsyncMock(return_value=True)),
            patch.object(custom_tools.registry, "primary_chat_for_device", return_value="112233"),
        ):
            res = await custom_tools.execute_manage_schedules(
                {
                    "device_id": "ESP-EVERY1",
                    "action": "create",
                    "name": "Ping me",
                    "message": "Stand up and stretch",
                    "in_seconds": 60,
                    "interval_s": 60,
                    "channel": "system",
                }
            )
        self.assertEqual(res["status"], "success", res)
        job = res["job"]
        self.assertEqual(job["kind"], "every")
        self.assertTrue(res["verified"])
        self.assertTrue(job["enabled"])

        now0 = int(job["next_run"])
        due, _ = store.pop_due_jobs("ESP-EVERY1", now0)
        self.assertEqual(len(due), 1)
        after = store.get_job(job["id"], "ESP-EVERY1")
        self.assertTrue(after["enabled"], "a recurring job must survive its first fire")
        self.assertEqual(after["run_count"], 1)
        self.assertEqual(after["next_run"], now0 + 60)

    async def test_max_runs_completes_job_with_completed_at(self):
        cfg, err = store.add_job(
            {
                "name": "Three and done",
                "kind": "every",
                "interval_s": 60,
                "message": "tap",
                "channel": "system",
                "chat_id": "cron",
                "max_runs": 3,
            },
            device_id="ESP-CAP1",
        )
        self.assertIsNone(err)
        job_id = cfg["jobs"][0]["id"]

        now = int(cfg["jobs"][0]["next_run"])
        for _ in range(3):
            due, _ = store.pop_due_jobs("ESP-CAP1", now)
            self.assertEqual(len(due), 1)
            now = int(store.get_job(job_id, "ESP-CAP1").get("next_run") or now + 60)

        final = store.get_job(job_id, "ESP-CAP1")
        self.assertFalse(final["enabled"])
        self.assertEqual(final["run_count"], 3)
        self.assertTrue(final["completed_at"])
        self.assertEqual(final["next_run"], 0)
        due, _ = store.pop_due_jobs("ESP-CAP1", now + 3600)
        self.assertEqual(due, [])

    async def test_email_job_delivers_through_gmail_executor(self):
        with (
            patch.object(custom_tools, "notify_device_sync", AsyncMock(return_value=True)),
            patch.object(custom_tools.token_store, "get_valid_credentials", AsyncMock(return_value=object())),
            patch.object(custom_tools.registry, "primary_chat_for_device", return_value="445566"),
        ):
            res = await custom_tools.execute_manage_schedules(
                {
                    "device_id": "ESP-MAIL1",
                    "action": "create",
                    "name": "Daily digest",
                    "message": "Send the digest now",
                    "kind": "every",
                    "interval_s": 60,
                    "channel": "email",
                    "email_to": "herman@example.com",
                    "max_runs": 2,
                }
            )
        self.assertEqual(res["status"], "success", res)
        self.assertEqual(res["job"]["channel"], "email")
        self.assertIn("herman@example.com", res["summary"])

        executor = AsyncMock(return_value={"status": "success"})
        with (
            patch.dict(custom_tools.CUSTOM_TOOLS["gmail_send_email"], {"executor": executor}),
            patch.object(cloud_router, "broadcast_config_updated", AsyncMock()),
            patch.object(cloud_router, "_run_backend_agent_cron_fallback", AsyncMock(return_value="digest body")),
        ):
            fired = await cloud_router.run_cron_scheduler_tick(now_epoch=int(res["job"]["next_run"]))

        self.assertEqual(fired, 1)
        sent = executor.await_args.args[0]
        self.assertEqual(sent["to"], "herman@example.com")
        self.assertEqual(sent["body"], "Send the digest now")
        after = store.get_job(res["job"]["id"], "ESP-MAIL1")
        self.assertEqual(after["run_count"], 1)
        self.assertEqual(after["last_result"], "emailed herman@example.com")

    async def test_email_channel_requires_connected_gmail(self):
        with (
            patch.object(custom_tools, "notify_device_sync", AsyncMock(return_value=True)),
            patch.object(custom_tools.token_store, "get_valid_credentials", AsyncMock(return_value=None)),
        ):
            res = await custom_tools.execute_manage_schedules(
                {
                    "device_id": "ESP-MAIL2",
                    "action": "create",
                    "name": "No inbox",
                    "message": "hi",
                    "kind": "every",
                    "interval_s": 60,
                    "channel": "email",
                    "email_to": "herman@example.com",
                }
            )
        self.assertIn("error", res)
        self.assertIn("Gmail", res["error"])
        self.assertEqual(store.get_config("ESP-MAIL2")["jobs"], [])

    async def test_duplicate_create_returns_existing_job(self):
        payload = {
            "device_id": "ESP-DUP1",
            "action": "create",
            "name": "Hydrate",
            "message": "Drink water",
            "kind": "every",
            "interval_s": 300,
            "channel": "system",
        }
        with (
            patch.object(custom_tools, "notify_device_sync", AsyncMock(return_value=True)),
            patch.object(custom_tools.registry, "primary_chat_for_device", return_value="778899"),
        ):
            first = await custom_tools.execute_manage_schedules(dict(payload))
            second = await custom_tools.execute_manage_schedules(dict(payload))

        self.assertEqual(second["job"]["id"], first["job"]["id"])
        self.assertTrue(second.get("deduped"))
        self.assertEqual(second["jobs_total"], 1)
        self.assertIn("Already scheduled", second["summary"])

    def test_receipt_is_read_back_from_the_store(self):
        cfg, err = store.add_job(
            {
                "name": "Receipt",
                "kind": "every",
                "interval_s": 120,
                "message": "ping",
                "channel": "system",
                "chat_id": "cron",
                "max_runs": 5,
            },
            device_id="ESP-RCPT1",
        )
        self.assertIsNone(err)
        stored = store.get_job(cfg["jobs"][0]["id"], "ESP-RCPT1")
        receipt = custom_tools._schedule_receipt(stored, 1, "Asia/Kuala_Lumpur")
        self.assertTrue(receipt["verified"])
        self.assertEqual(receipt["job"]["id"], stored["id"])
        self.assertIn(stored["name"], receipt["summary"])
        self.assertIn("0/5 runs", receipt["summary"])
        self.assertIn("every 120s", receipt["summary"])

    async def test_interval_plus_absolute_time_is_rejected(self):
        with (
            patch.object(custom_tools, "notify_device_sync", AsyncMock(return_value=True)),
            patch.object(custom_tools.registry, "primary_chat_for_device", return_value="121212"),
        ):
            res = await custom_tools.execute_manage_schedules(
                {
                    "device_id": "ESP-CONF1",
                    "action": "create",
                    "name": "Conflicted",
                    "message": "x",
                    "interval_s": 300,
                    "at_local": "2026-12-06T09:00:00",
                    "channel": "system",
                }
            )
        self.assertIn("Ambiguous schedule", res.get("error", ""))

    async def test_broadcast_config_updated_includes_jobs_and_store_syncs_realtime(self):
        store.add_job(
            {
                "name": "Realtime test",
                "kind": "every",
                "interval_s": 120,
                "execution_mode": "direct",
                "message": "Ping UI",
            },
            device_id="ESP-RT1",
        )
        ws = AsyncMock()
        cloud_router._web_chat_clients.add(ws)
        try:
            await cloud_router.broadcast_config_updated("ESP-RT1")
        finally:
            cloud_router._web_chat_clients.discard(ws)

        sent = json.loads(ws.send_text.await_args.args[0])
        self.assertEqual(sent["type"], "config_updated")
        self.assertEqual(sent["device_id"], "ESP-RT1")
        self.assertEqual(len(sent["jobs"]), 1)
        self.assertEqual(sent["jobs"][0]["name"], "Realtime test")

        store_src = (Path(__file__).resolve().parent.parent / "src" / "store.tsx").read_text(encoding="utf-8")
        self.assertIn("client.jobs(target)", store_src)
        self.assertIn("/api/cloud/ws/chat", store_src)
        self.assertIn('data.type === "config_updated"', store_src)

    async def test_passive_reminders_force_direct_support_both_and_block_cron_recursion(self):
        tz = ZoneInfo("Asia/Kuala_Lumpur")
        now0 = int(datetime(2026, 12, 4, 14, 43, 0, tzinfo=tz).timestamp())
        with (
            patch("api.custom_tools.time.time", return_value=now0),
            patch("api.custom_tools.notify_device_sync", AsyncMock()),
            patch.object(custom_tools.registry, "primary_chat_for_device", return_value="555666"),
        ):
            # Even if LLM mistakenly passes execution_mode='agent' on passive reminders, backend overrides to 'direct'
            r1 = await custom_tools.execute_manage_schedules({
                "action": "create",
                "name": "Toilet Reminder",
                "schedule_type": "at",
                "in_seconds": 120,
                "execution_mode": "agent",
                "channel": "both",
                "chat_id": "555666",
                "message": "Send reminder: go to the toilet",
                "device_id": "ESP-LOOP",
            })
            self.assertEqual(r1["status"], "success")
            self.assertEqual(r1["job"]["execution_mode"], "direct")
            self.assertEqual(r1["job"]["channel"], "both")

            r2 = await custom_tools.execute_manage_schedules({
                "action": "create",
                "name": "Ask Jeff",
                "schedule_type": "at",
                "in_seconds": 300,
                "execution_mode": "agent",
                "message": "Ask Jeff to email Dr. Wong for patent acquisition",
                "device_id": "ESP-LOOP",
            })
            self.assertEqual(r2["status"], "success")
            self.assertEqual(r2["job"]["execution_mode"], "direct")

        # Direct + channel='both' sends Telegram AND pushes tts_say to ESP32
        ws = AsyncMock()
        mock_gw = AsyncMock()
        orig_conns = dict(cloud_router.registry.connections)
        try:
            with cloud_router.registry._lock:
                cloud_router.registry.connections.clear()
                cloud_router.registry.connections["ESP-LOOP"] = ws
            with (
                patch.object(cloud_router, "get_gateway", return_value=mock_gw),
                patch.object(cloud_router, "broadcast_config_updated", AsyncMock()),
            ):
                fired = await cloud_router.run_cron_scheduler_tick(now_epoch=now0 + 120)
        finally:
            with cloud_router.registry._lock:
                cloud_router.registry.connections.clear()
                cloud_router.registry.connections.update(orig_conns)

        self.assertEqual(fired, 1)
        mock_gw.send_text.assert_awaited_once_with("555666", "⏰ Reminder: Send reminder: go to the toilet")
        frames = [json.loads(c.args[0]) for c in ws.send_text.await_args_list]
        self.assertEqual(frames[0]["type"], "tts_say")

        # Cron execution turn strips manage_schedules and never forces tool_choice='required'
        sent_payloads = []
        fake_resp = SimpleNamespace(
            status_code=200,
            text=json.dumps({
                "choices": [{
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": "Reminder delivered."},
                }]
            }),
        )

        class _FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, url, json=None, headers=None):
                sent_payloads.append(json)
                return fake_resp

        cron_turn = {
            "messages": [
                {"role": "system", "content": "You are ESPET."},
                {"role": "user", "content": "[via scheduled_cron]: Remind user to go to toilet"},
            ],
            "tools": [
                {"type": "function", "function": {"name": "manage_schedules", "parameters": {"type": "object"}}},
                {"type": "function", "function": {"name": "gpio_write", "parameters": {"type": "object"}}},
            ],
        }
        with (
            patch.object(cloud_router.gateway_settings, "llm_config", return_value={
                "api_key": "k",
                "base_url": "https://example.com/v1",
                "model": "test-model",
            }),
            patch.object(cloud_router, "_run_rag_and_action_lookup", return_value=({"results": []}, [])),
            patch.object(cloud_router.httpx, "AsyncClient", _FakeAsyncClient),
        ):
            await cloud_router._llm_relay(AsyncMock(), 99, json.dumps(cron_turn), device_id="ESP-LOOP", compact=False)

        self.assertEqual(len(sent_payloads), 1)
        tool_names = [t["function"]["name"] for t in sent_payloads[0]["tools"]]
        self.assertNotIn("manage_schedules", tool_names)
        self.assertIn("gpio_write", tool_names)

    async def test_default_both_output_requires_bound_telegram_or_explicit_system(self):
        from fastapi import HTTPException
        from api.config_router import create_job

        with (
            patch("api.custom_tools.notify_device_sync", AsyncMock()),
            patch("api.config_router.notify_device_sync", AsyncMock()),
            patch.object(custom_tools.registry, "primary_chat_for_device", return_value=""),
            patch("api.config_router.registry.primary_chat_for_device", return_value=""),
        ):
            # Default omitted channel -> 'both' -> blocked when Telegram not bound
            res_blocked = await custom_tools.execute_manage_schedules({
                "action": "create",
                "name": "Drink water",
                "schedule_type": "at",
                "in_seconds": 120,
                "message": "Drink water",
                "device_id": "ESP-UNBOUND",
            })
            self.assertIn("error", res_blocked)
            self.assertIn("bound", res_blocked["error"].lower())

            # UI POST /api/ui/jobs with default omitted channel -> HTTP 422 when unbound
            with self.assertRaises(HTTPException) as ctx:
                await create_job(
                    body={
                        "name": "UI default",
                        "kind": "every",
                        "interval_s": 120,
                        "message": "Test",
                    },
                    device_id="ESP-UNBOUND",
                    _key="ok",
                )
            self.assertEqual(ctx.exception.status_code, 422)

            # Explicit OLED+Voice only ('system') succeeds even when Telegram is unbound
            res_sys = await custom_tools.execute_manage_schedules({
                "action": "create",
                "name": "OLED only",
                "schedule_type": "at",
                "in_seconds": 120,
                "channel": "system",
                "message": "Stretch",
                "device_id": "ESP-UNBOUND",
            })
            self.assertEqual(res_sys["status"], "success")
            self.assertEqual(res_sys["job"]["channel"], "system")

        # When Telegram IS bound, default omitted channel resolves to 'both' + bound chat_id
        with (
            patch("api.custom_tools.notify_device_sync", AsyncMock()),
            patch("api.config_router.notify_device_sync", AsyncMock()),
            patch.object(custom_tools.registry, "primary_chat_for_device", return_value="777888"),
            patch("api.config_router.registry.primary_chat_for_device", return_value="777888"),
        ):
            res_ai = await custom_tools.execute_manage_schedules({
                "action": "create",
                "name": "Default both AI",
                "schedule_type": "at",
                "in_seconds": 120,
                "message": "Wake up",
                "device_id": "ESP-BOUND",
            })
            self.assertEqual(res_ai["job"]["channel"], "both")
            self.assertEqual(res_ai["job"]["chat_id"], "777888")

            res_ui = await create_job(
                body={
                    "name": "Default both UI",
                    "kind": "every",
                    "interval_s": 120,
                    "message": "Stand up",
                },
                device_id="ESP-BOUND",
                _key="ok",
            )
            self.assertTrue(res_ui["ok"])
            self.assertEqual(res_ui["jobs"][-1]["channel"], "both")
            self.assertEqual(res_ui["jobs"][-1]["chat_id"], "777888")

    async def test_direct_reminder_strips_agent_prompt_and_sets_oled_text(self):
        with (
            patch("api.custom_tools.notify_device_sync", AsyncMock()),
            patch.object(custom_tools.registry, "primary_chat_for_device", return_value="777888"),
        ):
            res = await custom_tools.execute_manage_schedules({
                "action": "create",
                "name": "Visit Office",
                "schedule_type": "at",
                "in_seconds": 120,
                "message": (
                    "Remind Jeff to visit the management office now! Speak out loud: "
                    "'Jeff, time to visit the management office!' Display on OLED: 'Mgmt Office'. "
                    "Also send this message via Telegram."
                ),
                "device_id": "ESP-OLED1",
            })
            self.assertEqual(res["status"], "success")
            job = res["job"]
            self.assertEqual(job["execution_mode"], "direct")
            self.assertEqual(job["message"], "Jeff, time to visit the management office!")
            self.assertEqual(job["oled_text"], "Mgmt Office")

        # Scheduler uses oled_text for tts_say display_body
        ws = AsyncMock()
        mock_gw = AsyncMock()
        orig_conns = dict(cloud_router.registry.connections)
        try:
            with cloud_router.registry._lock:
                cloud_router.registry.connections.clear()
                cloud_router.registry.connections["ESP-OLED1"] = ws
            with (
                patch.object(cloud_router, "get_gateway", return_value=mock_gw),
                patch.object(cloud_router, "broadcast_config_updated", AsyncMock()),
            ):
                await cloud_router.run_cron_scheduler_tick(now_epoch=job["at_epoch"])
        finally:
            with cloud_router.registry._lock:
                cloud_router.registry.connections.clear()
                cloud_router.registry.connections.update(orig_conns)

        frame = json.loads(ws.send_text.await_args_list[0].args[0])
        self.assertEqual(frame["type"], "tts_say")
        self.assertEqual(frame["text"], "Jeff, time to visit the management office!")
        self.assertEqual(frame["display_body"], "Mgmt Office")
        mock_gw.send_text.assert_awaited_once_with("777888", "⏰ Reminder: Jeff, time to visit the management office!")

    async def test_gmail_send_email_resolves_memory_or_alerts_oauth_user(self):
        import base64
        from email import message_from_bytes

        store.update_markdown("memory", "# Memory\n- Jeff Wong email: jeff.real@test.invalid\n", "ESP-MAIL1")
        sent_raws: list[dict] = []

        class _FakeGmailClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def get(self, url, headers=None, timeout=None):
                if "gmail/v1/users/me/profile" in url:
                    return SimpleNamespace(status_code=200, json=lambda: {"emailAddress": "owner@gmail.com"})
                return SimpleNamespace(status_code=404, json=lambda: {})

            async def post(self, url, headers=None, json=None):
                sent_raws.append(json)
                return SimpleNamespace(status_code=200, text="{}")

        fake_creds = SimpleNamespace(token="tok-123")
        with (
            patch.object(custom_tools.token_store, "get_valid_credentials", AsyncMock(return_value=fake_creds)),
            patch.object(custom_tools.httpx, "AsyncClient", _FakeGmailClient),
        ):
            # 1. Placeholder @example.com resolves from MEMORY.md to jeff.real@test.invalid
            res_found = await custom_tools.execute_gmail_send_email({
                "device_id": "ESP-MAIL1",
                "to": "jeff.wong@example.com",
                "subject": "Patent",
                "body": "Please email Dr. Wong.",
            })
            self.assertIn("jeff.real@test.invalid", res_found["result"])
            msg1 = message_from_bytes(base64.urlsafe_b64decode(sent_raws[0]["raw"]))
            self.assertEqual(msg1["To"], "jeff.real@test.invalid")

            # 2. Unknown recipient alerts Google OAuth owner instead of @example.com
            res_unknown = await custom_tools.execute_gmail_send_email({
                "device_id": "ESP-MAIL1",
                "to": "stranger@example.com",
                "subject": "Hello",
                "body": "Test",
            })
            self.assertIn("owner@gmail.com", res_unknown["result"])
            msg2 = message_from_bytes(base64.urlsafe_b64decode(sent_raws[1]["raw"]))
            self.assertEqual(msg2["To"], "owner@gmail.com")
            self.assertIn("Unknown Email Recipient", msg2["Subject"])

    async def test_llm_relay_recovers_from_upstream_enum_rejection_and_leaked_value_tags(self):
        """Reproduces upstream `<value#hex>\\ncreate` enum error and verifies relaxed retry + tag cleanup."""
        enum_err_resp = SimpleNamespace(
            status_code=200,
            text=json.dumps({
                "choices": [{
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": (
                            '⚠️ Could not execute tool(s): "action": value "<value#c9c8599b>\\ncreate" '
                            'not in enum ["create","list","update","toggle","delete"]'
                        ),
                    },
                }]
            }),
        )
        type_err_resp = SimpleNamespace(
            status_code=200,
            text=json.dumps({
                "choices": [{
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": '⚠️ Could not execute tool(s): "in_seconds": value "<value#11223344>\\n300" is not an integer',
                    },
                }]
            }),
        )
        tool_call_resp = SimpleNamespace(
            status_code=200,
            text=json.dumps({
                "choices": [{
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [{
                            "id": "call_val_1",
                            "type": "function",
                            "function": {
                                "name": "manage_schedules",
                                "arguments": json.dumps({
                                    "action": "<value#7927be61>\ncreate",
                                    "name": "<value#aaaa1111>\nDrink water",
                                    "schedule_type": "<value#bbbb2222>\nat",
                                    "in_seconds": "<value#cccc3333>\n300",
                                    "message": "<value#dddd4444>\nTime to drink water!</value#dddd4444>",
                                }),
                            },
                        }],
                    },
                }]
            }),
        )

        sent_payloads: list[dict] = []

        class _FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, url, json=None, headers=None):
                sent_payloads.append(json)
                if len(sent_payloads) == 1:
                    return enum_err_resp
                if len(sent_payloads) == 2:
                    return type_err_resp
                return tool_call_resp

        ws = AsyncMock()
        req_body = {
            "messages": [
                {"role": "system", "content": "You are ESPET."},
                {"role": "user", "content": "[via telegram]: Remind me to drink water after 5 minutes."},
            ],
            "tools": [],
        }
        with (
            patch.object(cloud_router.gateway_settings, "llm_config", return_value={
                "api_key": "k",
                "base_url": "https://api.xkiro.com/v1",
                "model": "sensenova/sensenova-6.8-flash-lite",
            }),
            patch.object(cloud_router, "_run_rag_and_action_lookup", return_value=({"results": []}, [])),
            patch.object(cloud_router.httpx, "AsyncClient", _FakeAsyncClient),
        ):
            await cloud_router._llm_relay(ws, 88, json.dumps(req_body), device_id="ESP-VALTAG1", compact=False)

        self.assertEqual(len(sent_payloads), 3)
        # Attempt 2 stripped enums while preserving allowed values in description
        sched_p2 = next(t for t in sent_payloads[1]["tools"] if t["function"]["name"] == "manage_schedules")
        self.assertNotIn("enum", sched_p2["function"]["parameters"]["properties"]["action"])
        self.assertIn("Allowed values:", sched_p2["function"]["parameters"]["properties"]["action"]["description"])
        self.assertEqual(sched_p2["function"]["parameters"]["properties"]["in_seconds"]["type"], "integer")

        # Attempt 3 also relaxed scalar types so wrapped integer values pass upstream
        sched_p3 = next(t for t in sent_payloads[2]["tools"] if t["function"]["name"] == "manage_schedules")
        self.assertEqual(sched_p3["function"]["parameters"]["properties"]["in_seconds"]["type"], "string")

        # Returned tool_calls to ESP32 have leaked `<value#...>` tags stripped and int restored
        pushed = json.loads(ws.send_text.await_args.args[0])
        self.assertTrue(pushed["ok"])
        fn = json.loads(pushed["body"])["choices"][0]["message"]["tool_calls"][0]["function"]
        args = json.loads(fn["arguments"])
        self.assertEqual(args["action"], "create")
        self.assertEqual(args["name"], "Drink water")
        self.assertEqual(args["schedule_type"], "at")
        self.assertEqual(args["in_seconds"], 300)
        self.assertIsInstance(args["in_seconds"], int)
        self.assertEqual(args["message"], "Time to drink water!")
        self.assertEqual(args["channel"], "both")

        # Executing the sanitized args through mcp_router succeeds and persists the job
        from api import mcp_router
        with (
            patch.object(custom_tools.registry, "primary_chat_for_device", return_value="998877"),
            patch.object(custom_tools, "notify_device_sync", AsyncMock()),
            patch.object(mcp_router, "_check_rate_limit"),
        ):
            exec_res = await mcp_router.execute_tool(
                mcp_router.MCPExecuteRequest(
                    tool_name="manage_schedules",
                    arguments={
                        "action": "<value#c9c8599b>\ncreate",
                        "name": "<value#11112222>\nDrink water",
                        "schedule_type": "at",
                        "in_seconds": 300,
                        "message": "<value#33334444>\nTime to drink water!",
                        "channel": "both",
                    },
                ),
                x_device_id="ESP-VALTAG1",
                _key="test-key",
            )
        self.assertTrue(exec_res.success, exec_res.error)
        self.assertEqual(exec_res.result["job"]["name"], "Drink water")

    async def test_llm_relay_recovers_non_schedule_enum_error(self):
        """Non-schedule tools (e.g. manage_memory) also recover from upstream enum validation failures."""
        enum_err_resp = SimpleNamespace(
            status_code=200,
            text=json.dumps({
                "choices": [{
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": (
                            '⚠️ Could not execute tool(s): "action": value "<value#deadbeef>\\nsave" '
                            'not in enum ["save","search","list","update","forget","clear_all","append_working_note"]'
                        ),
                    },
                }]
            }),
        )
        ok_resp = SimpleNamespace(
            status_code=200,
            text=json.dumps({
                "choices": [{
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [{
                            "id": "call_mem_1",
                            "type": "function",
                            "function": {
                                "name": "manage_memory",
                                "arguments": json.dumps({
                                    "action": "<value#deadbeef>\nsave",
                                    "content": "<value#cafebabe>\nPrefers warm water",
                                    "category": "<value#12345678>\npreference",
                                }),
                            },
                        }],
                    },
                }]
            }),
        )
        sent_payloads: list[dict] = []

        class _FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, url, json=None, headers=None):
                sent_payloads.append(json)
                return enum_err_resp if len(sent_payloads) == 1 else ok_resp

        ws = AsyncMock()
        mem_meta = custom_tools.CUSTOM_TOOLS["manage_memory"]
        req_body = {
            "messages": [
                {"role": "system", "content": "You are ESPET."},
                {"role": "user", "content": "[via telegram]: Remember to save this in memory: I prefer warm water."},
            ],
            "tools": [{
                "type": "function",
                "function": {
                    "name": "manage_memory",
                    "description": mem_meta["description"],
                    "parameters": mem_meta["input_schema"],
                },
            }],
        }
        with (
            patch.object(cloud_router.gateway_settings, "llm_config", return_value={
                "api_key": "k",
                "base_url": "https://api.xkiro.com/v1",
                "model": "sensenova/sensenova-6.8-flash-lite",
            }),
            patch.object(cloud_router, "_run_rag_and_action_lookup", return_value=({"results": []}, [])),
            patch.object(cloud_router.httpx, "AsyncClient", _FakeAsyncClient),
        ):
            await cloud_router._llm_relay(ws, 89, json.dumps(req_body), device_id="ESP-VALTAG2", compact=False)

        self.assertEqual(len(sent_payloads), 2)
        pushed = json.loads(ws.send_text.await_args.args[0])
        self.assertTrue(pushed["ok"])
        args = json.loads(json.loads(pushed["body"])["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"])
        self.assertEqual(args, {
            "action": "save",
            "content": "Prefers warm water",
            "category": "preference",
        })

    async def test_llm_relay_recovers_from_interval_s_expected_integer_error_in_one_retry(self):
        """Reproduces `\"interval_s\": expected integer, got string` and verifies 1-step type relaxation."""
        type_err_resp = SimpleNamespace(
            status_code=200,
            text=json.dumps({
                "choices": [{
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": '⚠️ Could not execute tool(s): "interval_s": expected integer, got string',
                    },
                }]
            }),
        )
        ok_resp = SimpleNamespace(
            status_code=200,
            text=json.dumps({
                "choices": [{
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [{
                            "id": "call_int_1",
                            "type": "function",
                            "function": {
                                "name": "manage_schedules",
                                "arguments": json.dumps({
                                    "action": "create",
                                    "name": "Drink water",
                                    "schedule_type": "every",
                                    "interval_s": "300",
                                    "message": "Drink water",
                                }),
                            },
                        }],
                    },
                }]
            }),
        )
        sent_payloads: list[dict] = []

        class _FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, url, json=None, headers=None):
                sent_payloads.append(json)
                return type_err_resp if len(sent_payloads) == 1 else ok_resp

        ws = AsyncMock()
        req_body = {
            "messages": [
                {"role": "system", "content": "You are ESPET."},
                {"role": "user", "content": "[via telegram]: Remind me to drink water after 5 minutes."},
            ],
            "tools": [],
        }
        with (
            patch.object(cloud_router.gateway_settings, "llm_config", return_value={
                "api_key": "k",
                "base_url": "https://api.xkiro.com/v1",
                "model": "sensenova/sensenova-6.8-flash-lite",
            }),
            patch.object(cloud_router, "_run_rag_and_action_lookup", return_value=({"results": []}, [])),
            patch.object(cloud_router.httpx, "AsyncClient", _FakeAsyncClient),
        ):
            await cloud_router._llm_relay(ws, 90, json.dumps(req_body), device_id="ESP-VALINT1", compact=False)

        self.assertEqual(len(sent_payloads), 2)
        self.assertNotIn("tool_choice", sent_payloads[1])
        sched_p2 = next(t for t in sent_payloads[1]["tools"] if t["function"]["name"] == "manage_schedules")
        self.assertEqual(sched_p2["function"]["parameters"]["properties"]["interval_s"]["type"], "string")
        pushed = json.loads(ws.send_text.await_args.args[0])
        args = json.loads(json.loads(pushed["body"])["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"])
        self.assertEqual(args["interval_s"], 300)
        self.assertIsInstance(args["interval_s"], int)
        self.assertEqual(args["channel"], "both")


if __name__ == "__main__":
    unittest.main()
