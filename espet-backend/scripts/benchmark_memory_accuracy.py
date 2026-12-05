"""Load disposable sqlite-vec memories and benchmark the production query route over loopback."""

from __future__ import annotations

import argparse
import csv
import os
import platform
import secrets
import socket
import sqlite3
import sys
import tempfile
from contextlib import contextmanager
from importlib.metadata import version
from itertools import islice
from pathlib import Path
from threading import Thread
from time import perf_counter, sleep

import httpx
import numpy as np
import uvicorn
from fastapi import FastAPI
from fastembed import TextEmbedding

from memory_accuracy_workload import SEED, TARGETS, Probe, distractors, probes, target_memories

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SIZES = (48, 64, 80, 96, 128, 250, 500, 1_000, 2_500, 5_000, 10_000, 25_000, 50_000)
DEVICE = "benchmark-owner"
OTHER = "benchmark-other-device"
TOP_K = 3
THRESHOLD = 0.28
EPSILON = 1e-6  # Ties / numerical boundary of float32 cosine comparisons.
BATCH = 128


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=SIZES, help="same-device row counts to sample")
    parser.add_argument("--embedding-threads", type=int, default=4,
                        help="FastEmbed CPU threads; 0 uses the backend's runtime default")
    parser.add_argument("--output", type=Path, required=True, help="new per-query CSV file (never overwrites)")
    args = parser.parse_args()
    if min(args.sizes) < TARGETS:
        parser.error(f"sizes must be at least {TARGETS} to fit all labeled targets")
    if args.embedding_threads < 0:
        parser.error("embedding threads cannot be negative")
    args.sizes = sorted({TARGETS, *args.sizes})
    return args


@contextmanager
def local_api(route, key):
    app = FastAPI()
    app.router.routes.append(route)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="off", ws="none"))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = perf_counter() + 10
            while not server.started:
                if not thread.is_alive() or perf_counter() > deadline:
                    raise RuntimeError("Could not start isolated loopback API")
                sleep(0.01)
            print(f"Production POST /api/memory/query mounted at {url}", flush=True)
            with httpx.Client(base_url=url, headers={"Authorization": f"Bearer {key}"},
                              trust_env=False, timeout=60) as client:
                yield client
        finally:
            server.should_exit = True
            thread.join(timeout=5)


def normalize(vectors):
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors


def insert_batch(db, texts, vectors, device):
    """Bulk load the same chunk/vector pairs as add_memory, one transaction per batch."""
    conn = db.get_conn()
    cur = conn.cursor()
    with conn:
        for text, vector in zip(texts, vectors, strict=True):
            cur.execute(
                "INSERT INTO memory_chunks (user_id, device_id, source_type, source_ref, content, metadata_json) "
                "VALUES ('default_user', ?, 'fact', 'accuracy_benchmark', ?, '{}')",
                (device, text),
            )
            cur.execute("INSERT INTO vec_memories (chunk_id, embedding) VALUES (?, ?)",
                        (cur.lastrowid, vector.astype('<f4', copy=False).tobytes()))


def measure(client, workload, total, owner_rows, db_bytes, probe, target_id, distance, rank, last_tied_rank):
    t0 = perf_counter()
    response = client.post("/api/memory/query", json={
        "query": probe.query, "device_id": DEVICE, "top_k": TOP_K, "threshold": THRESHOLD,
    })
    http_ms = (perf_counter() - t0) * 1000
    response.raise_for_status()
    result = response.json()
    ids = [r["id"] for r in result["results"]]
    hit_rank = ids.index(target_id) + 1 if target_id in ids else 0
    if abs(distance - THRESHOLD) <= EPSILON or rank <= TOP_K < last_tied_rank:
        cause = "boundary"
    elif bool(hit_rank) != (distance < THRESHOLD and rank <= TOP_K):
        cause = "api_vs_in_device_reference"
    elif hit_rank:
        cause = "hit"
    elif rank > TOP_K:
        cause = "rank"
    else:
        cause = "threshold"
    return {
        "workload": workload, "total_rows": total, "owner_rows": owner_rows, "db_bytes": db_bytes,
        "wording": probe.wording, "target_id": target_id, "hit_rank": hit_rank, "returned": len(ids),
        "result_ids": " ".join(map(str, ids)), "exact_rank": rank, "last_tied_rank": last_tied_rank,
        "exact_distance": f"{distance:.7f}", "outcome": cause,
        "service_ms": result["latency_ms"], "http_ms": round(http_ms, 3),
    }


def snapshot(db, total, owner_rows):
    conn = db.get_conn()
    chunks = conn.execute("SELECT COUNT(*) FROM memory_chunks").fetchone()[0]
    vectors = conn.execute("SELECT COUNT(*) FROM vec_memories").fetchone()[0]
    owner = conn.execute("SELECT COUNT(*) FROM memory_chunks WHERE device_id = ?", (DEVICE,)).fetchone()[0]
    if (chunks, vectors, owner) != (total, total, owner_rows):
        raise RuntimeError(f"Row counts disagree: chunks={chunks}, vectors={vectors}, owner={owner}")
    return conn.execute("PRAGMA page_count").fetchone()[0] * conn.execute("PRAGMA page_size").fetchone()[0]


