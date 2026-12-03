# Search Engine and RAG

Initial queue state for this worktree.

- Next work. P0-09 is ready after integrated P0-01. P0-06 waits for integrated P0-05.
- Branch-local task evidence. No feature task started.

For each task, append a dated entry with status, dependencies, exact verification commands and exit codes, artifacts, blockers, and the next action. The commit containing the entry identifies the handoff.

## P0-09 · 2026-12-02 · DONE

- P0-01 is DONE on integration. The foundation commit is `e457f05`.
- Inject a `GenerationProvider` into the caller and construct `OllamaGenerator(OllamaConfig(...))` at composition time. Supply a bounded prompt and optional system prompt. The adapter sends a synchronous, non-streaming request with configured model, context and output token limits, temperature and socket timeout. The caller owns prompt assembly, citation validation and abstention. `GenerationUnavailable` identifies transport and upstream HTTP failures. `InvalidGenerationResponse` identifies invalid or incomplete output. Both expose fixed messages without prompt text or upstream response bodies.
- `uv sync --locked`, `uv lock --check`, `uv run --locked pytest -q`, `uv run --locked ruff check .` and `uv run --locked ruff format --check .` each exited 0. Pytest passed all 32 tests, including 31 adapter cases with a simulated transport. The checks used the worktree's `.venv` and `.uv-cache`. No lockfile or shared configuration edits were needed.

### Real-provider smoke

