FROM ghcr.io/astral-sh/uv:0.9.30-python3.11-bookworm-slim@sha256:4f5d923c9dcea037f57bda425dd209f3ec643da2f0b74227f68d09dab0b3bb36 AS base
WORKDIR /opt/eda
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PATH="/opt/eda/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./

FROM base AS runtime-deps
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-install-project

FROM base AS checks
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-install-project
COPY . .
# Windows build contexts can mark ordinary Python sources executable.
RUN find . -path './.venv' -prune -o -type f -name '*.py' -exec chmod a-x {} +

FROM base AS runtime
COPY --from=runtime-deps /opt/eda/.venv .venv
COPY app app
COPY frontend frontend
COPY ml ml
COPY deploy deploy
COPY alembic.ini ./
COPY migrations migrations
COPY experiments/classification/selection_v1.json experiments/classification/
COPY experiments/rag/hybrid_held_out_v1.json experiments/rag/generation_held_out_v1.json experiments/rag/
RUN groupadd --gid 10001 eda \
    && useradd --uid 10001 --gid eda --create-home --home-dir /home/eda --no-log-init eda \
    && mkdir -p /var/lib/eda/documents /var/lib/eda/huggingface \
    && mkdir -p /opt/eda/.local \
    && ln -s /var/lib/eda/huggingface /opt/eda/.local/huggingface \
    && chown -R 10001:10001 /var/lib/eda
ENV HOME=/home/eda
USER 10001:10001
