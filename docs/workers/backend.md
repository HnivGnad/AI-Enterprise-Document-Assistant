# Backend and Data Engineering

## P0-02 · 2026-12-02 · DONE

- Dependency. P0-01 is integrated at `e457f05`. Docker Desktop 4.93.0 server (Engine 29.8.1) was reachable under ADMIN via `desktop-linux`.
- Local integration database. `docker run -d --name eda-backend-postgres --publish 127.0.0.1:5411:5432 -e POSTGRES_USER=eda -e POSTGRES_PASSWORD=eda_local_only -e POSTGRES_DB=eda_backend_integration postgres:17-alpine` and `docker exec eda-backend-postgres pg_isready -U eda -d eda_backend_integration` exited 0. The container reported PostgreSQL 17.12. Set `DATABASE_URL` to the local value in `.env.example` and `BACKEND_TEST_DATABASE_URL` to the same URL to run the opt-in integration checks.
- `uv run --locked alembic upgrade head`, `uv run --locked alembic current`, `uv run --locked alembic check`, and `uv run --locked alembic downgrade base` exited 0 on the real dedicated database. Head was `0001`, metadata matched, and `psql` confirmed that only an empty `alembic_version` remained after downgrade. Upgraded again for subsequent tests.
- `uv lock --check`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .` and `uv run --locked pytest -q` exited 0. Three tests passed, covering liveness, readiness without configuration, real connection, schema constraints and PostgreSQL readiness through HTTP.
- Handoff. SQLAlchemy 2.0.58, Alembic 1.20.1, and psycopg 3.3.9 are locked. Revision 0001 defines all four relational tables with database-side cascades and nullable vector metadata for pre-indexing chunks. `GET /ready` checks PostgreSQL connectivity. Document routes are next at P0-03.
