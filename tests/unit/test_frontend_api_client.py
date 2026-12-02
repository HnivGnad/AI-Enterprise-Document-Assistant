import json
from io import BytesIO
from uuid import UUID

import httpx
import pytest

from frontend.api_client import TIMEOUT, APIClient, APIError

_DOCUMENT_ID = UUID("f5783cb1-220b-4d05-8941-426b727199ed")


@pytest.fixture
def client_for():
    def client(handler):
        return httpx.Client(
            base_url="http://test.local",
            transport=httpx.MockTransport(handler),
            timeout=TIMEOUT,
        )

    return client


def test_upload_sends_multipart_to_the_public_api(client_for):
    def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/api/v1/documents"
        assert request.headers["content-type"].startswith("multipart/form-data;")
        assert b'name="file"; filename="memo.txt"' in request.content
        assert b"Content-Type: text/plain" in request.content
        assert b"Synthetic memo" in request.content
        return httpx.Response(409, json={"detail": "Document already exists"})

    with (
        client_for(handler) as http,
        pytest.raises(APIError, match=r"^Document already exists\.$"),
    ):
        APIClient(http).upload("memo.txt", "text/plain", BytesIO(b"Synthetic memo"))


def test_delete_accepts_empty_204(client_for):
    def handler(request):
        assert request.method == "DELETE"
        assert request.url.path == f"/api/v1/documents/{_DOCUMENT_ID}"
        return httpx.Response(204)

    with client_for(handler) as http:
        APIClient(http).delete(_DOCUMENT_ID)


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (200, {"answer": "invalid partial response"}, "unreadable response"),
        (422, {"detail": [{"input": "PRIVATE query"}]}, "Check the file or shorten"),
        (
            503,
            {"detail": "Generation service unavailable"},
            "Generation service unavailable",
        ),
        (
            503,
            {"detail": "PRIVATE upstream failure"},
            "required service is unavailable",
        ),
        (500, {"detail": "PRIVATE stack trace"}, "unexpected response"),
    ],
)
def test_chat_handles_invalid_or_unsafe_responses(client_for, status, body, message):
    with (
        client_for(lambda _: httpx.Response(status, json=body)) as http,
        pytest.raises(APIError, match=message) as error,
    ):
        APIClient(http).chat("What is the policy?")
    assert "PRIVATE" not in str(error.value)


@pytest.mark.parametrize(
    ("exception", "message"),
    [(httpx.ReadTimeout, "too long"), (httpx.ConnectError, "Could not connect")],
)
def test_transport_errors_are_bounded_and_displayable(client_for, exception, message):
    def handler(request):
        assert request.extensions["timeout"] == {
            "connect": 3.0,
            "read": 75.0,
            "write": 30.0,
            "pool": 3.0,
        }
        raise exception("PRIVATE endpoint", request=request)

    with client_for(handler) as http, pytest.raises(APIError, match=message) as error:
        APIClient(http).documents(0, 20)
    assert "PRIVATE" not in str(error.value)


def test_conversation_list_and_detail_use_server_pagination(client_for):
    conversation = {
        "id": str(_DOCUMENT_ID),
        "title": "Travel deadline",
        "created_at": "2026-12-02T00:00:00Z",
    }

    def handler(request):
        assert request.method == "GET"
        if request.url.path == "/api/v1/conversations":
            assert dict(request.url.params) == {"offset": "20", "limit": "20"}
            return httpx.Response(
                200,
                json={"items": [conversation], "offset": 20, "limit": 20, "total": 21},
            )
        assert request.url.path == f"/api/v1/conversations/{_DOCUMENT_ID}"
        return httpx.Response(
            200,
            json={
                **conversation,
                "messages": [
                    {
                        "id": "49e8efb1-1cf9-4d56-ab4d-20a4e497b8a3",
                        "role": "user",
                        "content": "When is the travel deadline?",
                        "citations": [],
                        "latency_ms": None,
                        "created_at": "2026-12-02T00:00:00Z",
                    }
                ],
            },
        )

    with client_for(handler) as http:
        api = APIClient(http)
        page = api.conversations(20, 20)
        assert page.total == 21 and page.items[0].id == _DOCUMENT_ID
        detail = api.conversation(page.items[0].id)
        assert detail.title == "Travel deadline"
        assert [message.role for message in detail.messages] == ["user"]


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({}, {"question": "When?"}),
        (
            {"category": 0, "create_conversation": True},
            {
                "question": "When?",
                "filters": {"category": 0},
                "create_conversation": True,
            },
        ),
        (
            {"conversation_id": _DOCUMENT_ID},
            {"question": "When?", "conversation_id": str(_DOCUMENT_ID)},
        ),
    ],
)
def test_chat_uses_only_the_requested_history_option(client_for, kwargs, expected):
    saved_id = str(_DOCUMENT_ID) if kwargs else None

    def handler(request):
        assert request.method == "POST" and request.url.path == "/api/v1/chat"
        assert json.loads(request.content) == expected
        return httpx.Response(
            200,
            json={
                "answer": "No evidence.",
                "citations": [],
                "abstained": True,
                "latency_ms": 7,
                "conversation_id": saved_id,
            },
        )

    with client_for(handler) as http:
        answer = APIClient(http).chat("When?", **kwargs)
    assert answer.conversation_id == (_DOCUMENT_ID if kwargs else None)
