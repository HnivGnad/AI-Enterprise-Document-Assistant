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
