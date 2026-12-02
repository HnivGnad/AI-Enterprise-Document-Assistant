import json
from pathlib import Path

import httpx
from streamlit.testing.v1 import AppTest

from frontend import api_client
from frontend.api_client import APIClient

_APP = Path(__file__).resolve().parents[2] / "frontend" / "app.py"
_DOC_ID = "f5783cb1-220b-4d05-8941-426b727199ed"
_DOC = {
    "id": _DOC_ID,
    "filename": "leave.txt",
    "media_type": "text/plain",
    "size_bytes": 20,
    "status": "READY",
    "error_message": None,
    "created_at": "2026-12-02T00:00:00Z",
    "updated_at": "2026-12-02T00:00:00Z",
    "category": 0,
    "classification_confidence": 0.875,
    "classifier_version": "test-version",
}


def _submit(tab, name):
    next(button for button in tab.button if button.label == name).click()


def test_classify_and_filter_controls_use_the_http_contract(monkeypatch):
    def send(request):
        route = request.url.path.removeprefix("/api/v1")
        if route == "/documents":
            category = request.url.params.get("category")
            assert category in (None, "0", "1")
            items = [] if category == "1" else [_DOC]
            return httpx.Response(
                200, json={"items": items, "offset": 0, "total": len(items)}
            )
        if route == f"/documents/{_DOC_ID}":
            return httpx.Response(200, json=_DOC)
        if route == "/classify":
            assert request.method == "POST"
            assert json.loads(request.content) == {"text": "A leave request."}
            return httpx.Response(
                200,
                json={
                    "category_id": 0,
                    "category": "Human Resources",
                    "confidence": 0.875,
                    "model_version": "test-version",
                },
            )
        if route == "/search":
            assert json.loads(request.content)["filters"] == {"category": 0}
            return httpx.Response(200, json={"hits": []})
        if route == "/chat":
            assert json.loads(request.content)["filters"] == {"category": 0}
            return httpx.Response(
                200,
                json={
                    "answer": "No evidence.",
                    "citations": [],
                    "abstained": True,
                    "latency_ms": 1,
                },
            )
        raise AssertionError(f"Unexpected request {request.method} {route}")

    with httpx.Client(
        base_url="http://test.local", transport=httpx.MockTransport(send)
    ) as http:
        monkeypatch.setattr(api_client, "APIClient", lambda _: APIClient(http))
        ui = AppTest.from_file(str(_APP)).run()
        docs = ui.tabs[0]

        docs.selectbox[0].set_value("Finance").run()
        docs = ui.tabs[0]
        assert docs.info[0].value == "No documents in this category."
        assert len(docs.selectbox) == 1

        docs = ui.tabs[0]
        docs.selectbox[0].set_value("Human Resources").run()
        docs = ui.tabs[0]
        docs.selectbox(key="selected_document").set_value("leave.txt · READY").run()
        expected = {
            "Category: Human Resources",
            "Confidence: 87.5%",
            "Model version: test-version",
        }
        assert expected <= {element.value for element in ui.tabs[0].text}

        classify = ui.tabs[3]
        classify.text_area[0].input(" A leave request. ")
        _submit(classify, "Classify text")
        ui.run()
        assert expected <= {element.value for element in ui.tabs[3].text}

        search = ui.tabs[1]
        search.selectbox[0].set_value("Human Resources")
        search.text_input[0].input("leave")
        _submit(search, "Search")
        ui.run()
        assert ui.tabs[1].info[0].value == "No matching passages."

        chat = ui.tabs[2]
        chat.selectbox[0].set_value("Human Resources")
        chat.text_area[0].input("What is the leave policy?")
        _submit(chat, "Ask")
        ui.run()
        assert "Insufficient evidence" in [
            caption.value for caption in ui.tabs[2].caption
        ]
        assert not ui.exception


def test_saved_conversations_are_loaded_only_when_requested(monkeypatch):
    conversation = {"id": _DOC_ID, "title": "Travel", "created_at": _DOC["created_at"]}
    paths = []

    def send(request):
        paths.append(request.url.path)
        if request.url.path == "/api/v1/documents":
            return httpx.Response(200, json={"items": [], "offset": 0, "total": 0})
        assert request.method == "GET"
        if request.url.path == "/api/v1/conversations":
            return httpx.Response(
                200,
                json={"items": [conversation], "offset": 0, "limit": 20, "total": 1},
            )
        assert request.url.path == f"/api/v1/conversations/{_DOC_ID}"
        return httpx.Response(
            200,
            json={
                **conversation,
                "messages": [
                    {
                        "id": _DOC_ID,
                        "role": "assistant",
                        "content": "Saved answer.",
                        "latency_ms": 33,
                        "created_at": _DOC["created_at"],
                        "citations": [
                            {
                                "document_id": _DOC_ID,
                                "chunk_id": _DOC_ID,
                                "filename": "policy.pdf",
                                "locator": {"page_number": 1, "reference": None},
                                "excerpt": "Saved evidence.",
                            }
                        ],
                    }
                ],
            },
        )

    with httpx.Client(
        base_url="http://test.local", transport=httpx.MockTransport(send)
    ) as http:
        monkeypatch.setattr(api_client, "APIClient", lambda _: APIClient(http))
        ui = AppTest.from_file(str(_APP)).run()
        assert paths == ["/api/v1/documents"]
        ui.tabs[2].toggle[0].set_value(True).run()
        saved = ui.tabs[2].selectbox(key="history_selection")
        saved.set_value(saved.options[0]).run()
        chat = ui.tabs[2]
        assert "Saved answer." in [item.value for item in chat.text]
        assert "policy.pdf · Page 1" in [item.value for item in chat.text]
        assert "Saved evidence." in [item.value for item in chat.text]
        assert "API latency · 33 ms" in [item.value for item in chat.caption]
        assert not ui.exception
