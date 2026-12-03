from pathlib import Path

import httpx
from streamlit.testing.v1 import AppTest

from frontend import api_client
from frontend.api_client import APIClient

_APP = Path(__file__).resolve().parents[2] / "frontend" / "app.py"


def test_metrics_view_uses_only_get_metrics_and_keeps_experiments_separate(monkeypatch):
    requests = []

    def send(request):
        requests.append((request.method, request.url.path))
        return httpx.Response(
            200,
            json={
                "operational": {
                    "documents_total": 100 + len(requests),
                    "documents_ready": 95,
                },
                "experiments": {
                    "held_out_cases": 18,
                    "retrieval": [
                        {
                            "method": "semantic",
                            "recall_at_5": 0.9,
                            "mrr_at_5": 0.83,
                            "p95_ms": 52.2,
                        },
                        {
                            "method": "rrf",
                            "recall_at_5": 1.0,
                            "mrr_at_5": 0.99,
                            "p95_ms": 61.4,
                        },
                    ],
                    "generation": {
                        "complete": 14,
                        "cases": 18,
                        "citation_support": 0.95,
                        "p95_ms": 726.3,
                    },
                    "future_aggregate": 5,
                },
            },
        )

    with httpx.Client(
        base_url="http://test.local", transport=httpx.MockTransport(send)
    ) as http:
        monkeypatch.setattr(api_client, "APIClient", lambda _: APIClient(http))
        ui = AppTest.from_file(str(_APP))
        ui.query_params["view"] = "Metrics"
        ui.run()

        assert not ui.exception
        assert requests == [("GET", "/api/v1/metrics")]
        assert [heading.value for heading in ui.subheader] == [
            "Operational metrics",
            "Held-out experiments",
        ]
        metrics = {metric.label: metric.value for metric in ui.metric}
        assert metrics == {
            "Total documents": "101",
            "Ready documents": "95",
            "Complete cases": "14 / 18",
            "Citation support": "95.0%",
            "QA P95 latency": "726.30 ms",
        }
        assert ui.dataframe[0].value.to_dict(orient="records")[1] == {
            "method": "rrf",
            "recall_at_5": 1.0,
            "mrr_at_5": 0.99,
            "p95_ms": 61.4,
        }

        ui.button[0].click().run()
        assert not ui.exception
        assert requests == [("GET", "/api/v1/metrics")] * 2
        current = {metric.label: metric.value for metric in ui.metric}
        assert current == {**metrics, "Total documents": "102"}


def test_metrics_service_error_is_bounded_and_can_be_retried(monkeypatch):
    requests = []

    def send(request):
        assert request.method == "GET" and request.url.path == "/api/v1/metrics"
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(503, json={"detail": "PRIVATE database detail"})
        return httpx.Response(
            200,
            json={
                "operational": {"documents_total": 0, "documents_ready": 0},
                "experiments": {
                    "held_out_cases": 0,
                    "retrieval": [],
                    "generation": {
                        "complete": 0,
                        "cases": 0,
                        "citation_support": 0.0,
                        "p95_ms": 0.0,
                    },
                },
            },
        )

    with httpx.Client(
        base_url="http://test.local", transport=httpx.MockTransport(send)
    ) as http:
        monkeypatch.setattr(api_client, "APIClient", lambda _: APIClient(http))
        ui = AppTest.from_file(str(_APP))
        ui.query_params["view"] = "Metrics"
        ui.run()
        assert (
            ui.error[0].value == "A required service is unavailable. Try again shortly."
        )
        assert not ui.metric

        ui.button[0].click().run()
        assert not ui.exception and not ui.error
        assert ui.metric[0].value == "0"
        assert ui.info[0].value == "No retrieval results are available."
