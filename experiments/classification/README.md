# Reproduce the enterprise classification experiment

Run from the repository root in PowerShell with Python 3.11 and uv. Each
training command expects its destination to be new. Use a clean worktree for
the complete experiment. Training and inference use CPU and local files. The
only model acquisition is the public pinned DistilBERT snapshot.

```powershell
uv sync --locked --group ml
uv run --locked python -m ml.datasets.corpus
uv run --locked python -m ml.datasets.splits

$env:HF_HOME = Join-Path (Get-Location) '.local/huggingface'
$env:HF_HUB_DISABLE_XET = '1'
uv run --locked hf download distilbert/distilbert-base-uncased --revision 12040accade4e8a0f71eabdb258fecc2e7e948be --include config.json tokenizer.json tokenizer_config.json vocab.txt model.safetensors LICENSE

uv run --locked python -m ml.training.train_baseline lr
uv run --locked python -m ml.training.train_baseline nb
uv run --locked python -m ml.training.train_baseline svm
uv run --locked python -m ml.training.train_transformer --smoke --output artifacts/models/distilbert-smoke
uv run --locked python -m ml.training.train_transformer
uv run --locked python -m ml.training.train_baseline lr --lr-c 4 --output artifacts/models/lr-c4
uv run --locked python -m ml.training.train_transformer --learning-rate 5e-5 --output artifacts/models/distilbert-lr5e5

uv run --locked python -m ml.evaluation.select_classifier
uv run --locked --group ml python -m ml.evaluation.evaluate_classifier
```

The storage under `data/raw/`, `artifacts/models/`, `.local/`, and `mlruns/` is
ignored by Git. The [frozen validation decision](selection_v1.json) lists
the exact settings and SHA-256 hashes of the original artifacts. Use
`--verify-original-files` for a checksum-matched copy of the original files.
For reproduced files the evaluator checks the frozen artifact metadata and
model identity. Runtime metadata, timings and serialization can vary across
machines. The [held-out report](held_out_v1.json) identifies all six original
MLflow runs. Evaluation writes a new local report under `mlruns/held_out.json`
by default. It uses SQLite at `mlruns/classification.db` with JSON metadata
and held-out reports stored under `mlruns/artifacts/`. The package dependency
is the optional `ml` group and the experiment uses no tracking server.

## P1-08 adapter

Load the selected trusted local artifact once per process. Use the same
classifier instance for normalized document text in both ingestion and the
classification service. The weights remain under
`artifacts/models/distilbert-lr5e5` and the SHA-256 of the original
`model.safetensors` is
`d3d0023c368d07528627f218ff9404a86eda434fb823f7ed47ca3b85c0311470`.

```python
from pathlib import Path

from ml.inference.classifier import ArtifactClassifier

classifier = ArtifactClassifier.load(Path("artifacts/models/distilbert-lr5e5"))
result = classifier.classify("Schedule the supplier invoice for payment.")
```

`Classification` contains `category_id` (0–5), `category` (display label),
`confidence` (uncalibrated float from 0 to 1), and `model_version`.
`ArtifactClassifier.confidence_semantics` reports the score type.
`InvalidClassifierInput` indicates empty normalized text.
`ClassifierUnavailable` indicates an unavailable or incompatible artifact
or a scoring failure. The backend owns HTTP validation, sanitized error
responses, and persistence. The adapter reads the transformer artifact
offline. The joblib loaders for the alternative classical artifacts expect
trusted local files.

See the [model card](../../docs/model-card.md) for measured performance,
the confusion matrix and limitations.
