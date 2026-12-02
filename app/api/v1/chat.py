import os
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.ai.rag.generation import GenerationError, GenerationProvider
from app.ai.rag.ollama import OllamaConfig, OllamaGenerator
from app.api.v1.conversations import HISTORY_ERRORS, history_repository
from app.api.v1.documents import embedding_provider
from app.api.v1.search import search_service
from app.schemas.chat import ChatRequest, ChatResponse
from app.schemas.documents import DocumentErrorResponse
from app.services.chat import ChatService

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])
DEFAULT_MODEL = "qwen2.5:0.5b-instruct-q4_K_M"
search_scope = contextmanager(search_service)


def generation_provider() -> GenerationProvider:
    try:
        return OllamaGenerator(
            OllamaConfig(
                base_url=os.environ.get("RAG_OLLAMA_URL", "http://127.0.0.1:11434"),
                model=os.environ.get("RAG_OLLAMA_MODEL", DEFAULT_MODEL),
                max_output_tokens=32,
            )
        )
    except ValueError:
        raise HTTPException(503, "Generation service unavailable") from None


@router.post(
    "",
    response_model=ChatResponse,
    responses={
        404: HISTORY_ERRORS[404],
        422: {"model": DocumentErrorResponse},
        503: {"model": DocumentErrorResponse},
    },
)
def chat(
    request: ChatRequest,
    provider: Annotated[GenerationProvider, Depends(generation_provider)],
) -> ChatResponse:
    if request.conversation_id is not None:
        with history_repository() as repository:
            repository.get(request.conversation_id)
    try:
        with search_scope() as search:
            result = ChatService(search, provider, embedding_provider).answer(request)
    except GenerationError:
        raise HTTPException(503, "Generation service unavailable") from None

    if request.create_conversation or request.conversation_id is not None:
        with history_repository() as repository:
            result.conversation_id = repository.append_turn(
                request.conversation_id,
                request.question,
                result.answer,
                [citation.model_dump(mode="json") for citation in result.citations],
                result.latency_ms,
            )
    return result
