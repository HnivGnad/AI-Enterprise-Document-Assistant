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
    docs, search, chat = ui.tabs[:3]
    assert docs.info[0].value == "No documents uploaded."
    ids = []
    for filename, data, media_type in fixtures:
        docs.file_uploader[0].set_value((filename, data, media_type))
        _button(docs, "Upload and index").click()
        docs, search, chat = _run(ui).tabs[:3]
        assert docs.success[0].value == "Document uploaded and ready to search."
        assert filename in _text(docs)
        ids.append(str(docs.selectbox(key="selected_document").value))
        assert any(ids[-1] in detail for detail in _text(docs))
    pdf_id, docx_id, txt_id = ids
    assert all(
        any(
            filename in option
            for option in docs.selectbox(key="selected_document").options
        )
        for filename, _, _ in fixtures
    )
    assert _button(docs, "Delete document").disabled

    docs.file_uploader[0].set_value(fixtures[2])
    _button(docs, "Upload and index").click()
    docs, search, chat = _run(ui).tabs[:3]
    assert docs.error[0].value == "Document already exists."

    for query, filename in [
        ("barcode scanners", fixtures[1][0]),
        ("chlorophyll fluorescence", fixtures[2][0]),
    ]:
        search.text_input[0].input(query)
        _button(search, "Search").click()
        docs, search, chat = _run(ui).tabs[:3]
        assert f"{filename} · paragraph:1" in _text(search)

    travel_pdf = fixtures[0][0]
    for method, label in [("bm25", "BM25"), ("semantic", "Dense (semantic)")]:
        search.radio[0].set_value(method)
        search.text_input[0].input("travel expense reports submitted")
        _button(search, "Search").click()
        docs, search, chat = _run(ui).tabs[:3]
        assert f"{travel_pdf} · Page 1" in _text(search)
        assert any(f"Rank 1 · {label} score" in c.value for c in search.caption)

    question = "When must travel expense reports be submitted?"
    chat.text_area[0].input(question)
    _button(chat, "Ask").click()
    docs, search, chat = _run(ui).tabs[:3]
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

    docs.selectbox(key="selected_document").set_value(
        next(
            value
            for value in docs.selectbox(key="selected_document").options
            if travel_pdf in value
        )
    )
    docs, search, chat = _run(ui).tabs[:3]
    docs.checkbox[0].check()
    docs, search, chat = _run(ui).tabs[:3]
    _button(docs, "Delete document").click()
    docs, search, chat = _run(ui).tabs[:3]
    assert docs.success[0].value == "Document deleted."
    assert all(
        travel_pdf not in option
        for option in docs.selectbox(key="selected_document").options
    )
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
    docs, search, chat = _run(ui).tabs[:3]
    assert "Insufficient evidence" in [caption.value for caption in chat.caption]
    assert _POLICY not in _text(chat)

    for doc_id in (docx_id, txt_id):
        http.delete(f"/api/v1/documents/{doc_id}").raise_for_status()
    _button(docs, "Refresh documents").click()
    docs, _, _ = _run(ui).tabs[:3]
    assert docs.info[0].value == "No documents uploaded."


