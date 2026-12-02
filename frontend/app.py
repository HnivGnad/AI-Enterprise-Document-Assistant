"""Streamlit entry point. Run with python -m streamlit run frontend/app.py."""

import os

import httpx
import streamlit as st

from frontend.api_client import DEFAULT_API_URL, TIMEOUT, APIClient, APIError
from frontend.responses import SearchMethod, SourceLocator

_METHODS: dict[SearchMethod, str] = {"bm25": "BM25", "semantic": "Dense (semantic)"}
_PAGE_SIZE = 20


def _clear_results() -> None:
    # Corpus changes can invalidate rankings and the evidence behind an answer.
    st.session_state.pop("search_result", None)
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
    st.button("Refresh documents", on_click=_clear_results)
    if flash := st.session_state.pop("delete_success", None):
        st.success(flash)
    offset = st.session_state.get("document_offset", 0)
    try:
        page = api.documents(offset, _PAGE_SIZE)
        if offset and not page.items:
            offset = max(0, (page.total - 1) // _PAGE_SIZE * _PAGE_SIZE)
            _move_page(offset)
            page = api.documents(offset, _PAGE_SIZE)
    except APIError as error:
        st.error(str(error))
        return

    if not page.items:
        st.info("No documents uploaded.")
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
        method = st.radio(
            "Search method",
            ["bm25", "semantic"],
            format_func=_METHODS.__getitem__,
            horizontal=True,
        )
        top_k = st.number_input("Maximum results", min_value=1, max_value=50, value=5)
        submitted = st.form_submit_button("Search", type="primary")
    if submitted:
        st.session_state.pop("search_result", None)
        if not query.strip():
            st.warning("Enter a search query.")
        else:
            try:
                with st.spinner("Searching…"):
                    response = api.search(query.strip(), method, top_k)
                st.session_state.search_result = (query.strip(), response)
            except APIError as error:
                st.error(str(error))

    if "search_result" not in st.session_state:
        return
    submitted_query, response = st.session_state.search_result
    st.text(f"Results for {submitted_query}")
    if not response.hits:
        st.info("No matching passages.")
    for hit in response.hits:
        with st.container(border=True):
            st.text(f"{hit.filename} · {_location(hit.locator)}")
            st.caption(
                f"Rank {hit.rank} · {_METHODS[hit.method]} score {hit.score:.6g}"
            )
            st.text(hit.excerpt)


def _chat(api: APIClient) -> None:
    with st.form("chat_form"):
        question = st.text_area("Question about your documents", max_chars=1000)
        submitted = st.form_submit_button("Ask", type="primary")
    if submitted:
        st.session_state.pop("chat_result", None)
        if not question.strip():
            st.warning("Enter a question.")
        else:
            try:
                with st.spinner("Checking document evidence…"):
                    answer = api.chat(question.strip())
                st.session_state.chat_result = (question.strip(), answer)
            except APIError as error:
                st.error(str(error))

    if "chat_result" not in st.session_state:
        return
    submitted_question, answer = st.session_state.chat_result
    with st.chat_message("user"):
        st.text(submitted_question)
    with st.chat_message("assistant"):
        if answer.abstained:
            st.caption("Insufficient evidence")
        st.text(answer.answer)
        st.caption(f"API latency · {answer.latency_ms:,} ms")
        if answer.citations:
            st.markdown("**Sources**")
            for cited in answer.citations:
                with st.container(border=True):
                    st.text(f"{cited.filename} · {_location(cited.locator)}")
                    st.text(cited.excerpt)
                    st.text(
                        f"Document ID: {cited.document_id}\nChunk ID: {cited.chunk_id}"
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
        documents, search, chat = st.tabs(["Documents", "Search", "Chat"])
        with documents:
            _documents(api)
        with search:
            _search(api)
        with chat:
            _chat(api)


if __name__ == "__main__":
    main()
