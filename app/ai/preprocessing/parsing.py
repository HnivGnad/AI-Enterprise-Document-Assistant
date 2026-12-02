import re
from dataclasses import dataclass
from io import BytesIO
from typing import BinaryIO
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError

import pymupdf
from docx import Document as open_docx
from docx.opc.exceptions import PackageNotFoundError
from docx.table import Table
from docx.text.paragraph import Paragraph
from lxml.etree import XMLSyntaxError

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TXT = "text/plain"
MAX_DOCX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_DOCX_MEMBERS = 10_000


class ParseError(ValueError):
    pass


@dataclass(frozen=True)
class ParsedSection:
    text: str
    page_number: int | None = None
    locator: str | None = None


def has_text(text: str) -> bool:
    return any(
        character.isprintable() and not character.isspace() for character in text
    )


def parse_document(source: BinaryIO, media_type: str) -> list[ParsedSection]:
    parsers = {PDF: parse_pdf, DOCX: parse_docx, TXT: parse_txt}
    sections = parsers[media_type](source.read())
    sections = [section for section in sections if has_text(section.text)]
    if not sections:
        raise ParseError("Document contains no extractable text")
    return sections


def parse_pdf(content: bytes) -> list[ParsedSection]:
    if b"%PDF-" not in content[:1024]:
        raise ParseError("Invalid PDF document")
    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            if (
                document.needs_pass
                or document.is_encrypted
                or (document.metadata or {}).get("encryption")
            ):
                raise ParseError("Encrypted PDF documents are unsupported")
            if document.is_repaired:
                raise ParseError("Invalid PDF document")
            return [
                ParsedSection(page.get_text(sort=True), page_number=index)
                for index, page in enumerate(document, start=1)
            ]
    except RuntimeError:
        raise ParseError("Invalid PDF document") from None


def iter_docx_sections(container, prefix: str = ""):
    if len(prefix) > 225:
        raise ParseError("DOCX tables are nested too deeply")
    paragraph_index = 0
    table_index = 0
    for block in container.iter_inner_content():
        if isinstance(block, Paragraph):
            paragraph_index += 1
            yield ParsedSection(
                block.text, locator=f"{prefix}paragraph:{paragraph_index}"
            )
        elif isinstance(block, Table):
            table_index += 1
            seen_cells = set()
            for row_index, row in enumerate(block.rows, start=1):
                for cell_index, cell in enumerate(
                    row.cells, start=row.grid_cols_before + 1
                ):
                    if cell._tc in seen_cells:
                        continue
                    seen_cells.add(cell._tc)
                    locator = f"{prefix}table:{table_index}/row:{row_index}/cell:{cell_index}/"
                    yield from iter_docx_sections(cell, locator)


def parse_docx(content: bytes) -> list[ParsedSection]:
    stream = BytesIO(content)
    try:
        with ZipFile(stream) as archive:
            entries = archive.infolist()
            if (
                len(entries) > MAX_DOCX_MEMBERS
                or sum(entry.file_size for entry in entries)
                > MAX_DOCX_UNCOMPRESSED_BYTES
            ):
                raise ParseError("DOCX archive exceeds the extraction limit")
            if any(entry.flag_bits & 1 for entry in entries):
                raise ParseError("Encrypted DOCX documents are unsupported")
        stream.seek(0)
        document = open_docx(stream)
        if document.element.body is None:
            raise ParseError("Invalid DOCX document")
        return list(iter_docx_sections(document))
    except ParseError:
        raise
    except (
        AttributeError,
        BadZipFile,
        PackageNotFoundError,
        XMLSyntaxError,
        KeyError,
        ValueError,
        RuntimeError,
        ZlibError,
    ):
        raise ParseError("Invalid DOCX document") from None


def parse_txt(content: bytes) -> list[ParsedSection]:
    encoding = (
        "utf-16" if content.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    )
    try:
        text = content.decode(encoding).replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise ParseError("TXT documents must use UTF-8 or UTF-16 with a BOM") from None
    if re.search(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", text):
        raise ParseError("Invalid TXT document")

    paragraphs = re.split(r"\n[ \t]*\n(?:[ \t]*\n)*", text)
    return [
        ParsedSection(paragraph, locator=f"paragraph:{index}")
        for index, paragraph in enumerate(paragraphs, start=1)
    ]
