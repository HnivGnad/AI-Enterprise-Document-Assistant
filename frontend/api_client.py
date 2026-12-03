"""HTTP boundary between Streamlit and the public FastAPI routes."""

from typing import BinaryIO, TypeVar
from uuid import UUID

import httpx
from pydantic import BaseModel, ValidationError

from frontend.responses import (
    ChatResponse,
    ClassificationResponse,
    ConversationDetail,
    ConversationList,
    DocumentList,
    DocumentResponse,
    MetricsResponse,
    SearchMethod,
    SearchResponse,
    SummaryResponse,
)

DEFAULT_API_URL = "http://127.0.0.1:8000"
TIMEOUT = httpx.Timeout(75.0, connect=3.0, write=30.0, pool=3.0)
ResponseModel = TypeVar("ResponseModel", bound=BaseModel)

_STATUS_MESSAGES = {
    400: "The API rejected the request.",
    404: "The requested item is no longer available.",
    409: "The request conflicts with an existing document or operation.",
    413: "The file exceeds the API upload size limit.",
    415: "Choose a PDF, DOCX, or TXT document.",
    422: "The API could not process this input. Check the file or shorten the text.",
    429: "The API is busy. Try again shortly.",
    503: "A required service is unavailable. Try again shortly.",
}
_PUBLIC_DETAILS = {
    409: {"Document already exists", "Document deletion is in progress"},
    422: {
        "Document contains no extractable text",
        "Document is empty",
        "Invalid DOCX document",
        "Invalid PDF document",
        "Invalid TXT document",
        "TXT documents must use UTF-8 or UTF-16 with a BOM",
    },
    503: {
        "Classification service unavailable",
        "Conversation history unavailable",
        "Document indexing unavailable",
        "Document service unavailable",
        "Generation service unavailable",
        "Search service unavailable",
    },
}


class APIError(Exception):
    """An API failure that can be displayed to the user."""


def _error_message(response: httpx.Response) -> str:
    status = response.status_code
    if status in _PUBLIC_DETAILS:
        try:
            body = response.json()
        except (ValueError, RecursionError):
            body = None
        detail = body.get("detail") if isinstance(body, dict) else None
        if isinstance(detail, str) and detail in _PUBLIC_DETAILS[status]:
            return detail + "."
    return _STATUS_MESSAGES.get(status, "The API returned an unexpected response.")


class APIClient:
    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    def _request(
        self, method: str, path: str, expected: int, **kwargs
    ) -> httpx.Response:
        try:
            response = self._http.request(method, "/api/v1" + path, **kwargs)
        except httpx.TimeoutException:
            raise APIError(
                "The API took too long to respond. Check its status before retrying."
            ) from None
        except (httpx.RequestError, httpx.InvalidURL):
            raise APIError("Could not connect to the document API.") from None
        if response.status_code != expected:
            raise APIError(_error_message(response))
        return response

    @staticmethod
    def _parse(response: httpx.Response, model: type[ResponseModel]) -> ResponseModel:
        try:
            return model.model_validate_json(response.content)
        except ValidationError:
            raise APIError("The API returned an unreadable response.") from None

    def upload(
        self, filename: str, media_type: str, file: BinaryIO
    ) -> DocumentResponse:
        response = self._request(
            "POST", "/documents", 201, files={"file": (filename, file, media_type)}
        )
        return self._parse(response, DocumentResponse)

    def documents(
        self, offset: int, limit: int, category: int | None = None
    ) -> DocumentList:
        params = {"offset": offset, "limit": limit}
        if category is not None:
            params["category"] = category
        response = self._request("GET", "/documents", 200, params=params)
        return self._parse(response, DocumentList)

    def document(self, document_id: UUID) -> DocumentResponse:
        response = self._request("GET", f"/documents/{document_id}", 200)
        return self._parse(response, DocumentResponse)

    def delete(self, document_id: UUID) -> None:
        self._request("DELETE", f"/documents/{document_id}", 204)

    def classify(self, text: str) -> ClassificationResponse:
        response = self._request("POST", "/classify", 200, json={"text": text})
        return self._parse(response, ClassificationResponse)

    def search(
        self,
        query: str,
        method: SearchMethod,
        top_k: int,
        category: int | None = None,
        *,
        rerank: bool = False,
    ) -> SearchResponse:
        payload = {"query": query, "method": method, "top_k": top_k}
        if category is not None:
            payload["filters"] = {"category": category}
        if rerank:
            payload["rerank"] = True
        response = self._request("POST", "/search", 200, json=payload)
        return self._parse(response, SearchResponse)

    def chat(
        self,
        question: str,
        category: int | None = None,
        *,
        conversation_id: UUID | None = None,
        create_conversation: bool = False,
    ) -> ChatResponse:
        payload = {"question": question}
        if category is not None:
            payload["filters"] = {"category": category}
        if create_conversation:
            payload["create_conversation"] = True
        if conversation_id is not None:
            payload["conversation_id"] = str(conversation_id)
        response = self._request("POST", "/chat", 200, json=payload)
        return self._parse(response, ChatResponse)

    def conversations(self, offset: int, limit: int) -> ConversationList:
        response = self._request(
            "GET", "/conversations", 200, params={"offset": offset, "limit": limit}
        )
        return self._parse(response, ConversationList)

    def conversation(self, conversation_id: UUID) -> ConversationDetail:
        response = self._request("GET", f"/conversations/{conversation_id}", 200)
        return self._parse(response, ConversationDetail)

    def summarize(self, document_id: UUID) -> SummaryResponse:
        response = self._request(
            "POST", "/summarize", 200, json={"document_id": str(document_id)}
        )
        return self._parse(response, SummaryResponse)

    def metrics(self) -> MetricsResponse:
        return self._parse(self._request("GET", "/metrics", 200), MetricsResponse)
