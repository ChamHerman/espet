"""
Memory Router — REST endpoints for Long-Term Memory (SQLite-Vec) & Daily Note Archival (FR-8).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from auth.device_auth import verify_device_key
from services.gateway_settings import gateway_settings
from services.rag_service import rag_service
import config_store as store

logger = logging.getLogger("espet-backend.api.memory")

router = APIRouter(prefix="/api/memory", tags=["memory"])

CONFIRM_DELETE_ALL_PHRASE = "I confirm to delete all my long-term memories."
CONFIRM_DELETE_SELECTED_PHRASE = "I confirm to delete selected long-term memories."


class MemorySettingsRequest(BaseModel):
    allow_agent_memory_delete: bool


class MemoryBatchDeleteRequest(BaseModel):
    device_id: str = Field(default="espet_s3_01", description="Device ID")
    ids: list[int] = Field(..., min_length=1, description="Selected memory chunk IDs to delete")
    confirmation: str = Field(..., min_length=1, description="Exact typed confirmation phrase")


class MemoryClearAllRequest(BaseModel):
    device_id: str = Field(default="espet_s3_01", description="Device ID")
    category: str | None = Field(default=None, description="Optional category filter")
    confirmation: str = Field(..., min_length=1, description="Exact typed confirmation phrase")


class MemoryCreateRequest(BaseModel):
    content: str = Field(..., min_length=1, description="Memory content to save")
    category: str = Field(default="fact", description="Category: fact, preference, event, action, note")
    device_id: str = Field(default="espet_s3_01", description="Device ID")


class MemoryUpdateRequest(BaseModel):
    content: str = Field(..., min_length=1, description="Updated memory content")
    category: str | None = Field(default=None, description="Optional updated category")


class MemoryQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Search query")
    top_k: int = Field(default=3, ge=1, le=20, description="Top matches to return")
    threshold: float = Field(default=0.28, ge=0.0, le=2.0, description="Cosine distance threshold")
    device_id: str = Field(default="espet_s3_01", description="Device ID")


class DailyNoteArchiveRequest(BaseModel):
    note_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$", description="Date string YYYY-MM-DD")
    content: str = Field(..., min_length=1, description="Raw markdown content of daily note")
    device_id: str = Field(default="espet_s3_01", description="Device ID")


@router.get("/list", summary="List long-term memory items")
async def list_memory_items(
    device_id: str = Query("espet_s3_01"),
    category: str | None = Query(None),
    search: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    items = await asyncio.to_thread(
        rag_service.list_memories,
        device_id=device_id,
        source_type=category,
        search=search,
        limit=limit,
        offset=offset,
    )
    total = await asyncio.to_thread(
        rag_service.count_memories,
        device_id=device_id,
        source_type=category,
        search=search,
    )
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "device_id": device_id,
    }


@router.post("/item", summary="Create a long-term memory item")
async def create_memory_item(
    payload: MemoryCreateRequest,
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    try:
        chunk_id = await asyncio.to_thread(
            rag_service.add_memory,
            device_id=payload.device_id,
            content=payload.content,
            source_type=payload.category,
            source_ref="web_ui",
        )
        item = await asyncio.to_thread(rag_service.get_memory, chunk_id)
        return {"ok": True, "id": chunk_id, "item": item}
    except Exception as e:
        logger.error("Failed to create memory item: %r", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/item/{item_id}", summary="Update a long-term memory item")
async def update_memory_item(
    item_id: int,
    payload: MemoryUpdateRequest,
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    try:
        updated = await asyncio.to_thread(
            rag_service.update_memory,
            chunk_id=item_id,
            content=payload.content,
            source_type=payload.category,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Memory item not found")
        item = await asyncio.to_thread(rag_service.get_memory, item_id)
        return {"ok": True, "id": item_id, "item": item}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to update memory item %d: %r", item_id, e)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/settings", summary="Get long-term memory policy settings")
async def get_memory_settings(
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    return {
        "ok": True,
        "allow_agent_memory_delete": gateway_settings.allow_agent_memory_delete(),
        "confirm_delete_all_phrase": CONFIRM_DELETE_ALL_PHRASE,
        "confirm_delete_selected_phrase": CONFIRM_DELETE_SELECTED_PHRASE,
    }


@router.put("/settings", summary="Update long-term memory policy settings")
async def update_memory_settings(
    payload: MemorySettingsRequest,
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    snap = gateway_settings.update({
        "allow_agent_memory_delete": bool(payload.allow_agent_memory_delete),
    })
    logger.info("Updated allow_agent_memory_delete=%s", snap.get("allow_agent_memory_delete"))
    return {
        "ok": True,
        "allow_agent_memory_delete": bool(snap.get("allow_agent_memory_delete", False)),
    }


@router.post("/delete-batch", summary="Batch-delete selected long-term memory items")
async def delete_memory_batch(
    payload: MemoryBatchDeleteRequest,
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    if payload.confirmation.strip() != CONFIRM_DELETE_SELECTED_PHRASE:
        raise HTTPException(
            status_code=400,
            detail=f"Confirmation phrase mismatch. Type exactly: {CONFIRM_DELETE_SELECTED_PHRASE}",
        )
    deleted = await asyncio.to_thread(
        rag_service.delete_memories_by_ids,
        payload.device_id,
        payload.ids,
    )
    return {"ok": True, "deleted_count": deleted, "device_id": payload.device_id}


@router.post("/delete-all", summary="Delete all long-term memory items for a device")
async def delete_all_memories(
    payload: MemoryClearAllRequest,
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    if payload.confirmation.strip() != CONFIRM_DELETE_ALL_PHRASE:
        raise HTTPException(
            status_code=400,
            detail=f"Confirmation phrase mismatch. Type exactly: {CONFIRM_DELETE_ALL_PHRASE}",
        )
    deleted = await asyncio.to_thread(
        rag_service.delete_all_memories,
        payload.device_id,
        category=payload.category,
    )
    return {
        "ok": True,
        "deleted_count": deleted,
        "device_id": payload.device_id,
        "category": payload.category,
    }


@router.delete("/item/{item_id}", summary="Delete a long-term memory item")
async def delete_memory_item(
    item_id: int,
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    deleted = await asyncio.to_thread(rag_service.delete_memory, item_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory item not found")
    return {"ok": True, "deleted": True, "id": item_id}


@router.post("/query", summary="Test semantic vector retrieval")
async def test_memory_query(
    payload: MemoryQueryRequest,
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    try:
        res = await asyncio.to_thread(
            rag_service.search,
            query=payload.query,
            device_id=payload.device_id,
            top_k=payload.top_k,
            threshold=payload.threshold,
        )
        return res
    except Exception as e:
        logger.error("Memory query failed: %r", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/archive", summary="Archive daily notes from SPIFFS (FR-8)")
async def archive_daily_notes(
    payload: DailyNoteArchiveRequest,
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    try:
        count = await asyncio.to_thread(
            rag_service.archive_daily_note,
            device_id=payload.device_id,
            note_date=payload.note_date,
            raw_content=payload.content,
        )
        return {
            "ok": True,
            "archived_date": payload.note_date,
            "chunks_indexed": count,
            "device_id": payload.device_id,
        }
    except Exception as e:
        logger.error("Archive daily note failed: %r", e)
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/sync-from-md", summary="Import and index MEMORY.md content into SQLite-Vec")
async def sync_from_memory_md(
    device_id: str = Query("espet_s3_01"),
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    cfg = store.get_config()
    content = cfg.get("memory_md", "")
    lines = []
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("(empty"):
            continue
        if line.startswith("- ") or line.startswith("* "):
            line = line[2:].strip()
        if len(line) >= 3:
            lines.append(line)

    indexed = 0
    existing = await asyncio.to_thread(rag_service.list_memories, device_id=device_id, limit=200)
    existing_texts = {e["content"].strip().lower() for e in existing}

    for item in lines:
        if item.lower() not in existing_texts:
            await asyncio.to_thread(
                rag_service.add_memory,
                device_id=device_id,
                content=item,
                source_type="fact",
                source_ref="MEMORY.md",
            )
            indexed += 1
            existing_texts.add(item.lower())

    return {"ok": True, "indexed": indexed, "total_lines": len(lines)}


@router.post("/auto-organize", summary="Clean noisy action records and organize memories")
async def auto_organize_memory(
    device_id: str = Query("espet_s3_01"),
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    try:
        cleaned = await asyncio.to_thread(rag_service.delete_noisy_actions, device_id=device_id)
        return {"ok": True, "cleaned_actions": cleaned, "device_id": device_id}
    except Exception as e:
        logger.error("Auto-organize memory failed: %r", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/actions", summary="List recent tool execution traces from action_logs")
async def get_recent_actions(
    device_id: str = Query("espet_s3_01"),
    limit: int = Query(20, ge=1, le=100),
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    try:
        actions = await asyncio.to_thread(rag_service.list_recent_actions, device_id=device_id, limit=limit)
        return {"ok": True, "actions": actions, "count": len(actions), "device_id": device_id}
    except Exception as e:
        logger.error("Failed to list recent actions: %r", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/distill", summary="Distill long-term memories into bounded on-device MEMORY.md")
async def distill_working_memory(
    device_id: str = Query("espet_s3_01"),
    sync_to_device: bool = Query(True),
    max_bytes: int = Query(3000, ge=500, le=8000),
    _key: str = Depends(verify_device_key),
) -> dict[str, Any]:
    try:
        distilled_md = await asyncio.to_thread(
            rag_service.distill_working_memory,
            device_id=device_id,
            max_bytes=max_bytes,
        )
        if sync_to_device:
            store.update_markdown("memory", distilled_md, device_id)
            from api.cloud_router import notify_device_sync
            await notify_device_sync(device_id)

        return {
            "ok": True,
            "distilled_bytes": len(distilled_md.encode("utf-8")),
            "synced": sync_to_device,
            "content": distilled_md,
            "device_id": device_id,
        }
    except Exception as e:
        logger.error("Failed to distill working memory: %r", e)
        raise HTTPException(status_code=500, detail=str(e))
