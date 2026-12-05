# ESPET long-term memory retrieval accuracy

**No universal record-count cutoff was found.** With unrelated growth, close paraphrases stayed at **48/48** Recall@3 through **50,000 records**. With similarly named same-device memories, the first close-paraphrase loss was at **137 records** (47/48), falling to **26/48 (54.2%)** at 50,000. In a separate cross-device control, **50 closer foreign records** hid the correct memory at **51 total records**. These are three different results: storage capacity, semantic ranking, and candidate filtering are not the same limit.

## Results

| Records per device | Background close R@3 | Confusable close R@3 | Background loose R@3 | Confusable loose R@3 |
| ---: | ---: | ---: | ---: | ---: |
| 48 | 48/48 | 48/48 | 4/48 | 4/48 |
| 64 | 48/48 | 48/48 | 4/48 | 4/48 |
| 80 | 48/48 | 48/48 | 4/48 | 4/48 |
| 96 | 48/48 | 48/48 | 4/48 | 4/48 |
| 128 | 48/48 | 48/48 | 4/48 | 4/48 |
| 136 (onset check) | 48/48 | 48/48 | 4/48 | 4/48 |
| **137 (onset check)** | 48/48 | **47/48** | 4/48 | 4/48 |
| 250 | 48/48 | 39/48 | 4/48 | 2/48 |
| 500 | 48/48 | 36/48 | 4/48 | 2/48 |
| 1,000 | 48/48 | 33/48 | 4/48 | 1/48 |
| 2,500 | 48/48 | 29/48 | 4/48 | 0/48 |
| 5,000 | 48/48 | 27/48 | 4/48 | 0/48 |
| 10,000 | 48/48 | 26/48 | 4/48 | 0/48 |
| 25,000 | 48/48 | 26/48 | 4/48 | 0/48 |
| 50,000 | 48/48 | 26/48 | 4/48 | 0/48 |

Close-paraphrase R@1 was already **46/48** at baseline. It stayed there in the background workload; in the confusable workload it was **41/48** at 80 records (the first sampled R@1 decline) and **26/48** at 50,000. All six verbatim controls were returned first at every same-device checkpoint.

Both workloads successfully stored 50,000 chunks and 50,000 vectors each. At that checkpoint the databases occupied **85.12 MiB** (background) and **85.89 MiB** (confusable), from SQLite page count × page size, excluding WAL sidecars. Loopback HTTP p95 was **104.48 ms** and **105.15 ms**, respectively, versus **30.82 ms** and **32.21 ms** at 10,000. This is one local, warm run; latency is hardware- and load-dependent.

## Why recall fell

1. **Similar facts outranked the right fact.** For “Where is the prototype for project Juniper displayed?”, the correct record (`41`, north lobby) was third at 136 rows. Adding record `137` about *Juniper North Bridge* pushed it to fourth. The target's cosine distance stayed **0.2292881**, inside the `0.28` cutoff. The exhaustive reference identified the transition, and a separate HTTP run confirmed both sides. At 50,000 confusable records, all **22** close-paraphrase misses were outside the exhaustive top three. No same-device target-hit disagreements with the reference were observed.
2. **The cutoff can reject a correct result even in a small database.** At 48 records, all **44** missed loose paraphrases had a target in the exhaustive top three, but beyond the `0.28` distance cutoff. The unrelated growth run did not recover any. At 50,000 confusable records, 42 loose targets were outside the top three; the other six were in the top three but beyond the cutoff.
3. **The global candidate cap can hide the owner's best match.** The owner target remained rank one among owner rows, at cosine distance **0.2165158**. The query returned it with 49 closer foreign rows (50 total), but returned nothing with 50 closer foreign rows (51 total). The global `vec0` KNN filled all 50 slots before the join discarded the foreign rows. No foreign record was returned. This is a retrieval failure under contention for the candidate list, not an SQLite storage limit.

## Method

The test measured whether `POST /api/memory/query` returned the **one labeled record** containing the answer. Recall@1 (R@1) requires that record first; Recall@3 (R@3) requires it anywhere in the first three results. These are retrieval scores, not LLM answer accuracy. The benchmark uses the repo's default `top_k=3` and maximum cosine distance `0.28` (minimum cosine similarity `0.72`), the production `RAGService`, FastEmbed `BAAI/bge-small-en-v1.5`, and SQLite's `vec0` table with 384-dimensional float32 cosine vectors.

