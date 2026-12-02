# Backend and Data Engineering

## P0-02 · 2026-12-02 · DONE

- Dependency. P0-01 is integrated at `e457f05`. Docker Desktop 4.93.0 server (Engine 29.8.1) was reachable under ADMIN via `desktop-linux`.
- Local integration database. `docker run -d --name eda-backend-postgres --publish 127.0.0.1:5411:5432 -e POSTGRES_USER=eda -e POSTGRES_PASSWORD=eda_local_only -e POSTGRES_DB=eda_backend_integration postgres:17-alpine` and `docker exec eda-backend-postgres pg_isready -U eda -d eda_backend_integration` exited 0. The container reported PostgreSQL 17.12. Set `DATABASE_URL` to the local value in `.env.example` and `BACKEND_TEST_DATABASE_URL` to the same URL to run the opt-in integration checks.
- `uv run --locked alembic upgrade head`, `uv run --locked alembic current`, `uv run --locked alembic check`, and `uv run --locked alembic downgrade base` exited 0 on the real dedicated database. Head was `0001`, metadata matched, and `psql` confirmed that only an empty `alembic_version` remained after downgrade. Upgraded again for subsequent tests.
- `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .` and `uv run --locked pytest -q` exited 0. Three tests passed, covering liveness, readiness without configuration, real connection, schema constraints and PostgreSQL readiness through HTTP.
- Handoff. SQLAlchemy 2.0.58, Alembic 1.20.1, and psycopg 3.3.9 are locked. Revision 0001 defines all four relational tables with database-side cascades and nullable vector metadata for pre-indexing chunks. `GET /ready` checks PostgreSQL connectivity. Document routes are next at P0-03.

## P0-03 · 2026-12-02 · DONE

- Dependency. P0-02 branch-local PostgreSQL schema and readiness are at b9f9813.
- Handoff. Multipart POST returns 201 with PENDING metadata. GET supports detail and offset/limit with status/category filters. DELETE returns 204 and persists DELETING before file cleanup so failed deletes can be retried. Filenames, media types, size, and SHA-256 deduplication are validated. Originals live under generated UUID keys. Client errors omit storage paths and hashes.
- Verification. With the dedicated DATABASE_URL and BACKEND_TEST_DATABASE_URL from P0-02, uv lock --check, uv run --locked ruff check ., uv run --locked ruff format --check ., and uv run --locked pytest -q exited 0. Twelve tests passed, including API CRUD, duplicate hash, invalid uploads, upload rollback on a storage failure and retry after a failed delete. python-multipart 0.0.34 is locked.
- Next. P0-04 adds actual parse validation and source locators. If an upload loses its DB connection during commit, the original is retained so a potentially committed row still has its source. Check the UUID against PostgreSQL before manually reconciling unreferenced originals. Vector cleanup belongs to P0-07.

## P0-04 · 2026-12-02 · DONE

- Dependency. P0-03 document upload and storage are at 13e9c02.
- Handoff. Upload now checks actual content before reserving a hash or writing an original. PDF uses one-based original page numbers. DOCX reads the main body in order, including paragraph and table-cell references. TXT uses paragraph references and accepts UTF-8 with or without a BOM and UTF-16 with a BOM. Corrupt, encrypted and textless inputs return sanitized 422 errors. DOCX extraction has ZIP expansion limits. OCR, DOCX headers/footers and text embedded in shapes are outside this parser slice.
- Verification. uv lock --check, uv run --locked ruff check ., uv run --locked ruff format --check ., and uv run --locked pytest -q exited 0 with the dedicated integration database configured. Twenty-six tests passed, including generated PDF/DOCX/TXT fixtures, page gaps, merged cells, encrypted and textless PDFs, corrupt inputs and rejection through HTTP. PyMuPDF 1.28.2, python-docx 1.2.0 and lxml 6.2.1 are locked.
- Next. P0-05 persists normalized, bounded chunks and lifecycle state.

## P0-05 · 2026-12-02 · DONE

- Dependency. P0-04 parsers and locators are at d5c78db.
- Handoff. Upload saves the original and commits PENDING, then takes a row lock and commits normalized, locator-preserving chunks and PROCESSING together. Chunks have zero-based indexes and stable UUIDs. Deterministic preprocessing errors persist FAILED with a sanitized message and no chunks. A failed database write preserves the prior state and original for retry. Repeating preparation on a PROCESSING row keeps the existing chunks.
- Tokenization. The provisional offline tokenizer uses a 128-token window and 16-token overlap within each source section, with a 20,000-chunk document cap. ChunkTokenizer accepts untruncated character offsets, maximum sequence length and special token count. Each extracted window is re-tokenized against the effective limit before persistence. P0-06/P0-07 must supply the pinned model tokenizer when preparing index input and rebuild provisional chunks as needed.
- Verification. uv sync --locked, uv lock --check, uv run --locked ruff check ., uv run --locked ruff format --check ., uv run --locked alembic current, uv run --locked alembic check, and uv run --locked pytest -q exited 0. Revision 0001 was current and 36 tests passed with PostgreSQL on 127.0.0.1:5411. Coverage includes deterministic overlap, special token budgets, normalized text, PDF/DOCX/TXT locator persistence, repeat preparation, failure/retry and actual cascading deletion. The database error during chunk insertion was simulated.
- Next. P0-07 requires integrated P0-06. It owns model-aware reindex, Qdrant compensation, and the transition to READY after indexing. The Docker container is retained for local integration verification.

## P0 gate fixes · 2026-12-02 · DONE

- Integration baseline. Fast-forwarded the clean backend worktree to 9ae4d9c. Both fixes use the existing locked dependencies.
- P0-02 readiness. SQLAlchemy ValueError for a malformed URL port is handled as invalid database configuration. The exact reproduction returns 503 with {"status":"unavailable"}. The live readiness test also passed against PostgreSQL on 127.0.0.1:5411.
- P0-03 upload. The FastAPI app limits the ASGI body for POST /api/v1/documents to DOCUMENT_MAX_UPLOAD_BYTES plus 64 KiB for multipart framing. Oversized Content-Length is rejected before reading. The receive wrapper counts actual bytes and aborts before passing an oversized chunk to the form parser, including when Content-Length is absent. The original exact per-file limit still applies. Tests confirmed early rejection and a real multipart upload at the exact file limit.
- Evidence. docker port eda-backend-postgres 5432/tcp and docker exec eda-backend-postgres pg_isready -U eda -d eda_backend_integration exited 0. With DATABASE_URL and BACKEND_TEST_DATABASE_URL on port 5411, uv lock --check, uv run --locked alembic current, uv run --locked alembic check, uv run --locked ruff check ., uv run --locked ruff format --check ., uv run --locked pytest -q and git diff --check exited 0. Revision 0001 is at head, no migration drift was detected, and 71 tests passed.
- Open gate work. PDF extraction resource limits remain open. Limiting returned characters alone would leave native page extraction work unbounded. DOCX ZIP limits remain in place. P0-07 awaits integrated P0-06 and Integration coordination on shared dependencies.
