"""Text generation boundary for RAG services."""

from typing import Protocol


class GenerationError(RuntimeError):
    """A sanitized failure from the generation provider."""


class GenerationUnavailable(GenerationError):
    """The provider or configured model could not complete the request."""


class InvalidGenerationResponse(GenerationError):
    """The provider returned no usable completed text."""


class GenerationProvider(Protocol):
    def generate(self, prompt: str, *, system_prompt: str | None = None) -> str:
        """Generate completed text from a prompt already bounded by the caller."""
        ...
