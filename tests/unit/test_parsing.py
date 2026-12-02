from io import BytesIO

import pymupdf
import pytest
from docx import Document

from app.ai.preprocessing import parsing
from app.ai.preprocessing._pdf_worker import PDFExit, PDFRejected, extract
from app.ai.preprocessing.parsing import DOCX, PDF, TXT, ParseError, parse_document


def test_pdf_uses_original_one_based_pages():
    with pymupdf.open() as pdf:
        pdf.new_page()
        page = pdf.new_page()
        page.insert_text((72, 72), "Travel policy")
        sections = parse_document(BytesIO(pdf.tobytes()), PDF)
    assert len(sections) == 1
    assert sections[0].text.strip() == "Travel policy"
    assert sections[0].page_number == 2
    assert sections[0].locator is None


def test_pdf_without_extractable_text_is_rejected():
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.draw_rect(pymupdf.Rect(10, 10, 50, 50))
        with pytest.raises(ParseError, match="no extractable text"):
            parse_document(BytesIO(pdf.tobytes()), PDF)


@pytest.mark.parametrize("user_password", ["private", ""])
def test_encrypted_pdf_is_rejected(user_password):
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "Private")
        encrypted = pdf.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            user_pw=user_password,
            owner_pw="owner",
        )
    with pytest.raises(ParseError, match="Encrypted"):
        parse_document(BytesIO(encrypted), PDF)


def test_docx_preserves_body_order_and_table_locators():
    document = Document()
    document.add_paragraph("Travel policy")
    document.add_paragraph("")
    table = document.add_table(rows=1, cols=2)
    merged = table.cell(0, 0).merge(table.cell(0, 1))
    merged.text = "Approval required"
    document.add_paragraph("Submit receipts")
    content = BytesIO()
    document.save(content)
    content.seek(0)

    sections = parse_document(content, DOCX)

    assert [(section.locator, section.text) for section in sections] == [
        ("paragraph:1", "Travel policy"),
        ("table:1/row:1/cell:1/paragraph:1", "Approval required"),
        ("paragraph:3", "Submit receipts"),
    ]
    assert all(section.page_number is None for section in sections)


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16"])
def test_txt_line_endings_and_paragraph_locators(encoding):
    content = "Travel policy\r\nContinued\r\n\r\nSubmit receipts".encode(encoding)
    sections = parse_document(BytesIO(content), TXT)
    assert [(section.locator, section.text) for section in sections] == [
        ("paragraph:1", "Travel policy\nContinued"),
        ("paragraph:2", "Submit receipts"),
    ]
    assert all(section.page_number is None for section in sections)


@pytest.mark.parametrize(
    "media, content",
    [
        (PDF, b"%PDF-1.7\ninvalid"),
        (DOCX, b"not a zip"),
        (TXT, b"\x01garbage"),
        (TXT, b"\xff"),
    ],
)
def test_corrupt_documents_are_rejected(media, content):
    with pytest.raises(ParseError):
        parse_document(BytesIO(content), media)


@pytest.fixture
def two_page_pdf():
    with pymupdf.open() as pdf:
        for text in ("First", "Second"):
            pdf.new_page().insert_text((72, 72), text)
        return pdf.tobytes()


def test_pdf_page_budget_checked_before_loading_pages(two_page_pdf, monkeypatch):
    def unexpected_load(*args):
        pytest.fail("Over-limit PDF reached page loading")

    monkeypatch.setattr(pymupdf.Document, "load_page", unexpected_load)
    with pytest.raises(PDFRejected) as rejected:
        extract(two_page_pdf, max_pages=1, max_text_chars=100)
    assert rejected.value.code == PDFExit.PAGE_LIMIT


def test_pdf_accepts_exact_budgets_and_rejects_excess_text(two_page_pdf, monkeypatch):
    monkeypatch.setattr(parsing, "MAX_PDF_PAGES", 2)
    monkeypatch.setattr(parsing, "MAX_PDF_TEXT_CHARS", len("FirstSecond"))
    sections = parse_document(BytesIO(two_page_pdf), PDF)
    assert [(section.page_number, section.text) for section in sections] == [
        (1, "First"),
        (2, "Second"),
    ]

    monkeypatch.setattr(parsing, "MAX_PDF_TEXT_CHARS", len("FirstSecond") - 1)
    with pytest.raises(ParseError, match="exceeds the extracted text limit"):
        parse_document(BytesIO(two_page_pdf), PDF)


@pytest.mark.parametrize(
    "worker_code, detail",
    [
        ("import os; os._exit(99)", "Invalid PDF document"),
        (
            "import time; time.sleep(60)",
            "PDF document exceeds the extraction time limit",
        ),
    ],
)
def test_pdf_worker_failure_is_sanitized(
    two_page_pdf, monkeypatch, tmp_path, worker_code, detail
):
    worker = tmp_path / "test_pdf_worker.py"
    worker.write_text(worker_code, encoding="utf-8")
    monkeypatch.setattr(parsing, "PDF_WORKER_PATH", worker)
    monkeypatch.setattr(
        parsing, "PDF_TIMEOUT_SECONDS", 0.25 if "sleep" in worker_code else 5
    )
    with pytest.raises(ParseError, match=f"^{detail}$"):
        parse_document(BytesIO(two_page_pdf), PDF)


@pytest.mark.parametrize(
    "limit_name", ["MAX_DOCX_MEMBERS", "MAX_DOCX_UNCOMPRESSED_BYTES"]
)
def test_docx_zip_limits_still_apply(monkeypatch, limit_name):
    document = Document()
    document.add_paragraph("Travel policy")
    content = BytesIO()
    document.save(content)
    content.seek(0)

    monkeypatch.setattr(parsing, limit_name, 1)
    with pytest.raises(ParseError, match="DOCX archive exceeds the extraction limit"):
        parse_document(content, DOCX)


def test_pdf_text_budget_stops_before_loading_another_page(two_page_pdf, monkeypatch):
    load_page = pymupdf.Document.load_page
    loaded = []

    def record_page(document, index):
        loaded.append(index)
        return load_page(document, index)

    monkeypatch.setattr(pymupdf.Document, "load_page", record_page)
    with pytest.raises(PDFRejected) as rejected:
        extract(two_page_pdf, max_pages=2, max_text_chars=4)
    assert rejected.value.code == PDFExit.TEXT_LIMIT
    assert loaded == [0]
