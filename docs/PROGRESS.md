# Project progress

The local P0 gate passed on 2026-12-02 and the local P1 gate passed on 2026-12-03. The project is in P2. See [AGENTS.md](../AGENTS.md) §10 for dependencies and acceptance criteria and the [runbook](WORKFLOW.md) for ownership and worker logs.

| ID | Status | Evidence or next action |
|---|---|---|
| P0-01 | DONE | Locked Python environment, FastAPI liveness and OpenAPI smoke, lint and unit test. See verification below. |
| P0-02 | DONE | Backend handoff `b9f9813c4f3d8f8ef646d0f4105b4ac6ec3959d7`. Revision `0001` upgrade and downgrade, live PostgreSQL readiness, and 3 tests passed on integration. P0-03 can proceed. |
| P0-03 | DONE | Backend handoff `13e9c020f881ea401bbd8188e601cdba0f5a20df`. Document upload, list, detail, delete, deduplication, and failure recovery passed against PostgreSQL. P0-04 can proceed. |
| P0-04 | DONE | Backend handoff `d5c78dbad1647889b06e19cd0d93f991b9ad34d4`. Parser and source locator tests passed, and all three supported formats passed live upload and delete. P0-05 can proceed. |
| P0-05 | DONE | Backend handoff `980f6d86424510e94bd8c17b38c73698603bbfe7`. Deterministic chunks, persisted source locators, failure recovery, and cascading delete passed. P0-06 can proceed. |
| P0-06 | DONE | RAG handoff `e794970a52b72238968d7075bbaa0760e53ec42f`. Pinned MiniLM passed real CPU batch encoding, token-limit checks and offline reload. P0-07 can proceed. |
| P0-07 | DONE | Backend handoff `2706b38efa4e5c74febce6e24d5bfb3f3cca2b81`. Upload, reindex, delete, stale candidate exclusion and failure recovery passed with real PostgreSQL, Qdrant and cached MiniLM. P0-08 can proceed. |
| P0-08 | DONE | RAG handoff `cd5ea2723b443121885e1967e72046700c15e562` and Backend routing `e6bc3dd3503d73d51e54a9e0d0fbd4cbfe843bab`. Both methods passed against the normal API, with verified PDF locators and no hits after deletion. P0-10 can proceed. |
| P0-09 | DONE | RAG handoff `5fc0eb5bfaa630cd3c021bef435b066c8bc70643`. Adapter tests and real CPU generation with a pinned Ollama model passed. P0-10 also requires P0-08. |
| P0-10 | DONE | RAG handoff `1c64624205aa4b30f7f5b1019e28453ba257289c`. Public chat returned the expected PDF source with real Ollama. See the [integration log](workers/integration.md) for wiring SHAs. |
| P0-11 | DONE | RAG handoff `2577a52a1848048ea46307aea7599183ada21c52`. Public API tests covered citations, abstention, an embedded-instruction fixture and provider outages. The final real-service suite passed 117 tests. |
| P0-12 | DONE | Frontend handoff `d9a59ab574b37fbb1d0d10b99aba0d453becbc33`. All 127 tests passed with real services. Live FastAPI and Streamlit browser checks verified the local P0 gate. See the [integration log](workers/integration.md). |
| P1-01 | DONE | ML handoff `6764299a3a9e9b1127fb2c6200d6cf2dcd5b44d8`. Rebuilt and independently audited the synthetic CC0 corpus. It has 216 examples across 72 families and six balanced labels. |
| P1-02 | DONE | ML handoff `02dfb4b698f8d9595f3bf273dfbb86648451e28b`. Independently replayed the 144/36/36 split and checked 11,664 pairs. No family or normalized duplicate crossed partitions. |
| P1-03 | DONE | ML handoff `35b20aef3cc165ccbad3576cedc2420b62afa9a4`. Independently trained and reloaded LR, NB and SVM twice. Validation macro F1 was 0.6411, 0.6102 and 0.6411, respectively. |
| P1-04 | DONE | ML handoff `cdf79d353759cc4d63cc30afbf89ee06669f0e6e`. Ran a real CPU optimizer step and independently reloaded the saved six-class checkpoint offline. |
| P1-05 | DONE | ML handoff `bd11454f984ee8e7e0485606af1db5371e54f844`. Reproduced all 54 CPU optimizer steps, checkpoint and metadata hashes, and validation macro F1 of 0.9441. |
| P1-06 | DONE | ML handoff `738881ae7de60dab721fe2e832035ec8d326cf97`. Replayed both variants, checked all six validation scores, and verified 28 artifact hashes. Validation selected `distilbert-739f713f69deadb7` at macro F1 0.9720 before held-out scoring. |
| P1-07 | DONE | ML handoff `a5139f99d587029fd4b5ac8fdbb46c7a50578742`. Reproduced all six held-out evaluations and verified local MLflow and offline reload. The frozen model scored 0.8542 macro F1 on 36 synthetic examples. |
| P1-08 | DONE | Backend `37dbaa69bc2f816bb769e0c6e56c0c8abbfa8abc` and Frontend `1f362ae48719dd60a4a70bb7fc41170038a29c4c`. Full suite passed 150 tests, zero failures or skips. The normal API and Streamlit browser verified classification, filters, saved history and failure handling. |
| P2-01 | DONE | RAG handoff `07e42d82bd179d356ee9d5aa741e113c2ad1782a`. Independently verified 36 versioned cases and all 36 source spans across disjoint dev/held-out source documents. |
| P2-02 | DONE | RAG handoff `7b9bb1fdebc85f42cc90a3719f941cc904111e29`. Independently reproduced all per-case development ranks and aggregate metrics across three chunk variants with real PostgreSQL, Qdrant and MiniLM. |
| P2-03 | DONE | RAG handoff `fe282a1116504607a0325f1e3b25edd38b52045f`. Reproduced development and held-out ranks for BM25, dense, RRF and reranking. Normal API checks verified both fallback branches. |
| P2-04 | DONE | RAG `36f52f72367abe82d5f2504653c7b51e642f6aaa` and Backend routing `95be2d20c333ed1fa77e13d0e5bf3950a91c470d`. Reproduced generation evaluation, verified live multi-document chat and summaries, and passed 156 real-service regression tests. |
| P2-05 | DONE | Backend `e31a5ed116dcb2b6a3d62af43ec8fcdee64a8b9a`, RAG `7a5463af217813a03f3293a4d4261c083962744b` and Frontend `8eb4655dfa9e4593ffc4d74b1b904c2ea05e7de3`. Verified the public metrics API, live dashboard refresh, hybrid/rerank and cited summary. The 3.39% prompt reduction dropped a required vendor rule, so production keeps baseline context. |
| P2-06 | DONE | 166 passed (112 unit, 50 integration, 4 live AppTest), zero failures or skips. Real Edge browser verified the cited workflow and cleanup. App/Frontend coverage was 93.38% statements and 82.94% branches. See [test results](test-results.md) for critical modules, shortfalls and reproduction. |
| P2-07 | DONE | DevOps `c7bd99cd5603f4c7319b862c6eea588bdc127847` accepted after fresh isolated Compose migration, real public API and Streamlit browser/AppTest smoke, actionlint and Linux CI-equivalent checks (146 passed, 16 model-gated skips). Remote CI unrun because the handoff stayed local. |
| P2-08 | DONE | English README, architecture and readiness ADR, linked setup and model cards, limitations, and [experiment report](experiment-report.md) with measured gains, regressions and reproduction sources. Local links and frozen comparison values verified. |
| P2-09 | DONE | Local v1.0.0 readiness verified. The [checklist](release-checklist.md) records the live demo rehearsal, sanitized screenshot and factual CV bullets. Promotion, push, tag and release publication are separately deferred. |

