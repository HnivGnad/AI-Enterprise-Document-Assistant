from app.core.document_upload import DOCUMENTS_PATH, MULTIPART_OVERHEAD_BYTES


def test_oversized_content_length_rejected_without_reading_body(
    monkeypatch, request_api
):
    monkeypatch.setenv("DOCUMENT_MAX_UPLOAD_BYTES", "4")

    async def unread_body():
        raise AssertionError("The oversized announced body was read")
        yield b""

    response = request_api(
        "POST",
        DOCUMENTS_PATH,
        headers={
            "Content-Type": "multipart/form-data; boundary=test",
            "Content-Length": str(MULTIPART_OVERHEAD_BYTES + 5),
        },
        content=unread_body(),
    )

    assert response.status_code == 413
    assert response.json() == {
        "detail": "Document upload request exceeds the total size limit"
    }


def test_streamed_multipart_without_content_length_stops_reading_at_limit(
    monkeypatch, request_api
):
    monkeypatch.setenv("DOCUMENT_MAX_UPLOAD_BYTES", "4")

    async def streamed_body():
        yield (
            b'--test\r\nContent-Disposition: form-data; name="file"; filename="notes.txt"\r\n'
            b"Content-Type: text/plain\r\n\r\nstart"
        )
        yield b"x" * MULTIPART_OVERHEAD_BYTES
        raise AssertionError(
            "The request continued reading after reaching its body limit"
        )

    response = request_api(
        "POST",
        DOCUMENTS_PATH,
        headers={"Content-Type": "multipart/form-data; boundary=test"},
        content=streamed_body(),
    )

    assert "content-length" not in response.request.headers
    assert response.status_code == 413
    assert response.json() == {
        "detail": "Document upload request exceeds the total size limit"
    }
