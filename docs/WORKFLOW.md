# Codex worker runbook

Run one top-level Codex session in each existing worktree. Each worker has its own branch, working files and progress log. Codex custom agents in `.codex/agents/` also provide named roles for delegated reviews within a session. A delegated agent works in its parent's environment and should report findings there. Cross-branch implementation belongs to the separate worktree sessions below.

## Launch workers

Open a PowerShell terminal for each command. Approve project trust if Codex offers it for the worktree so the repository configuration loads. `--approve-for-me` uses automatic approval review in the workspace-write sandbox. It still respects managed restrictions. Review a blocked Git operation if it needs access to the shared Git metadata.

```powershell
codex --approve-for-me -C "D:\AI\AI Enterprise Document Assistant Worktrees\backend" "Run the backend worker."
codex --approve-for-me -C "D:\AI\AI Enterprise Document Assistant Worktrees\ml" "Run the ml worker."
codex --approve-for-me -C "D:\AI\AI Enterprise Document Assistant Worktrees\rag" "Run the rag worker."
codex --approve-for-me -C "D:\AI\AI Enterprise Document Assistant Worktrees\frontend" "Run the frontend worker."
codex --approve-for-me -C "D:\AI\AI Enterprise Document Assistant Worktrees\integration" "Run the integration worker."
```

Each prompt starts that role's queue. Read the matching role TOML in `.codex/agents/` and your matching log in `docs/workers/` before execution. Replace the absolute parent path if these worktrees are recreated on another machine.

## Ownership

| Role | Branch | Task lead | Files and contracts owned |
|---|---|---|---|
| Backend & Data Engineering | `feature/backend` | P0-02–05, P0-07 | API composition, document lifecycle, storage, migrations, repositories, parsers, Qdrant writes and document endpoints. Also owns history persistence and HTTP wiring for P1-08. |
| ML & Deep Learning | `feature/ml` | P1-01–07 | `ml/`, classification data and experiments, label manifest, classifier inference, dataset/model cards. Provides the classifier adapter for P1-08. |
| Search & RAG | `feature/rag` | P0-06, P0-08–11, P2-01–04 | Embedding, retrieval, reranking, RAG and evaluation code, query/evidence sets, search/chat/summarize schemas and routes. Implements semantic search filters and evidence metrics. |
| Frontend & DevOps | `feature/frontend` | P0-12, P2-05, P2-07 | `frontend/`, Docker and CI, release-serving configuration. Owns the P1-08 UI and P2-05 metrics UI. Search & RAG supplies the measured context and latency changes for P2-05. |
| Integration & QA | `integration` | P1-08, P2-06, P2-08–09 | Shared workflow, interface docs, lockfile arbitration, integrated progress and cross-role integration/E2E checks, architecture and release evidence. |

Workers own tests for their modules. For P1-08 and P2-05, the assigned task lead coordinates component commits with named contributors using their existing paths. The lead records the acceptance result once all component commits are integrated. Integration coordinates edits if two workers need the same path, including `app/main.py`, shared API schemas, `pyproject.toml`, `uv.lock`, and the project tracker. Each change to a shared contract has one owner, a compatibility review and a test before consumers rely on it.

## Worker task loop

1. Confirm the branch and inspect local changes. Read `docs/PROGRESS.md`, your worker log, the role TOML and the task dependencies and acceptance criteria in AGENTS.md. Read the current integration tracker with `git show integration:docs/PROGRESS.md`.
2. Use local evidence for tasks owned by your role. For a dependency from another role, require integrated evidence and sync the corresponding integration commit before writing code. A task with multiple contributors starts after all its roadmap dependencies are ready.
3. Mark the task `IN_PROGRESS` in your worker log. Implement the smallest complete slice and run its checks. Record exact commands, exit codes, actual evidence, unrun checks and deviations. Record blockers and continue any independent eligible task.
4. Stage the intended files, check `git diff --cached --check`, and commit with the task ID. Record the handoff in your worker log in that commit with acceptance notes and dependencies. Integration identifies the handoff by the commit containing that log entry. Repeat while eligible work remains. If another active worker is producing a dependency during the run, check the integrated tracker for that handoff without requiring another assignment. If no eligible work or active producer remains, report the branch, latest SHA and blocker or completion.

