# Enterprise document classifier v1

The validation-selected model is `distilbert-739f713f69deadb7`, a six-class English
classifier fine-tuned on CPU from DistilBERT base uncased. It uses
`distilbert/distilbert-base-uncased` at
`12040accade4e8a0f71eabdb258fecc2e7e948be` under Apache-2.0.
[Upstream model card](https://huggingface.co/distilbert/distilbert-base-uncased/tree/12040accade4e8a0f71eabdb258fecc2e7e948be)

Training used 144 synthetic documents, seed 42, four CPU threads, AdamW with
weight decay 0.01 and learning rate 5e-5, cross entropy, three epochs, and batch
size 8. The run updated both the classification head and encoder. The shared input
policy normalizes Unicode and whitespace using the application preprocessor and
keeps the first 8,192 characters. DistilBERT then keeps the first 64 WordPiece
tokens including special tokens. Inference uses the checkpoint's local tokenizer
and the same length policy. Whole source families remain in one partition.

## Evaluation

The selected run scored **0.9720 macro F1 on validation** and **0.8542 macro F1
on the 36 held-out documents** (31 correct). The original learning rate of 2e-5
scored 0.9441 on validation and 0.9720 on test. The deployment choice was frozen
before looking at test outcomes and stays fixed. The held-out set has two families
and six examples per class, so a few family-specific errors can change the ranking.

| Candidate | Val. macro F1 | Test accuracy | Test macro precision | Test macro recall | Test macro F1 | Test P95 ms | Bytes |
|---|---:|---:|---:|---:|---:|---:|---:|
| TF-IDF Logistic Regression, C=1 | 0.6411 | 0.8333 | 0.8556 | 0.8333 | 0.8307 | 0.789 | 56,049 |
| TF-IDF Multinomial NB | 0.6102 | 0.8611 | 0.8889 | 0.8611 | 0.8610 | 0.811 | 49,409 |
| TF-IDF Linear SVM | 0.6411 | 0.8333 | 0.8556 | 0.8333 | 0.8307 | 1.086 | 55,775 |
| DistilBERT, LR 2e-5 | 0.9441 | 0.9722 | 0.9762 | 0.9722 | 0.9720 | 73.196 | 268,791,369 |
| TF-IDF Logistic Regression, C=4 | 0.6411 | 0.8333 | 0.8556 | 0.8333 | 0.8307 | 1.359 | 56,080 |
| **DistilBERT, LR 5e-5** | **0.9720** | **0.8611** | **0.8869** | **0.8611** | **0.8542** | **84.524** | **268,791,369** |

Latency is warm, single-document model inference including preprocessing, timed
on a Windows i7-11800H with four Torch threads. P50 for the selected artifact
was 41.863 ms. Artifact size includes inference files and metadata and excludes
validation results. Timing reflects this workstation run, including shared CPU
activity, with no HTTP or cold-load timing.

The table below shows the selected model's confusion matrix. Rows are actual
classes, columns are predicted classes. The full report includes matrices,
misclassified example IDs, P50 and P95, and local MLflow run IDs for every model.

| Actual / predicted | HR | Finance | IT | Legal | Operations | Admin |
|---|---:|---:|---:|---:|---:|---:|
| Human Resources | 3 | 2 | 0 | 0 | 0 | 1 |
| Finance | 0 | 5 | 0 | 0 | 1 | 0 |
| Information Technology | 0 | 0 | 5 | 0 | 1 | 0 |
| Legal & Compliance | 0 | 0 | 0 | 6 | 0 | 0 |
| Operations | 0 | 0 | 0 | 0 | 6 | 0 |
| General Administration | 0 | 0 | 0 | 0 | 0 | 6 |

The model classified two compensation examples as Finance and a workplace
mediation example as General Administration. It also classified one
receivables reminder and one database storage report as Operations. The
confidence is the winning softmax score. It is uncalibrated and lacks an
out-of-domain detection or abstention threshold. LR and NB expose uncalibrated
`predict_proba`; SVM is a label-only comparison.

This is a local portfolio model for short English enterprise classification.
Real enterprise data, multilingual input and long or mixed-purpose documents
lack validation. The short prefix can omit decisive material late in a
document. Label assignment used one author and a balanced synthetic corpus.
The model's original pretraining may also contribute bias.

For reproduction and the P1-08 in-process API, see the
[classification experiment instructions](../experiments/classification/README.md).
See the [dataset card](dataset-card.md) for provenance and split checks.
