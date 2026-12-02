# Machine Learning and Deep Learning

## P1-01 · 2026-12-02 · IN_PROGRESS

Integrated P0-12 is DONE at `f9f7233`. Verified the integrated tracker and
fast-forwarded the clean `feature/ml` worktree to that commit before editing.
This branch is the sole dependency and lockfile writer for P1-01 through P1-07
under the operator's coordination with Integration. Integration owns project
tracker and merge acceptance.

## P1-01 · DONE

`uv sync --locked`, `uv run --locked ruff check ml`, `uv run --locked ruff format --check ml`,
and `uv run --locked python -m ml.datasets.corpus` exited 0. The manifest has 216
documents across 72 families, 36 per label, no empty text, duplicate IDs or
exact duplicate bodies, and 10/13/18 min/median/max whitespace words.
The LF-normalized source SHA-256 is
`93d96a01be5c143c7984340233555fc19e56380c55e81caaba6348bf2dd3f11b`.
Original synthetic CC0-1.0 provenance, label boundaries and limits are in the
dataset card. Independent annotation was unavailable. P1-02 is eligible.

## P1-02 · 2026-12-02 · IN_PROGRESS

Depends on the committed P1-01 corpus.

## P1-02 · DONE

`uv run --locked python -m ml.datasets.splits`, Ruff lint and format checks for
`ml tests/unit/test_ml_splits.py`, and
`uv run --locked pytest -q tests/unit/test_ml_splits.py` exited 0.
The frozen split is 144/36/36 documents and 48/12/12 whole families.
No family or normalized duplicate crosses splits. The audit compared 11,664
cross-split pairs, with maximum word Jaccard 0.35 against a 0.50 cutoff.
The audit does not measure semantic paraphrase similarity. P1-03 and P1-04
are eligible.

## P1-03 · 2026-12-02 · IN_PROGRESS

Depends on the frozen grouped P1-02 split.

## P1-03 · DONE

`uv run --locked python -m ml.training.train_baseline KIND` exited 0 for
`lr`, `nb`, and `svm`. Each fit used 144 train rows, verified joblib reload
prediction parity, and scored 36 validation rows. Accuracy / macro F1 was
0.6667 / 0.6411 for LR, 0.6111 / 0.6102 for NB, and 0.6667 / 0.6411 for
SVM. Serialized artifacts total 56,049 / 49,409 / 55,775 bytes, respectively,
including metadata. Warm single-document P95 was 0.748 / 0.681 / 0.728 ms.
SVM has no probability output. Validation JSON and model files are under the
ignored `artifacts/models/` tree. Ruff and the split tests exited 0.
The held-out set was reserved for P1-07. P1-04 is the next ordered task.

## P1-04 · 2026-12-02 · IN_PROGRESS

Depends on the frozen grouped P1-02 split. CPU training uses the locked Torch wheel.

## P1-04 · DONE

Pinned `distilbert/distilbert-base-uncased` at
`12040accade4e8a0f71eabdb258fecc2e7e948be` (Apache-2.0). The local
`uv run --locked hf download` for that revision and its safetensors,
configuration, tokenizer and license files exited 0. With `HF_HOME`
pointing to the worktree cache, `uv run --locked python -m
ml.training.train_transformer --smoke --output artifacts/models/distilbert-smoke`
exited 0. One six-example CPU batch produced loss 1.807254, updated the
classification head and an encoder weight, and reloaded identical sample
probabilities from the saved checkpoint. Smoke used only training and
validation samples. Ruff and split tests exited 0. P1-05 is eligible.

## P1-05 · 2026-12-02 · IN_PROGRESS

Depends on the tested CPU training pipeline from P1-04.

## P1-05 · DONE

With worktree-local `HF_HOME`, `uv run --locked python -m
ml.training.train_transformer --output artifacts/models/distilbert` exited 0.
The Linux-independent settings were 3 epochs, batch 8, 64 WordPiece tokens
including special tokens, four CPU threads, seed 42, AdamW at 2e-5 and
cross-entropy. The 64-token cap suits these short synthetic texts. This run
took 33.753 training seconds on the Intel i7-11800H (Windows, Python 3.11.16,
Torch 2.10.0+cpu) for 54 updates over 144 train examples. Epoch losses were
1.772675, 1.523073 and 1.083700. It updated head and encoder and save/reload
probability parity passed. Validation accuracy / macro F1 was 0.9444 / 0.9441
with 36 examples. Warm P50/P95 was 25.607/30.384 ms and the artifact was
268,791,369 bytes. Test scoring remains reserved for P1-07.

