# ADR 0001 · PostgreSQL owns document readiness

**Status** Accepted for the local v1.0.0 scope.

The application needs relational metadata, original source files and vector search. PostgreSQL, disk and Qdrant each commit independently, so a request can fail after changing one of them. The UI needs a consistent view of which passages it can retrieve and cite.

PostgreSQL owns the lifecycle. Only `READY` documents contribute authoritative text. Qdrant points use stable chunk IDs and carry the embedding revision. The semantic read path verifies candidates against current PostgreSQL rows and obtains text there. Lexical search reads the same READY corpus. Before deletion, the service commits `DELETING`, which removes the document from retrieval while cleanup proceeds. Reindex rebuilds the stored source with explicit retry behavior. Generation checks current source state again before rendering citations.

This choice adds an authoritative lookup after vector search and requires failure compensation. It makes repeated deletion and reindex testable with fixed IDs and lets the application exclude stale points even if physical cleanup is temporarily incomplete. The local release performs synchronous ingestion. Extending this design to background processing would require a durable scheduling and recovery decision.

The lifecycle and retrieval invariants are exercised by partial-upsert recovery, retryable deletion, repeated reindex, stale-point exclusion and citation state revalidation tests. [API contracts](../contracts.md), [test results](../test-results.md)
