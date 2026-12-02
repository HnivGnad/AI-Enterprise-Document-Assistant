import json
import sys
from enum import IntEnum


class PDFExit(IntEnum):
    INVALID = 2
    ENCRYPTED = 3
    PAGE_LIMIT = 4
    TEXT_LIMIT = 5


class PDFRejected(Exception):
    def __init__(self, code: PDFExit) -> None:
        self.code = code


def extract(
    content: bytes, max_pages: int, max_text_chars: int
) -> list[tuple[int, str]]:
    # MuPDF is isolated in the worker so a native fault cannot take down the API.
    import pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)

    with pymupdf.open(stream=content, filetype="pdf") as document:
        if (
            document.needs_pass
            or document.is_encrypted
            or (document.metadata or {}).get("encryption")
        ):
            raise PDFRejected(PDFExit.ENCRYPTED)
        if document.is_repaired:
            raise PDFRejected(PDFExit.INVALID)

        page_count = document.page_count
        if page_count > max_pages:
            raise PDFRejected(PDFExit.PAGE_LIMIT)

        sections = []
        remaining_chars = max_text_chars
        for index in range(page_count):
            text = document.load_page(index).get_text(sort=True)
            remaining_chars -= len(text)
            if remaining_chars < 0:
                raise PDFRejected(PDFExit.TEXT_LIMIT)
            sections.append((index + 1, text))
        return sections


def main() -> int:
    max_pages, max_text_chars = map(int, sys.argv[1:])
    try:
        sections = extract(sys.stdin.buffer.read(), max_pages, max_text_chars)
    except PDFRejected as error:
        return error.code
    except (RuntimeError, MemoryError):
        return PDFExit.INVALID

    json.dump(sections, sys.stdout, ensure_ascii=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
