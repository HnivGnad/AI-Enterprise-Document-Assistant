from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import DatabaseConfigurationError, database_engine
from app.repositories.conversations import ConversationNotFound, ConversationRepository
from app.schemas.conversations import (
    ConversationDetail,
    ConversationList,
    ConversationMessage,
    ConversationSummary,
)
from app.schemas.documents import DocumentErrorResponse

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])
HISTORY_ERRORS = {
    404: {"model": DocumentErrorResponse, "description": "Conversation not found"},
    422: {"model": DocumentErrorResponse, "description": "Invalid request"},
    503: {
        "model": DocumentErrorResponse,
        "description": "Conversation history unavailable",
    },
}


@contextmanager
def history_repository():
    try:
        with Session(database_engine()) as session:
            yield ConversationRepository(session)
    except ConversationNotFound:
        raise HTTPException(404, "Conversation not found") from None
    except (DatabaseConfigurationError, SQLAlchemyError):
        raise HTTPException(503, "Conversation history unavailable") from None


@router.get(
    "",
    response_model=ConversationList,
    responses={422: HISTORY_ERRORS[422], 503: HISTORY_ERRORS[503]},
)
def list_conversations(
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ConversationList:
    with history_repository() as repository:
        conversations, total = repository.page(offset, limit)
        return ConversationList(
            items=[
                ConversationSummary.model_validate(conversation)
                for conversation in conversations
            ],
            offset=offset,
            limit=limit,
            total=total,
        )


@router.get(
    "/{conversation_id}", response_model=ConversationDetail, responses=HISTORY_ERRORS
)
def get_conversation(conversation_id: UUID) -> ConversationDetail:
    with history_repository() as repository:
        summary = ConversationSummary.model_validate(repository.get(conversation_id))
        return ConversationDetail(
            **summary.model_dump(),
            messages=[
                ConversationMessage.model_validate(message)
                for message in repository.messages(conversation_id)
            ],
        )
