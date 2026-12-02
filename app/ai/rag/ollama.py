"""Synchronous adapter for a local Ollama server."""

import json
import math
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit

from app.ai.rag.generation import GenerationUnavailable, InvalidGenerationResponse

_MAX_RESPONSE_BYTES = 1024 * 1024


@dataclass(frozen=True, slots=True)
class OllamaConfig:
    base_url: str
    model: str
    context_tokens: int = 4096
    max_output_tokens: int = 256
    temperature: float = 0.0
    timeout_seconds: float = 60.0

    def __post_init__(self) -> None:
        if not self.model.strip():
            raise ValueError("Ollama model must be set.")
        if not 0 < self.max_output_tokens < self.context_tokens:
            raise ValueError(
                "Output tokens must be positive and below the context limit."
            )
        if not math.isfinite(self.temperature) or self.temperature < 0:
            raise ValueError("Temperature must be finite and nonnegative.")
        if not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0:
            raise ValueError("Timeout must be finite and positive.")


class OllamaGenerator:
    def __init__(self, config: OllamaConfig) -> None:
        endpoint = urlsplit(config.base_url)
        host, port = endpoint.hostname, endpoint.port
        if (
            endpoint.scheme != "http"
            or host not in {"localhost", "127.0.0.1", "::1"}
            or port is None
            or port == 0
            or endpoint.username is not None
            or endpoint.path not in {"", "/"}
            or endpoint.query
            or endpoint.fragment
        ):
            raise ValueError(
                "Ollama requires a loopback HTTP URL with an explicit port."
            )
        self._host = host
        self._port = port
        self._config = config

    def generate(self, prompt: str, *, system_prompt: str | None = None) -> str:
        config = self._config
        payload = {
            "model": config.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "num_ctx": config.context_tokens,
                "num_predict": config.max_output_tokens,
                "temperature": config.temperature,
            },
        }
        if system_prompt is not None:
            payload["system"] = system_prompt

        connection = HTTPConnection(
            self._host, self._port, timeout=config.timeout_seconds
        )
        try:
            connection.request(
                "POST",
                "/api/generate",
                body=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
            )
            response = connection.getresponse()
            if response.status != 200:
                raise GenerationUnavailable("Local generation is unavailable.")
            body = response.read(_MAX_RESPONSE_BYTES + 1)
        except (OSError, HTTPException):
            raise GenerationUnavailable("Local generation is unavailable.") from None
        finally:
            connection.close()

        if len(body) > _MAX_RESPONSE_BYTES:
            raise InvalidGenerationResponse("Local generation response is too large.")
        try:
            result = json.loads(body.decode("utf-8"))
        except (ValueError, RecursionError):
            raise InvalidGenerationResponse(
                "Local generation returned invalid JSON."
            ) from None

        text = result.get("response") if isinstance(result, dict) else None
        if (
            not isinstance(text, str)
            or not text.strip()
            or result.get("done") is not True
            or result.get("error")
            or result.get("done_reason") == "length"
        ):
            raise InvalidGenerationResponse(
                "Local generation returned no complete text."
            )
        return text.strip()
