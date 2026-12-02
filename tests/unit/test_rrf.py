from uuid import UUID

from app.ai.retrieval.rrf import reciprocal_rank_fusion


def test_fusion_is_rank_based_and_deduplicates_each_branch():
    a, b, c = (UUID(int=value) for value in range(1, 4))
    scores = reciprocal_rank_fusion([[a, a, b], [b, c]])
    assert scores[b] == 1 / 62 + 1 / 61
    assert scores[a] == 1 / 61
    assert scores[c] == 1 / 62
    assert scores[b] > scores[a] > scores[c]
