"""Freeze group assignments and fail on detected cross-split leakage."""

import json
import re
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from ml.datasets.corpus import LABELS, VERSION, documents, fingerprint

MANIFEST = Path(__file__).with_name("splits_v1.json")
SEED = 42
SPLITS = ("train", "validation", "test")
NEAR_DUPLICATE_THRESHOLD = 0.5


def vocabulary(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold()))


def audit(rows: list[dict], assignments: dict[str, str]) -> dict:
    if {row["group"] for row in rows} != set(assignments):
        raise ValueError("Split assignment does not cover the corpus groups")
    if set(assignments.values()) != set(SPLITS):
        raise ValueError("Unexpected split names")
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate document IDs")
    normalized = [
        (
            row["id"],
            assignments[row["group"]],
            tuple(re.findall(r"\w+", row["text"].casefold())),
        )
        for row in rows
    ]
    maximum = 0.0
    compared = 0
    for (left, left_split, left_tokens), (
        right,
        right_split,
        right_tokens,
    ) in combinations(normalized, 2):
        if left_split == right_split:
            continue
        compared += 1
        a, b = set(left_tokens), set(right_tokens)
        similarity = len(a & b) / len(a | b)
        if left_tokens == right_tokens or similarity >= NEAR_DUPLICATE_THRESHOLD:
            raise ValueError(
                f"Cross-split duplicate candidate: {left} / {right} ({similarity:.3f})"
            )
        maximum = max(maximum, similarity)
    counts = {split: Counter() for split in SPLITS}
    for row in rows:
        counts[assignments[row["group"]]][str(row["label_id"])] += 1
    return {
        "label_counts": {
            split: dict(sorted(counts[split].items())) for split in SPLITS
        },
        "compared_cross_split_pairs": compared,
        "max_cross_split_word_jaccard": maximum,
        "near_duplicate_threshold": NEAR_DUPLICATE_THRESHOLD,
    }


def manifest(rows: list[dict]) -> dict:
    families = defaultdict(set)
    for row in rows:
        if not vocabulary(row["text"]):
            raise ValueError(f"Empty document {row['id']}")
        families[row["label_id"]].add(row["group"])
    assignments = {}
    for label_id in range(len(LABELS)):
        groups = sorted(
            families[label_id], key=lambda group: fingerprint(f"{SEED}:{group}")
        )
        if len(groups) != 12:
            raise ValueError("Expected 12 families per category for v1")
        assignments.update(
            zip(groups, ["train"] * 8 + ["validation"] * 2 + ["test"] * 2)
        )
    return {
        "dataset_version": VERSION,
        "seed": SEED,
        "labels": list(LABELS),
        "groups": dict(sorted(assignments.items())),
        "document_sha256": {row["id"]: row["sha256"] for row in rows},
        "audit": audit(rows, assignments),
    }


def load_partition(split: str) -> list[dict]:
    if split not in SPLITS:
        raise ValueError(f"Unknown split: {split}")
    frozen = json.loads(MANIFEST.read_text(encoding="utf-8"))
    rows = documents()
    if (
        frozen["dataset_version"] != VERSION
        or frozen["labels"] != list(LABELS)
        or frozen["document_sha256"] != {row["id"]: row["sha256"] for row in rows}
    ):
        raise ValueError("Corpus does not match the frozen manifest")
    return [row for row in rows if frozen["groups"][row["group"]] == split]


if __name__ == "__main__":
    frozen = manifest(documents())
    serialized = json.dumps(frozen, indent=2) + "\n"
    if MANIFEST.exists() and MANIFEST.read_text(encoding="utf-8") != serialized:
        raise SystemExit(
            "Frozen split manifest differs. Version the dataset before changing it."
        )
    if not MANIFEST.exists():
        MANIFEST.write_bytes(serialized.encode("utf-8"))
    print(json.dumps(frozen["audit"], indent=2))
