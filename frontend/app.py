"""Streamlit entry point. Run with python -m streamlit run frontend/app.py."""

import os
from uuid import UUID

import httpx
import streamlit as st

from frontend.api_client import DEFAULT_API_URL, TIMEOUT, APIClient, APIError
from frontend.metrics import render_metrics
from frontend.responses import (
    Citation,
    ConversationDetail,
    ConversationSummary,
    SearchMethod,
    SourceLocator,
)

_METHODS: dict[SearchMethod, str] = {
    "bm25": "BM25",
    "semantic": "Dense (semantic)",
    "hybrid": "Hybrid (RRF)",
}
_SEARCH_OPTIONS = {**_METHODS, "rerank": "Hybrid with reranking"}
_SEARCH_FALLBACKS = {
    "dense_unavailable": "Dense search is unavailable. Showing BM25 results.",
    "reranker_unavailable": "The reranker is unavailable. Showing hybrid (RRF) results.",
}
_PAGE_SIZE = 20
_CATEGORIES = (
    "Human Resources",
    "Finance",
    "Information Technology",
    "Legal & Compliance",
    "Operations",
    "General Administration",
)


def _category_filter(label: str, **kwargs) -> int | None:
    return st.selectbox(
        label,
        options=[None, *range(len(_CATEGORIES))],
        format_func=lambda category: (
            "All categories" if category is None else _CATEGORIES[category]
        ),
        **kwargs,
    )


def _classification_details(
    category: str, confidence: float | None, version: str | None
) -> None:
    st.text(f"Category: {category}")
    if confidence is not None:
        st.text(f"Confidence: {confidence:.1%}")
    if version is not None:
        st.text(f"Model version: {version}")


def _classify(api: APIClient) -> None:
    with st.form("classify_form"):
        text = st.text_area("Text to classify", max_chars=32_768)
        submitted = st.form_submit_button("Classify text", type="primary")
    if submitted:
        st.session_state.pop("classification_result", None)
        if not text.strip():
            st.warning("Enter text to classify.")
        else:
            try:
                with st.spinner("Classifying…"):
                    st.session_state.classification_result = api.classify(text.strip())
            except APIError as error:
                st.error(str(error))

    if prediction := st.session_state.get("classification_result"):
        _classification_details(
            prediction.category, prediction.confidence, prediction.model_version
        )


def _clear_results() -> None:
    # Corpus changes can invalidate rankings and the evidence behind an answer.
    st.session_state.pop("search_result", None)
    st.session_state.pop("summary_result", None)
    _clear_chat_result()


def _clear_chat_result() -> None:
    st.session_state.pop("chat_result", None)


def _upload(api: APIClient) -> None:
    with st.form("upload_form", clear_on_submit=True):
        upload = st.file_uploader(
            "Choose a PDF, DOCX, or TXT file",
            type=["pdf", "docx", "txt"],
            max_upload_size=20,
        )
        submitted = st.form_submit_button("Upload and index", type="primary")
    if not submitted:
        return
    if upload is None:
        st.warning("Choose a document to upload.")
        return

    _clear_results()
    try:
        with st.spinner("Uploading and indexing…"):
            document = api.upload(upload.name, upload.type, upload)
    except APIError as error:
        st.error(str(error))
        return

    if document.status == "READY":
        st.success("Document uploaded and ready to search.")
    elif document.status == "FAILED":
        st.error("Document processing failed.")
        if document.error_message:
            st.text(document.error_message)
    else:
        st.info(f"Upload status · {document.status}")
    st.session_state.document_offset = 0
    st.session_state.selected_document = document.id


def _move_page(offset: int) -> None:
    st.session_state.document_offset = offset
    st.session_state.pop("selected_document", None)


