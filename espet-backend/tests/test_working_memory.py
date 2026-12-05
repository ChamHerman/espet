"""Tests for the conversational working-memory lifecycle and device sync."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import config_store as store
from api import cloud_router, config_router
from services import memory_organizer as organizer


class TestWorkingMemory(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(store, "_DATA_DIR", Path(tmp)))
        self.enterContext(patch.object(store, "_CONFIG_FILE", Path(tmp) / "config.json"))
        self.device = "test-device"
        self.manual = "# Working Memory\n\n- Manual note\n"
        store.update_markdown("memory", self.manual, self.device)
        self.worker = organizer.MemoryOrganizer()
        self.sync = self.enterContext(patch.object(cloud_router, "notify_device_sync", new_callable=AsyncMock))
        self.save_rag = self.enterContext(patch.object(
            organizer.rag_service, "upsert_memory_with_conflict_resolution",
            return_value={"action": "created", "id": 1},
        ))
        self.enterContext(patch.object(organizer.gateway_settings, "llm_config", return_value={
            "base_url": "https://example.invalid", "api_key": "test",
        }))
        factory = self.enterContext(patch.object(organizer.httpx, "AsyncClient"))
        self.client = factory.return_value.__aenter__.return_value

    def memory(self):
        return store.get_config(self.device)["memory_md"]

    async def turn(self, action, status="", memories=None, task="Audio test"):
        data = {"working_memory": [{"action": action, "task": task, "status": status}],
                "memories": memories or []}
        self.client.post.return_value = Mock(status_code=200, json=Mock(return_value={
            "choices": [{"message": {"content": json.dumps(data)}}],
        }))
        return await self.worker.extract_from_turn(self.device, "Audio test progress", "Got it.")

    async def test_assistant_guess_cannot_initialize_unset_name(self):
        original = store.update_markdown("user", "- Name: (not set)\n", self.device)
        self.client.post.return_value = Mock(status_code=200, json=Mock(return_value={
            "choices": [{"message": {"content": json.dumps({"profile_update": {"name": "Jensen Huang"}})}}],
        }))

        await self.worker.extract_from_turn(self.device, "What is my name?", "I think it's Jensen Huang.")

        final = store.get_config(self.device)
        self.assertEqual(final["user_md"], original["user_md"])
        self.assertEqual(final["versions"]["user"], original["versions"]["user"])

    async def test_extracted_names_cannot_replace_a_saved_name(self):
        saved, inferred = "Babi", "Jensen Huang"
        response = {"profile_update": {"name": inferred}}
        self.client.post.return_value = Mock(status_code=200, json=Mock(return_value={
            "choices": [{"message": {"content": json.dumps(response)}}],
        }))
        def saved_name():
            return store.parse_user_md(store.get_config(self.device)["user_md"])["name"]

        store.update_markdown("user", "- Name: (not set)", self.device)
        await self.worker.extract_from_turn(self.device, f"Call me {inferred}", "Understood")
        self.assertEqual(saved_name(), inferred)
        store.update_markdown("user", f"- Name: {saved}", self.device)
        await self.worker.extract_from_turn(self.device, f"I used to go by {inferred}", inferred)
        self.assertEqual(saved_name(), saved)

    async def test_create_update_complete_and_ignore_stale_device_copy(self):
        await self.turn("create", "Next: test microphone")
        stale = self.memory()
        self.assertIn("- Audio test: Next: test microphone", stale)
        self.assertIn(self.manual, stale)
        self.save_rag.assert_not_called()
        self.assertIn("Manual note", stale)
        self.sync.assert_awaited_once_with(self.device)

        await self.turn("update", "Mic works. Next: test speaker", task="AUDIO TEST")
        self.assertIn("Next: test speaker", self.memory())
        self.assertNotIn("Next: test microphone", self.memory())
        self.assertEqual(self.memory().count("Audio test:"), 1)

        await self.turn("complete")
        self.assertEqual(self.memory(), self.manual)
        store.apply_device_report(self.device, stale, None)
        self.assertEqual(self.memory(), self.manual)

    async def test_confirmed_durable_fact_is_saved_before_task_is_removed(self):
        await self.turn("create", "Next: inspect wiring")

        def save(**kwargs):
            self.assertIn("inspect wiring", self.memory())
            return {"action": "created", "id": 1}

        self.save_rag.side_effect = save
        await self.turn("complete", memories=[{"content": "Speaker needs its ground wire", "category": "fact"}])
        self.save_rag.assert_called_once()
        self.assertEqual(self.memory(), self.manual)

    async def test_storage_failure_keeps_task_and_invalid_updates_do_not_sync(self):
        await self.turn("create", "Next: inspect wiring")
        original = self.memory()
        before = store.get_config(self.device)["versions"]["memory"]
        self.sync.reset_mock()
        self.save_rag.side_effect = RuntimeError("write failed")
        await self.turn("complete", memories=[{"content": "Speaker wiring result"}])
        await self.turn("update", "Unrelated", task="Unknown")
        await self.turn("update", "Next: inspect wiring")
        self.assertEqual(self.memory(), original)
        self.assertEqual(store.get_config(self.device)["versions"]["memory"], before)
        self.sync.assert_not_awaited()

    async def test_bounds_and_device_isolation(self):
        await self.turn("create", "下一步檢查" * 1200)
        self.assertEqual(self.memory(), self.manual)
        self.sync.assert_not_awaited()
        await self.turn("create", "Inspect wiring")
        self.assertNotIn("Inspect wiring", store.get_config("another-device")["memory_md"])

    async def test_manual_save_cannot_restore_stale_automatic_tasks(self):
        await self.turn("create", "Next: test microphone")
        stale_draft = self.memory()
        await self.turn("complete")
        store.update_markdown("memory", stale_draft + "- New manual note\n", self.device)
        self.assertEqual(self.memory(), self.manual + "- New manual note\n")

    async def test_manual_edit_during_extraction_is_preserved(self):
        await self.turn("create", "Next: test microphone", task="Audio test")
        await self.turn("create", "Next: read logs", task="Network test")

        def reply_after_manual_append(*args, **kwargs):
            store.append_memory_note("Dashboard note", self.device)
            return Mock(status_code=200, json=Mock(return_value={
                "choices": [{"message": {"content": json.dumps({
                    "working_memory": [{"action": "complete", "task": "Audio test"}],
                    "memories": [],
                })}}],
            }))

        self.client.post.side_effect = reply_after_manual_append
        await self.worker.extract_from_turn(self.device, "Audio test completed", "Got it.")
        self.assertNotIn("Audio test", self.memory())
        self.assertIn("Network test: Next: read logs", self.memory())
        self.assertIn("Dashboard note", self.memory())

    async def test_dashboard_profile_save_during_extraction_preserves_user_and_updates_task(self):
        await self.turn("create", "Next: test microphone")
        original = store.update_markdown("user", "- Name: (not set)\n- Language: English\n", self.device)
        saved_profile = "# User Profile\n- Name: Babi\n- Language: French\n"
        self.enterContext(patch.object(config_router, "notify_device_sync", new_callable=AsyncMock))
        response = {
            "profile_update": {
                "name": "Jensen Huang",
                "language": "English",
                "timezone": "Europe/London",
                "note": "Uses headphones at night",
            },
            "working_memory": [{
                "action": "update", "task": "Audio test", "status": "Mic works. Next: test speaker",
            }],
            "memories": [{"content": "The microphone uses a USB adapter.", "category": "fact"}],
        }

        async def reply_after_dashboard_save(*args, **kwargs):
            await config_router.put_profile({"user_md": saved_profile}, self.device, _key="test")
            return Mock(status_code=200, json=Mock(return_value={
                "choices": [{"message": {"content": json.dumps(response)}}],
            }))

        self.client.post.side_effect = reply_after_dashboard_save
        await self.worker.extract_from_turn(
            self.device,
            "Call me Jensen Huang. I prefer English and use the Europe/London timezone. "
            "I use headphones at night. The microphone works with its USB adapter; next I'll test the speaker.",
            "Got it.",
        )

        final = store.get_config(self.device)
        self.assertEqual(final["user_md"], saved_profile)
        self.assertEqual(final["versions"]["user"], original["versions"]["user"] + 1)
        self.assertIn("Audio test: Mic works. Next: test speaker", final["memory_md"])
        self.save_rag.assert_called_once_with(
            device_id=self.device, content="The microphone uses a USB adapter.",
            source_type="fact", source_ref="auto_organizer", threshold=0.18,
        )

    async def test_extraction_uses_supplied_user_version_even_if_save_already_happened(self):
        old_version = store.get_config(self.device)["versions"]["user"]
        saved_profile = "# User Profile\n- Name: (not set)\n- Language: French\n"
        saved = store.update_markdown("user", saved_profile, self.device)
        self.client.post.return_value = Mock(status_code=200, json=Mock(return_value={
            "choices": [{"message": {"content": json.dumps({
                "profile_update": {"name": "Jensen Huang", "language": "English"},
            })}}],
        }))

        await self.worker.extract_from_turn(
            self.device, "Call me Jensen Huang. I prefer English.", "Understood",
            expected_user_version=old_version,
        )

        final = store.get_config(self.device)
        self.assertEqual(final["user_md"], saved_profile)
        self.assertEqual(final["versions"]["user"], saved["versions"]["user"])
        self.sync.assert_not_awaited()
