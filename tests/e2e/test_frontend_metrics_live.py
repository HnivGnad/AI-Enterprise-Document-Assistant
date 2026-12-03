"""Exercise the metrics dashboard against the integrated public API."""

import os
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from streamlit.testing.v1 import AppTest

_APP = Path(__file__).resolve().parents[2] / "frontend" / "app.py"


def _read_metrics(http):
    return http.get("/api/v1/metrics").raise_for_status().json()


def _assert_dashboard(ui, report):
    assert not ui.exception and not ui.error
    operational = report["operational"]
    experiments = report["experiments"]
    generation = experiments["generation"]
    values = {metric.label: metric.value for metric in ui.metric}
    assert values["Total documents"] == f"{operational['documents_total']:,}"
    assert values["Ready documents"] == f"{operational['documents_ready']:,}"
    assert (
        values["Complete cases"]
        == f"{generation['complete']:,} / {generation['cases']:,}"
    )
    assert values["Citation support"] == f"{generation['citation_support']:.1%}"
    assert values["QA P95 latency"] == f"{generation['p95_ms']:,.2f} ms"
    assert f"Synthetic evaluation · {experiments['held_out_cases']:,} cases" in [
        caption.value for caption in ui.caption
    ]
    assert ui.dataframe[0].value.to_dict(orient="records") == [
        {key: row[key] for key in ("method", "recall_at_5", "mrr_at_5", "p95_ms")}
        for row in experiments["retrieval"]
    ]


def test_live_metrics_refresh_updates_only_operational_counts(monkeypatch):
    url = os.environ.get("FRONTEND_TEST_METRICS_API_URL")
    if not url:
        pytest.skip("Set FRONTEND_TEST_METRICS_API_URL to the dedicated integrated API")
    monkeypatch.setenv("DOCUMENT_ASSISTANT_API_URL", url)

    with httpx.Client(base_url=url, timeout=75, trust_env=False) as http:
        before = _read_metrics(http)
        assert before["experiments"]["retrieval"]
        ui = AppTest.from_file(str(_APP), default_timeout=90)
        ui.query_params["view"] = "Metrics"
        _assert_dashboard(ui.run(), before)

        fixture_id = uuid4().hex
        document = (
            http.post(
                "/api/v1/documents",
                files={
                    "file": (
                        f"metrics-{fixture_id}.txt",
                        f"Operations record {fixture_id} verifies the current document count.".encode(),
                        "text/plain",
                    )
                },
            )
            .raise_for_status()
            .json()
        )
        try:
            assert document["status"] == "READY"
            after = _read_metrics(http)
            assert after["experiments"] == before["experiments"]
            for counter in ("documents_total", "documents_ready"):
                assert (
                    after["operational"][counter] == before["operational"][counter] + 1
                )
            ui.button[0].click().run()
            _assert_dashboard(ui, after)
        finally:
            http.delete(f"/api/v1/documents/{document['id']}").raise_for_status()
        ui.button[0].click().run()
        _assert_dashboard(ui, before)


def test_live_hybrid_rerank_and_document_summary_controls(monkeypatch):
    url = os.environ.get("FRONTEND_TEST_METRICS_API_URL")
    if not url:
        pytest.skip("Set FRONTEND_TEST_METRICS_API_URL to the dedicated integrated API")
    monkeypatch.setenv("DOCUMENT_ASSISTANT_API_URL", url)

    policy = "Travel expense reports must be submitted within 14 calendar days of the return date."
    filename = f"p205-policy-{uuid4().hex}.txt"
    with httpx.Client(base_url=url, timeout=75, trust_env=False) as http:
        try:
            ui = AppTest.from_file(str(_APP), default_timeout=90).run()
            docs = ui.tabs[0]
            docs.file_uploader[0].set_value((filename, policy.encode(), "text/plain"))
            next(
                button for button in docs.button if button.label == "Upload and index"
            ).click().run()

            docs = ui.tabs[0]
            next(
                button for button in docs.button if button.label == "Summarize document"
            ).click().run()
            docs = ui.tabs[0]
            assert policy in [item.value for item in docs.text]
            assert f"{filename} · paragraph:1" in [item.value for item in docs.text]

            for method, score in [
                ("hybrid", "Hybrid (RRF) score"),
                ("rerank", "Reranker score"),
            ]:
                search = ui.tabs[1]
                search.text_input[0].input("travel expense reports submitted")
                search.radio[0].set_value(method)
                next(
                    button for button in search.button if button.label == "Search"
                ).click().run()
                search = ui.tabs[1]
                assert not ui.exception and not search.error
                assert f"{filename} · paragraph:1" in [
                    item.value for item in search.text
                ]
                assert any(f"Rank 1 · {score}" in item.value for item in search.caption)
        finally:
            page = http.get("/api/v1/documents").raise_for_status().json()
            for item in page["items"]:
                if item["filename"] == filename:
                    http.delete(f"/api/v1/documents/{item['id']}").raise_for_status()
