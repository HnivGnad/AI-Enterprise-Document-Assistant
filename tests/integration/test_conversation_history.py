from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import pairwise
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.rag.generation import GenerationUnavailable
from app.models.db import Conversation, Message
from app.schemas.chat import ChatResponse, Citation
from app.schemas.search import SourceLocator
from app.services.chat import ChatService

CHAT = "/api/v1/chat"
CONVERSATIONS = "/api/v1/conversations"


@pytest.fixture
def history(postgres, request_api, monkeypatch):
    created = []
    citation = Citation(
        document_id=uuid4(),
        chunk_id=uuid4(),
        filename="fixture.pdf",
        locator=SourceLocator(page_number=1),
        excerpt="fixture evidence",
    )

    def answer(service, request):
        return ChatResponse(
            answer=f"Reply to {request.question}",
            citations=[citation],
            abstained=False,
            latency_ms=17,
        )

    monkeypatch.setattr(ChatService, "answer", answer)

    def create(question="History fixture question"):
        response = request_api(
            "POST", CHAT, json={"question": question, "create_conversation": True}
        )
        assert response.status_code == 200, response.text
        conversation_id = response.json()["conversation_id"]
        created.append(UUID(conversation_id))
        return conversation_id

    try:
        yield create, citation
    finally:
        with Session(postgres) as session, session.begin():
            session.execute(delete(Conversation).where(Conversation.id.in_(created)))


def test_history_start_append_and_stateless_behavior(history, request_api):
    create, citation = history
    before = request_api("GET", CONVERSATIONS).json()
    stateless = request_api(
        "POST", CHAT, json={"question": "Stateless fixture question"}
    )
    assert stateless.status_code == 200 and stateless.json()["conversation_id"] is None
    assert request_api("GET", CONVERSATIONS).json() == before

    conversation_id = create("First   fixture question")
    page = request_api("GET", CONVERSATIONS, params={"offset": 0, "limit": 1}).json()
    assert set(page) == {"items", "offset", "limit", "total"}
    assert (
        page["offset"] == 0
        and page["limit"] == 1
        and page["total"] == before["total"] + 1
    )
    (summary,) = page["items"]
    assert set(summary) == {"id", "title", "created_at"}
    assert (
        summary["id"] == conversation_id
        and summary["title"] == "First fixture question"
    )
    assert summary["created_at"].endswith("Z")

    appended = request_api(
        "POST", CHAT, json={"question": "Follow-up", "conversation_id": conversation_id}
    )
    assert (
        appended.status_code == 200
        and appended.json()["conversation_id"] == conversation_id
    )
    detail = request_api("GET", f"{CONVERSATIONS}/{conversation_id}").json()
    assert set(detail) == {"id", "title", "created_at", "messages"}
    messages = detail["messages"]
    assert [message["role"] for message in messages] == ["user", "assistant"] * 2
    assert [message["content"] for message in messages] == [
        "First   fixture question",
        "Reply to First   fixture question",
        "Follow-up",
        "Reply to Follow-up",
    ]
    assert all(
        set(message)
        == {"id", "role", "content", "citations", "latency_ms", "created_at"}
        for message in messages
    )
    assert messages[0]["citations"] == [] and messages[0]["latency_ms"] is None
    assert (
        messages[1]["citations"] == [citation.model_dump(mode="json")]
        and messages[1]["latency_ms"] == 17
    )


def test_history_unknown_id_and_invalid_options(history, request_api, monkeypatch):
    def unexpected_answer(*args):
        pytest.fail("Invalid history request reached generation")

    monkeypatch.setattr(ChatService, "answer", unexpected_answer)
    missing = str(uuid4())
    assert request_api("GET", f"{CONVERSATIONS}/{missing}").status_code == 404
    unknown = request_api(
        "POST", CHAT, json={"question": "Example", "conversation_id": missing}
    )
    assert unknown.status_code == 404 and unknown.json() == {
        "detail": "Conversation not found"
    }
    conflict = request_api(
        "POST",
        CHAT,
        json={
            "question": "Example",
            "conversation_id": missing,
            "create_conversation": True,
        },
    )
    assert conflict.status_code == 422
    assert request_api("GET", CONVERSATIONS, params={"limit": 101}).status_code == 422


def test_concurrent_writes_keep_turns_paired_and_ordered(history, request_api):
    create, _ = history
    conversation_id = create()
    questions = [f"Concurrent question {index}" for index in range(8)]

    def append(question):
        return request_api(
            "POST",
            CHAT,
            json={"question": question, "conversation_id": conversation_id},
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(append, questions))
    assert all(response.status_code == 200 for response in results)
    messages = request_api("GET", f"{CONVERSATIONS}/{conversation_id}").json()[
        "messages"
    ]
    assert len(messages) == 18
    assert {message["content"] for message in messages[2::2]} == set(questions)
    for user, assistant in zip(messages[::2], messages[1::2], strict=True):
        assert user["role"] == "user" and assistant["role"] == "assistant"
        assert assistant["content"] == f"Reply to {user['content']}"
    timestamps = [datetime.fromisoformat(message["created_at"]) for message in messages]
    assert all(earlier < later for earlier, later in pairwise(timestamps))


def test_failed_assistant_write_rolls_back_new_conversation_and_existing_turn(
    history, request_api
):
    create, _ = history
    conversation_id = create()
    before = request_api("GET", f"{CONVERSATIONS}/{conversation_id}").json()
    total = request_api("GET", CONVERSATIONS).json()["total"]

    def invalidate_assistant(mapper, connection, target):
        if target.role == "assistant":
            target.content = None

    event.listen(Message, "before_insert", invalidate_assistant)
    try:
        for options in (
            {"create_conversation": True},
            {"conversation_id": conversation_id},
        ):
            response = request_api(
                "POST", CHAT, json={"question": "Failed write", **options}
            )
            assert response.status_code == 503
            assert response.json() == {"detail": "Conversation history unavailable"}
    finally:
        event.remove(Message, "before_insert", invalidate_assistant)
    assert request_api("GET", CONVERSATIONS).json()["total"] == total
    assert request_api("GET", f"{CONVERSATIONS}/{conversation_id}").json() == before


def test_provider_outage_does_not_create_history(history, request_api, monkeypatch):
    before = request_api("GET", CONVERSATIONS).json()["total"]

    def unavailable(*args):
        raise GenerationUnavailable("unavailable")

    monkeypatch.setattr(ChatService, "answer", unavailable)
    failure = request_api(
        "POST", CHAT, json={"question": "Provider outage", "create_conversation": True}
    )
    assert failure.status_code == 503
    assert request_api("GET", CONVERSATIONS).json()["total"] == before


def test_postgres_enforces_message_foreign_key_and_cascade(history, postgres):
    create, _ = history
    with (
        pytest.raises(IntegrityError) as error,
        Session(postgres) as session,
        session.begin(),
    ):
        session.add(
            Message(conversation_id=uuid4(), role="user", content="Orphan fixture")
        )
    assert error.value.orig.sqlstate == "23503"

    conversation_id = UUID(create())
    with Session(postgres) as session, session.begin():
        conversation = session.get(Conversation, conversation_id)
        session.delete(conversation)
        session.flush()
        assert (
            session.scalar(
                select(func.count())
                .select_from(Message)
                .where(Message.conversation_id == conversation_id)
            )
            == 0
        )