def summarize(rows):
    workload, total = rows[0]["workload"], rows[0]["total_rows"]
    summaries = []
    for wording in dict.fromkeys(row["wording"] for row in rows):
        group = [r for r in rows if r["wording"] == wording]
        hits = sum(bool(r["hit_rank"]) for r in group)
        summaries.append(f"{wording} R@3={hits}/{len(group)}")
    p95 = np.quantile([r["service_ms"] for r in rows], 0.95)
    print(f"{workload:11s} {total:>7,d} rows | {' | '.join(summaries)} | p95 service {p95:.2f} ms", flush=True)


def single_device(rag, client, workload, sizes, saved, query_probes, emit):
    db = rag.db
    ids = [rag.add_memory(DEVICE, text, source_ref="accuracy_benchmark") for text in saved]
    conn = db.get_conn()
    targets = normalize(np.stack([
        np.frombuffer(row[0], dtype='<f4')
        for row in conn.execute("SELECT embedding FROM vec_memories ORDER BY chunk_id")
    ]))
    queries = normalize(np.asarray([rag.get_embedding(p.query) for p in query_probes], dtype=np.float32))
    target_indices = np.array([p.target for p in query_probes])
    d = 1 - queries @ targets.T
    distances = d[np.arange(len(query_probes)), target_indices].clip(0, 2)
    lower = distances[:, None] - EPSILON
    upper = distances[:, None] + EPSILON
    before = np.count_nonzero(d < lower, axis=1)
    at_or_before = np.count_nonzero(d <= upper, axis=1)

    corpus = distractors(workload)
    size = len(ids)
    for total in sizes:
        while size < total:
            texts = list(islice(corpus, min(BATCH, total - size)))
            vectors = np.stack(list(rag.model.embed(texts, batch_size=BATCH)))
            insert_batch(db, texts, vectors, DEVICE)
            d = 1 - queries @ normalize(vectors).T
            before += np.count_nonzero(d < lower, axis=1)
            at_or_before += np.count_nonzero(d <= upper, axis=1)
            size += len(texts)
        db_bytes = snapshot(db, total, total)
        emit([
            measure(client, workload, total, total, db_bytes, probe, ids[probe.target],
                    float(distances[i]), int(before[i]) + 1, int(at_or_before[i]))
            for i, probe in enumerate(query_probes)
        ])


def other_device(rag, client, saved, query_probes, emit):
    probe = next(probe for probe in query_probes if probe.wording == "close")
    target_id = rag.add_memory(DEVICE, saved[probe.target], source_ref="accuracy_benchmark")
    vector = np.asarray(rag.get_embedding(probe.query), dtype=np.float32)
    conn = rag.db.get_conn()
    distance = conn.execute("SELECT vec_distance_cosine(embedding, ?) FROM vec_memories WHERE chunk_id = ?",
                            (vector.astype('<f4', copy=False).tobytes(), target_id)).fetchone()[0]
    if not 0 < distance < THRESHOLD:
        raise RuntimeError(f"Isolation control requires a retrievable non-identical target; got {distance}")
    previous = 0
    for foreign in (0, 1, 48, 49, 50, 51, 100):
        added = foreign - previous
        insert_batch(rag.db, (probe.query for _ in range(added)), (vector for _ in range(added)), OTHER)
        total = foreign + 1
        row = measure(client, "other_device", total, 1, snapshot(rag.db, total, 1),
                      probe, target_id, distance, 1, 1)
        if row["returned"] != bool(row["hit_rank"]):
            raise RuntimeError("Search returned a foreign-device record")
        emit([row])
        previous = foreign


def run(args, output):
    # Imports instantiate the production singleton and read relative .env settings.
    # main() places the whole benchmark in a fresh temp directory first.
    from api import memory_router
    from config import settings
    from services.memory_db import MemoryDB
    from services import rag_service as rag_module

    memory_router.rag_service.db.close()
    if args.embedding_threads:
        rag_module._embedding_model = TextEmbedding("BAAI/bge-small-en-v1.5", threads=args.embedding_threads)
    settings.device_api_key = secrets.token_urlsafe(32)
    route, = (r for r in memory_router.router.routes if r.path == "/api/memory/query")
    saved = target_memories()
    query_probes = probes(saved)
    writer = None

    def emit(rows):
        nonlocal writer
        if writer is None:
            writer = csv.DictWriter(output, fieldnames=rows[0].keys())
            writer.writeheader()
        writer.writerows(rows)
        output.flush()
        summarize(rows)

    print(f"{platform.system()} {platform.processor()}, {os.cpu_count()} logical CPUs; "
          f"Python {platform.python_version()}, SQLite {sqlite3.sqlite_version}, "
          f"sqlite-vec {version('sqlite-vec')}, fastembed {version('fastembed')}, "
          f"numpy {version('numpy')}; seed={SEED}, k={TOP_K}, threshold={THRESHOLD}, "
          f"embedding threads={args.embedding_threads or 'runtime default'}", flush=True)
    with local_api(route, settings.device_api_key) as client:
        for workload in ("background", "confusable", "other_device"):
            db = MemoryDB(f"{workload}.db")
            rag = memory_router.rag_service = rag_module.RAGService(db)
            try:
                rag.get_embedding("warm up the embedding model")
                if workload == "other_device":
                    other_device(rag, client, saved, query_probes, emit)
                else:
                    single_device(rag, client, workload, args.sizes, saved, query_probes, emit)
            finally:
                db.close()


def main():
    args = parse_args()
    with args.output.open("x", encoding="utf-8", newline="") as output, tempfile.TemporaryDirectory() as workdir:
        cwd = Path.cwd()
        os.chdir(workdir)
        try:
            run(args, output)
        finally:
            os.chdir(cwd)


if __name__ == "__main__":
    main()
