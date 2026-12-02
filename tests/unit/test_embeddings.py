from unittest.mock import Mock

import pytest

from app.ai.embeddings.minilm import (
    EmbeddingInputError,
    EmbeddingUnavailable,
    MiniLMEmbedder,
)


@pytest.fixture
def provider(monkeypatch):
    fake_model = Mock(max_seq_length=256)
    fake_model.get_sentence_embedding_dimension.return_value = 384
    fake_model.tokenizer.is_fast = True
    fake_model.tokenizer.num_special_tokens_to_add.return_value = 2

    embedder = MiniLMEmbedder(batch_size=2)
    load = Mock(return_value=fake_model)
    monkeypatch.setattr(embedder, "_load_model", load)
    return embedder, fake_model, load


def test_single_string_is_not_treated_as_a_batch(provider):
    embedder, _, load = provider

    with pytest.raises(EmbeddingInputError, match="Expected a batch"):
        embedder.encode("single input")

    load.assert_not_called()


def test_empty_batch_does_not_load_model(provider):
    embedder, _, load = provider

    assert embedder.encode([]) == []
    load.assert_not_called()


def test_offsets_follow_source_characters_without_special_tokens_or_truncation(
    provider,
):
    embedder, model, load = provider
    model.tokenizer.return_value = {"offset_mapping": [(2, 6)]}

    assert embedder.offsets("  Café") == [(2, 6)]
    assert embedder.offsets("  Café") == [(2, 6)]
    model.tokenizer.assert_called_with(
        "  Café",
        add_special_tokens=False,
        truncation=False,
        return_offsets_mapping=True,
        verbose=False,
    )
    load.assert_called_once_with()


def test_batch_checks_exact_limit_and_reuses_the_loaded_model(provider):
    embedder, model, load = provider
    model.tokenizer.side_effect = [
        {"offset_mapping": [(0, 5)]},
        {"input_ids": [[0] * 256, [0] * 4]},
    ]
    vectors = [[1.0] + [0.0] * 383, [0.0, 1.0] + [0.0] * 382]
    model.encode.return_value.shape = (2, 384)
    model.encode.return_value.tolist.return_value = vectors

    assert embedder.offsets("first") == [(0, 5)]
    assert embedder.encode([" first ", "second"]) == vectors
    model.tokenizer.assert_called_with(
        ["first", "second"], add_special_tokens=True, truncation=False, verbose=False
    )
    model.encode.assert_called_once_with(
        ["first", "second"],
        prompt="",
        batch_size=2,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    load.assert_called_once_with()


@pytest.mark.parametrize("length", [2, 257])
def test_rejects_invalid_batch_before_inference(provider, length):
    embedder, model, _ = provider
    model.tokenizer.return_value = {"input_ids": [[0] * 3, [0] * length]}

    with pytest.raises(EmbeddingInputError, match="Embedding input 2"):
        embedder.encode(["first", "second"])

    model.encode.assert_not_called()


def test_model_load_error_can_be_retried_without_exposing_details(provider):
    embedder, model, load = provider
    model.tokenizer.return_value = {"offset_mapping": [(0, 5)]}
    load.side_effect = [OSError("private local path"), model]

    with pytest.raises(
        EmbeddingUnavailable, match=r"^The embedding model is unavailable\.$"
    ):
        embedder.offsets("first")

    assert embedder.offsets("first") == [(0, 5)]
    assert load.call_count == 2


def test_rejects_incompatible_model_metadata(provider):
    embedder, model, _ = provider
    model.get_sentence_embedding_dimension.return_value = 128

    with pytest.raises(EmbeddingUnavailable, match="metadata is incompatible"):
        embedder.offsets("first")


def test_rejects_incompatible_batch_shape(provider):
    embedder, model, _ = provider
    model.tokenizer.return_value = {"input_ids": [[0] * 3]}
    model.encode.return_value.shape = (1, 128)

    with pytest.raises(EmbeddingUnavailable, match="incompatible shape"):
        embedder.encode(["first"])
