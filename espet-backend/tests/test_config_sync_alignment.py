"""
Config alignment across an offline→online cycle.

Covers the contract that keeps the dashboard authoritative when the device is
offline while settings are edited:

  1. hello_ack carries the backend's section versions (device compares them
     with what it applied and pulls immediately when behind).
  2. A device_sync_report stamped with an older memory version is ignored and
     the device is told to pull (sync_now).
  3. A report at the current version still merges (device-authored memory).
  4. Legacy firmware sending no versions keeps the old merge behaviour.

Run:  python tests/test_config_sync_alignment.py   (or pytest)
"""
import shutil
import sys
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

import config_store as store
from config import settings
from main import app

DEVICE_ID = "sync-align-test-device"
DEVICE_KEY = "sync-align-test-key"


def wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


class TestConfigSyncAlignment(unittest.TestCase):
    def setUp(self):
        # Inside the repo: the sandbox denies writes to the OS temp folder and
        # to directories made by mkdtemp (restrictive ACL); espet-backend/tmp
        # is already gitignored.
        scratch = Path(__file__).resolve().parent.parent / "tmp" / "config-sync-align"
        scratch.mkdir(parents=True, exist_ok=True)
        self._tmp = scratch / uuid.uuid4().hex
        self._tmp.mkdir()
        self._orig_data = store._DATA_DIR
        self._orig_cfg = store._CONFIG_FILE
        store._DATA_DIR = self._tmp
        store._CONFIG_FILE = self._tmp / "config.json"
        # Keep the shared device registry out of the developer's data files and
        # free of this test's bindings (the gateway suite reuses it).
        from api.cloud_router import registry
        self._registry = registry
        self._orig_bindings = registry.persist_path
        self._orig_devices = registry.devices_path
        registry.persist_path = self._tmp / "cloud_bindings.json"
        registry.devices_path = self._tmp / "devices.json"
        self._key_patch = patch.object(settings, "device_api_key", DEVICE_KEY)
        self._key_patch.start()
        # Seed a clean per-device config (defaults, versions all 0).
        store.get_config(DEVICE_ID)

    def tearDown(self):
        self._key_patch.stop()
        self._registry.connections.pop(DEVICE_ID, None)
        self._registry.devices.pop(DEVICE_ID, None)
        for chat, dev in list(self._registry.chat_to_device.items()):
            if dev == DEVICE_ID:
                self._registry.chat_to_device.pop(chat, None)
        self._registry.persist_path = self._orig_bindings
        self._registry.devices_path = self._orig_devices
        store._DATA_DIR = self._orig_data
        store._CONFIG_FILE = self._orig_cfg
        shutil.rmtree(self._tmp, ignore_errors=True)

    def _hello(self, ws):
        ws.send_json({"type": "hello", "device_id": DEVICE_ID, "fw": "test"})
        ack = ws.receive_json()
        self.assertEqual(ack["type"], "hello_ack")
        return ack

    def _connect(self, client):
        return client.websocket_connect(f"/api/cloud/ws/device?key={DEVICE_KEY}")

    def _ws(self):
        # No lifespan: starting the real app would launch the Telegram poller and
        # leak it into other suites in the same process.
        return self._connect(TestClient(app))

    def test_hello_ack_reports_backend_versions(self):
        store.update_markdown("memory", "SERVER EDIT", device_id=DEVICE_ID)
        versions = store.get_config(DEVICE_ID)["versions"]

        with self._ws() as ws:
            ack = self._hello(ws)
            self.assertEqual(ack["versions"]["memory"], versions["memory"])
            for section in ("user", "soul", "jobs", "device", "skills"):
                self.assertIn(section, ack["versions"])

    def test_stale_device_memory_is_ignored_and_device_is_told_to_pull(self):
        store.update_markdown("memory", "SERVER EDIT", device_id=DEVICE_ID)
        backend_version = store.get_config(DEVICE_ID)["versions"]["memory"]

        with self._ws() as ws:
            self._hello(ws)
            ws.send_json({
                "type": "device_sync_report",
                "device_id": DEVICE_ID,
                "memory_md": "DEVICE STALE",
                "versions": {"memory": backend_version - 1},
            })
            frame = ws.receive_json()
            self.assertEqual(frame["type"], "sync_now")

        cfg = store.get_config(DEVICE_ID)
        self.assertEqual(cfg["memory_md"], "SERVER EDIT")
        self.assertEqual(cfg["versions"]["memory"], backend_version)

    def test_report_at_current_version_still_merges(self):
        store.update_markdown("memory", "SERVER EDIT", device_id=DEVICE_ID)
        backend_version = store.get_config(DEVICE_ID)["versions"]["memory"]

        with self._ws() as ws:
            self._hello(ws)
            ws.send_json({
                "type": "device_sync_report",
                "device_id": DEVICE_ID,
                "memory_md": "DEVICE NOTE",
                "versions": {"memory": backend_version},
            })
            self.assertTrue(wait_for(
                lambda: store.get_config(DEVICE_ID)["memory_md"] == "DEVICE NOTE"
            ))

        cfg = store.get_config(DEVICE_ID)
        self.assertEqual(cfg["memory_md"], "DEVICE NOTE")
        self.assertEqual(cfg["versions"]["memory"], backend_version + 1)

    def test_legacy_report_without_versions_keeps_merging(self):
        store.update_markdown("memory", "SERVER EDIT", device_id=DEVICE_ID)
        backend_version = store.get_config(DEVICE_ID)["versions"]["memory"]

        with self._ws() as ws:
            self._hello(ws)
            ws.send_json({
                "type": "device_sync_report",
                "device_id": DEVICE_ID,
                "memory_md": "OLD FIRMWARE",
            })
            self.assertTrue(wait_for(
                lambda: store.get_config(DEVICE_ID)["memory_md"] == "OLD FIRMWARE"
            ))

        cfg = store.get_config(DEVICE_ID)
        self.assertEqual(cfg["memory_md"], "OLD FIRMWARE")
        self.assertEqual(cfg["versions"]["memory"], backend_version + 1)

    def test_hello_ack_comes_before_any_report(self):
        # Order contract: the backend answers hello with versions first; only
        # then can the device stamp a report with what it has applied. A report
        # sent before the ack would be an unstamped (and possibly stale) one.
        with self._ws() as ws:
            ack = self._hello(ws)
            self.assertEqual(ack["type"], "hello_ack")
            ws.send_json({
                "type": "device_sync_report",
                "device_id": DEVICE_ID,
                "memory_md": "DEVICE AFTER ACK",
                "versions": {"memory": ack["versions"]["memory"]},
            })
            self.assertTrue(wait_for(
                lambda: store.get_config(DEVICE_ID)["memory_md"] == "DEVICE AFTER ACK"
            ))


if __name__ == "__main__":
    unittest.main(verbosity=2)
