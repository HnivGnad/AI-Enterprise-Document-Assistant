from io import BytesIO

import pymupdf
import pytest
from docx import Document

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
