"""Tests for cross-channel context engineering and STT repair helpers."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from api import cloud_router, voice_router


class TestContextEngineering(unittest.TestCase):
    def test_extract_query_strips_origin_prefix_and_builds_repair_clues(self):
        messages = [
            {"role": "system", "content": "System prompt"},
            {
                "role": "user",
                "content": "[via voice, STT transcript]: Remind me tomorrow meet dot the wang",
            },
            {
                "role": "assistant",
                "content": (
                    "Reminder scheduled for tomorrow (Dec 1) to meet Dot the Wang.\n"
                    "[Tools executed: cron_add({\"name\":\"meet\",\"message\":\"meet Dot the Wang\"})->OK: id=ab12]"
                ),
            },
            {
                "role": "user",
                "content": "[via telegram]: it is Dr Wong, not dot the wang",
            },
        ]

        user_query, search_query, include_actions = cloud_router._extract_query_and_rag_inputs(messages)

        self.assertEqual(user_query, "it is Dr Wong, not dot the wang")
        self.assertTrue(include_actions)
        self.assertNotIn("[via telegram]", user_query)
        self.assertNotIn("[Tools executed", search_query)
        self.assertTrue(
            any(tok in search_query for tok in ("Remind", "tomorrow", "meet")),
            f"Expected prior-turn clues in search_query={search_query!r}",
        )

    def test_extract_query_skips_action_lookup_for_ordinary_turn(self):
        messages = [
            {"role": "system", "content": "System prompt"},
            {"role": "user", "content": "[via telegram]: please turn on the white status LED"},
        ]

        user_query, search_query, include_actions = cloud_router._extract_query_and_rag_inputs(messages)

        self.assertEqual(user_query, "please turn on the white status LED")
        self.assertEqual(search_query, "please turn on the white status LED")
        self.assertFalse(include_actions)

    def test_stt_command_prompt_extracts_entities_and_excludes_wake_words(self):
        import config_store as store
        from services.rag_service import rag_service

        fake_cfg = {
            "user_md": "# User Profile\nName: Herman\nContact: Dr Wong\nLocation: Kuala Lumpur",
            "memory_md": "# Working Memory\n- Meeting with Prof Tan at TAR UMT",
        }

        with (
            patch.object(voice_router.settings, "voice_wake_words", "mimi, hi esp, hey espet"),
            patch.object(voice_router.settings, "voice_stt_prompt", ""),
            patch.object(store, "get_config", return_value=fake_cfg),
            patch.object(
                rag_service,
                "list_memories",
                return_value=[
                    {"content": "Hey ESPET remind me about Dr Wong"},
                    {"content": "User has a friend named Jensen Huang."},
                ],
            ),
        ):
            voice_router.invalidate_stt_command_prompt_cache()
            prompt = voice_router._get_stt_command_prompt()

        self.assertIsNotNone(prompt)
        self.assertIn("Dr Wong", prompt)
        self.assertIn("Herman", prompt)
        self.assertIn("Prof Tan", prompt)
        low = prompt.lower()
        self.assertNotIn("mimi", low)
        self.assertNotIn("hi esp", low)
        self.assertNotIn("espet", low)


if __name__ == "__main__":
    unittest.main()
