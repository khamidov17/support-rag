from __future__ import annotations

import time
from collections.abc import Iterator

import openai as _openai

from .base import LLMResult, Messages, StreamUsage


class OpenAILLM:
    provider = "openai"

    def __init__(self, model: str = "gpt-4o-mini", api_key: str | None = None):
        self.model = model
        self._client = _openai.OpenAI(api_key=api_key or None)

    def _msgs(self, system: str, messages: Messages) -> list:
        return [{"role": "system", "content": system}, *messages]

    def complete(
        self, system: str, messages: Messages, max_tokens: int = 1024, temperature: float = 0.0
    ) -> LLMResult:
        t0 = time.perf_counter()
        r = self._client.chat.completions.create(
            model=self.model,
            messages=self._msgs(system, messages),
            max_completion_tokens=max_tokens,
            temperature=temperature,
        )
        u = r.usage
        return LLMResult(
            text=r.choices[0].message.content or "",
            input_tokens=u.prompt_tokens if u else 0,
            output_tokens=u.completion_tokens if u else 0,
            model=self.model,
            latency_ms=(time.perf_counter() - t0) * 1000,
        )

    def stream(
        self, system: str, messages: Messages, max_tokens: int = 1024, temperature: float = 0.0
    ) -> Iterator[str | StreamUsage]:
        t0 = time.perf_counter()
        it = self._client.chat.completions.create(
            model=self.model,
            messages=self._msgs(system, messages),
            max_completion_tokens=max_tokens,
            temperature=temperature,
            stream=True,
            stream_options={"include_usage": True},
        )
        pin = pout = 0
        for ev in it:
            if ev.choices and ev.choices[0].delta.content:
                yield ev.choices[0].delta.content
            if ev.usage:
                pin, pout = ev.usage.prompt_tokens, ev.usage.completion_tokens
        yield StreamUsage(pin, pout, self.model, (time.perf_counter() - t0) * 1000)
