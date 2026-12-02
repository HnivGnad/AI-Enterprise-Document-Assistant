import io
import json
from http.client import HTTPConnection, HTTPException, HTTPResponse
from unittest.mock import create_autospec

import pytest

from app.ai.rag import ollama
from app.ai.rag.generation import (
    GenerationProvider,
    GenerationUnavailable,
    InvalidGenerationResponse,
)
from app.ai.rag.ollama import OllamaConfig, OllamaGenerator


@pytest.fixture
def config() -> OllamaConfig:
    return OllamaConfig(
        base_url="http://127.0.0.1:11443/",
        model="test-model:fixture",
        context_tokens=1024,
        max_output_tokens=64,
        temperature=0.2,
        timeout_seconds=3,
    )


@pytest.fixture
def connection(monkeypatch):
    factory = create_autospec(HTTPConnection)
    monkeypatch.setattr(ollama, "HTTPConnection", factory)
    return factory.return_value


def set_response(connection, body: bytes, status: int = 200):
    response = create_autospec(HTTPResponse, instance=True)
    response.status = status
    response.read.side_effect = io.BytesIO(body).read
    connection.getresponse.return_value = response
    return response


def test_generates_with_configured_limits(config, connection):
    set_response(connection, b'{"response":"  Example answer.  ","done":true}')
    provider: GenerationProvider = OllamaGenerator(config)

    assert provider.generate("Question?", system_prompt="Use the evidence.") == (
        "Example answer."
    )
    ollama.HTTPConnection.assert_called_once_with("127.0.0.1", 11443, timeout=3)
    args, kwargs = connection.request.call_args
    assert args == ("POST", "/api/generate")
    assert kwargs["headers"]["Content-Type"] == "application/json"
    assert json.loads(kwargs["body"]) == {
        "model": "test-model:fixture",
        "prompt": "Question?",
        "system": "Use the evidence.",
        "stream": False,
        "options": {"num_ctx": 1024, "num_predict": 64, "temperature": 0.2},
    }
    connection.close.assert_called_once_with()


def test_omits_optional_system_prompt(config, connection):
    set_response(connection, b'{"response":"Example answer.","done":true}')

    OllamaGenerator(config).generate("Question?")

    assert "system" not in json.loads(connection.request.call_args.kwargs["body"])


@pytest.mark.parametrize("status", [302, 404, 503])
def test_http_failure_is_unavailable_and_body_is_ignored(config, connection, status):
    response = set_response(connection, b"private provider detail", status)

    with pytest.raises(
        GenerationUnavailable, match=r"^Local generation is unavailable\.$"
    ):
        OllamaGenerator(config).generate("private question")

    response.read.assert_not_called()
    connection.close.assert_called_once_with()


@pytest.mark.parametrize("error", [TimeoutError, ConnectionRefusedError, HTTPException])
def test_transport_failure_is_sanitized(config, connection, error):
    connection.getresponse.side_effect = error("private provider detail")

    with pytest.raises(
        GenerationUnavailable, match=r"^Local generation is unavailable\.$"
    ):
        OllamaGenerator(config).generate("private question")

    connection.close.assert_called_once_with()


@pytest.mark.parametrize(
    "body",
    [
        b"malformed private body",
        b"\xff",
        b"[]",
        b'{"response":12,"done":true}',
        b'{"response":" ","done":true}',
        b'{"response":"partial","done":false}',
        b'{"response":"partial","done":true,"done_reason":"length"}',
        b'{"response":"partial","done":true,"error":"private provider detail"}',
    ],
)
def test_invalid_output_is_distinct_from_provider_unavailability(
    config, connection, body
):
    set_response(connection, body)

    with pytest.raises(InvalidGenerationResponse, match=r"^Local generation"):
        OllamaGenerator(config).generate("private question")

    connection.close.assert_called_once_with()


def test_response_read_is_bounded(config, connection):
    response = set_response(connection, b"x" * (2 * 1024 * 1024))

    with pytest.raises(InvalidGenerationResponse, match="too large"):
        OllamaGenerator(config).generate("Question?")

    response.read.assert_called_once_with(1024 * 1024 + 1)


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1:11443",
        "http://remote.example:11443",
        "http://127.0.0.1",
        "http://127.0.0.1:0",
        "http://user@127.0.0.1:11443",
        "http://127.0.0.1:11443/api",
        "http://127.0.0.1:11443?query=1",
    ],
)
def test_rejects_urls_outside_local_endpoint_contract(url):
    with pytest.raises(ValueError, match="loopback HTTP"):
        OllamaGenerator(OllamaConfig(base_url=url, model="test-model:fixture"))


@pytest.mark.parametrize(
    "overrides",
    [
        {"model": " "},
        {"max_output_tokens": 0},
        {"context_tokens": 256},
        {"temperature": -1},
        {"temperature": float("nan")},
        {"timeout_seconds": 0},
        {"timeout_seconds": float("inf")},
    ],
)
def test_rejects_invalid_configuration(overrides):
    options = {"base_url": "http://127.0.0.1:11443", "model": "test-model:fixture"}
    options.update(overrides)

    with pytest.raises(ValueError):
        OllamaConfig(**options)
