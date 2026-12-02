import os

from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

DOCUMENTS_PATH = "/api/v1/documents"
MULTIPART_OVERHEAD_BYTES = 64 * 1024
REQUEST_TOO_LARGE = "Document upload request exceeds the total size limit"


def document_max_upload_bytes() -> int:
    limit = int(os.environ.get("DOCUMENT_MAX_UPLOAD_BYTES", "20971520"))
    if limit < 1:
        raise ValueError("Document upload limit must be positive")
    return limit


class DocumentUploadLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        root = scope.get("root_path", "").rstrip("/")
        if root and path.startswith(f"{root}/"):
            path = path[len(root) :]
        if path.rstrip("/") != DOCUMENTS_PATH:
            await self.app(scope, receive, send)
            return

        try:
            limit = document_max_upload_bytes() + MULTIPART_OVERHEAD_BYTES
        except ValueError:
            response = JSONResponse(
                {"detail": "Document service unavailable"}, status_code=503
            )
            await response(scope, receive, send)
            return

        try:
            announced_size = int(Headers(scope=scope).get("content-length", ""))
        except ValueError:
            announced_size = 0
        if announced_size > limit:
            response = JSONResponse({"detail": REQUEST_TOO_LARGE}, status_code=413)
            await response(scope, receive, send)
            return

        received = 0

        async def bounded_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise HTTPException(413, REQUEST_TOO_LARGE)
            return message

        await self.app(scope, bounded_receive, send)
