from collections.abc import Iterable
from dataclasses import dataclass
from itertools import islice
from typing import Protocol
from uuid import UUID

from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ApiException, UnexpectedResponse

COLLECTION = "document_embeddings"
BATCH_SIZE = 64


class VectorUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class VectorPoint:
    id: UUID
    vector: list[float]
    payload: dict[str, str | int | None]


class VectorStore(Protocol):
    def replace(self, document_id: UUID, points: Iterable[VectorPoint]) -> None: ...

    def delete_document(self, document_id: UUID) -> None: ...


def document_filter(document_id: UUID) -> models.Filter:
    return models.Filter(
        must=[
            models.FieldCondition(
                key="document_id", match=models.MatchValue(value=str(document_id))
            )
        ]
    )


class QdrantVectorStore:
    def __init__(self, client: QdrantClient, revision: str, dimensions: int) -> None:
        self.client = client
        self.revision = revision
        self.dimensions = dimensions

    def _get_collection(self) -> models.CollectionInfo | None:
        try:
            return self.client.get_collection(COLLECTION)
        except UnexpectedResponse as error:
            if error.status_code != 404:
                raise
            return None

    def _collection(self, *, create: bool) -> bool:
        info = self._get_collection()
        if info is None and create:
            try:
                self.client.create_collection(
                    COLLECTION,
                    vectors_config=models.VectorParams(
                        size=self.dimensions, distance=models.Distance.COSINE
                    ),
                    metadata={"embedding_version": self.revision},
                )
            except UnexpectedResponse:
                # Another document can initialize the same collection concurrently.
                if not self.client.collection_exists(COLLECTION):
                    raise
            info = self._get_collection()
            if info is None:
                raise VectorUnavailable("Vector collection unavailable")
        if info is None:
            return False

        vectors = info.config.params.vectors
        if (
            not isinstance(vectors, models.VectorParams)
            or vectors.size != self.dimensions
            or vectors.distance != models.Distance.COSINE
            or (info.config.metadata or {}).get("embedding_version") != self.revision
        ):
            raise VectorUnavailable("Vector collection is incompatible")
        return True

    def _delete(self, document_id: UUID) -> None:
        result = self.client.delete(
            COLLECTION,
            document_filter(document_id),
            wait=True,
            ordering=models.WriteOrdering.STRONG,
        )
        if result.status != models.UpdateStatus.COMPLETED:
            raise VectorUnavailable("Vector delete was not confirmed")

    def delete_document(self, document_id: UUID) -> None:
        try:
            if self._collection(create=False):
                self._delete(document_id)
        except ApiException:
            raise VectorUnavailable("Vector database unavailable") from None

    def replace(self, document_id: UUID, points: Iterable[VectorPoint]) -> None:
        try:
            self._collection(create=True)
            self._delete(document_id)
            iterator = iter(points)
            while batch := list(islice(iterator, BATCH_SIZE)):
                result = self.client.upsert(
                    COLLECTION,
                    [
                        models.PointStruct(
                            id=str(point.id), vector=point.vector, payload=point.payload
                        )
                        for point in batch
                    ],
                    wait=True,
                    ordering=models.WriteOrdering.STRONG,
                )
                if result.status != models.UpdateStatus.COMPLETED:
                    raise VectorUnavailable("Vector write was not confirmed")
        except ApiException:
            raise VectorUnavailable("Vector database unavailable") from None
