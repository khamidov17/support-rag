from __future__ import annotations

import time
from collections.abc import Iterator

from google import genai
from google.genai import types

from .base import LLMResult, Messages, StreamUsage


class GeminiLLM:
    provider = "gemini"

    def __init__(self, model: str = "gemini-2.5-flash", api_key: str | None = None):
        self.model = model
        self._client = genai.Client(api_key=api_key or None)

    @staticmethod
    def _contents(messages: Messages) -> list[types.Content]:
        return [
            types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[types.Part(text=m["content"])],
            )
            for m in messages
        ]

    def _cfg(self, system: str, max_tokens: int, temperature: float) -> types.GenerateContentConfig:
        return types.GenerateContentConfig(
            system_instruction=system, max_output_tokens=max_tokens, temperature=temperature
        )

    def complete(
        self, system: str, messages: Messages, max_tokens: int = 1024, temperature: float = 0.0
    ) -> LLMResult:
        t0 = time.perf_counter()
        r = self._client.models.generate_content(
            model=self.model,
            contents=self._contents(messages),
            config=self._cfg(system, max_tokens, temperature),
        )
        u = r.usage_metadata
        return LLMResult(
            text=r.text or "",
            input_tokens=(u.prompt_token_count or 0) if u else 0,
            output_tokens=(u.candidates_token_count or 0) if u else 0,
            model=self.model,
            latency_ms=(time.perf_counter() - t0) * 1000,
        )

    def stream(
        self, system: str, messages: Messages, max_tokens: int = 1024, temperature: float = 0.0
    ) -> Iterator[str | StreamUsage]:
        t0 = time.perf_counter()
        pin = pout = 0
        for ch in self._client.models.generate_content_stream(
            model=self.model,
            contents=self._contents(messages),
            config=self._cfg(system, max_tokens, temperature),
        ):
            if ch.text:
                yield ch.text
            if ch.usage_metadata:
                pin = ch.usage_metadata.prompt_token_count or pin
                pout = ch.usage_metadata.candidates_token_count or pout
        yield StreamUsage(pin, pout, self.model, (time.perf_counter() - t0) * 1000)
