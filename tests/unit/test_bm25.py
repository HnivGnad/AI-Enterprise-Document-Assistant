from app.ai.retrieval.bm25 import bm25


def test_bm25_ranks_matches_above_irrelevant_passages():
    scores = bm25(
        "RECEIPTS audit", ["Travel receipts audit", "Travel receipts", "Laptop"]
    )
    assert scores[0] > scores[1] > 0
    assert 2 not in scores


def test_bm25_empty_and_no_match():
    assert bm25("travel", []) == {}
    assert bm25("travel", ["", "laptop"]) == {}
    assert bm25("!!!", ["travel"]) == {}
