# Run the local Docker demo

Use Docker Engine with Linux containers and Docker Compose v2 or later. The
release was verified on amd64. Docker builds the Python 3.11 environment from
`uv.lock`. The Compose file pins PostgreSQL, Qdrant and Ollama by digest, and
the Dockerfile pins the uv/Python base image by digest.

## Prepare the project

Run these PowerShell 7 commands from the repository root. Use a Compose project
name and free ports reserved for this instance. Keep the same environment file
and project name when you restart it.

```powershell
$project = 'eda-local'
$envFile = ".env.$project"
if (Test-Path -LiteralPath $envFile) {
    throw "Reuse the existing project environment file instead of replacing it."
}
$password = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(24)).ToLowerInvariant()
@(
    "POSTGRES_PASSWORD=$password"
    "EDA_API_PORT=8000"
    "EDA_UI_PORT=8501"
) | Set-Content -LiteralPath $envFile -Encoding ascii
```

The ignored environment file holds a generated password for this project's
database. Keep the password hexadecimal so it can be used directly in the
database URL. Use distinct project names and ports for parallel instances.
Compose puts each project's PostgreSQL, Qdrant, Ollama, Hugging Face cache and
documents in its own named volumes. PostgreSQL and Qdrant use the project
network. The only published ports are the API and Streamlit, bound to IPv4
loopback on the host.

## Prepare the models and start the application

Place the trusted validation-selected classifier in
`artifacts/models/distilbert-lr5e5`. Use the frozen artifact or reproduce it
using the [classification experiment instructions](../experiments/classification/README.md).
Set `EDA_CLASSIFIER_DIR` in the ignored environment file if the trusted
artifact is stored elsewhere. Compose mounts this directory read-only. The
API startup preflight compares the inference files with the frozen selection
manifest. The timing report `validation.json` is optional. The selected version
is `distilbert-739f713f69deadb7`, with weight SHA-256
`d3d0023c368d07528627f218ff9404a86eda434fb823f7ed47ca3b85c0311470`.

```powershell
docker compose --env-file $envFile -p $project config --quiet
docker compose --env-file $envFile -p $project build api
docker compose --env-file $envFile -p $project run --rm --no-deps model-setup
docker compose --env-file $envFile -p $project up -d --wait ollama
docker compose --env-file $envFile -p $project exec -T ollama ollama pull qwen2.5:0.5b-instruct-q4_K_M
docker compose --env-file $envFile -p $project up -d --no-build --wait
```

The one-time model setup uses internet access for the pinned model downloads.
It provisions `sentence-transformers/all-MiniLM-L6-v2` at
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41` and
`cross-encoder/ms-marco-MiniLM-L2-v2` at
`1b5cd67b15209f24824c50370e0397743aa9b787`. At API startup the preflight checks
both locally available revisions and the Ollama manifest digest
`a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67`.
Subsequent startups use the local model files. For an offline setup,
prepopulate the project's model volumes with these exact artifacts. A
workflow for importing a pre-populated Hugging Face cache is to mount its root
read-only as `/seed` in the one-off model setup container and copy
`/seed/hub` into `/var/lib/eda/huggingface/`, dereferencing snapshot symlinks.

Compose runs Alembic before starting the API. The API shares Ollama's network
namespace and reaches it on container-local loopback. Streamlit reaches the
API through `http://ollama:8000` on the Compose project network. Streamlit's
health check and API readiness only confirm that the services have started
and that the API can reach PostgreSQL. The feature smoke exercises model
inference and Qdrant.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready
Invoke-RestMethod http://127.0.0.1:8501/_stcore/health
docker compose --env-file $envFile -p $project exec -T api alembic current
```

Open `http://127.0.0.1:8501` for Streamlit or `http://127.0.0.1:8000/docs` for
OpenAPI. Start with a synthetic TXT, PDF or DOCX, upload it, search for a
phrase with BM25 and dense retrieval, ask a question with a visible citation,
and classify a short text sample. The Metrics tab serves the current
document counts and the frozen held-out report. To stop the project and
preserve data, run `docker compose --env-file $envFile -p $project stop`.

For an automated feature smoke, use an empty demo project with the real
models above. Run the existing live Streamlit interaction tests from the
host. Set these URLs to the API host port for your instance.

```powershell
$env:FRONTEND_TEST_API_URL = 'http://127.0.0.1:8000'
$env:FRONTEND_TEST_P1_API_URL = $env:FRONTEND_TEST_API_URL
$env:FRONTEND_TEST_METRICS_API_URL = $env:FRONTEND_TEST_API_URL
uv run --locked pytest -q tests/e2e/test_frontend_live.py tests/e2e/test_frontend_metrics_live.py
```

The tests create and remove synthetic documents. The saved-chat test leaves
its synthetic history in the demo database.

## Local CI equivalent

Create a separate environment file with a new random hexadecimal
`POSTGRES_PASSWORD`. Use a fresh project with disposable PostgreSQL and Qdrant
test volumes. From the repository root, replace `$ciEnvFile` with that path.

```powershell
$ciProject = 'eda-ci-local'
docker compose --env-file $ciEnvFile -p $ciProject config --quiet
docker compose --env-file $ciEnvFile -p $ciProject build api checks
docker run --rm --network none "${ciProject}-app:local" python -c 'from fastapi.testclient import TestClient; from app.main import app; from ml.inference.transformer import TransformerPredictor; assert TestClient(app).get("/health").json() == {"status": "ok"}'
docker compose --env-file $ciEnvFile -p $ciProject run --rm checks
```

The checks container validates the lock, Ruff lint and formatting, Alembic
upgrade and schema drift, and runs unit and integration tests with real
PostgreSQL and Qdrant. Model-dependent integration cases remain in the
separate real-model smoke. The CI job runs without training or starting
Ollama.
