"""Build and describe the versioned synthetic enterprise classification corpus."""

import hashlib
import json
from collections import Counter
from pathlib import Path

VERSION = "enterprise-synthetic-v1"
LABELS = (
    "Human Resources",
    "Finance",
    "Information Technology",
    "Legal & Compliance",
    "Operations",
    "General Administration",
)
SOURCE = Path(__file__).with_name("families_v1.txt")


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def documents() -> list[dict]:
    rows = []
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        label, family, *bodies = line.split("|")
        label_id = int(label)
        group = f"{label_id}-{family}"
        if len(bodies) != 3 or not family or not 0 <= label_id < len(LABELS):
            raise ValueError(f"Invalid source family {group}")
        for number, body in enumerate(bodies, 1):
            rows.append(
                {
                    "id": f"{group}-{number}",
                    "group": group,
                    "label_id": label_id,
                    "text": body,
                    "sha256": fingerprint(body),
                    "dataset_version": VERSION,
                    "language": "en",
                    "origin": "original-fictional",
                    "license": "CC0-1.0",
                }
            )
    return rows


def eda(rows: list[dict]) -> dict:
    lengths = sorted(len(row["text"].split()) for row in rows)
    return {
        "dataset_version": VERSION,
        "documents": len(rows),
        "groups": len({row["group"] for row in rows}),
        "per_label": dict(sorted(Counter(row["label_id"] for row in rows).items())),
        "empty": lengths.count(0),
        "duplicate_ids": len(rows) - len({row["id"] for row in rows}),
        "exact_duplicate_bodies": len(rows) - len({row["sha256"] for row in rows}),
        "whitespace_words_min_median_max": [
            lengths[0],
            (lengths[(len(lengths) - 1) // 2] + lengths[len(lengths) // 2]) / 2,
            lengths[-1],
        ],
        "source_sha256": hashlib.sha256(
            SOURCE.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest(),
    }


if __name__ == "__main__":
    rows = documents()
    output = Path("data/raw") / f"{VERSION}.jsonl"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode(
            "utf-8"
        )
    )
    print(json.dumps(eda(rows), indent=2))
