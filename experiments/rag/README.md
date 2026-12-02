# RAG pilot v1

The [frozen pilot](../../data/evaluation/rag_pilot_v1.json) contains eight synthetic TXT policy documents and 36 questions. Each original document is the ordered concatenation of its sections separated by blank lines. Each reference was checked against the source and each unanswerable request was checked for absence of the requested fact in the corpus. The validator checks quotations, offsets, source boundaries, split isolation and coverage.

Development and held-out splits each have 18 cases. Their source documents are disjoint. Both splits search the same eight-document corpus. Held-out questions are reserved for reporting after choices on development. The split is deterministic. This pilot has no independent inter-rater agreement.

Evidence uses document slug, TXT paragraph locator and zero-based half-open character offsets in the original paragraph. Quotes are verbatim. Multi-document references list required spans in question order. Two documents contain harmless embedded instructions alongside policy facts. The corpus is original synthetic material with no third-party documents or private data.

```powershell
uv run --locked python -m experiments.rag.pilot
```

## Reproduce the evaluations

Run from the RAG worktree with the migrated PostgreSQL fixture on port 5413, Qdrant on 6313 and the pinned Ollama fixture on 11443. The evaluation only writes synthetic rows and points. PostgreSQL writes roll back and Qdrant removes only the evaluation IDs. The commands read the cached MiniLM weights from `.local/huggingface`. Provision the optional cross-encoder online once before setting offline mode.

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.local/uv'
$env:HF_HOME = Join-Path (Get-Location) '.local/huggingface'
uv run --locked python -m app.ai.retrieval.rerank
$env:HF_HUB_OFFLINE = '1'
uv run --locked python -m experiments.rag.retrieval --split dev --repeat 3 --output .local/retrieval_dev.json
uv run --locked python -m experiments.rag.retrieval --split held_out --variant CH-02 --repeat 3 --method bm25 --method semantic --method rrf --method rerank --output .local/hybrid_held_out.json
uv run --locked python -m experiments.rag.generation --split dev --output .local/generation_dev.json
uv run --locked python -m experiments.rag.generation --split held_out --output .local/generation_held_out.json
```

The retrieval reports use a warm-up per method and three passes over each split. Recall@5 measures unique annotated spans fully present with the correct original document and locator. Precision@5, MRR@5 and nDCG@5 use binary chunk relevance when a chunk contains any full annotated span. Unanswerables are tracked separately because they have no positive relevance labels. Latency percentiles use nearest rank. Index time is reported separately.

## Generation rubric

- Complete QA requires every reference span with its correct original document and locator. An unanswerable question is correct when the service abstains with no citations. A two-part answer needs both facts.
- Citation support checks that each cited excerpt appears in the authoritative original section. Literal-answer coverage checks that every output sentence is copied from a validated citation. Reference precision and coverage measure relevance against the exact authored facts and can miss valid alternative summaries.
- Context precision and recall count matches against authored reference text. The corpus has unique reference quotations. The evaluation excludes empty denominators and keeps per-case evidence, provider selections and timing so a reviewer can inspect errors. Scoring uses deterministic matching against the author annotations.
- Reports contain one warm run per case and context policy. P95 from 18 QA or four summary cases is coarse. Prompt bytes count JSON sent as user context. The system prompt is constant across QA policies and excluded from that byte count.
- Multi-document QA uses two or three separately phrased questions, each ending in a question mark, in a single chat request. The service retrieves and validates each part separately and abstains if a part has no verified answer. It joins independent verbatim facts. Contradiction reconciliation and cross-source inference require separate evaluation.
- The summary router accepts a document UUID. It considers up to eight READY chunks, chooses from the first three source locators and returns up to one verified sentence per locator. Summaries are extractive and coverage of longer documents is limited. An unknown document returns 404, insufficient evidence returns a 200 abstention, and an unavailable provider returns 503. Backend registers the router in the public app.
