import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import config_store as store
from api import custom_tools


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


if __name__ == "__main__":
    unittest.main()
