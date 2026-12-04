"""
Unit and integration tests for ESPET's decoupled action logging,
conflict-resolving memory upsert, distillation, agent memory management tools,
permission gating, and bulk deletion REST endpoints.
"""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException

import api.custom_tools as ct_mod
import api.memory_router as mr_mod
import services.rag_service as rs_mod
from api.custom_tools import (
    execute_manage_memory,
    execute_memory_clear_all,
    execute_memory_forget,
    execute_memory_save,
    execute_memory_search,
    execute_memory_update,
)
from services.gateway_settings import GatewaySettings
from services.memory_db import MemoryDB
from services.memory_organizer import MemoryOrganizer
from services.rag_service import RAGService


class TestMemorySystem(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db = MemoryDB(db_path=f"{self._tmpdir.name}/test_mem.db")
        self.rag = RAGService(db=self.db)
        self.gw = GatewaySettings(persist_path=f"{self._tmpdir.name}/gw.json")

        self._orig_rs = rs_mod.rag_service
        self._orig_ct_rag = ct_mod.rag_service
        self._orig_mr_rag = mr_mod.rag_service
        self._orig_ct_gw = ct_mod.gateway_settings
        self._orig_mr_gw = mr_mod.gateway_settings

        rs_mod.rag_service = self.rag
        ct_mod.rag_service = self.rag
        mr_mod.rag_service = self.rag
        ct_mod.gateway_settings = self.gw
        mr_mod.gateway_settings = self.gw

    def tearDown(self) -> None:
        rs_mod.rag_service = self._orig_rs
        ct_mod.rag_service = self._orig_ct_rag
        mr_mod.rag_service = self._orig_mr_rag
        ct_mod.gateway_settings = self._orig_ct_gw
        mr_mod.gateway_settings = self._orig_mr_gw
        self.db.close()
        self._tmpdir.cleanup()

    def test_action_logging_decoupled_from_vector(self):
        """Verify tool action traces go strictly to action_logs and never pollute vec_memories."""
        device_id = "espet_test_01"

        act_id1 = self.rag.log_tool_action(device_id, "gpio_write", '{"pin":42,"state":1}', "OK")
        act_id2 = self.rag.log_tool_action(device_id, "get_current_time", "{}", "2026-11-20T22:00:00")

        self.assertGreater(act_id1, 0)
        self.assertGreater(act_id2, 0)

        actions = self.rag.list_recent_actions(device_id, limit=10)
        self.assertEqual(len(actions), 2)
        self.assertIn(actions[0]["tool_name"], ("gpio_write", "get_current_time"))

        cur = self.rag.db.fetchone("SELECT COUNT(*) FROM vec_memories")
        self.assertEqual(cur[0], 0)
        self.assertEqual(len(self.rag.list_memories(device_id)), 0)

    def test_delete_noisy_actions_purges_all_action_chunks(self):
        """Verify delete_noisy_actions removes legacy action chunks from vec_memories and memory_chunks."""
        device_id = "espet_test_02"

        self.rag.add_memory(device_id, "Action: executed tool gpio_read with args {}", source_type="action")
        self.rag.add_memory(device_id, "Action: executed tool read_file with args /spiffs/test", source_type="action")
        fact_id = self.rag.add_memory(device_id, "User prefers dark mode", source_type="preference")

        self.assertEqual(self.rag.count_memories(device_id), 3)
        cleaned = self.rag.delete_noisy_actions(device_id, all_actions=True)
        self.assertEqual(cleaned, 2)

        remaining = self.rag.list_memories(device_id)
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0]["id"], fact_id)
        self.assertEqual(remaining[0]["content"], "User prefers dark mode")

    def test_upsert_memory_with_conflict_resolution(self):
        """Verify conflict resolution: duplicate skipping and updating similar preferences."""
        device_id = "espet_test_03"

        res1 = self.rag.upsert_memory_with_conflict_resolution(
            device_id=device_id,
            content="User prefers green tea over coffee",
            source_type="preference",
        )
        self.assertEqual(res1["action"], "created")
        chunk_id = res1["id"]

        res2 = self.rag.upsert_memory_with_conflict_resolution(
            device_id=device_id,
            content="User prefers green tea over coffee",
            source_type="preference",
        )
        self.assertEqual(res2["action"], "duplicate_skipped")
        self.assertEqual(res2["id"], chunk_id)

        res3 = self.rag.upsert_memory_with_conflict_resolution(
            device_id=device_id,
            content="User prefers black tea over coffee",
            source_type="preference",
        )
        self.assertEqual(res3["action"], "updated")
        self.assertEqual(res3["id"], chunk_id)

        memories = self.rag.list_memories(device_id)
        self.assertEqual(len(memories), 1)
        self.assertEqual(memories[0]["content"], "User prefers black tea over coffee")

    def test_upsert_reports_failure_when_matching_record_disappears(self):
        with (
            patch.object(self.rag, "search", return_value={"results": [
                {"id": 1, "content": "Old fact"},
            ]}),
            patch.object(self.rag, "update_memory", return_value=False),
        ):
            with self.assertRaisesRegex(RuntimeError, "disappeared"):
                self.rag.upsert_memory_with_conflict_resolution("test-device", "Updated fact")

    def test_distill_working_memory(self):
        """Verify distill_working_memory builds bounded Markdown for on-device SPIFFS MEMORY.md."""
        device_id = "espet_test_04"

        self.rag.add_memory(device_id, "User prefers metric units", source_type="preference")
        self.rag.add_memory(device_id, "User works at TARUMT on FYP project", source_type="fact")
        self.rag.add_memory(device_id, "Supervisor meeting on Friday at 3 PM", source_type="event")

        distilled = self.rag.distill_working_memory(device_id, max_bytes=1000)

        self.assertIn("# Working Memory (Distilled)", distilled)
        self.assertIn("## User Preferences", distilled)
        self.assertIn("User prefers metric units", distilled)
        self.assertIn("## Important Facts", distilled)
        self.assertIn("User works at TARUMT on FYP project", distilled)
        self.assertIn("## Events & Tasks", distilled)
        self.assertIn("Supervisor meeting on Friday at 3 PM", distilled)
        self.assertLessEqual(len(distilled.encode("utf-8")), 1000)

    def test_custom_tools_memory_lifecycle(self):
        """Verify agent tools: save, search, update, and permission-gated forget."""
        async def _run():
            device_id = "espet_test_05"

            save_res = await execute_memory_save({
                "device_id": device_id,
                "content": "User lives in Penang",
                "category": "fact",
            })
            self.assertIn("Successfully saved", save_res["result"])

            search_res = await execute_memory_search({
                "device_id": device_id,
                "query": "Where does the user live?",
            })
            self.assertIn("Penang", search_res["result"])

            update_res = await execute_memory_update({
                "device_id": device_id,
                "target": "Where does the user live?",
                "new_content": "User lives in Kuala Lumpur",
            })
            self.assertIn("Successfully updated", update_res["result"])

            search_res2 = await execute_memory_search({
                "device_id": device_id,
                "query": "Where does the user live?",
            })
            self.assertIn("Kuala Lumpur", search_res2["result"])
            self.assertNotIn("Penang", search_res2["result"])

            # Forget blocked by default when allow_agent_memory_delete is False
            blocked_res = await execute_memory_forget({
                "device_id": device_id,
                "query": "User lives in Kuala Lumpur",
            })
            self.assertIn("disabled on the backend server", blocked_res["error"])

            # Enable agent memory deletion and forget
            self.gw.update({"allow_agent_memory_delete": True})
            forget_res = await execute_memory_forget({
                "device_id": device_id,
                "query": "User lives in Kuala Lumpur",
            })
            self.assertIn("Successfully forgot", forget_res["result"])

            search_res3 = await execute_memory_search({
                "device_id": device_id,
                "query": "Where does the user live?",
            })
            self.assertIn("No relevant", search_res3["result"])

        asyncio.run(_run())

    def test_agent_memory_list_and_clear_all_workflow(self):
        """Verify memory_list always works and wipe obeys backend toggle + confirm=true."""
        async def _run():
            device_id = "espet_test_clear"
            other_device = "espet_test_other"
            await execute_memory_save({"device_id": device_id, "content": "Default backend is http://localhost:8000", "category": "preference"})
            await execute_memory_save({"device_id": device_id, "content": "User has a friend named Jensen Huang.", "category": "fact"})
            await execute_memory_save({"device_id": other_device, "content": "Other device fact preserved", "category": "fact"})

            list_res = await execute_manage_memory({"action": "list", "device_id": device_id})
            self.assertEqual(list_res["total"], 2)
            self.assertIn("Jensen Huang", list_res["result"])

            blocked = await execute_memory_forget({"device_id": device_id, "query": "all the memories in rag db"})
            self.assertIn("disabled on the backend server", blocked["error"])
            self.assertEqual(self.rag.count_memories(device_id), 2)

            self.gw.update({"allow_agent_memory_delete": True})
            need_confirm = await execute_memory_forget({"device_id": device_id, "query": "all the memories in rag db"})
            self.assertEqual(need_confirm["status"], "confirmation_required")
            self.assertEqual(need_confirm["total"], 2)

            wiped = await execute_memory_clear_all({"device_id": device_id, "confirm": True})
            self.assertEqual(wiped["deleted_count"], 2)
            self.assertEqual(self.rag.count_memories(device_id), 0)
            self.assertEqual(self.rag.count_memories(other_device), 1)

        asyncio.run(_run())

    def test_memory_router_settings_and_bulk_delete(self):
        """Verify REST settings toggle and typed-phrase batch/all delete endpoints."""
        async def _run():
            device_id = "espet_rest_bulk"
            other_device = "espet_rest_other"
            id1 = self.rag.add_memory(device_id, "Fact one", "fact", "web_ui")
            id2 = self.rag.add_memory(device_id, "Fact two", "fact", "web_ui")
            id3 = self.rag.add_memory(device_id, "Pref three", "preference", "web_ui")
            self.rag.add_memory(other_device, "Untouched other device fact", "fact", "web_ui")

            s0 = await mr_mod.get_memory_settings()
            self.assertFalse(s0["allow_agent_memory_delete"])

            s1 = await mr_mod.update_memory_settings(mr_mod.MemorySettingsRequest(allow_agent_memory_delete=True))
            self.assertTrue(s1["allow_agent_memory_delete"])

            with self.assertRaises(HTTPException) as ctx1:
                await mr_mod.delete_memory_batch(mr_mod.MemoryBatchDeleteRequest(
                    device_id=device_id,
                    ids=[id1, id2],
                    confirmation="yes delete",
                ))
            self.assertEqual(ctx1.exception.status_code, 400)
            self.assertEqual(self.rag.count_memories(device_id), 3)

            batch_ok = await mr_mod.delete_memory_batch(mr_mod.MemoryBatchDeleteRequest(
                device_id=device_id,
                ids=[id1, id2],
                confirmation=mr_mod.CONFIRM_DELETE_SELECTED_PHRASE,
            ))
            self.assertEqual(batch_ok["deleted_count"], 2)
            self.assertEqual(self.rag.count_memories(device_id), 1)

            with self.assertRaises(HTTPException) as ctx2:
                await mr_mod.delete_all_memories(mr_mod.MemoryClearAllRequest(
                    device_id=device_id,
                    confirmation="delete all",
                ))
            self.assertEqual(ctx2.exception.status_code, 400)
            self.assertEqual(self.rag.count_memories(device_id), 1)

            all_ok = await mr_mod.delete_all_memories(mr_mod.MemoryClearAllRequest(
                device_id=device_id,
                confirmation=mr_mod.CONFIRM_DELETE_ALL_PHRASE,
            ))
            self.assertEqual(all_ok["deleted_count"], 1)
            self.assertGreater(id3, 0)
            self.assertEqual(self.rag.count_memories(device_id), 0)
            self.assertEqual(self.rag.count_memories(other_device), 1)

        asyncio.run(_run())

    def test_memory_organizer_should_skip(self):
        """Verify should_skip correctly filters out trivial chatter and greetings."""
        self.assertTrue(MemoryOrganizer.should_skip(""))
        self.assertTrue(MemoryOrganizer.should_skip("   "))
        self.assertTrue(MemoryOrganizer.should_skip("turn on led"))
        self.assertTrue(MemoryOrganizer.should_skip("hi"))
        self.assertTrue(MemoryOrganizer.should_skip("hello"))
        self.assertTrue(MemoryOrganizer.should_skip("thanks"))
        self.assertTrue(MemoryOrganizer.should_skip("what time is it"))

        self.assertFalse(MemoryOrganizer.should_skip("My name is Cham Herman and I am a student"))
        self.assertFalse(MemoryOrganizer.should_skip("I am allergic to peanuts"))
        self.assertFalse(MemoryOrganizer.should_skip("My FYP supervisor is Dr. Wong"))
