import json

import pytest

from ml.datasets.corpus import documents
from ml.datasets.splits import MANIFEST, SPLITS, audit, load_partition, manifest


def test_frozen_splits_are_reproducible_and_disjoint():
    frozen = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert frozen == manifest(documents())
    groups = []
    for split, expected in zip(SPLITS, (144, 36, 36)):
        rows = load_partition(split)
        assert len(rows) == expected
        groups.extend({row["group"] for row in rows})
    assert len(groups) == len(set(groups)) == 72


def test_audit_rejects_near_duplicate_in_another_split():
    rows = [
        {"id": "a", "group": "a", "label_id": 0, "text": "Review the ledger next week"},
        {
            "id": "b",
            "group": "b",
            "label_id": 0,
            "text": "Review the ledger next month",
        },
        {"id": "c", "group": "c", "label_id": 0, "text": "Prepare tax returns"},
    ]
    with pytest.raises(ValueError, match="Cross-split duplicate"):
        audit(rows, {"a": "train", "b": "validation", "c": "test"})
