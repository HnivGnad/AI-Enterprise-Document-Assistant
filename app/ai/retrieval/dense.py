from collections.abc import Mapping
from itertools import islice
from math import isfinite
from uuid import UUID

from qdrant_client import models
from qdrant_client.http.exceptions import ApiException, UnexpectedResponse

from app.repositories.vectors import COLLECTION, QdrantVectorStore, VectorUnavailable

_CANDIDATE_BATCH_SIZE = 256
_IDENTITY_FIELDS = ["document_id", "chunk_id", "embedding_version"]


def dense_scores(
    store: QdrantVectorStore,
    vector: list[float],
    eligible: Mapping[str, str],
) -> dict[UUID, float]:
    """Score only SQL-eligible IDs, retaining every valid match for final ranking."""
    try:
        try:
            info = store.client.get_collection(COLLECTION)
        except UnexpectedResponse as error:
            if error.status_code == 404 and not eligible:
                # A fresh installation has no collection until the first upload.
                return {}
            raise

        config = info.config.params.vectors
        if (
            not isinstance(config, models.VectorParams)
            or config.size != store.dimensions
            or config.distance != models.Distance.COSINE
            or (info.config.metadata or {}).get("embedding_version") != store.revision
        ):
            raise VectorUnavailable("Vector collection is incompatible")

        scores: dict[UUID, float] = {}
        candidates = iter(eligible)
        while ids := list(islice(candidates, _CANDIDATE_BATCH_SIZE)):
            response = store.client.query_points(
                COLLECTION,
                query=vector,
                query_filter=models.Filter(
                    must=[
                        models.HasIdCondition(has_id=ids),
                        models.FieldCondition(
                            key="embedding_version",
                            match=models.MatchValue(value=store.revision),
                        ),
                    ]
                ),
                search_params=models.SearchParams(exact=True),
                limit=len(ids),
                with_payload=_IDENTITY_FIELDS,
            )
            for point in response.points:
                point_id = str(point.id)
                payload = point.payload or {}
                if (
                    point_id in eligible
                    and payload.get("chunk_id") == point_id
                    and payload.get("document_id") == eligible[point_id]
                    and payload.get("embedding_version") == store.revision
                    and isfinite(point.score)
                ):
                    scores[UUID(point_id)] = point.score
        return scores
    except ApiException:
        raise VectorUnavailable("Vector query unavailable") from None