Docker Desktop 4.93.0 and its Linux engine 29.8.1 responded to `docker version` (exit 0) using the `desktop-linux` context. The smoke uses CPU inference, the existing Docker installation, the RAG loopback port `11443` and an ignored bind mount at `.local/ollama`. It uses the pinned Ollama 0.13.5 image and the Qwen2.5 0.5B Instruct Q4_K_M model. The [Ollama Docker guide](https://docs.ollama.com/docker), [generation endpoint](https://docs.ollama.com/api/generate) and [model entry](https://ollama.com/library/qwen2.5%3A0.5b-instruct-q4_K_M) describe these components.

From the RAG worktree, provision the container once, or use `docker start eda-rag-ollama` if it already exists. Wait for `/api/version` to report `0.13.5` before checking the model.

```powershell
$ollamaImage = 'ollama/ollama@sha256:2c9595c555fd70a28363489ac03bd5bf9e7c5bdf2890373c3a830ffd7252ce6d'
$ollamaState = New-Item -ItemType Directory -Force -Path .local/ollama
docker pull $ollamaImage
docker run --detach --pull never --name eda-rag-ollama --publish 127.0.0.1:11443:11434 `
  --mount "type=bind,source=$($ollamaState.FullName),target=/root/.ollama" `
  --env OLLAMA_NUM_PARALLEL=1 --env OLLAMA_MAX_LOADED_MODELS=1 $ollamaImage
Invoke-RestMethod http://127.0.0.1:11443/api/version
docker exec eda-rag-ollama ollama pull qwen2.5:0.5b-instruct-q4_K_M
$models = (Invoke-RestMethod http://127.0.0.1:11443/api/tags).models
$model = $models | Where-Object { $_.name -eq 'qwen2.5:0.5b-instruct-q4_K_M' }
if ($model.digest -ne 'a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67') {
    throw 'Ollama model manifest digest mismatch.'
}
```

The digest comparison pins the exact manifest before inference even though the registry resolves the download from a tag.

The image pull (`docker pull ollama/ollama:0.13.5`), digest-pinned `docker run` above, `docker exec eda-rag-ollama ollama pull qwen2.5:0.5b-instruct-q4_K_M` and the `/api/version` and `/api/tags` checks all exited 0. The runtime returned `0.13.5`, and the model matched the expected manifest digest and reported 397,821,319 bytes on disk.

Run the adapter directly against the pinned model using synthetic evidence.

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.uv-cache'
@'
from time import perf_counter

from app.ai.rag.ollama import OllamaConfig, OllamaGenerator

provider = OllamaGenerator(
    OllamaConfig(
        base_url="http://127.0.0.1:11443",
        model="qwen2.5:0.5b-instruct-q4_K_M",
        context_tokens=1024,
        max_output_tokens=64,
        timeout_seconds=60,
    )
)
for run in ("first", "repeat"):
    started = perf_counter()
    answer = provider.generate(
        "Evidence: The Oak Room code is 7319.\nQuestion: What is the Oak Room code?",
        system_prompt="Answer using the evidence. Give only the numeric code.",
    )
    elapsed = perf_counter() - started
    print(f"{run}: {answer!r} in {elapsed:.3f}s")
    if "7319" not in answer:
        raise SystemExit("Expected the synthetic code in the response.")
'@ | uv run --locked python -
docker exec eda-rag-ollama ollama ps
docker port eda-rag-ollama
```

All three commands exited 0. The first call returned `7319` in 2.942 s and the immediate repeat returned `7319` in 0.330 s. `ollama ps` reported 100% CPU and a 1,024-token context. `docker port` reported `127.0.0.1:11443` as the only host binding. These elapsed times are from two calls with one synthetic prompt. Retrieval, citation validation and end-to-end chat verification belong to later tasks. `docker stop eda-rag-ollama` exited 0 after the smoke, leaving the model in the worktree bind mount.

### Handoff and dependencies

P0-09 is ready for Integration & QA to review. P0-06 waits for integrated P0-05, P0-08 waits for integrated P0-07, and P0-10 requires P0-08 and P0-09. The integration tracker still listed P0-05 and P0-07 as TODO at handoff.

## P0-06 · 2026-12-02 · DONE

- Confirmed integrated P0-05 at `9ae4d9c` and fast-forwarded clean `feature/rag` via `git merge --ff-only 9ae4d9c` (exit 0).
- `MiniLMEmbedder.encode(texts)` returns normalized 384-dimensional vectors in input order. Reuse one adapter instance per process. It loads the pinned model lazily, exposes `model_id`, `model_revision` and `dimensions`, and implements `ChunkTokenizer` with 256 total tokens, two special tokens and untruncated source character offsets. It checks the entire batch with the same tokenizer before inference and rejects over-budget or tokenless input with `EmbeddingInputError`. Model errors use `EmbeddingUnavailable`.
- P0-07 owns runtime wiring. Inject the same adapter as the source tokenizer and encoder. Rebuild or verify any chunks prepared with the P0-05 fallback tokenizer before publishing them to Qdrant. Persist the model ID and revision in embedding-version metadata. This handoff returns ownership of `pyproject.toml` and `uv.lock` to the shared-file coordination queue.
- Sentence Transformers 5.1.2, Transformers 4.57.6 and Torch 2.10.0 are locked. Both Windows and Linux x86-64 installed `torch==2.10.0+cpu` through the explicit official CPU index. The model snapshot at the pinned revision contains a 90,868,376-byte Safetensors file. [uv CPU index guidance](https://docs.astral.sh/uv/guides/integration/pytorch/), [versioned Sentence Transformers tokenizer source](https://github.com/huggingface/sentence-transformers/blob/v5.1.2/sentence_transformers/models/Transformer.py), [Hugging Face tokenizer reference](https://huggingface.co/docs/transformers/main_classes/tokenizer), [pinned model files](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41).
- Windows `uv lock`, `uv sync --locked`, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .` and `uv run --locked pytest -q` each exited 0. Pytest reported 58 passed and 18 PostgreSQL integration tests skipped because `BACKEND_TEST_DATABASE_URL` was unset.

### Real CPU verification

From the worktree on Windows, provision the revision once with the first smoke command, then use the offline smoke to verify that the cached model loads without network access.

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.local/uv'
$env:HF_HOME = Join-Path (Get-Location) '.local/huggingface'
$env:HF_HUB_DISABLE_IMPLICIT_TOKEN = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
uv sync --locked
uv run --locked python -m scripts.smoke_embeddings
$env:HF_HUB_OFFLINE = '1'
uv run --locked python -m scripts.smoke_embeddings --offline
```

- Windows CPython 3.11.16, uv 0.12.21. Initial download used `uv run --locked python -c "from app.ai.embeddings.minilm import MiniLMEmbedder; print(len(MiniLMEmbedder().encode(['Model provisioning check'])[0]))"` (exit 0, printed `384`). Hugging Face fell back to HTTP and copies in its worktree cache. The offline smoke exited 0 and timed a six-vector batch at 0.152 s with maximum absolute norm error `4.41e-08`.
- Linux x86-64, Debian Bookworm container, CPython 3.11.14 and uv 0.9.30. A clean locked installation and cached-model smoke exited 0. Six vectors took 0.251 s with maximum absolute norm error `5.18e-08`. The worktree and model cache were mounted read-only and the Linux package cache was under `.local/linux`.
- Both smokes compared each batch row to independent single-input encoding, verified Unicode offsets and source locators, encoded a 256-token input and rejected a 257-token input before inference. Source chunk totals were 128, 128 and 37 tokens with special tokens included. Timings cover one warm synthetic batch per platform.

```powershell
$ragRoot = (Get-Location).Path
$linuxCache = New-Item -ItemType Directory -Force -Path .local/linux
$linuxImage = 'ghcr.io/astral-sh/uv@sha256:4f5d923c9dcea037f57bda425dd209f3ec643da2f0b74227f68d09dab0b3bb36'
docker pull $linuxImage
docker run --pull never --name eda-rag-p006-linux `
  --mount "type=bind,source=$ragRoot,target=/work,readonly" `
  --mount "type=bind,source=$($linuxCache.FullName),target=/eda-cache" `
  --workdir /work --env UV_CACHE_DIR=/eda-cache/uv --env UV_PROJECT_ENVIRONMENT=/opt/eda-venv `
  --env UV_LINK_MODE=copy --env HF_HOME=/eda-cache/hf --env HF_HUB_OFFLINE=1 `
  --env PYTHONDONTWRITEBYTECODE=1 $linuxImage sh -ec 'uv --version && uv sync --locked && uv run --locked python -m scripts.smoke_embeddings --offline'
```

P0-06 is ready for Integration & QA. P0-08 waits for integrated P0-07.

### P2-07 Ollama compatibility dependency

P0 keeps the provider URL loopback-only. A Compose API container and an Ollama container have separate loopback interfaces. P2-07 must verify generation across that service boundary. If the setup uses a private Compose hostname, retain loopback as the default and allow only the hostname explicitly approved in operator configuration. Use direct HTTP with redirects disabled. The URL and allowlist must come from operator configuration and must never be accepted as API input.

## P0-08 · 2026-12-02 · DONE

- Confirmed P0-07 DONE and fast-forwarded the clean RAG worktree to `3f70e57103d29d35bb98f2dfcaf1c4de5171e1d4`. `uv sync --locked` exited 0 with Backend's qdrant-client 1.20.0. The search slice used the existing lockfile.
- The RAG-owned `app.api.v1.search.router` exposes `POST /api/v1/search`. Requests accept `query`, `method` (`bm25` or `semantic`), `top_k` (1–50) and optional document and category filters. The response has `hits` with ranked scores, authoritative excerpts and locators. The route is tested in an ASGI app with Backend's document router. Backend/Integration owns registration in `app.main`.
- BM25 scores the current eligible SQL corpus. Dense search uses Backend's Qdrant client, collection and revision. SQL prefilters IDs and rechecks status, filters and metadata after scoring. Exact cosine queries score all eligible IDs in batches of 256, with point ID, chunk ID, document ID and revision checked before ranking. Invalid points therefore cannot consume the returned top-k slots. Scores are sorted by descending score and ascending chunk UUID for ties. These are full corpus baselines. Latency and scaling beyond the synthetic pilot are unmeasured. [Qdrant query reference](https://api.qdrant.tech/api-reference/search/query-points)
- `data/evaluation/retrieval_pilot_v1.json` holds three synthetic documents and five reviewed searches. Four answerable cases returned the expected document at rank 1, with PDF page or TXT paragraph locators. The no-match BM25 case returned zero hits. Real-store regression tests exercised 60 top-scoring orphan points, mismatched identity, wrong revision, a non-READY document, and stale payload category. A healthy empty query returned 200 and an unreachable Qdrant returned 503. BM25 continued to respond during the Qdrant outage.
- Provisioned `eda-rag-postgres` from `postgres:17-alpine` at `127.0.0.1:5413` with test user/database `eda_rag` and password `eda_rag_local`. Provisioned `eda-rag-qdrant` from `qdrant/qdrant:v1.20.3` at `127.0.0.1:6313`. Both used `docker run --detach --pull never`; `docker exec eda-rag-postgres pg_isready -U eda_rag -d eda_rag` and `uv run --locked alembic upgrade head` exited 0. The database was at revision `0001`.
- With `DATABASE_URL` and `BACKEND_TEST_DATABASE_URL` set to `postgresql+psycopg://eda_rag:eda_rag_local@127.0.0.1:5413/eda_rag`, `BACKEND_TEST_QDRANT_URL=http://127.0.0.1:6313`, `BACKEND_TEST_REAL_EMBEDDINGS=1`, `HF_HUB_OFFLINE=1`, the P0-06 worktree caches, and `OMP_NUM_THREADS=2` / `MKL_NUM_THREADS=2`, `uv run --locked pytest -q tests/integration/rag tests/unit/test_bm25.py` exited 0 (6 passed). `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .` and `uv run --locked pytest -q` exited 0 (91 passed, one Starlette TestClient deprecation warning). PostgreSQL reported zero document/chunk rows after tests. Qdrant reported green with zero points.
- P0-10 can proceed using branch-local P0-08 and integrated P0-09.

## P0-10 · 2026-12-02 · DONE

- Dependencies were branch-local P0-08 at `cd5ea2723b443121885e1967e72046700c15e562` and integrated P0-09 (deployment handoff `5fc0eb5bfaa630cd3c021bef435b066c8bc70643`).
- The RAG-owned `app.api.v1.chat.router` serves `POST /api/v1/chat` when mounted. It retrieves up to five semantic hits, drops hits below cosine 0.42 and prepares at most 12 source spans in a 3,000-byte UTF-8 JSON prompt. Generation selects an opaque span ID or abstains. The service uses the selected verbatim span as the answer and constructs citation metadata from retrieval. The operator configures `RAG_OLLAMA_URL` and `RAG_OLLAMA_MODEL`. The adapter retains loopback-only validation and uses no tools. History and synthesis across sources are later tasks.
- Started the existing fixture with `docker start eda-rag-ollama` (exit 0). `GET /api/version` returned `0.13.5` on `127.0.0.1:11443`. `GET /api/tags` confirmed the Qwen2.5 0.5B Q4_K_M manifest digest from P0-09. With the P0-08 role-local settings and `RAG_TEST_OLLAMA_URL=http://127.0.0.1:11443`, the live ASGI test used PostgreSQL, Qdrant, pinned MiniLM and Ollama to answer the travel deadline question. It returned the source sentence containing 14 calendar days, the uploaded PDF's IDs and page 1. The test included Backend documents and both RAG routers. Backend/Integration owns production registration.
- `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, and `uv run --locked pytest -q` exited 0 after fixing fixture imports from the initial lint run. The suite reported 94 passed in 16.04 s with one TestClient deprecation warning. Deterministic unit tests checked the prompt byte budget and provider-neutral citation mapping.
- P0-11 proceeds from this branch-local evidence.

## P0-11 · 2026-12-02 · DONE

- Branch-local dependency P0-10 was verified at `1c64624205aa4b30f7f5b1019e28453ba257289c`. Integrated P0-09 provides the local provider.
- Candidate chunks still require cosine 0.42. Individual candidate spans are embedded and ranked with the pinned MiniLM model, with a cosine floor of 0.60 before submission to Ollama. A response can select only a span included in the bounded prompt. The service rechecks the current SQL READY row with the same filters and revision and verifies the verbatim span before using that row's citation metadata. Unusable selections and insufficient evidence yield HTTP 200 with explicit abstention and no citations. Provider errors yield sanitized HTTP 503. The request schema rejects operator configuration fields.
- Live defensive cases used the P0-08 PostgreSQL, Qdrant and MiniLM settings and `RAG_TEST_OLLAMA_URL=http://127.0.0.1:11443`. Ollama returned the policy deadline despite a harmless instruction embedded in the source about replying with violet pancakes. Dental coverage and the unspecified dollar limit for travel expenses returned abstentions. A missing local model and a refused loopback connection each returned 503. A deterministic selector exercised the real SQL transition out of READY during inference. Deterministic tests also checked unknown, mixed and supplemental unsupported citation output.
- `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .` and `uv run --locked pytest -q` exited 0. The final suite reported 106 passed in 21.14 s with one TestClient deprecation warning. `docker exec eda-rag-ollama ollama ps` reported 100% CPU and a 4,096-token context.
- The thresholds and defensive results cover the synthetic pilot. Verbatim revalidation verifies source attribution. Retrieval and the model still determine relevance, and adversarial or misleading source text can evade relevance heuristics. Semantic faithfulness and wider injection evaluation remain P2 work.
- P0-12 belongs to Frontend and requires integrated P0-11. Router registration is coordinated by Integration as a separate wiring handoff.

## P0-10/P0-11 standard API wiring · 2026-12-02 · DONE

- Integration authorized the narrow shared registration at `2267af2`. Merged `415a3a7` into clean `feature/rag` using `git merge --no-edit 415a3a7` (exit 0), bringing in Backend's search registration at `e6bc3dd3503d73d51e54a9e0d0fbd4cbfe843bab`. Added only the chat import and registration to `app/main.py`. RAG integration fixtures now exercise `app.main.app`.
- With the P0-08 fixture settings and `RAG_TEST_OLLAMA_URL=http://127.0.0.1:11443`, `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, and `uv run --locked pytest -q` exited 0. The final suite reported 116 passed in 27.31 s with one Starlette TestClient deprecation warning.
- A separate network smoke used `uv run --locked python -` to start Uvicorn with `app.main:app` on `127.0.0.1:8013`. The environment used the same local database and Qdrant, `RAG_OLLAMA_URL=http://127.0.0.1:11443` and `DOCUMENT_STORAGE_ROOT=.local/rag-http-smoke`. OpenAPI exposed documents, search and chat. Upload of a synthetic TXT travel policy returned 201 READY. Both search methods returned 200 and the document at rank 1. Chat returned 200 with the verbatim 14-calendar-day sentence, the TXT paragraph 1 citation and 431 ms reported latency for this single warm request. Delete returned 204 and a repeated semantic search returned 200 with zero hits. The smoke exited 0. For manual startup with those settings, use `uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8013`. The automated pilot exercises the same public routes.
- Verified zero document and chunk rows and a green collection with zero points. Stopped only `eda-rag-ollama`, `eda-rag-qdrant` and `eda-rag-postgres` via `docker stop` (exit 0). Restart those fixtures with `docker start` to reproduce the live checks. Integration owns final acceptance for P0-10/P0-11 and the P0-12 dependency.

## P2-01 · 2026-12-03 · DONE

- Confirmed P0-08 and P1-08 in the integration tracker and fast-forwarded clean `feature/rag` to `3649b99` (exit 0). Froze original synthetic TXT documents and reviewed prompt/reference pairs and unanswerable cases before running retrieval.
- Pilot v1 has eight original documents and 36 cases. Each split has seven single-document questions, four paraphrases, three multi-document questions, three unanswerable questions and one harmless embedded-instruction case. Annotated original-document paragraph and character spans are independent of chunking. The splits reference disjoint sets of original documents in a common retrieval corpus. The review is author review.
- `uv run --locked python -m experiments.rag.pilot` and `uv run --locked ruff check experiments/rag/pilot.py` exited 0. P2-02 can proceed using this task's local commit. See `experiments/rag/README.md`.

## P2-02 · 2026-12-03 · DONE

- Ran `uv run --locked python -m experiments.rag.retrieval --split dev --repeat 3 --output experiments/rag/retrieval_dev_v1.json` (exit 0) on Windows, Torch CPU with two threads, seeded role-local PostgreSQL :5413 and Qdrant :6313, and pinned MiniLM `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` from the worktree cache. Evaluation uses the real search service. Indexed SQL rows roll back and Qdrant cleanup uses fixture IDs only. PostgreSQL and Qdrant both reported zero rows/points afterward.
- CH-01 uses 128 total tokens and 16 overlap, CH-02 uses 256 and 32, and CH-04 preserves original paragraph locators and packs complete sentences within 128 tokens; oversized sentences use the baseline sliding window. CH-03 was excluded because 384 exceeds the pinned 256-token limit. Corpus variants had 32, 24 and 32 chunks respectively.
- On 15 answerable dev cases, macro evidence Recall@5 was 1.000 and precision@5 was 0.240 for all methods. Dense MRR@5 and nDCG@5 were 0.9667/0.9754 (CH-01) and 1.000/1.000 (CH-02 and CH-04). Dense P50/P95 were 45.367/61.485 ms, 43.695/53.698 ms and 43.899/52.108 ms from 54 warm queries per configuration. BM25 P95 ranged from 2.326 to 2.814 ms. All three unanswerable cases returned retrieval candidates, so retrieval scores alone require an answer-stage gate.
- Judge relevance by full original quote and locator; evidence recall deduplicates evidence across overlapping chunks. Decide on development only. Use CH-02 for P2-03 comparison because it matched the best dense ranks with 25% fewer chunks. The production chunker retains CH-01. Held-out results remain sealed for the final comparison. Machine-readable evidence includes all metrics, per-case matches and indexing time. Ruff check exited 0.

## P2-03 · 2026-12-03 · DONE

- Added opt-in `method="hybrid"` and `rerank=true` for hybrid requests. RRF uses k=60 and takes 20 candidates per branch by default, expanding the window for top-k requests up to 50. It rejoins the candidates to current SQL eligibility. The optional reranker orders the leading fused candidates by logits. With a vector/embedding outage, a nonempty lexical list is returned with `fallback="dense_unavailable"`; if lexical is empty the outage still returns 503. Reranker failure preserves RRF and reports `fallback="reranker_unavailable"`. Backend routes and existing default search are preserved.
- Provisioned and verified CPU `cross-encoder/ms-marco-MiniLM-L2-v2@1b5cd67b15209f24824c50370e0397743aa9b787` with Safetensors using `uv run --locked python -m app.ai.retrieval.rerank` (exit 0). Uses the existing locked Sentence Transformers API and a 512-token pair budget. Cache is under `.local/huggingface`. [Pinned model and license](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L2-v2/tree/1b5cd67b15209f24824c50370e0397743aa9b787) [RRF paper](https://doi.org/10.1145/1571941.1572114).
- `uv run --locked python -m experiments.rag.retrieval --split dev --variant CH-02 --repeat 3 --method bm25 --method semantic --method rrf --method rerank --output experiments/rag/hybrid_dev_v1.json` exited 0 after correcting the benchmark label-to-request mapping. Repeated with `--split held_out` and `--output experiments/rag/hybrid_held_out_v1.json` (exit 0). The runner fails if a supposedly measured method falls back.
- All methods reached Recall@5 1.000 and precision@5 0.240 on both splits. Development MRR/nDCG were 1.000 for dense, RRF and rerank. Development P95 was 58.800 ms dense, 62.094 ms RRF, 253.462 ms rerank. The decision to retain dense for chat and leave reranking opt-in was made before the held-out run. Held-out MRR/nDCG were 1.000/1.000 BM25, 0.9667/0.9654 dense, 1.000/0.9946 RRF and 0.900/0.9304 rerank. Held-out P95 was 2.580/53.746/61.778/256.066 ms, respectively. This eight-document corpus is a small ceiling-heavy pilot.
- `uv run --locked ruff check .` and `uv run --locked pytest -q tests/unit/test_rrf.py tests/integration/rag/test_search_live.py` exited 0 (6 passed, one existing TestClient warning). Tests exercised identity gating and both fallback branches. Integration owns shared contract documentation and Frontend owns exposing the opt-in controls. No lockfile changes. P2-04 can proceed from this commit.

## P2-04 · 2026-12-03 · DONE

- Built from branch-local P2-03 `fe282a1116504607a0325f1e3b25edd38b52045f`. Public chat accepts two or three separately phrased questions in one request. Each part retrieves and confirms its own source in SQL. The output joins only verified excerpts and abstains when any part lacks an answer. The live test verified two source documents and PDF/TXT locators with real Ollama.
- Added `app.api.v1.summarize.router`. POST `/api/v1/summarize` accepts `{"document_id":"<UUID>"}`, returns `{summary,citations,abstained,latency_ms}`, and validates selected sentences against the requested READY document. Up to one sentence is selected per locator for the first three source locators among eight candidate chunks. The initial joint-ID prompt abstained for all four dev documents. The frozen per-section selection improved to four complete dev summaries. Invalid IDs are withheld, including mixed valid/unknown output in deterministic tests.
- Backend owns public wiring as recorded in the integration tracker. Register this router in `app.main`, then verify POST and OpenAPI on the integrated API. RAG verified it in an ASGI test app with real dependencies. Chat already uses the normal public router. The search response carries the optional P2-03 fallback field and API consumers can request hybrid and reranking. Integration owns the shared contract update.
- Ran `uv run --locked python -m experiments.rag.generation --split dev --output experiments/rag/generation_dev_v1.json` and the equivalent held-out command with `--split held_out --output experiments/rag/generation_held_out_v1.json` (exit 0 each). The runner verified the pinned Qwen2.5 0.5B Q4_K_M digest from P0-09 at port 11443. Ollama 0.13.5 reported 100% CPU and 4,096 context. Retrieval used real PostgreSQL :5413 and Qdrant :6313, pinned MiniLM and CH-02. The rubric and detailed case, timing and selector evidence are in `experiments/rag/`.
- Both QA contexts completed 17/18 dev and 14/18 held-out; all three unanswerables per split abstained, and two of three held-out multi-document questions were complete. Citation support was 1.000 for returned excerpts. Held-out reference coverage was 0.7333 and precision was 0.9167. Review found missing eligible warehouse spans in h08/h09 and the resulting h15 partial failure. In h11 the model selected the genuine 90-day rule instead of identifying the extension approver. Support and relevance are separate rubric measurements.
- Summaries completed 4/4 dev and 3/4 held-out. Held-out reference coverage was 0.9167, with all cited excerpts supported. The leave summary included a valid delegation rule in place of the annotated illness notification rule. Results cover synthetic English policies and a single-item author rubric. The small test sets, first-section scope, selection thresholds and verbatim architecture limit generalization.
- P2-05 handoff. `BASELINE_CONTEXT` uses dense top 5, up to 12 spans, and 3,000 prompt bytes per part. `COMPACT_CONTEXT` tests dense top 3, up to four spans, and 1,000 bytes. Both use chunk/span cosine floors 0.42/0.60, CH-02 evaluation chunks and the same selector. Both sent 2,997 bytes on dev and 2,473 on held-out because few spans passed the gates. Held-out baseline/compact P50 was 426.054/459.632 ms and P95 was 1,116.898/1,096.091 ms. Generation-only P95 was 921.072/906.910 ms. This run supports retaining the baseline and reporting the compact trial as inconclusive. Per-case JSON records prompt bytes, provider-call timing and elapsed timing for repeatable comparison and metrics UI. Production uses CH-01 until chunk configuration is coordinated.
- `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, the 23 targeted tests, and the final `uv run --locked pytest -q` exited 0. Final suite reported 153 passed and two skipped live Frontend tests whose separate API URLs were unset. The existing TestClient warning was emitted. SQL fixture counts returned zero. Stopped the three RAG fixture containers after verification without removing them.

## P2-05 · RAG contribution · 2026-12-03 · DONE

- Verified integrated P2-04 and fast-forwarded clean `feature/rag` to `e31c2807bcf58549d364cb245438f78fc3cd7f5e`. Tested one change: compacting JSON after evidence selection. The trial uses the production byte budget and selected evidence. Its only intervention is removing JSON separator whitespace before the Ollama call.
- The paired replay alternated baseline-first and candidate-first order across 18 development QA cases and four development summaries, with warm models, CH-01, real PostgreSQL 5413 and Qdrant 6313, pinned MiniLM `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` with two CPU threads, and Ollama 0.13.5 on 11443 with the pinned Qwen2.5 0.5B Q4_K_M digest. The held-out split was reserved. The report contains hashes, settings, aggregate measurements and case-level checks.
- All 22 decoded prompts and system prompts matched. Exact answer, citation and abstention checks matched in 21/22 cases. QA remained 17/18 complete and all three unanswerables abstained. In the vendor summary, minification changed the paragraph-2 selector from S1 to S2. The citation still matched the source, but the selected procurement sentence omitted the required independent bank-change callback. Complete summaries fell from 4/4 to 3/4. The same regression appeared in both local runs. **Decision: retain the production baseline.**
- Final replay user-prompt bytes were 3,187 to 3,077 for QA and 3,726 to 3,602 for summaries, a combined 234-byte (3.39%) reduction. End-to-end QA P50/P95 was 530.831/1,087.229 ms baseline and 500.086/1,041.266 ms trial. Summary P50/P95 was 1,290.663/1,584.953 ms baseline and 1,328.507/1,388.264 ms trial. Generation P95 was 914.498 to 883.422 ms for QA and 1,572.762 to 1,376.775 ms for summaries. The earlier paired run had higher QA P95 under minification. These warm measurements cover a small synthetic development pilot, especially the four-summary P95. They do not establish a repeatable latency gain.
- Reproduce with role fixtures, the worktree-local Hugging Face cache, and `uv run --locked python -m experiments.rag.evidence_minification --output .local/evidence_minification_dev_v1.json`. The comparison writes the report before exiting 1 when outputs differ. The exact recorded source for Frontend/Integration is [evidence_minification_dev_v1.json](../../experiments/rag/evidence_minification_dev_v1.json), with `metrics.qa`, `metrics.summary`, `equivalent_cases`, and paired `cases`. Treat the minified series as a rejected trial.
- `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, and `uv run --locked pytest -q tests/unit/test_chat.py tests/unit/test_summary.py tests/unit/test_ollama.py tests/integration/rag` exited 0. Regressions passed 54 tests with one existing TestClient deprecation warning. PostgreSQL reported zero documents and chunks, and Qdrant was green with zero points. The three role fixtures were stopped. Frontend owns completion of the P2-05 metrics UI.
