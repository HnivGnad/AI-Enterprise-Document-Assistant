# Local v1.0.0 readiness checklist

Application baseline `c7bd99cd5603f4c7319b862c6eea588bdc127847`, independently accepted after merge `3646490e970f610cbc3f6e9aee85629dab3dbce0`. Documentation baseline `d64c998fdcdf4e55f6d3bd84ccb16c8a565841d0`.

| Gate | Status | Evidence |
|---|---|---|
| P0 document processing and cited search/chat | Verified locally | PDF, DOCX and TXT loading, READY gating, locators, real Ollama citations, reindex, deletion and stale-result exclusion. [Progress](PROGRESS.md), [test results](test-results.md) |
| P1 data, models and integration | Verified locally | Group-split 216-example corpus, reproducible TF-IDF models and actual DistilBERT fine-tuning, validation-only selection, independent held-out scoring, matching artifact hashes, live classification, filters and history. [Dataset card](dataset-card.md), [model card](model-card.md) |
| P2 comparisons and negative results | Verified locally | Versioned retrieval and QA pilot, explicit abstention checks, measured reranking and context trade-offs, and published limitations. [Experiment report](experiment-report.md) |
| Regression and browser | Verified locally | 166 passed with zero failures or skips in the full P2-06 suite. The Edge gate verified a cited workflow and cleanup. Critical-module coverage and shortfalls are recorded. [Test results](test-results.md) |
| Clean Compose and CI-equivalent checks | Verified locally | Fresh isolated volumes reached Alembic `0001`, model preflight and public smoke passed, actionlint passed, and Linux CI-equivalent checks returned 146 passed with 16 model-gated skips. [Deployment](deployment.md), [test results](test-results.md) |
| Demo and portfolio materials | Verified locally | Edge rehearsed the synthetic upload, reindex, hybrid search, cited answer, abstention and deletion on the clean Compose stack. The checked-in screenshot shows the cited synthetic answer. [Demo](demo.md) |

## Publication status

The local candidate is ready. Package metadata remains at version 0.1.0 pending the release version bump. Promotion to `main`, push, Git tag and hosting release are **deferred**. GitHub Actions is **unrun** because the branch stayed local. Optional P3 work remains **deferred**, including OCR, cloud deployment, authorization, background workers and further optimization.

## CV bullets

- Built a local Python document assistant with FastAPI, Streamlit, PostgreSQL, Qdrant and Ollama. Implemented PDF/DOCX/TXT ingestion, BM25 and semantic retrieval, and cited answers that abstain when policy evidence is absent.
- Built a 216-document synthetic English corpus across six categories and trained TF-IDF baselines and fine-tuned DistilBERT on a 144-document training partition with family-disjoint validation and test splits. The validation-selected model achieved 0.854 macro F1 on 36 held-out synthetic documents.
- Evaluated BM25, dense, hybrid and reranked retrieval on a versioned 36-question synthetic pilot. All four methods reached Recall@5 of 1.00 on the 15 answerable held-out questions. Measured latency, answer completeness and a context optimization that regressed summary quality.
- Verified pinned local Docker Compose deployment, migrations, a 166-test regression suite and a browser workflow with actual local models. The instrumented app and UI suite achieved 93.38% statement and 82.94% branch coverage.
