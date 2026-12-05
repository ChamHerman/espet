"""Kuala Lumpur time handling: SQLite timestamps, memory rows and the calendar briefing.

Every timestamp a person reads must be KL time regardless of the process timezone.
"""

from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import sqlite_vec

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.kl_time import KL_TZ, sqlite_utc_to_kl, today_kl
from services.memory_db import MemoryDB
from services.owner_briefing import _format_event_time
from services.rag_service import RAGService

UNIT_VEC = [1.0] + [0.0] * 383


def test_sqlite_utc_timestamp_becomes_a_kl_instant():
    assert sqlite_utc_to_kl("2026-12-05 06:52:57") == "2026-12-05T14:52:57+08:00"


def test_non_sqlite_values_pass_through():
    assert sqlite_utc_to_kl(None) is None
    zoned = "2026-12-05T14:52:57+08:00"
    assert sqlite_utc_to_kl(zoned) == zoned


def test_today_is_the_kl_calendar_date():
    assert today_kl() == datetime.now(KL_TZ).date().isoformat()


def test_memory_and_action_rows_carry_kl_timestamps():
    with tempfile.TemporaryDirectory() as tmpdir:
        db = MemoryDB(db_path=os.path.join(tmpdir, "espet.db"))
        try:
            rag = RAGService(db=db)
            rag.get_embedding = lambda text: UNIT_VEC
            db.execute(
                """
                INSERT INTO memory_chunks (user_id, device_id, source_type, source_ref, content, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                ("u", "dev", "fact", "test", "hello", "2026-12-05 06:52:57", "2026-12-05 07:00:00"),
            )
            chunk_id = db.fetchone("SELECT id FROM memory_chunks")["id"]
            db.execute(
                "INSERT INTO vec_memories (chunk_id, embedding) VALUES (?, ?)",
                (chunk_id, sqlite_vec.serialize_float32(UNIT_VEC)),
            )
            db.execute(
                "INSERT INTO action_logs (device_id, tool_name, created_at) VALUES (?, ?, ?)",
                ("dev", "gpio_write", "2026-12-05 06:52:57"),
            )

            (item,) = rag.list_memories("dev")
            assert item["created_at"] == "2026-12-05T14:52:57+08:00"
            assert item["updated_at"] == "2026-12-05T15:00:00+08:00"
            assert rag.get_memory(chunk_id)["created_at"] == "2026-12-05T14:52:57+08:00"
            assert rag.search("hello", device_id="dev")["results"][0]["created_at"] == "2026-12-05T14:52:57+08:00"
            (action,) = rag.list_recent_actions("dev")
            assert action["created_at"] == "2026-12-05T14:52:57+08:00"
        finally:
            db.close()


def test_calendar_event_time_is_spoken_in_kl():
    assert _format_event_time("2026-12-05T06:30:00Z") == ("2:30 PM", "14:30")