def _documents(api: APIClient) -> None:
    _upload(api)
    st.subheader("Document library")
    category = _category_filter("Document category", on_change=_move_page, args=(0,))
    st.button("Refresh documents", on_click=_clear_results)
    if flash := st.session_state.pop("delete_success", None):
        st.success(flash)
    offset = st.session_state.get("document_offset", 0)
    try:
        page = api.documents(offset, _PAGE_SIZE, category)
        if offset and not page.items:
            offset = max(0, (page.total - 1) // _PAGE_SIZE * _PAGE_SIZE)
            _move_page(offset)
            page = api.documents(offset, _PAGE_SIZE, category)
    except APIError as error:
        st.error(str(error))
        return

    if not page.items:
        st.info(
            "No documents uploaded."
            if category is None
            else "No documents in this category."
        )
        return

    end = page.offset + len(page.items)
    st.caption(f"Showing {page.offset + 1}–{end} of {page.total}")
    previous, following, _ = st.columns([1, 1, 3])
    previous.button(
        "Previous page",
        on_click=_move_page,
        args=(max(0, offset - _PAGE_SIZE),),
        disabled=offset == 0,
    )
    following.button(
        "Next page",
        on_click=_move_page,
        args=(offset + _PAGE_SIZE,),
        disabled=end >= page.total,
    )
    items = {item.id: f"{item.filename} · {item.status}" for item in page.items}
    if st.session_state.get("selected_document") not in items:
        st.session_state.pop("selected_document", None)
    selected = st.selectbox(
        "Select a document",
        options=list(items),
        format_func=items.__getitem__,
        index=None,
        key="selected_document",
    )
    if selected is None:
        return

    try:
        document = api.document(selected)
    except APIError as error:
        st.error(str(error))
        return

    with st.container(border=True):
        st.text(document.filename)
        st.caption(f"{document.status} · {document.size_bytes:,} bytes")
        st.text(
            f"Media type: {document.media_type}\n"
            f"Document ID: {document.id}\n"
            f"Created: {document.created_at:%Y-%m-%d %H:%M:%S} UTC\n"
            f"Updated: {document.updated_at:%Y-%m-%d %H:%M:%S} UTC"
        )
        _classification_details(
            "Unclassified"
            if document.category is None
            else _CATEGORIES[document.category],
            document.classification_confidence,
            document.classifier_version,
        )
        if document.error_message:
            st.text(document.error_message)
        confirmed = st.checkbox("Confirm deletion", key=f"confirm_{document.id}")
        if st.button("Delete document", disabled=not confirmed):
            # A timed-out or failed delete can still have taken the source out of READY.
            _clear_results()
            try:
                with st.spinner("Deleting document…"):
                    api.delete(document.id)
            except APIError as error:
                st.error(str(error))
            else:
                st.session_state.delete_success = "Document deleted."
                st.rerun()
        if document.status == "READY":
            _summarize(api, document.id)


def _summarize(api: APIClient, document_id: UUID) -> None:
    if st.button("Summarize document"):
        st.session_state.pop("summary_result", None)
        try:
            with st.spinner("Summarizing document evidence…"):
                st.session_state.summary_result = (
                    document_id,
                    api.summarize(document_id),
                )
        except APIError as error:
            st.error(str(error))
    result = st.session_state.get("summary_result")
    if result is None or result[0] != document_id:
        return

    summary = result[1]
    st.markdown("**Document summary**")
    if summary.abstained:
        st.caption("Insufficient evidence")
    st.text(summary.summary)
    st.caption(f"API latency · {summary.latency_ms:,} ms")
    _render_citations(summary.citations)


def _location(locator: SourceLocator | None) -> str:
    parts = []
    if locator is not None:
        if locator.page_number is not None:
            parts.append(f"Page {locator.page_number}")
        if locator.reference:
            parts.append(locator.reference)
    return " · ".join(parts) or "Location unavailable"


def _search(api: APIClient) -> None:
    with st.form("search_form"):
        query = st.text_input("Search query", max_chars=1000)
        option = st.radio(
            "Search method",
            list(_SEARCH_OPTIONS),
            format_func=_SEARCH_OPTIONS.__getitem__,
            horizontal=True,
        )
        top_k = st.number_input("Maximum results", min_value=1, max_value=50, value=5)
        category = _category_filter("Search category")
        submitted = st.form_submit_button("Search", type="primary")
    if submitted:
        st.session_state.pop("search_result", None)
        if not query.strip():
            st.warning("Enter a search query.")
        else:
            try:
                with st.spinner("Searching…"):
                    rerank = option == "rerank"
                    method = "hybrid" if rerank else option
                    response = api.search(
                        query.strip(), method, top_k, category, rerank=rerank
                    )
                st.session_state.search_result = (
                    query.strip(),
                    category,
                    rerank,
                    response,
                )
            except APIError as error:
                st.error(str(error))

    if "search_result" not in st.session_state:
        return
    submitted_query, submitted_category, reranked, response = (
        st.session_state.search_result
    )
    st.text(f"Results for {submitted_query}")
    if submitted_category is not None:
        st.text(f"Category: {_CATEGORIES[submitted_category]}")
    if response.fallback:
        st.info(_SEARCH_FALLBACKS[response.fallback])
    if not response.hits:
        st.info("No matching passages.")
    for hit in response.hits:
        with st.container(border=True):
            st.text(f"{hit.filename} · {_location(hit.locator)}")
            score_type = (
                "Reranker"
                if reranked and response.fallback is None
                else _METHODS[hit.method]
            )
            st.caption(f"Rank {hit.rank} · {score_type} score {hit.score:.6g}")
            st.text(hit.excerpt)


def _render_assistant(
    content: str,
    citations: list[Citation],
    latency_ms: int | None,
    *,
    abstained: bool = False,
) -> None:
    with st.chat_message("assistant"):
        if abstained:
            st.caption("Insufficient evidence")
        st.text(content)
        if latency_ms is not None:
            st.caption(f"API latency · {latency_ms:,} ms")
        _render_citations(citations)


def _render_citations(citations: list[Citation]) -> None:
    if not citations:
        return

    st.markdown("**Sources**")
    for cited in citations:
        with st.container(border=True):
            st.text(f"{cited.filename} · {_location(cited.locator)}")
            st.text(cited.excerpt)
            st.text(f"Document ID: {cited.document_id}\nChunk ID: {cited.chunk_id}")


def _move_history_page(offset: int) -> None:
    st.session_state.history_offset = offset
    st.session_state.pop("history_selection", None)


def _conversation_label(item: ConversationSummary) -> str:
    return f"{item.title} · {item.created_at:%Y-%m-%d %H:%M} UTC · {str(item.id)[:8]}"


def _select_conversation(api: APIClient) -> UUID | None:
    offset = st.session_state.get("history_offset", 0)
    page = api.conversations(offset, _PAGE_SIZE)
    if offset and not page.items:
        offset = max(0, (page.total - 1) // _PAGE_SIZE * _PAGE_SIZE)
        _move_history_page(offset)
        page = api.conversations(offset, _PAGE_SIZE)

    labels = {item.id: _conversation_label(item) for item in page.items}
    if created_id := st.session_state.pop("new_conversation_id", None):
        if created_id not in labels:
            labels[created_id] = _conversation_label(api.conversation(created_id))
        st.session_state.history_selection = created_id

    if not labels:
        st.info("Ask a question to start a saved conversation.")
        return None

    end = page.offset + len(page.items)
    st.caption(f"Conversations {page.offset + 1}–{end} of {page.total}")
    previous, following, new = st.columns([1, 1, 1])
    previous.button(
        "Previous conversations",
        on_click=_move_history_page,
        args=(max(0, page.offset - page.limit),),
        disabled=page.offset == 0,
    )
    following.button(
        "Next conversations",
        on_click=_move_history_page,
        args=(end,),
        disabled=end >= page.total,
    )
    new.button("New conversation", on_click=_move_history_page, args=(0,))

    if st.session_state.get("history_selection") not in labels:
        st.session_state.pop("history_selection", None)
    return st.selectbox(
        "Saved conversation",
        options=list(labels),
        format_func=labels.__getitem__,
        index=None,
        placeholder="Start a new conversation",
        key="history_selection",
    )


def _render_conversation(conversation: ConversationDetail) -> None:
    st.text(conversation.title)
    if not conversation.messages:
        st.info("This conversation has no messages.")
    for message in conversation.messages:
        if message.role == "assistant":
            _render_assistant(message.content, message.citations, message.latency_ms)
        else:
            with st.chat_message("user"):
                st.text(message.content)


def _chat(api: APIClient) -> None:
    save = st.toggle("Save conversation history", on_change=_clear_chat_result)
    conversation_id = None
    conversation = None
    if save:
        try:
            conversation_id = _select_conversation(api)
            if conversation_id is not None:
                conversation = api.conversation(conversation_id)
        except APIError as error:
            st.error(str(error))
            return

    with st.form("chat_form"):
        question = st.text_area("Question about your documents", max_chars=1000)
        category = _category_filter("Chat category", key="chat_category")
        submitted = st.form_submit_button("Ask", type="primary")
    if submitted:
        _clear_chat_result()
        if not question.strip():
            st.warning("Enter a question.")
        else:
            try:
                with st.spinner("Checking document evidence…"):
                    answer = api.chat(
                        question.strip(),
                        category,
                        conversation_id=conversation_id,
                        create_conversation=save and conversation_id is None,
                    )
            except APIError as error:
                st.error(str(error))
            else:
                if save:
                    if answer.conversation_id is None or (
                        conversation_id is not None
                        and answer.conversation_id != conversation_id
                    ):
                        st.error(
                            "The API did not confirm the saved conversation. Check history before retrying."
                        )
                    else:
                        if conversation_id is None:
                            st.session_state.history_offset = 0
                            st.session_state.new_conversation_id = (
                                answer.conversation_id
                            )
                        st.rerun()
                else:
                    st.session_state.chat_result = (question.strip(), category, answer)

    if conversation is not None:
        _render_conversation(conversation)
    elif not save and (result := st.session_state.get("chat_result")):
        submitted_question, submitted_category, answer = result
        with st.chat_message("user"):
            st.text(submitted_question)
            if submitted_category is not None:
                st.text(f"Category: {_CATEGORIES[submitted_category]}")
        _render_assistant(
            answer.answer,
            answer.citations,
            answer.latency_ms,
            abstained=answer.abstained,
        )


def main() -> None:
    st.set_page_config(page_title="Enterprise Document Assistant")
    st.title("Enterprise Document Assistant")
    api_url = os.environ.get("DOCUMENT_ASSISTANT_API_URL", DEFAULT_API_URL)
    try:
        http = httpx.Client(base_url=api_url, timeout=TIMEOUT, trust_env=False)
    except httpx.InvalidURL:
        st.error("Check the configured document API URL.")
        return
    with http:
        api = APIClient(http)
        documents, search, chat, classify, metrics = st.tabs(
            ["Documents", "Search", "Chat", "Classify", "Metrics"],
            key="view",
            on_change="rerun",
            bind="query-params",
        )
        if metrics.open:
            with metrics:
                render_metrics(api)
            return
        with documents:
            _documents(api)
        with search:
            _search(api)
        with chat:
            _chat(api)
        with classify:
            _classify(api)


if __name__ == "__main__":
    main()
