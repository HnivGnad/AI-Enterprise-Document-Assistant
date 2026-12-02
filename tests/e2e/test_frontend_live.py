"""Opt-in Streamlit interaction test against a dedicated real FastAPI stack."""

import os
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import httpx
import pymupdf
import pytest
from docx import Document
from streamlit.testing.v1 import AppTest

_POLICY = "Travel expense reports must be submitted within 14 calendar days of the return date."


def _fixtures(prefix):
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        assert page.insert_textbox(pymupdf.Rect(50, 50, 550, 250), _POLICY) >= 0
        pdf_data = pdf.tobytes()

    docx = Document()
    docx.add_paragraph("Warehouse inventories are recorded using barcode scanners.")
    buffer = BytesIO()
    docx.save(buffer)
    return [
        (f"{prefix}-travel.pdf", pdf_data, "application/pdf"),
        (
            f"{prefix}-warehouse.docx",
            buffer.getvalue(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        (
            f"{prefix}-botany.txt",
            b"Botanical specimens undergo a chlorophyll fluorescence assay.",
            "text/plain",
        ),
    ]


def _run(ui):
    ui.run()
    assert not ui.exception
    return ui


def _button(tab, label):
    return next(button for button in tab.button if button.label == label)


def _text(tab):
    return [element.value for element in tab.text]


def test_streamlit_upload_search_chat_and_delete(monkeypatch):
    url = os.environ.get("FRONTEND_TEST_API_URL")
    if not url:
        pytest.skip("Set FRONTEND_TEST_API_URL to the dedicated live FastAPI service")

    monkeypatch.setenv("DOCUMENT_ASSISTANT_API_URL", url)
    app = Path(__file__).resolve().parents[2] / "frontend" / "app.py"
    fixtures = _fixtures(f"frontend-e2e-{uuid4().hex}")
    filenames = {file[0] for file in fixtures}
    with httpx.Client(base_url=url, timeout=75, trust_env=False) as http:
        assert http.get("/api/v1/documents").raise_for_status().json()["total"] == 0
        try:
            _exercise(
                _run(AppTest.from_file(str(app), default_timeout=90)), http, fixtures
            )
        finally:
            data = http.get("/api/v1/documents").raise_for_status().json()
            for item in data["items"]:
                if item["filename"] in filenames:
                    http.delete(f"/api/v1/documents/{item['id']}").raise_for_status()


def _exercise(ui, http, fixtures):
    docs, search, chat = ui.tabs
    assert docs.info[0].value == "No documents uploaded."
    ids = []
    for filename, data, media_type in fixtures:
        docs.file_uploader[0].set_value((filename, data, media_type))
        _button(docs, "Upload and index").click()
        docs, search, chat = _run(ui).tabs
        assert docs.success[0].value == "Document uploaded and ready to search."
        assert filename in _text(docs)
        ids.append(str(docs.selectbox[0].value))
        assert any(ids[-1] in detail for detail in _text(docs))
    pdf_id, docx_id, txt_id = ids
    assert all(
        any(filename in option for option in docs.selectbox[0].options)
        for filename, _, _ in fixtures
    )
    assert _button(docs, "Delete document").disabled

    docs.file_uploader[0].set_value(fixtures[2])
    _button(docs, "Upload and index").click()
    docs, search, chat = _run(ui).tabs
    assert docs.error[0].value == "Document already exists."

    for query, filename in [
        ("barcode scanners", fixtures[1][0]),
        ("chlorophyll fluorescence", fixtures[2][0]),
    ]:
        search.text_input[0].input(query)
        _button(search, "Search").click()
        docs, search, chat = _run(ui).tabs
        assert f"{filename} · paragraph:1" in _text(search)

    travel_pdf = fixtures[0][0]
    for method, label in [("bm25", "BM25"), ("semantic", "Dense (semantic)")]:
        search.radio[0].set_value(method)
        search.text_input[0].input("travel expense reports submitted")
        _button(search, "Search").click()
        docs, search, chat = _run(ui).tabs
        assert f"{travel_pdf} · Page 1" in _text(search)
        assert any(f"Rank 1 · {label} score" in c.value for c in search.caption)

    question = "When must travel expense reports be submitted?"
    chat.text_area[0].input(question)
    _button(chat, "Ask").click()
    docs, search, chat = _run(ui).tabs
    assert _POLICY in _text(chat)
    assert f"{travel_pdf} · Page 1" in _text(chat)
    hits = (
        http.post(
            "/api/v1/search", json={"query": question, "method": "semantic", "top_k": 1}
        )
        .raise_for_status()
        .json()["hits"]
    )
    assert hits[0]["document_id"] == pdf_id
    assert f"Document ID: {pdf_id}\nChunk ID: {hits[0]['chunk_id']}" in _text(chat)

    docs.selectbox[0].set_value(
        next(value for value in docs.selectbox[0].options if travel_pdf in value)
    )
    docs, search, chat = _run(ui).tabs
    docs.checkbox[0].check()
    docs, search, chat = _run(ui).tabs
    _button(docs, "Delete document").click()
    docs, search, chat = _run(ui).tabs
    assert docs.success[0].value == "Document deleted."
    assert all(travel_pdf not in option for option in docs.selectbox[0].options)
    assert not _text(search) and not _text(chat)
    assert http.get(f"/api/v1/documents/{pdf_id}").status_code == 404
    for method in ("bm25", "semantic"):
        response = http.post(
            "/api/v1/search",
            json={
                "query": question,
                "method": method,
                "filters": {"document_ids": [pdf_id]},
            },
        )
        assert response.raise_for_status().json()["hits"] == []

    chat.text_area[0].input(question)
    _button(chat, "Ask").click()
    docs, search, chat = _run(ui).tabs
    assert "Insufficient evidence" in [caption.value for caption in chat.caption]
    assert _POLICY not in _text(chat)

    for doc_id in (docx_id, txt_id):
        http.delete(f"/api/v1/documents/{doc_id}").raise_for_status()
    _button(docs, "Refresh documents").click()
    docs, _, _ = _run(ui).tabs
    assert docs.info[0].value == "No documents uploaded."