Two fresh, single-device databases started with the same 48 labeled facts about eight fictional projects. Each checkpoint used the same 48 close paraphrases, 48 looser phrasings, and six verbatim controls. Each label names the exact project and fact type, so a fact for a similarly named project is not a correct answer. The background run grew with unrelated everyday notes. The confusable run grew with facts of the same types about similarly named projects, e.g. `Juniper` versus `Juniper North Annex`. The third database held one owner fact and a growing number of foreign-device records deliberately closer to the query. It tests whether foreign results consume the candidate list, not how likely that situation is in practice.

The script inserted the labeled facts through `RAGService.add_memory` and bulk-loaded the generated records into the production schema using the same embedding model. It checked the chunk count, vector count, and owner-row count at every stage. An independent exhaustive cosine calculation ranked each target against all the stored owner vectors, without the API cutoff or candidate cap. The raw evidence records both the API hit position and the target's exhaustive rank and distance. A miss is attributed to rank first if three or more owner vectors scored closer; otherwise, the distance cutoff is tested. Numerical boundaries are marked separately. Agreement here means agreement on **whether the labeled target was returned**, not that every returned neighbor was checked for relevance.

The API ran over real HTTP on `127.0.0.1` with the production query route and device-key check. Only that route was mounted; all databases and settings used a disposable working directory. No live memory, device, or accounts were used. This run used Windows x64, 16 logical CPUs, Python 3.13.5, SQLite 3.49.1, sqlite-vec 0.1.9, FastEmbed 0.9.1, and NumPy 2.5.4. The corpus seed was `1729`. FastEmbed used four CPU threads per ONNX session; this is a benchmark runtime setting, not a production configuration change.

## Product implications

- **Scope the candidate search to the device.** In [`RAGService.search`](../espet-backend/services/rag_service.py#L373-L401), the `vec0` query uses `k = max(top_k * 5, 50)`, while `device_id` is on the joined `memory_chunks` table. Move the device constraint into the KNN search itself, for example with [sqlite-vec metadata or partition keys](https://alexgarcia.xyz/sqlite-vec/features/vec0.html). Overfetching more candidates would move the failure point, not eliminate it.
- **Improve ranking for entity-specific memories.** Evaluate exact project or person name matching alongside vector similarity, or rerank a larger eligible candidate set. Evaluate threshold changes on held-out paraphrases and queries with no matching fact: a looser cutoff may recover correct results but also return unrelated ones. A looser cutoff cannot recover a target already ranked below the returned top three.
- **Define capacity with both recall and latency.** Set a product recall target for a representative corpus and a p95 latency budget on the deployment hardware. This test is synthetic, English-only and single-client. It does not test concurrent writes, chat answer accuracy, multilingual memory, ingestion deduplication, or disk exhaustion. The largest passing insert is a verified lower bound on storage capacity, not [SQLite's implementation limit](https://www.sqlite.org/limits.html) or a universal accuracy guarantee.

## Reproduce

From the repository root with the backend virtual environment installed (PowerShell):

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$py = '.\espet-backend\venv\Scripts\python.exe'
& $py .\espet-backend\scripts\benchmark_memory_accuracy.py --output .\memory_accuracy_rerun.csv
& $py .\espet-backend\scripts\summarize_memory_accuracy.py .\memory_accuracy_rerun.csv
```

The FastEmbed model may download on first use. The output path must not exist. For a smoke run append `--sizes 64`; the script always includes the 48-record baseline and the separate device control. To extend the study, pass checkpoints such as `--sizes 1000 10000 50000 100000`. Use `--embedding-threads 0` to restore FastEmbed's runtime thread default. On Linux/macOS use `espet-backend/venv/bin/python` and set `OPENBLAS_NUM_THREADS=1` in the shell environment.

To reproduce the exact observed onset separately, run the benchmark with `--sizes 136 137 --output .\memory_accuracy_onset_rerun.csv`.

[Raw 50,000-record run](long_term_memory_accuracy.csv) · [Raw onset check](long_term_memory_onset.csv) · [Benchmark](../espet-backend/scripts/benchmark_memory_accuracy.py) · [Corpus and labels](../espet-backend/scripts/memory_accuracy_workload.py) · [Table generator](../espet-backend/scripts/summarize_memory_accuracy.py)
