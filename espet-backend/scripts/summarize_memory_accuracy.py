"""Turn a benchmark_memory_accuracy.py CSV into reproducible Markdown tables."""

import argparse
import csv
from collections import Counter, defaultdict
from statistics import quantiles


def load(path):
    groups = defaultdict(list)
    with open(path, encoding="utf-8", newline="") as evidence:
        for row in csv.DictReader(evidence):
            for key in ("total_rows", "owner_rows", "db_bytes", "target_id", "hit_rank", "exact_rank", "returned"):
                row[key] = int(row[key])
            groups[row["workload"], row["total_rows"]].append(row)
    return groups


def table(headers, rows):
    for row in (headers, ("---",) * len(headers), *rows):
        print("| " + " | ".join(map(str, row)) + " |")
    print()


def corpus_summary(groups, workload):
    checkpoints = sorted(total for name, total in groups if name == workload)
    if not checkpoints:
        raise ValueError(f"missing {workload} checkpoints")
    print(f"### {workload.capitalize()}\n")
    stages = []
    for total in checkpoints:
        rows = groups[workload, total]
        close, loose, verbatim = ([r for r in rows if r["wording"] == kind]
                                  for kind in ("close", "loose", "verbatim"))
        service_p95 = quantiles([float(r["service_ms"]) for r in rows], n=100, method="inclusive")[94]
        http_p95 = quantiles([float(r["http_ms"]) for r in rows], n=100, method="inclusive")[94]
        stages.append((
            f"{total:,}", score(close, 1), score(close), score(loose), score(verbatim),
            f"{service_p95:.2f}", f"{http_p95:.2f}", f"{rows[0]['db_bytes'] / 2**20:.2f}",
        ))
    table(("Rows", "Close R@1", "Close R@3", "Loose R@3", "Verbatim R@3",
           "Service p95 (ms)", "HTTP p95 (ms)", "DB (MiB)"), stages)

    causes = []
    for total in dict.fromkeys((checkpoints[0], checkpoints[-1])):
        rows = groups[workload, total]
        for wording in ("close", "loose", "verbatim"):
            counts = Counter(r["outcome"] for r in rows if r["wording"] == wording)
            causes.append((f"{total:,}", wording, *(counts[cause] for cause in (
                "hit", "rank", "threshold", "api_vs_in_device_reference", "boundary",
            ))))
    table(("Rows", "Wording", "Hits", "Rank misses", "Cutoff misses", "Reference mismatches", "Boundaries"), causes)


def score(rows, k=3):
    return f"{sum(0 < r['hit_rank'] <= k for r in rows)}/{len(rows)}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", help="path to the per-query evidence")
    args = parser.parse_args()
    groups = load(args.csv)
    for workload in ("background", "confusable"):
        corpus_summary(groups, workload)
    foreign = [r for (name, _), rows in groups.items() if name == "other_device" for r in rows]
    if not foreign:
        raise ValueError("missing cross-device control")
    print("### Cross-device control\n")
    table(("Total rows", "Foreign rows", "Exact owner rank", "Returned", "Target found"), [
        (r["total_rows"], r["total_rows"] - r["owner_rows"], r["exact_rank"], r["returned"],
         "yes" if r["hit_rank"] else "no") for r in sorted(foreign, key=lambda r: r["total_rows"])
    ])


if __name__ == "__main__":
    main()
