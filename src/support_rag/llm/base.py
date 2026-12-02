"""LLM provider interface."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

# messages: [{"role": "user"|"assistant", "content": str}, ...]
Messages = list[dict[str, str]]


@dataclass
class LLMResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    latency_ms: float = 0.0


@dataclass
class StreamUsage:
    """Final item yielded by LLM.stream(): all earlier items are `str` text deltas."""

    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    latency_ms: float = 0.0


@runtime_checkable
class LLM(Protocol):
    provider: str
    model: str

    def complete(
        self,
        system: str,
        messages: Messages,
        max_tokens: int = 1024,
        temperature: float = 0.0,
    ) -> LLMResult: ...

    def stream(
        self,
        system: str,
        messages: Messages,
        max_tokens: int = 1024,
        temperature: float = 0.0,
    ) -> Iterator[str | StreamUsage]:
        """Yield text deltas (str); the last item is a StreamUsage."""
        ...
