from __future__ import annotations

import time
from collections.abc import Iterator

import anthropic

from .base import LLMResult, Messages, StreamUsage


class AnthropicLLM:
    provider = "anthropic"

    def __init__(self, model: str = "claude-haiku-5-5", api_key: str | None = None):
        self.model = model
        self._client = anthropic.Anthropic(api_key=api_key or None)

    def complete(
        self, system: str, messages: Messages, max_tokens: int = 1024, temperature: float = 0.0
    ) -> LLMResult:
        t0 = time.perf_counter()
        r = self._client.messages.create(
            model=self.model,
            system=system,
            messages=messages,  # type: ignore[arg-type]
            max_tokens=max_tokens,
            temperature=temperature,
        )
        text = "".join(b.text for b in r.content if b.type == "text")
        return LLMResult(
            text=text,
            input_tokens=r.usage.input_tokens,
            output_tokens=r.usage.output_tokens,
            model=self.model,
            latency_ms=(time.perf_counter() - t0) * 1000,
        )

    def stream(
        self, system: str, messages: Messages, max_tokens: int = 1024, temperature: float = 0.0
    ) -> Iterator[str | StreamUsage]:
        t0 = time.perf_counter()
        with self._client.messages.stream(
            model=self.model,
            system=system,
            messages=messages,  # type: ignore[arg-type]
            max_tokens=max_tokens,
            temperature=temperature,
        ) as s:
            yield from s.text_stream
            u = s.get_final_message().usage
        yield StreamUsage(
            u.input_tokens, u.output_tokens, self.model, (time.perf_counter() - t0) * 1000
        )
