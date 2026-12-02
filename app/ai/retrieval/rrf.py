from collections.abc import Iterable, Sequence
from uuid import UUID

RRF_K = 60


def reciprocal_rank_fusion(rankings: Iterable[Sequence[UUID]]) -> dict[UUID, float]:
    """Sum reciprocal rank contributions from each distinct ranking."""
    scores: dict[UUID, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(dict.fromkeys(ranking), start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (RRF_K + rank)
    return scores
