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
