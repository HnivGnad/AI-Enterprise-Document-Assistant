# RAG pilot v1

The [frozen pilot](../../data/evaluation/rag_pilot_v1.json) contains eight synthetic TXT policy documents and 36 questions. Each original document is the ordered concatenation of its sections separated by blank lines. Each reference was checked against the source and each unanswerable request was checked for absence of the requested fact in the corpus. The validator checks quotations, offsets, source boundaries, split isolation and coverage.

Development and held-out splits each have 18 cases. Their source documents are disjoint. Both splits search the same eight-document corpus. Held-out questions are reserved for reporting after choices on development. The split is deterministic. This pilot has no independent inter-rater agreement.

Evidence uses document slug, TXT paragraph locator and zero-based half-open character offsets in the original paragraph. Quotes are verbatim. Multi-document references list required spans in question order. Two documents contain harmless embedded instructions alongside policy facts. The corpus is original synthetic material with no third-party documents or private data.

```powershell
uv run --locked python -m experiments.rag.pilot
```
