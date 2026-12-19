"""Document-level retrieval evaluation, independent from answer quality."""

from __future__ import annotations

import argparse
import json
import math
import platform
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter


def score_ranking(relevant: Iterable[str], ranked: Iterable[str], k: int) -> dict[str, float]:
    """Score unique document IDs, preserving their order after deduplication."""
    if k <= 0:
        raise ValueError("k must be positive")
    targets = set(relevant)
    if not targets:
        raise ValueError("at least one relevant document is required")
    unique = list(dict.fromkeys(ranked))[:k]
    found = len(targets.intersection(unique))
    reciprocal_rank = next((1.0 / rank for rank, item in enumerate(unique, 1) if item in targets), 0.0)
    return {"recall": found / len(targets), "reciprocal_rank": reciprocal_rank}


def percentile(values: list[float], percent: float) -> float:
    """Nearest-rank percentile; inputs are observed values, not estimates."""
    if not values or not 0 < percent <= 100:
        raise ValueError("nonempty values and a percentile in (0, 100] are required")
    return sorted(values)[math.ceil(percent / 100 * len(values)) - 1]


def evaluate(
    cases: list[dict], search: Callable[[str, int], Iterable[str]], limit: int = 10
) -> dict:
    """Evaluate labeled, in-scope cases. Search failures abort instead of biasing scores."""
    if limit < 10:
        raise ValueError("limit must be at least 10")
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("case IDs must be unique")
    scored = []
    skipped = []
    for case in cases:
        relevant = case["relevant_documents"]
        if not relevant:
            skipped.append({"id": case["id"], "category": case["category"]})
            continue
        started = perf_counter()
        ranking = list(search(case["query"], limit))
        elapsed_ms = (perf_counter() - started) * 1000
        at5 = score_ranking(relevant, ranking, 5)
        at10 = score_ranking(relevant, ranking, 10)
        scored.append({
            "id": case["id"], "category": case["category"], "retrieved_documents": ranking,
            "recall_at_5": at5["recall"], "recall_at_10": at10["recall"],
            "reciprocal_rank_at_10": at10["reciprocal_rank"], "latency_ms": elapsed_ms,
        })
    if not scored:
        raise ValueError("dataset has no cases with relevant documents")
    count = len(scored)
    latencies = [row["latency_ms"] for row in scored]
    return {
        "count": count,
        "skipped": skipped,
        "recall_at_5": sum(row["recall_at_5"] for row in scored) / count,
        "recall_at_10": sum(row["recall_at_10"] for row in scored) / count,
        "mrr_at_10": sum(row["reciprocal_rank_at_10"] for row in scored) / count,
        "latency_ms_p50": percentile(latencies, 50),
        "latency_ms_p95": percentile(latencies, 95),
        "cases": scored,
    }


def load_cases(path: str | Path) -> list[dict]:
    with Path(path).open(encoding="utf-8") as source:
        return json.load(source)


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure document-level retrieval baselines")
    parser.add_argument("--dataset", default="data/evaluation/queries.json")
    parser.add_argument("--output", help="Write JSON report to this path; default: stdout")
    parser.add_argument("--mode", choices=["all", "dense", "keyword", "hybrid"], default="all")
    options = parser.parse_args()

    from dotenv import load_dotenv

    from enterprise_kb.retrieval import RetrievalService

    load_dotenv()
    service = RetrievalService()
    modes = ["dense", "keyword", "hybrid"] if options.mode == "all" else [options.mode]
    cases = load_cases(options.dataset)
    reports = {}
    for mode in modes:
        def search(query: str, limit: int, selected_mode=mode) -> list[str]:
            return [
                result["document_id"]
                for result in service.search(query, mode=selected_mode, limit=limit, rerank=False)
            ]

        reports[mode] = evaluate(cases, search)
    output = {
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset": options.dataset,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "notes": (
            "Document-level metrics after deduplicating the top 10 retrieved chunks; "
            "reranking disabled. Latency includes any cold model load. "
            "Unlabeled out-of-domain and ticket cases are excluded; evaluate refusal separately."
        ),
        "modes": reports,
    }
    rendered = json.dumps(output, indent=2, ensure_ascii=False) + "\n"
    if options.output:
        output_path = Path(options.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
