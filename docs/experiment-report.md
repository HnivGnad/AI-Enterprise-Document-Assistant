# Experiment report

These are local CPU results on versioned synthetic English data. The classifier runs used an Intel Core i7-11800H and four Torch threads. Retrieval and generation use offline MiniLM, Qdrant and the pinned Qwen2.5 0.5B Ollama model on the same workstation class. Timing comes from warm local runs. The published comparison tables use frozen reports, and the Integration log records independent replays and their timing variation. [Integration log](workers/integration.md)

## Classification

The corpus has 216 documents, six balanced labels and 72 source families. Whole families were assigned before tokenization, yielding 144 train, 36 validation and 36 held-out samples. The leakage audit checked 11,664 cross-split pairs. Maximum case-folded word Jaccard was 0.35 at a threshold of 0.50. This lexical test can miss paraphrase leakage. [Dataset card](dataset-card.md)

All TF-IDF models fit their vocabulary on training data. The two CPU DistilBERT runs fine-tuned the same pretrained revision and changed the learning rate. Validation macro F1 selected the 5e-5 checkpoint before held-out scoring. The original inference hashes were independently reproduced and all six held-out confusion matrices and prediction errors were independently recomputed. [Frozen selection](../experiments/classification/selection_v1.json), [training and MLflow reproduction](../experiments/classification/README.md)

| Model | Validation macro F1 | Held-out macro F1 | Held-out accuracy |
|---|---:|---:|---:|
| TF-IDF Logistic Regression, C=1 | 0.6411 | 0.8307 | 0.8333 |
| TF-IDF Multinomial NB | 0.6102 | 0.8610 | 0.8611 |
| TF-IDF Linear SVM | 0.6411 | 0.8307 | 0.8333 |
| DistilBERT, LR 2e-5 | 0.9441 | 0.9720 | 0.9722 |
| TF-IDF Logistic Regression, C=4 | 0.6411 | 0.8307 | 0.8333 |
| DistilBERT, LR 5e-5, selected | 0.9720 | 0.8542 | 0.8611 |

The deployed model scored 31/36 correct and met the proposed 0.85 held-out macro F1 target on this corpus. The 2e-5 model and Naive Bayes scored higher on the held-out set. Deployment retains the prespecified validation choice. Compensation examples accounted for two HR-to-Finance errors. The selected artifact occupies 268,791,369 bytes and its frozen warm inference P95 was 84.524 ms. Naive Bayes occupied 49,409 bytes with a warm P95 of 0.811 ms. The checkpoint’s top score is uncalibrated and performance on real or long enterprise documents is unmeasured. [Model card](model-card.md), [held-out report](../experiments/classification/held_out_v1.json)

## Retrieval and ranking

The pilot has eight synthetic policy documents and 36 questions, with 18 development and 18 held-out examples. Annotated source documents are disjoint between splits. Both splits query the same corpus. Relevance uses original evidence spans and locators. Recall, precision, MRR and nDCG exclude the three unanswerable queries per split. Each method’s timing uses 54 warm calls, including unanswerable queries. [Pilot and metric definitions](../experiments/rag/README.md)

Development dense MRR@5 improved from 0.9667 with CH-01 to 1.0000 with CH-02 and CH-04. CH-02 used 24 chunks versus 32 for CH-01 and CH-04. The 384-token CH-03 configuration exceeded MiniLM’s 256-token limit and was excluded. CH-02 was used for the held-out retrieval comparison. The application still uses CH-01 for document indexing. [Development chunking comparison](../experiments/rag/retrieval_dev_v1.json)

| Held-out method (CH-02) | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | P95 (ms) |
|---|---:|---:|---:|---:|---:|
| BM25 | 1.0000 | 0.2400 | 1.0000 | 1.0000 | 2.580 |
| Dense | 1.0000 | 0.2400 | 0.9667 | 0.9654 | 53.746 |
| Hybrid RRF | 1.0000 | 0.2400 | 1.0000 | 0.9946 | 61.778 |
| Hybrid with cross-encoder | 1.0000 | 0.2400 | 0.9000 | 0.9304 | 256.066 |

Recall@5 and warm P95 met the proposed 0.85 and one-second targets on this pilot. All methods returned candidates on the three unanswerable questions. RRF improved dense ranking but BM25 matched its MRR and had a higher nDCG at substantially lower latency. Reranking added latency and lowered rank quality. It remains opt-in. The pilot’s rank ceilings, low precision and limited scale constrain conclusions about method choice. [Held-out retrieval report](../experiments/rag/hybrid_held_out_v1.json)

## Grounded QA and context trials

Held-out baseline QA completed 14/18 cases. All three unanswerable questions abstained, with three additional abstentions on answerable questions. Reference span coverage was 0.7333 and reference precision was 0.9167. Summaries completed 3/4, with reference span coverage of 0.9167. Literal citation support was 1.0000 for cited cases. The leave summary quoted a valid delegation rule and omitted the required illness notification rule. The rubric uses authored reference spans and a single author review. [Frozen QA and summary report](../experiments/rag/generation_held_out_v1.json)

| Context policy comparison | Baseline | Trial | Outcome |
|---|---:|---:|---|
| Compact top-k and byte budget, held-out QA prompt bytes | 2,473 | 2,473 | Equivalent answers, no measured byte savings |
| Compact top-k and byte budget, held-out warm QA P95 | 1,116.898 ms | 1,096.091 ms | Warm QA median rose from 426.054 to 459.632 ms |
| JSON minification, development QA and summary bytes | 6,913 | 6,679 | 234 fewer bytes (3.39%) |
| JSON minification, development complete summaries | 4/4 | 3/4 | Vendor summary lost the independent bank-change callback |

The JSON trial held selection and decoded prompts constant. Across 18 QA cases and four summaries, 21 responses matched. QA stayed at 17/18 complete, with three correct unanswerable abstentions. The independent Integration replay measured warm QA P95 of 837.287 to 833.243 ms and summary P95 of 1,228.361 to 1,138.837 ms. The worker’s earlier paired run saw QA P95 increase. These small samples do not establish a repeatable latency gain. The project retains the baseline context. [Development minification report](../experiments/rag/evidence_minification_dev_v1.json), [exact replay evidence](workers/integration.md)

The prototype has no 1,000-document capacity result, real enterprise benchmark, multilingual validation, or independent judge agreement. The literal support result meets the rubric’s 90% target on cited pilot cases. Reference coverage and completeness provide separate evidence about missing facts. [Test results](test-results.md)
