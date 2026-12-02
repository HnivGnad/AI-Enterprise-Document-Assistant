"""Fine-tune a pinned DistilBERT checkpoint on CPU and score validation only."""

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter

import torch
from torch.utils.data import DataLoader
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from ml.classification import (
    ARTIFACTS,
    artifact_bytes,
    evaluate,
    metadata,
    runtime,
    write_json,
)
from ml.datasets.corpus import LABELS
from ml.datasets.splits import SEED, load_partition
from ml.inference.transformer import MODEL_ID, REVISION, TransformerPredictor, encode


@dataclass(frozen=True)
class Settings:
    epochs: int = 3
    batch_size: int = 8
    max_tokens: int = 64
    learning_rate: float = 2e-5
    threads: int = 4
    smoke: bool = False


def train_epoch(model, optimizer, batches) -> float:
    model.train()
    total_loss = 0.0
    samples = 0
    for batch, labels in batches:
        optimizer.zero_grad(set_to_none=True)
        loss = model(**batch, labels=labels).loss
        if not torch.isfinite(loss):
            raise ValueError("Non-finite loss")
        loss.backward()
        optimizer.step()
        total_loss += loss.item() * len(labels)
        samples += len(labels)
    return total_loss / samples


def fit(output: Path, settings: Settings) -> dict:
    if output.exists():
        raise FileExistsError(output)
    if min(settings.epochs, settings.batch_size, settings.threads) < 1:
        raise ValueError("Epochs, batch size and threads must be positive")
    train = load_partition("train")
    validation = load_partition("validation")
    if settings.smoke:
        train = [
            next(row for row in train if row["label_id"] == i)
            for i in range(len(LABELS))
        ]
        validation = validation[: settings.batch_size]
    torch.set_num_threads(settings.threads)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    tokenizer = AutoTokenizer.from_pretrained(
        MODEL_ID, revision=REVISION, local_files_only=True
    )
    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL_ID,
        revision=REVISION,
        local_files_only=True,
        use_safetensors=True,
        id2label=dict(enumerate(LABELS)),
        label2id={label: index for index, label in enumerate(LABELS)},
    )

    def collate(rows):
        batch = encode(tokenizer, [row["text"] for row in rows], settings.max_tokens)
        return batch, torch.tensor([row["label_id"] for row in rows])

    batches = DataLoader(
        train,
        batch_size=settings.batch_size,
        shuffle=True,
        generator=torch.Generator().manual_seed(SEED),
        collate_fn=collate,
    )
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=settings.learning_rate, weight_decay=0.01
    )
    before = model.classifier.weight.detach().clone()
    encoder_parameter = model.distilbert.transformer.layer[-1].ffn.lin2.weight
    encoder_before = encoder_parameter.detach().clone()
    losses = []
    start = perf_counter()
    for epoch in range(settings.epochs):
        loss = train_epoch(model, optimizer, batches)
        losses.append(loss)
        print(f"Epoch {epoch + 1}/{settings.epochs} train loss {loss:.6f}", flush=True)
    elapsed = perf_counter() - start
    if torch.equal(before, model.classifier.weight) or torch.equal(
        encoder_before, encoder_parameter
    ):
        raise RuntimeError("Training did not update both the head and encoder")
    model.eval()
    sample = validation[0]["text"]
    with torch.inference_mode():
        expected = (
            model(**encode(tokenizer, [sample], settings.max_tokens))
            .logits[0]
            .softmax(dim=-1)
        )
    meta = metadata(
        "distilbert",
        {
            **asdict(settings),
            "base_model": MODEL_ID,
            "base_revision": REVISION,
            "optimizer": "AdamW",
            "weight_decay": 0.01,
            "loss": "cross_entropy",
        },
        ("torch", "transformers", "tokenizers", "safetensors"),
        "uncalibrated_softmax",
    )
    output.mkdir(parents=True, exist_ok=False)
    model.save_pretrained(output, safe_serialization=True)
    tokenizer.save_pretrained(output)
    write_json(output / "metadata.json", meta)
    reloaded = TransformerPredictor(output, settings.max_tokens)
    torch.testing.assert_close(expected, reloaded.probabilities(sample), rtol=0, atol=0)
    report = {
        "partition": "validation",
        "metadata": meta,
        "runtime": runtime(),
        "train_documents": len(train),
        "optimizer_steps": len(batches) * settings.epochs,
        "train_seconds": elapsed,
        "train_losses": losses,
        "artifact_bytes": artifact_bytes(output),
        **evaluate(validation, reloaded.predict),
    }
    write_json(output / "validation.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ARTIFACTS / "distilbert")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--learning-rate", type=float, default=2e-5)
    args = parser.parse_args()
    print(
        json.dumps(
            fit(
                args.output,
                Settings(
                    smoke=args.smoke,
                    epochs=1 if args.smoke else args.epochs,
                    learning_rate=args.learning_rate,
                ),
            ),
            indent=2,
        )
    )