## Milestones and integration

| Checkpoint | Acceptance |
|---|---|
| Foundation | P0-01 runs from the lockfile with lint, unit test and HTTP smoke. All five worktrees start at the verified foundation commit. |
| P0 · Processing, search and grounded chat | P0-02–12 evidence shows upload, parse, index, search, source-grounded chat, reindex and delete. Validate failure cleanup and stale exclusion. Record real local generation results or mark generation blocked. |
| P1 · Classification | P1-01–08 evidence includes grouped splits, trained classical and fine-tuned models, held-out results, reproducible artifacts, live classification, filters and chat history. |
| P2 · Evaluation and release | P2-01–09 evidence includes reviewed retrieval/RAG comparisons, measured optimization, regression and E2E results, clean Compose smoke, CI status, docs and verified release checklist. |

Integration checks incoming ready handoffs during a milestone so just-in-time dependencies can unblock. Inspect each branch's committed worker log using `git show <branch>:docs/workers/<role>.md` and identify handoff commits with `git log <branch> -- docs/workers/<role>.md`. Verify the exact handoff SHA, including ancestry and changed files, then merge that reviewed SHA into `integration` using a normal merge. Rerun impacted checks and record the worker SHA, outcome and cross-worker dependencies in `docs/PROGRESS.md`. Mark a task DONE after its acceptance is verified on integration. Use the phase gates for promotion. With explicit operator authorization, promote the verified milestone commit to `main` and publish it. Keep releases and tags subject to their separate authorization.

Workers sync with clean owned worktrees using `git merge integration`. If a merge conflicts, use `git status` and review the conflicting hunks and both branches. Keep the accepted interface and user changes, coordinate the shared hunk with its owner, then rerun touched tests. If disputed, use `git merge --abort` for the current merge and record the exact paths and commits so the owner and Integration can resolve them. Preserve published history and use a reviewed revert for bad merged changes.

## Environment isolation

| Worktree | API | Streamlit | PostgreSQL | Qdrant HTTP / gRPC | Compose project |
|---|---:|---:|---:|---:|---|
| backend | 8011 | 8511 | 5411 | 6311 / 6411 | eda-backend |
| ml | 8012 | 8512 | 5412 | 6312 / 6412 | eda-ml |
| rag | 8013 | 8513 | 5413 | 6313 / 6413 | eda-rag |
| frontend | 8014 | 8514 | 5414 | 6314 / 6414 | eda-frontend |
| integration | 8015 | 8515 | 5415 | 6315 / 6415 | eda-integration |

Run `uv sync --locked` per worktree for its own `.venv`. Keep `.env`, local data and outputs under the current worktree. If access to uv's default cache is restricted, set `$env:UV_CACHE_DIR = Join-Path (Get-Location) '.uv-cache'` in that terminal. Use the port allocation when starting services. Once Compose exists, pass the role's project name with `docker compose -p <project>` so each role gets its own networks and volumes, and keep services bound to localhost. Share only immutable model downloads at pinned revisions if the owner provisions a cache. Use role-specific storage paths and separate MLflow runs and Qdrant test state. Start only the services required for the current check.

## Session recovery

Record the branch, task, latest commit, dirty paths and commands needed to reproduce a blocker. Resume by ID using `codex --approve-for-me -C "<worktree>" resume <session-id> "Continue your worker queue."` or relaunch with the original role prompt. Inspect `git worktree list --porcelain`, `git status --short --branch` and the branch's progress log before continuing. Resume or abort any in-progress merge with the owner. If a worktree directory is lost, recover its committed state using the existing branch, after checking its registration with Git. Preserve dirty work and review worktree repair or removal before proceeding. Each worktree permits one editing session at a time.
