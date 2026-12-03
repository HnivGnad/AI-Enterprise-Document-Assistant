from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import UnexpectedResponse

from app.repositories.vectors import (
    COLLECTION,
    QdrantVectorStore,
    VectorPoint,
    VectorUnavailable,
)


def missing_collection():
    return UnexpectedResponse(404, "Not Found", b"", {})


def test_first_index_write_initializes_pinned_collection():
    client = Mock(spec=QdrantClient)
    config = models.VectorParams(size=384, distance=models.Distance.COSINE)
    metadata = {"embedding_version": "pinned-revision"}
    info = SimpleNamespace(
        config=SimpleNamespace(
            params=SimpleNamespace(vectors=config), metadata=metadata
        )
    )
    client.get_collection.side_effect = [missing_collection(), info]
    completed = models.UpdateResult(status=models.UpdateStatus.COMPLETED)
    client.delete.return_value = completed
    client.upsert.return_value = completed
    document_id, point_id = uuid4(), uuid4()
    point = VectorPoint(
        point_id, [1.0] + [0.0] * 383, {"document_id": str(document_id)}
    )

    QdrantVectorStore(client, "pinned-revision", 384).replace(document_id, [point])

    client.create_collection.assert_called_once_with(
        COLLECTION, vectors_config=config, metadata=metadata
    )
    assert client.get_collection.call_count == 2
    client.delete.assert_called_once()
    client.upsert.assert_called_once_with(
        COLLECTION,
        [
            models.PointStruct(
                id=str(point_id), vector=point.vector, payload=point.payload
            )
        ],
        wait=True,
        ordering=models.WriteOrdering.STRONG,
    )


def test_cleanup_of_absent_collection_does_not_create_it():
    client = Mock(spec=QdrantClient)
    client.get_collection.side_effect = missing_collection()

    QdrantVectorStore(client, "pinned-revision", 384).delete_document(uuid4())

    client.create_collection.assert_not_called()
    client.delete.assert_not_called()


def test_cleanup_requires_confirmation_before_reporting_success():
    client = Mock(spec=QdrantClient)
    client.get_collection.return_value.config.params.vectors = models.VectorParams(
        size=384, distance=models.Distance.COSINE
    )
    client.get_collection.return_value.config.metadata = {
        "embedding_version": "pinned-revision"
    }
    client.delete.return_value = models.UpdateResult(
        status=models.UpdateStatus.ACKNOWLEDGED
    )

    with pytest.raises(VectorUnavailable, match="delete was not confirmed"):
        QdrantVectorStore(client, "pinned-revision", 384).delete_document(uuid4())

    assert client.delete.call_args.kwargs == {
        "wait": True,
        "ordering": models.WriteOrdering.STRONG,
    }
