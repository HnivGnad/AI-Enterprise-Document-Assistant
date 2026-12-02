"""Exercise the pinned CPU embedder on synthetic inputs without a database."""

import argparse
import math
from importlib.metadata import version
from time import perf_counter

import torch

from app.ai.embeddings.minilm import EmbeddingInputError, MiniLMEmbedder
from app.ai.preprocessing.chunking import ChunkTokenizer, build_chunks
from app.ai.preprocessing.parsing import ParsedSection


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline", action="store_true", help="Use the local model cache"
    )
    args = parser.parse_args()
    torch.set_num_threads(2)
    assert torch.version.cuda is None and not torch.cuda.is_available()

    embedder = MiniLMEmbedder(local_files_only=args.offline, batch_size=2)
    tokenizer: ChunkTokenizer = embedder
    assert tokenizer.max_tokens == 256 and tokenizer.special_tokens == 2
    assert tokenizer.offsets("  Café 😊.") == [(2, 6), (7, 8), (8, 9)]

    limit = "policy " * 254
    oversized = limit + "policy"
    assert len(tokenizer.offsets(oversized)) == 255
    try:
        embedder.encode(["Expense policy", oversized])
    except EmbeddingInputError as error:
        assert "input 2 exceeds" in str(error)
    else:
        raise AssertionError("An oversized input was embedded.")

    section = ParsedSection(text=oversized, page_number=3)
    chunks = build_chunks([section], tokenizer)
    budgets = [len(tokenizer.offsets(chunk.text)) + 2 for chunk in chunks]
    assert len(chunks) > 1 and max(budgets) == 128
    assert all(
        chunk.page_number == 3 and chunk.text in section.text for chunk in chunks
    )

    inputs = [
        "Travel approval",
        limit,
        "Finance audit evidence",
        *[c.text for c in chunks],
    ]
    start = perf_counter()
    batch = embedder.encode(inputs)
    seconds = perf_counter() - start
    assert len(batch) == len(inputs)
    norms = [math.hypot(*vector) for vector in batch]
    assert all(
        len(vector) == 384 and abs(norm - 1.0) < 1e-5
        for vector, norm in zip(batch, norms)
    )
    for text, vector in zip(inputs, batch):
        single = embedder.encode([text])[0]
        assert math.dist(vector, single) < 1e-5

    print(
        f"{embedder.model_id}@{embedder.model_revision}, Torch {torch.__version__}, "
        f"Sentence Transformers {version('sentence-transformers')}, CPU"
    )
    print(
        f"Batch {len(batch)} x {embedder.dimensions} in {seconds:.3f}s, "
        f"max norm error {max(abs(norm - 1.0) for norm in norms):.2e}, "
        f"chunk budgets {budgets}, order matches single-input encoding"
    )


if __name__ == "__main__":
    main()
