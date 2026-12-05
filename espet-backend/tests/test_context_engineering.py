"""Tests for cross-channel context engineering and STT repair helpers."""

import asyncio
import json
import sys
import unittest
from uuid import uuid4
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock, patch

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

        user_query, search_query, include_actions, origin = cloud_router._extract_query_and_rag_inputs(messages)

        self.assertEqual(origin, "telegram")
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

        user_query, search_query, include_actions, origin = cloud_router._extract_query_and_rag_inputs(messages)

        self.assertEqual(origin, "telegram")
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


class TestCompactVoiceRelay(unittest.IsolatedAsyncioTestCase):
    async def test_compact_conversation_preserves_model_controls_without_enrichment(self):
        socket = AsyncMock()
        body = {"model": "device", "messages": [
            {"role": "system", "content": "Brief voice reply. User prefers Chinese."},
            {"role": "user", "content": "LED 是什么？"},
            {"role": "assistant", "content": "发光二极管。"},
            {"role": "user", "content": "那它为什么不烫？"},
        ], "tools": [{"type": "function", "function": {"name": name,
                      "parameters": {"type": "object"}}}
                     for name in ("request_full_context", "end_conversation")]}
        cfg = {"base_url": "https://example.invalid", "api_key": "test", "model": "configured"}
        client = AsyncMock()
        client.post.return_value = Mock(status_code=200, text='{"choices":[]}')
        with (
            patch.object(cloud_router.gateway_settings, "llm_config", return_value=cfg),
            patch.object(cloud_router.httpx, "AsyncClient") as factory,
            patch.object(cloud_router, "_run_rag_and_action_lookup") as lookup,
            patch.object(cloud_router, "expand_tool_documentation") as expand,
            patch.object(cloud_router, "_add_connected_mcp_capabilities") as inject,
        ):
            factory.return_value.__aenter__.return_value = client
            await cloud_router._llm_relay(socket, 7, json.dumps(body), compact=True)
        lookup.assert_not_called()
        expand.assert_not_called()
        inject.assert_not_called()
        sent = client.post.await_args.kwargs["json"]
        self.assertEqual(sent, {**body, "stream": False, "model": "configured"})
        self.assertTrue(json.loads(socket.send_text.await_args.args[0])["ok"])

    async def test_relay_extracts_memory_after_final_user_replies_only(self):
        cfg = {"base_url": "https://example.invalid", "api_key": "test", "model": "configured"}
        for compact, origin, tool_call, expected in (
            (True, "voice", False, True),
            (True, "voice", True, False),
            (False, "telegram", False, True),
            (False, "scheduled_cron", False, False),
        ):
            with self.subTest(compact=compact, origin=origin, tool_call=tool_call):
                socket = AsyncMock()
                message = {"content": "Latest status noted."}
                if tool_call:
                    message["tool_calls"] = [{"function": {"name": "request_full_context"}}]
                body = {"messages": [{"role": "user", "content": f"[via {origin}]: Mic input confirmed."}]}
                if not compact:
                    body["messages"].append({"role": "tool", "content": "Tool result"})
                    body["tools"] = [{"type": "function", "function": {"name": "manage_memory"}}]
                client = AsyncMock()
                client.post.return_value = Mock(status_code=200, text=json.dumps({"choices": [{"message": message}]}))
                with (
                    patch.object(cloud_router.gateway_settings, "llm_config", return_value=cfg),
                    patch.object(cloud_router.httpx, "AsyncClient") as factory,
                    patch.object(cloud_router.store, "get_config", return_value={}),
                    patch.object(cloud_router, "_run_rag_and_action_lookup", return_value=({}, [])),
                    patch.object(cloud_router.memory_organizer, "extract_from_turn", new_callable=AsyncMock) as extract,
                    patch.object(cloud_router, "_capture_episodic_action", new_callable=AsyncMock),
                ):
                    factory.return_value.__aenter__.return_value = client
                    await cloud_router._llm_relay(socket, 7, json.dumps(body), "test-device", compact=compact)
                    await asyncio.sleep(0)
                if not compact and expected:
                    prompt = client.post.await_args.kwargs["json"]["messages"][0]["content"]
                    self.assertIn("background memory organizer", prompt)
                if expected:
                    extract.assert_awaited_once_with("test-device", "Mic input confirmed.", "Latest status noted.")
                else:
                    extract.assert_not_awaited()


