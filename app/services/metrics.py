import json
from functools import lru_cache
from pathlib import Path

from app.schemas.metrics import ExperimentMetrics, GenerationMetrics, RetrievalMetrics

REPORTS = Path(__file__).resolve().parents[2] / "experiments" / "rag"
RETRIEVAL_METHODS = ("bm25", "semantic", "rrf", "rerank")


class MetricsUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=1)
def experiment_metrics() -> ExperimentMetrics:
    try:
        retrieval_report = json.loads(
            (REPORTS / "hybrid_held_out_v1.json").read_text(encoding="utf-8")
        )
        generation_report = json.loads(
            (REPORTS / "generation_held_out_v1.json").read_text(encoding="utf-8")
        )
        if (
            retrieval_report["split"] != "held_out"
            or generation_report["split"] != "held_out"
            or retrieval_report["dataset_sha256"] != generation_report["dataset_sha256"]
        ):
            raise ValueError("Incompatible reports")

        # Project explicitly from the aggregate fields. Case records never enter the response.
        qa = generation_report["qa"]["baseline"]["metrics"]
        generation = GenerationMetrics(
            cases=qa["cases"],
            complete=qa["complete"],
            citation_support=qa["citation_support"],
            p95_ms=qa["p95_ms"],
        )
        if generation.complete > generation.cases:
            raise ValueError("Inconsistent QA counts")

        methods = retrieval_report["variants"]["CH-02"]["methods"]
        retrieval = [
            RetrievalMetrics(
                method=method,
                recall_at_5=methods[method]["recall_at_5"],
                mrr_at_5=methods[method]["mrr_at_5"],
                p95_ms=methods[method]["p95_ms"],
            )
            for method in RETRIEVAL_METHODS
        ]
        return ExperimentMetrics(
            held_out_cases=generation.cases, retrieval=retrieval, generation=generation
        )
    except (KeyError, OSError, TypeError, ValueError):
        raise MetricsUnavailable("Experiment metrics unavailable") from None