def test_streamlit_classification_and_category_filters(monkeypatch):
    url = os.environ.get("FRONTEND_TEST_P1_API_URL")
    if not url:
        pytest.skip("Set FRONTEND_TEST_P1_API_URL to the integrated P1 API")

    monkeypatch.setenv("DOCUMENT_ASSISTANT_API_URL", url)
    app = Path(__file__).resolve().parents[2] / "frontend" / "app.py"
    filename, source, media_type = _fixtures(f"frontend-p1-{uuid4().hex}")[0]
    finance_text = (
        "Match the supplier invoice to the purchase order and receiving record "
        "before Accounts Payable schedules transfer."
    )
    names = [
        "Human Resources",
        "Finance",
        "Information Technology",
        "Legal & Compliance",
        "Operations",
        "General Administration",
    ]
    with httpx.Client(base_url=url, timeout=75, trust_env=False) as http:
        try:
            initial_conversations = (
                http.get("/api/v1/conversations").raise_for_status().json()["total"]
            )
            ui = _run(AppTest.from_file(str(app), default_timeout=90))
            ui.tabs[3].text_area[0].input(finance_text)
            _button(ui.tabs[3], "Classify text").click()
            classify = _run(ui).tabs[3]
            assert "Category: Finance" in _text(classify)
            assert "Model version: distilbert-739f713f69deadb7" in _text(classify)
            assert any(line.startswith("Confidence: ") for line in _text(classify))

            docs = ui.tabs[0]
            docs.file_uploader[0].set_value((filename, source, media_type))
            _button(docs, "Upload and index").click()
            docs = _run(ui).tabs[0]
            document_id = docs.selectbox(key="selected_document").value
            assert document_id
            details = (
                http.get(f"/api/v1/documents/{document_id}").raise_for_status().json()
            )
            category_id = details["category"]
            category = names[category_id]
            different_category = names[(category_id + 1) % len(names)]
            assert f"Category: {category}" in _text(docs)
            assert f"Confidence: {details['classification_confidence']:.1%}" in _text(
                docs
            )
            assert f"Model version: {details['classifier_version']}" in _text(docs)

            docs.selectbox[0].set_value(different_category)
            docs = _run(ui).tabs[0]
            assert all(filename not in text for text in _text(docs))
            if len(docs.selectbox) > 1:
                assert all(
                    filename not in name
                    for name in docs.selectbox(key="selected_document").options
                )
            docs.selectbox[0].set_value(category)
            docs = _run(ui).tabs[0]
            assert any(
                filename in item
                for item in docs.selectbox(key="selected_document").options
            )

            question = "When must travel expense reports be submitted?"
            for method in ("bm25", "semantic"):
                search = ui.tabs[1]
                search.text_input[0].input(question)
                search.radio[0].set_value(method)
                search.selectbox[0].set_value(category)
                _button(search, "Search").click()
                search = _run(ui).tabs[1]
                assert f"{filename} · Page 1" in _text(search)
                search.selectbox[0].set_value(different_category)
                _button(search, "Search").click()
                search = _run(ui).tabs[1]
                assert f"{filename} · Page 1" not in _text(search)

            chat = ui.tabs[2]
            chat.text_area[0].input(question)
            chat.selectbox(key="chat_category").set_value(category)
            _button(chat, "Ask").click()
            chat = _run(ui).tabs[2]
            assert _POLICY in _text(chat)
            assert f"{filename} · Page 1" in _text(chat)
            chat.selectbox(key="chat_category").set_value(different_category)
            _button(chat, "Ask").click()
            chat = _run(ui).tabs[2]
            assert "Insufficient evidence" in [item.value for item in chat.caption]
            assert (
                http.get("/api/v1/conversations").raise_for_status().json()["total"]
                == initial_conversations
            )
            _check_saved_conversation(ui, app, http, question, category, filename)
            assert (
                http.get("/api/v1/conversations").raise_for_status().json()["total"]
                == initial_conversations + 1
            )
        finally:
            page = http.get("/api/v1/documents").raise_for_status().json()
            for item in page["items"]:
                if item["filename"] == filename:
                    http.delete(f"/api/v1/documents/{item['id']}").raise_for_status()


def _check_saved_conversation(ui, app, http, question, category, filename):
    chat = ui.tabs[2]
    chat.toggle[0].set_value(True)
    chat = _run(ui).tabs[2]
    chat.text_area[0].input(question)
    chat.selectbox(key="chat_category").set_value(category)
    _button(chat, "Ask").click()
    chat = _run(ui).tabs[2]
    conversation_id = chat.selectbox(key="history_selection").value
    assert conversation_id
    assert _POLICY in _text(chat)
    assert f"{filename} · Page 1" in _text(chat)

    reopened = _run(AppTest.from_file(str(app), default_timeout=90))
    reopened.tabs[2].toggle[0].set_value(True)
    chat = _run(reopened).tabs[2]
    picker = chat.selectbox(key="history_selection")
    label = next(
        option for option in picker.options if option.endswith(str(conversation_id)[:8])
    )
    picker.set_value(label)
    chat = _run(reopened).tabs[2]
    assert _POLICY in _text(chat)
    assert f"{filename} · Page 1" in _text(chat)

    follow_up = "What is the company dental coverage?"
    chat.text_area[0].input(follow_up)
    _button(chat, "Ask").click()
    chat = _run(reopened).tabs[2]
    assert chat.selectbox(key="history_selection").value == conversation_id
    assert follow_up in _text(chat)
    messages = (
        http.get(f"/api/v1/conversations/{conversation_id}")
        .raise_for_status()
        .json()["messages"]
    )
    assert [message["role"] for message in messages] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert messages[0]["content"] == question
    assert messages[1]["content"] == _POLICY
    assert messages[1]["citations"][0]["filename"] == filename
    assert messages[2]["content"] == follow_up
    assert messages[3]["citations"] == []