Optional P3 remains **DEFERRED**. GitHub Actions remains unrun for the local candidate.

## Foundation verification · 2026-12-02

- Windows x64, Python 3.11.16, uv 0.12.21, Git 2.55.0, Codex CLI 0.171.0-alpha.13.2. Intel Core i7-11800H (16 logical processors), 31.7 GiB RAM and about 333 GiB free on D:. Windows reported Intel UHD Graphics for the active adapter. Training acceleration remains unverified.
- `uv sync --locked`, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, and `uv run --locked pytest -q` exited 0. Pytest reported 1 passing test.
- Started Uvicorn on an available localhost port. HTTP smoke confirmed `GET /health` returned `{"status":"ok"}` and `GET /openapi.json` described the health response.
- The installed Codex app server accepted strict configuration and its `config/read` response contained the trusted project layer and an effective agent thread limit of 5. Parsed all five role TOMLs and checked tracker coverage for the 29 roadmap tasks and their dependencies.
- Next eligible tasks are P0-02 (Backend) and P0-09 (Search & RAG). Docker was unavailable on PATH during setup. Database, vector store, LLM and Compose checks are assigned to their roadmap tasks.

## Integration preparation · 2026-12-02

- Docker Desktop 4.93.0 is reachable from the owning Windows account. The integration-only PostgreSQL 17.12 container accepts connections at `127.0.0.1:5415`.
- Locked environment setup, lockfile check, Ruff lint and format, one foundation test, and live `/health` and OpenAPI on `127.0.0.1:8015` passed. See the [integration log](workers/integration.md) for the commands and handoff status.
- The P0-02/P0-03 follow-up `5fb56ee223492d9e5ed6d45cb62a38db1a0f8dc3` passed 71 tests and live upload limit checks with both `Content-Length` and chunked requests.
- The P0-04 follow-up `a5b597261dc574a06b4be67b1d6e9029dd585db9` passed 94 tests, including bounded PDF extraction and rejection without persistence. Native peak memory has no separate cap.
