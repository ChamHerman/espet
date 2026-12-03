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

    def test_apply_device_report_normalizes_unknown_channel(self):
        cfg = store.apply_device_report(
            "ESP-TEST2",
            memory_md=None,
            jobs=[
                {
                    "id": "ab12cd34",
                    "name": "Water",
                    "enabled": True,
                    "kind": "every",
                    "interval_s": 900,
                    "message": "Drink water",
                    "channel": "cloud",
                    "chat_id": "dashboard",
                }
            ],
        )
        self.assertEqual(len(cfg["jobs"]), 1)
        self.assertEqual(cfg["jobs"][0]["channel"], "system")
        self.assertEqual(cfg["jobs"][0]["chat_id"], "cron")

    async def test_manage_schedules_full_crud_and_aliases(self):
        did = "ESP-CRUD1"
        future_epoch = int(time.time()) + 7200

        with patch.object(custom_tools, "notify_device_sync", AsyncMock(return_value=True)) as notify:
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
                                "arguments": '{"action":"create","name":"wake_up","schedule_type":"at","in_seconds":60,"message":"Wake up!"}',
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
                {"role": "user", "content": "[via telegram]: help me create a cron job, remind me wake up in 1 minutes later"},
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
        self.assertIn("manage_schedules", pushed["body"])

    async def test_http_config_report_syncs_device_jobs_and_broadcasts(self):
        with patch("api.config_router.broadcast_config_updated", AsyncMock()) as bcast:
            res = await post_config_report(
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
            self.assertTrue(res["ok"])
            self.assertEqual(len(res["jobs"]), 1)
            bcast.assert_awaited_once_with("ESP-HTTP01")


if __name__ == "__main__":
    unittest.main()
