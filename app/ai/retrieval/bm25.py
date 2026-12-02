import re
from collections import Counter
from collections.abc import Sequence
from math import log1p


def _terms(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def bm25(query: str, passages: Sequence[str]) -> dict[int, float]:
    """Score passages with lexical matches using Okapi BM25."""
    terms = set(_terms(query))
    counts = [Counter(_terms(passage)) for passage in passages]
    lengths = [sum(count.values()) for count in counts]
    total = sum(lengths)
    if not terms or not total:
        return {}

    average = total / len(counts)
    k1, b = 1.5, 0.75
    scores: dict[int, float] = {}
    for term in sorted(terms):
        matches = [
            (index, count[term]) for index, count in enumerate(counts) if term in count
        ]
        if not matches:
            continue
        weight = log1p((len(counts) - len(matches) + 0.5) / (len(matches) + 0.5))
        for index, frequency in matches:
            denominator = frequency + k1 * (1 - b + b * lengths[index] / average)
            scores[index] = (
                scores.get(index, 0.0) + weight * frequency * (k1 + 1) / denominator
            )
    return scores
