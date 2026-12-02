from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.db import Conversation, Message


class ConversationNotFound(LookupError):
    pass


class ConversationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, conversation_id: UUID, *, for_update: bool = False) -> Conversation:
        conversation = self.session.get(
            Conversation, conversation_id, with_for_update=for_update
        )
        if conversation is None:
            raise ConversationNotFound
        return conversation

    def page(self, offset: int, limit: int) -> tuple[list[Conversation], int]:
        total = self.session.scalar(select(func.count()).select_from(Conversation))
        items = self.session.scalars(
            select(Conversation)
            .order_by(Conversation.created_at.desc(), Conversation.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(items), total or 0

    def messages(self, conversation_id: UUID) -> list[Message]:
        return list(
            self.session.scalars(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at, Message.id)
            )
        )

    def append_turn(
        self,
        conversation_id: UUID | None,
        question: str,
        answer: str,
        citations: list[dict],
        latency_ms: int,
    ) -> UUID:
        with self.session.begin():
            if conversation_id is None:
                conversation = Conversation(title=" ".join(question.split())[:120])
                self.session.add(conversation)
                self.session.flush()
            else:
                conversation = self.get(conversation_id, for_update=True)

            last_at = self.session.scalar(
                select(func.max(Message.created_at)).where(
                    Message.conversation_id == conversation.id
                )
            )
            question_at = self.session.execute(
                select(func.clock_timestamp())
            ).scalar_one()
            step = timedelta(microseconds=1)
            if last_at is not None:
                # The row lock serializes writers. Keep the next pair later even if the clock regresses.
                question_at = max(question_at, last_at + step)
            self.session.add_all(
                [
                    Message(
                        conversation_id=conversation.id,
                        role="user",
                        content=question,
                        citations=[],
                        latency_ms=None,
                        created_at=question_at,
                    ),
                    Message(
                        conversation_id=conversation.id,
                        role="assistant",
                        content=answer,
                        citations=citations,
                        latency_ms=latency_ms,
                        created_at=question_at + step,
                    ),
                ]
            )
            return conversation.id
