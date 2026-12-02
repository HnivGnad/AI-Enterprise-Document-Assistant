"""Load and score a local DistilBERT checkpoint."""

from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from ml.classification import prepare

MODEL_ID = "distilbert/distilbert-base-uncased"
REVISION = "12040accade4e8a0f71eabdb258fecc2e7e948be"


def encode(tokenizer, texts: list[str], max_tokens: int):
    return tokenizer(
        [prepare(text) for text in texts],
        padding=True,
        truncation=True,
        max_length=max_tokens,
        return_tensors="pt",
    )


class TransformerPredictor:
    def __init__(self, path: Path, max_tokens: int):
        self.model = AutoModelForSequenceClassification.from_pretrained(
            path, local_files_only=True, use_safetensors=True
        ).eval()
        self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        self.max_tokens = max_tokens

    @torch.inference_mode()
    def probabilities(self, text: str) -> torch.Tensor:
        batch = encode(self.tokenizer, [text], self.max_tokens)
        return self.model(**batch).logits[0].softmax(dim=-1)

    def predict(self, text: str) -> int:
        return int(self.probabilities(text).argmax())
