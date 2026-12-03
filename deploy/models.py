"""Provision fixed model snapshots and verify an offline deployment before startup."""

import argparse
import json
import os
from hashlib import file_digest
from pathlib import Path
from urllib.request import urlopen

from huggingface_hub import snapshot_download

from app.ai.embeddings.minilm import MODEL_ID, MODEL_REVISION
from app.ai.retrieval.rerank import RERANKER_MODEL, RERANKER_REVISION
from app.api.v1.chat import DEFAULT_MODEL

OLLAMA_DIGEST = "a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67"
SELECTION = Path("experiments/classification/selection_v1.json")
SNAPSHOTS = (
    (MODEL_ID, MODEL_REVISION, ("modules.json", "1_Pooling/config.json")),
    (RERANKER_MODEL, RERANKER_REVISION, ()),
)


def prepare_snapshots(*, offline: bool) -> None:
    cache = Path(os.environ["HF_HOME"]) / "hub"
    for model, revision, extra_files in SNAPSHOTS:
        required = ("config.json", "model.safetensors", "tokenizer.json", *extra_files)
        snapshot = Path(
            snapshot_download(
                model,
                revision=revision,
                cache_dir=cache,
                token=False,
                local_files_only=offline,
                allow_patterns=[*required, "*.json", "vocab.txt", "LICENSE"],
            )
        )
        if snapshot.name != revision or any(
            not (snapshot / filename).is_file() for filename in required
        ):
            raise SystemExit(f"Incomplete snapshot for {model}@{revision}")
        print(f"Verified {model}@{revision}")


def verify_classifier() -> None:
    selection = json.loads(SELECTION.read_text(encoding="utf-8"))
    chosen = next(
        item
        for item in selection["candidates"]
        if item["artifact"] == selection["selected_artifact"]
    )
    artifact = Path(os.environ["CLASSIFIER_ARTIFACT_DIR"])
    for name, expected in chosen["sha256"].items():
        if name == "validation.json":
            continue
        try:
            with (artifact / name).open("rb") as source:
                actual = file_digest(source, "sha256").hexdigest()
        except OSError:
            raise SystemExit(f"Missing classifier file: {name}") from None
        if actual != expected:
            raise SystemExit(f"Classifier checksum mismatch: {name}")
    print(f"Verified classifier {selection['selected_model_version']}")


def verify_ollama() -> None:
    with urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as response:
        models = json.load(response)["models"]
    if not any(
        model["name"] == DEFAULT_MODEL and model["digest"] == OLLAMA_DIGEST
        for model in models
    ):
        raise SystemExit(
            f"Pull the pinned Ollama model {DEFAULT_MODEL} before starting the API"
        )
    print(f"Verified Ollama {DEFAULT_MODEL}@{OLLAMA_DIGEST}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("fetch", "verify"))
    args = parser.parse_args()
    offline = args.mode == "verify"
    prepare_snapshots(offline=offline)
    if offline:
        verify_classifier()
        verify_ollama()


if __name__ == "__main__":
    main()