Local artifact `artifacts/models/distilbert`, version
`distilbert-9d915da031ff5370`, was produced by P1-04 code at `cdf79d3`.
Checkpoint SHA-256 is
`a9fd6023e54f1a6972418334f8f901f96d8d168c44b86c0cfd80b2df0b877954`.
Metadata SHA-256 is
`c57a09771597b94d675751fa257fb2a99b0f9616b3272a27ad3b7f062b37e37c`.
`git check-ignore` confirmed the model remains local. Ruff and split tests
exited 0. P1-06 is eligible.

## P1-06 · 2026-12-02 · IN_PROGRESS

Depends on the trained P1-03 and P1-05 artifacts. Vary LR C from 1 to 4
and DistilBERT learning rate from 2e-5 to 5e-5, one factor per family.
Rank confidence-capable artifacts on validation macro F1, then accuracy,
then smaller artifact size, then directory name. SVM is a comparison
without a calibrated confidence adapter. Record warm latency and size as
deployment trade-offs. Freeze the chosen configuration before test scoring.

## P1-06 · DONE

`uv run --locked python -m ml.training.train_baseline lr --lr-c 4 --output
artifacts/models/lr-c4` and `uv run --locked python -m
ml.training.train_transformer --learning-rate 5e-5 --output
artifacts/models/distilbert-lr5e5` both exited 0 and passed reload parity.
Raising LR C kept validation macro F1 at 0.6411. Raising DistilBERT's learning
rate improved validation macro F1 from 0.9441 to 0.9720 (35/36 correct),
with 32.049 ms warm P95 and 268,791,369 bytes. Its 54 updates took 32.106 s.
`uv run --locked python -m ml.evaluation.select_classifier` exited 0 and
froze `distilbert-739f713f69deadb7` in `selection_v1.json` before test scoring.
The manifest includes the validation metrics, model configs and every file's
SHA-256 for all six candidates. Training code is from `35b20ae` (classical)
and `cdf79d3` (DistilBERT). Ruff and split tests exited 0. P1-07 is eligible.

Integration dependency handoff. The dry run and isolated full lock trial
resolved `mlflow-skinny==3.10.1` for local tracking, with a protobuf change
from 7.36.2 to 6.33.6. P1-07 will update the shared lock in this branch and
run regression checks. No committed lock changes were made in P1-06.

## P1-07 · 2026-12-02 · IN_PROGRESS

Depends on the committed validation choice at `738881a`. Test scoring uses
those six candidates with no new training or hyperparameter selection.

## P1-07 · DONE on feature/ml

`uv lock`, `uv sync --locked --group ml`, `uv lock --check`,
`uv run --locked --group ml ruff check .`,
`uv run --locked --group ml ruff format --check .`, and
`uv run --locked --group ml pytest -q` exited 0. Pytest reported 92 passed
and 39 skipped with the existing Starlette TestClient deprecation. Live
PostgreSQL, Qdrant, Ollama and browser fixtures were not enabled in the ML
worktree. The optional `ml` group pins MLflow Skinny 3.10.1. The shared lock
moves protobuf from 7.36.2 to 6.33.6. Integration owns live regression
verification and integrated acceptance.

`uv run --locked --group ml python -m ml.evaluation.evaluate_classifier
--verify-original-files --output experiments/classification/held_out_v1.json`
exited 0 and checked every original artifact hash. The six held-out macro
F1 scores in report order were 0.8307, 0.8610, 0.8307, 0.9720, 0.8307 and
0.8542. The validation-selected DistilBERT scored 31/36 correct, with
macro precision 0.8869, recall 0.8611, warm P50/P95 41.863/84.524 ms
and 268,791,369 inference bytes. The other DistilBERT variant performed
better on this test. The frozen choice stays fixed. The report and model
card give matrices, errors, costs and synthetic-data limitations.

Six FINISHED local MLflow runs were saved in `mlruns/classification.db`,
with metadata and held-out JSON artifacts, and read back using
`uv run --locked --group ml python -` (exit 0). The selected run is
`e483d538e46d4343a3e230be059615ac`. Local files and database are ignored.
The same independent probe used `HF_HUB_OFFLINE=1` to load the selected
artifact through the adapter and returned Finance (ID 1), confidence
0.820102 and the expected model version for an invoice sample.

P1-08 handoff is ready for Integration acceptance. Backend can use
`ml.inference.classifier.ArtifactClassifier.load(Path(...)).classify(text)`
with the stable result and exceptions documented in
`experiments/classification/README.md`. Selected local path is
`artifacts/models/distilbert-lr5e5`, version
`distilbert-739f713f69deadb7`; all file checksums and frozen training
settings are recorded in `selection_v1.json`. The selected weights have
SHA-256 `d3d0023c368d07528627f218ff9404a86eda434fb823f7ed47ca3b85c0311470`.
HTTP, persistence, filters, chat history and UI remain with their assigned
P1-08 owners.