class TestTelegramProfileRelay(unittest.IsolatedAsyncioTestCase):
    async def test_direct_name_lookup_returns_saved_value_even_with_conflicting_history(self):
        saved, old = uuid4().hex, uuid4().hex
        for query, compact in (
            ("[via telegram]: what is my name now?", False),
            ("[via voice, STT transcript]: What's my name?", True),
            ("what is my name now", False),
        ):
            with self.subTest(query=query):
                body = {"messages": [
                    {"role": "system", "content": f"User profile excerpt: - Name: {old}"},
                    {"role": "assistant", "content": f"Your name is {old}."},
                    {"role": "user", "content": query},
                ]}
                socket = AsyncMock()
                with (
                    patch.object(cloud_router.store, "get_config", return_value={"user_md": f"- Name: {saved}"}) as read,
                    patch.object(cloud_router.gateway_settings, "llm_config", return_value={"model": "", "base_url": "", "api_key": ""}),
                ):
                    await cloud_router._llm_relay(socket, 9, json.dumps(body), "bound-device", compact=compact)
                frame = json.loads(socket.send_text.await_args.args[0])
                self.assertTrue(frame["ok"])
                answer = json.loads(frame["body"])["choices"][0]["message"]["content"]
                self.assertEqual(answer, saved)
                read.assert_called_once_with("bound-device")

    async def test_name_followup_reads_the_profile_again(self):
        saved_name = uuid4().hex
        socket = AsyncMock()
        body = {"messages": [
            {"role": "user", "content": "[via telegram]: What is my name now?"},
            {"role": "assistant", "content": uuid4().hex},
            {"role": "user", "content": "[via telegram]: how about now>"},
        ]}
        with (
            patch.object(cloud_router.store, "get_config", return_value={"user_md": f"- Name: {saved_name}"}) as read,
            patch.object(cloud_router.gateway_settings, "llm_config", return_value={"model": "", "base_url": "", "api_key": ""}),
        ):
            await cloud_router._llm_relay(socket, 9, json.dumps(body), "bound-device")
        frame = json.loads(socket.send_text.await_args.args[0])
        self.assertTrue(frame["ok"])
        self.assertEqual(json.loads(frame["body"])["choices"][0]["message"]["content"], saved_name)
        read.assert_called_once_with("bound-device")

    def test_name_followup_does_not_skip_an_intervening_topic(self):
        self.assertFalse(cloud_router._is_current_name_query({"messages": [
            {"role": "user", "content": "What is my name?"},
            {"role": "assistant", "content": uuid4().hex},
            {"role": "user", "content": "Is the camera working?"},
            {"role": "assistant", "content": "It is offline."},
            {"role": "user", "content": "How about now?"},
        ]}))

    async def test_latest_saved_name_takes_priority_over_history_and_retrieved_memory(self):
        socket = AsyncMock()
        client = AsyncMock()
        client.post.return_value = Mock(status_code=200, text='{"choices":[]}')
        gateway_config = {"base_url": "https://example.invalid", "api_key": "test", "model": "test"}
        previous_name = uuid4().hex
        updated_name = uuid4().hex
        old_memory = f"The user prefers {previous_name}."
        history = {"role": "assistant", "content": f"I'll call you {previous_name}."}
        body = {"messages": [
            {"role": "system", "content": f"## User Profile\n\n- Name: {previous_name}"},
            history,
            {"role": "user", "content": "[via telegram]: Please greet me by name."},
        ]}
        rag_result = {"results": [{"source_type": "preference", "content": old_memory}]}
        device_id = "ESP-TELEGRAM-PROFILE"

        with (
            TemporaryDirectory() as directory,
            patch.object(cloud_router.gateway_settings, "llm_config", return_value=gateway_config),
            patch.object(cloud_router.httpx, "AsyncClient") as factory,
            patch.object(cloud_router, "_run_rag_and_action_lookup", return_value=(rag_result, [])),
        ):
            factory.return_value.__aenter__.return_value = client
            data_dir = Path(directory)
            with (
                patch.object(cloud_router.store, "_DATA_DIR", data_dir),
                patch.object(cloud_router.store, "_CONFIG_FILE", data_dir / "config.json"),
            ):
                for name in (previous_name, updated_name):
                    with self.subTest(name=name):
                        cloud_router.store.update_markdown("user", f"# User Profile\n\n- Name: {name}\n", device_id)
                        await cloud_router._llm_relay(socket, 7, json.dumps(body), device_id)
                        sent = client.post.await_args.kwargs["json"]["messages"]
                        system = sent[0]["content"]
                        self.assertIn(f'Current preferred name: "{name}"', system)
                        self.assertIn("takes precedence over", system)
                        self.assertNotIn("Priority: Follow Strictly", system)
                        self.assertIn(old_memory, system)
                        self.assertEqual(sent[1], history)


if __name__ == "__main__":
    unittest.main()
