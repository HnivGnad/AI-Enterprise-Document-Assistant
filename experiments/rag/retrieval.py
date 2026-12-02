"""Benchmark real PostgreSQL and Qdrant retrieval on the pinned RAG pilot."""

import argparse
import json
import math
import platform
from hashlib import sha256
from pathlib import Path
from statistics import mean
from time import perf_counter

import torch

from app.ai.embeddings.minilm import MiniLMEmbedder
from app.ai.retrieval.rerank import RERANKER_MODEL, RERANKER_REVISION
from app.schemas.search import SearchRequest
from experiments.rag.lab import VARIANTS, LabIndex, indexed_lab
from experiments.rag.pilot import PILOT_PATH, Case, load_pilot

K = 5


def matching_spans(
    case: Case, document: str, locator: str | None, text: str
) -> set[int]:
    return {
        index
        for index, span in enumerate(case.evidence)
        if span.document_id == document
        and span.locator == locator
        and span.quote in text
    }


def score_ranking(case: Case, lab: LabIndex, hits) -> dict:
    ranked = [
        matching_spans(
            case,
            lab.documents[hit.document_id],
            hit.locator.reference if hit.locator else None,
            hit.excerpt,
        )
        for hit in hits[:K]
    ]
    relevance = [bool(matches) for matches in ranked]
    coverage = set().union(*ranked)
    relevant_count = sum(
        bool(
            matching_spans(
                case, lab.documents[chunk.document_id], chunk.locator, chunk.content
            )
        )
        for chunk in lab.chunks.values()
    )
    ideal = sum(1 / math.log2(rank + 2) for rank in range(min(K, relevant_count)))
    dcg = sum(
        1 / math.log2(rank + 2) for rank, relevant in enumerate(relevance) if relevant
    )
    return {
        "case": case.id,
        "reference_spans": len(case.evidence),
        "covered_spans": len(coverage),
        "recall_at_5": len(coverage) / len(case.evidence) if case.evidence else None,
        "precision_at_5": sum(relevance) / K if case.evidence else None,
        "mrr_at_5": next(
            (1 / (rank + 1) for rank, relevant in enumerate(relevance) if relevant), 0.0
        )
        if case.evidence
        else None,
        "ndcg_at_5": dcg / ideal if ideal else (0.0 if case.evidence else None),
        "returned": len(hits),
    }


def percentile(samples: list[float], fraction: float) -> float:
    return round(sorted(samples)[max(0, math.ceil(len(samples) * fraction) - 1)], 3)


def benchmark(lab: LabIndex, cases: list[Case], method: str, *, repeat: int) -> dict:
    requests = [
        SearchRequest(
            query=case.question,
            method="hybrid" if method in {"rrf", "rerank"} else method,
            rerank=method == "rerank",
            top_k=K,
            filters=lab.filters,
        )
        for case in cases
    ]
    lab.search.search_result(requests[0])
    samples, rows = [], []
    for iteration in range(repeat):
        for case, request in zip(cases, requests, strict=True):
            started = perf_counter()
            result = lab.search.search_result(request)
            if result.fallback:
                raise RuntimeError(f"Benchmark entered fallback: {result.fallback}")
            hits = result.hits
            elapsed = (perf_counter() - started) * 1000
            samples.append(elapsed)
            if not iteration:
                rows.append(score_ranking(case, lab, hits))
    keys = ("recall_at_5", "precision_at_5", "mrr_at_5", "ndcg_at_5")
    return {
        **{
            key: round(mean(row[key] for row in rows if row[key] is not None), 4)
            for key in keys
        },
        "p50_ms": percentile(samples, 0.50),
        "p95_ms": percentile(samples, 0.95),
        "latency_samples": len(samples),
        "unanswerable_returned_hits": sum(
            not row["reference_spans"] and bool(row["returned"]) for row in rows
        ),
        "cases": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "held_out"], default="dev")
    parser.add_argument("--variant", choices=VARIANTS, action="append")
    parser.add_argument("--repeat", type=int, choices=range(1, 11), default=3)
    parser.add_argument(
        "--method", choices=["bm25", "semantic", "rrf", "rerank"], action="append"
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    torch.set_num_threads(2)
    pilot = load_pilot()
    embedder = MiniLMEmbedder(local_files_only=True)
    embedder.encode(["Warm the pinned evaluation model."])
    report = {
        "dataset": pilot.version,
        "dataset_sha256": sha256(
            PILOT_PATH.read_text(encoding="utf-8").encode("utf-8")
        ).hexdigest(),
        "split": args.split,
        "model": embedder.model_id,
        "revision": embedder.model_revision,
        "max_tokens": embedder.max_tokens,
        "special_tokens": embedder.special_tokens,
        "device": str(torch.__version__) + " CPU, two threads",
        "platform": platform.platform(),
        "excluded": {"CH-03": "384 tokens exceed the pinned model's 256-token limit"},
        "reranker": {"model": RERANKER_MODEL, "revision": RERANKER_REVISION},
        "variants": {},
    }
    cases = [case for case in pilot.cases if case.split == args.split]
    for variant in args.variant or VARIANTS:
        with indexed_lab(pilot, variant, embedder) as lab:
            max_tokens = max(
                len(embedder.offsets(chunk.content)) + embedder.special_tokens
                for chunk in lab.chunks.values()
            )
            assert max_tokens <= (embedder.max_tokens if variant == "CH-02" else 128)
            report["variants"][variant] = {
                "documents": len(lab.documents),
                "chunks": len(lab.chunks),
                "max_total_tokens": max_tokens,
                "index_seconds": round(lab.indexed_seconds, 3),
                "methods": {
                    method: benchmark(lab, cases, method, repeat=args.repeat)
                    for method in (args.method or ("bm25", "semantic"))
                },
            }
            print(
                variant,
                len(lab.chunks),
                {
                    key: {k: v for k, v in value.items() if k != "cases"}
                    for key, value in report["variants"][variant]["methods"].items()
                },
            )
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
