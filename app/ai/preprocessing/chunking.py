import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import replace
from itertools import islice
from typing import Protocol

from app.ai.preprocessing.parsing import ParsedSection

CHUNK_MAX_TOKENS = 128
CHUNK_OVERLAP_TOKENS = 16
MAX_DOCUMENT_CHUNKS = 20_000


class PreprocessingError(ValueError):
    pass


class ChunkTokenizer(Protocol):
    max_tokens: int | None
    special_tokens: int

    def offsets(self, text: str) -> Sequence[tuple[int, int]]:
        """Return ordered character spans without special tokens or truncation."""


class LocalTokenizer:
    """Deterministic tokenizer for preprocessing before an embedding model is configured."""

    max_tokens = None
    special_tokens = 0
    _pattern = re.compile(r"\w{1,16}|[^\w\s]")

    def offsets(self, text: str) -> list[tuple[int, int]]:
        limit = MAX_DOCUMENT_CHUNKS * CHUNK_MAX_TOKENS
        matches = islice(self._pattern.finditer(text), limit + 1)
        offsets = [match.span() for match in matches]
        if len(offsets) > limit:
            raise PreprocessingError("Document exceeds the chunk limit")
        return offsets


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text.lstrip("\ufeff"))
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(
        " "
        if unicodedata.category(character) == "Cc" and character != "\n"
        else character
        for character in text
    )
    text = "\n".join(" ".join(line.split()) for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def build_chunks(
    sections: Iterable[ParsedSection],
    tokenizer: ChunkTokenizer,
    *,
    max_tokens: int = CHUNK_MAX_TOKENS,
    overlap: int = CHUNK_OVERLAP_TOKENS,
) -> list[ParsedSection]:
    total_budget = (
        min(max_tokens, tokenizer.max_tokens)
        if tokenizer.max_tokens is not None
        else max_tokens
    )
    budget = total_budget - tokenizer.special_tokens
    if tokenizer.special_tokens < 0 or not 0 <= overlap < budget:
        raise PreprocessingError("Invalid tokenizer budget")

    chunks = []
    for section in sections:
        text = normalize_text(section.text)
        offsets = tokenizer.offsets(text)
        start = 0
        while start < len(offsets):
            end = min(start + budget, len(offsets))
            while end > start:
                left, right = offsets[start][0], offsets[end - 1][1]
                if not 0 <= left < right <= len(text):
                    raise PreprocessingError("Tokenizer returned invalid offsets")
                excerpt = text[left:right]
                # Tokenization can change when a fragment is encoded independently.
                if 0 < len(tokenizer.offsets(excerpt)) <= budget:
                    break
                end -= 1
            else:
                raise PreprocessingError("Tokenizer cannot fit a source fragment")

            if len(chunks) == MAX_DOCUMENT_CHUNKS:
                raise PreprocessingError("Document exceeds the chunk limit")
            chunks.append(replace(section, text=excerpt))
            if end == len(offsets):
                break
            start = max(start + 1, end - overlap)
    if not chunks:
        raise PreprocessingError("Document contains no indexable text")
    return chunks
