import json

from app.services import metrics


def test_experiment_metrics_project_only_held_out_aggregates():
    retrieval = json.loads((metrics.REPORTS / "hybrid_held_out_v1.json").read_bytes())
    generation = json.loads(
        (metrics.REPORTS / "generation_held_out_v1.json").read_bytes()
    )
    methods = retrieval["variants"]["CH-02"]["methods"]
    qa = generation["qa"]["baseline"]["metrics"]

    assert metrics.experiment_metrics().model_dump() == {
        "held_out_cases": qa["cases"],
        "retrieval": [
            {
                "method": method,
                **{
                    key: methods[method][key]
                    for key in ("recall_at_5", "mrr_at_5", "p95_ms")
                },
            }
            for method in ("bm25", "semantic", "rrf", "rerank")
        ],
        "generation": {
            key: qa[key] for key in ("complete", "cases", "citation_support", "p95_ms")
        },
    }


def test_metrics_unavailable_response_does_not_expose_report_path(
    request_api, monkeypatch, tmp_path
):
    monkeypatch.setattr(metrics, "REPORTS", tmp_path / "private-benchmark-folder")
    metrics.experiment_metrics.cache_clear()
    try:
        response = request_api("GET", "/api/v1/metrics")
        assert response.status_code == 503
        assert response.json() == {"detail": "Metrics service unavailable"}
    finally:
        metrics.experiment_metrics.cache_clear()
