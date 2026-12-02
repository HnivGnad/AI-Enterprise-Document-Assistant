import pytest

from app.ai.preprocessing.chunking import (
    LocalTokenizer,
    PreprocessingError,
    build_chunks,
    normalize_text,
)
from app.ai.preprocessing.parsing import ParsedSection


def test_normalization_preserves_meaningful_unicode_and_paragraphs():
    source = "\ufeff  Cafe\u0301\u00a0policy \r\n\r\n  \nNext\tline —  terms "
    assert normalize_text(source) == "Café policy\n\nNext line — terms"


def test_overlapping_windows_preserve_source_locations():
    sections = [
        ParsedSection("one two three four five six seven", page_number=3),
        ParsedSection("last paragraph", locator="paragraph:2"),
    ]
    tokenizer = LocalTokenizer()
    chunks = build_chunks(sections, tokenizer, max_tokens=4, overlap=2)
    assert [(chunk.text, chunk.page_number, chunk.locator) for chunk in chunks] == [
        ("one two three four", 3, None),
        ("three four five six", 3, None),
        ("five six seven", 3, None),
        ("last paragraph", None, "paragraph:2"),
    ]
    assert chunks == build_chunks(sections, tokenizer, max_tokens=4, overlap=2)


class TinyTokenizer(LocalTokenizer):
    max_tokens = 5
    special_tokens = 2


def test_model_limit_accounts_for_special_tokens():
    tokenizer = TinyTokenizer()
    section = ParsedSection("one two three four five")
    chunks = build_chunks([section], tokenizer, max_tokens=128, overlap=1)
    assert [chunk.text for chunk in chunks] == ["one two three", "three four five"]
    assert all(
        len(tokenizer.offsets(chunk.text)) + tokenizer.special_tokens
        <= tokenizer.max_tokens
        for chunk in chunks
    )


def test_retokenizes_excerpt_before_accepting_it():
    class ContextTokenizer(TinyTokenizer):
        max_tokens = 4

        def offsets(self, text: str) -> list[tuple[int, int]]:
            return {
                "abcd efgh ijkl": [(0, 4), (5, 9), (10, 14)],
                "abcd efgh": [(0, 4), (5, 6), (6, 9)],
                "efgh ijkl": [(0, 4), (5, 6), (6, 9)],
                "abcd": [(0, 4)],
                "efgh": [(0, 4)],
                "ijkl": [(0, 4)],
            }[text]

    chunks = build_chunks(
        [ParsedSection("abcd efgh ijkl")], ContextTokenizer(), overlap=0
    )
    assert [chunk.text for chunk in chunks] == ["abcd", "efgh", "ijkl"]


def test_empty_text_and_invalid_overlap_fail():
    tokenizer = LocalTokenizer()
    with pytest.raises(PreprocessingError, match="no indexable text"):
        build_chunks([ParsedSection(" \r\n ")], tokenizer)
    with pytest.raises(PreprocessingError, match="Invalid tokenizer budget"):
        build_chunks([ParsedSection("text")], tokenizer, max_tokens=2, overlap=2)
