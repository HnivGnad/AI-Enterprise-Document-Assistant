"""Run the P2 browser smoke against the dedicated Integration API and Streamlit."""

import os
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

API = "http://127.0.0.1:8015/api/v1"
UI = "http://127.0.0.1:8515"
POLICY = "Travel expense reports must be submitted within 14 calendar days of the return date."
QUESTION = "When must travel expense reports be submitted?"


def tab(page, name):
    page.get_by_role("tab", name=name, exact=True).click()
    pane = page.get_by_role("tabpanel", name=name, exact=True)
    expect(pane).to_be_visible()
    return pane


def metric(page, pane, label, value):
    box = pane.get_by_test_id("stMetric").filter(
        has=page.get_by_text(label, exact=True)
    )
    expect(box.get_by_test_id("stMetricValue")).to_have_text(value)


def check_dashboard(page, expected):
    pane = tab(page, "Metrics")
    pane.get_by_role("button", name="Refresh metrics", exact=True).click()
    experiments = expected["experiments"]
    generation = experiments["generation"]
    expect(pane.get_by_role("heading", name="Operational metrics")).to_be_visible()
    expect(pane.get_by_role("heading", name="Held-out experiments")).to_be_visible()
    expect(
        pane.get_by_text(
            f"Synthetic evaluation · {experiments['held_out_cases']:,} cases"
        )
    ).to_be_visible()
    expect(pane.get_by_test_id("stDataFrame")).to_be_visible()
    metric(
        page, pane, "Total documents", f"{expected['operational']['documents_total']:,}"
    )
    metric(
        page, pane, "Ready documents", f"{expected['operational']['documents_ready']:,}"
    )
    metric(
        page,
        pane,
        "Complete cases",
        f"{generation['complete']:,} / {generation['cases']:,}",
    )
    metric(page, pane, "Citation support", f"{generation['citation_support']:.1%}")
    metric(page, pane, "QA P95 latency", f"{generation['p95_ms']:,.2f} ms")


def search(page, method):
    pane = tab(page, "Search")
    pane.get_by_role("textbox", name="Search query").fill(
        "travel expense reports submitted"
    )
    pane.get_by_text(method, exact=True).click()
    pane.get_by_role("button", name="Search", exact=True).click()
    return pane


def ask(page, question):
    pane = tab(page, "Chat")
    pane.get_by_role("textbox", name="Question about your documents").fill(question)
    pane.get_by_role("button", name="Ask", exact=True).click()
    return pane


def exercise(page, filename):
    page.goto(UI)
    expect(
        page.get_by_role("heading", name="Enterprise Document Assistant")
    ).to_be_visible()
    before = page.request.get(f"{API}/metrics").json()
    assert before["operational"] == {"documents_total": 0, "documents_ready": 0}
    dashboard = page.context.new_page()
    dashboard.goto(f"{UI}/?view=Metrics")
    check_dashboard(dashboard, before)
    print(
        "Browser dashboard rendered live counters and held-out aggregates", flush=True
    )

    docs = tab(page, "Documents")
    docs.locator("input[type=file]").set_input_files(
        {"name": filename, "mimeType": "text/plain", "buffer": POLICY.encode()}
    )
    expect(docs.get_by_text(filename, exact=True).first).to_be_visible()
    docs.get_by_role("button", name="Upload and index", exact=True).click()
    expect(docs.get_by_text("Document uploaded and ready to search.")).to_be_visible()
    (item,) = page.request.get(f"{API}/documents").json()["items"]
    assert item["filename"] == filename and item["status"] == "READY"
    source = f"{filename} · paragraph:1"

    with_item = page.request.get(f"{API}/metrics").json()
    assert with_item == {
        "operational": {"documents_total": 1, "documents_ready": 1},
        "experiments": before["experiments"],
    }
    check_dashboard(dashboard, with_item)
    docs.get_by_role("button", name="Summarize document", exact=True).click()
    expect(docs.get_by_text(source, exact=True)).to_be_visible()
    expect(docs.get_by_text(POLICY, exact=True).first).to_be_visible()

    for method, label in [
        ("Hybrid (RRF)", "Hybrid (RRF) score"),
        ("Hybrid with reranking", "Reranker score"),
    ]:
        results = search(page, method)
        expect(results.get_by_text(f"Rank 1 · {label}")).to_be_visible()
        expect(results.get_by_text(source, exact=True)).to_be_visible()

    chat = ask(page, QUESTION)
    expect(chat.get_by_text(source, exact=True)).to_be_visible()
    expect(chat.get_by_text(f"Document ID: {item['id']}")).to_be_visible()
    expect(chat.get_by_text(POLICY, exact=True).first).to_be_visible()
    chat = ask(page, "What is the deductible for dental coverage?")
    expect(chat.get_by_text("Insufficient evidence", exact=True)).to_be_visible()
    expect(chat.get_by_text(source, exact=True)).to_have_count(0)
    print(
        "Browser verified upload, summary, hybrid/rerank, cited chat and abstention",
        flush=True,
    )

    docs = tab(page, "Documents")
    docs.get_by_text("Confirm deletion", exact=True).click()
    docs.get_by_role("button", name="Delete document", exact=True).click()
    expect(docs.get_by_text("Document deleted.", exact=True)).to_be_visible()
    results = search(page, "Hybrid (RRF)")
    expect(results.get_by_text("No matching passages.", exact=True)).to_be_visible()
    expect(results.get_by_text(source, exact=True)).to_have_count(0)
    assert page.request.get(f"{API}/documents/{item['id']}").status == 404
    assert page.request.get(f"{API}/metrics").json() == before
    check_dashboard(dashboard, before)
    print(
        "Browser verified deletion, no stale search result and restored counters",
        flush=True,
    )


def main():
    filename = f"qa-{uuid4().hex[:8]}.txt"
    expect.set_options(timeout=65000)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=os.environ.get("QA_EDGE_BINARY"), headless=True
        )
        context = browser.new_context()
        context.set_default_timeout(65000)
        page = context.new_page()
        try:
            exercise(page, filename)
            print(f"Browser {browser.version} passed", flush=True)
        finally:
            try:
                listing = page.request.get(f"{API}/documents")
                if listing.ok:
                    for item in listing.json()["items"]:
                        if item["filename"] == filename:
                            result = page.request.delete(
                                f"{API}/documents/{item['id']}"
                            )
                            assert result.status == 204, result.text()
            finally:
                browser.close()


if __name__ == "__main__":
    main()
