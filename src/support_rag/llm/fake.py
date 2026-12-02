"""Deterministic LLM for tests."""

from __future__ import annotations

from collections.abc import Callable, Iterator

from .base import LLMResult, Messages, StreamUsage


class FakeLLM:
    provider = "fake"

    def __init__(
        self,
        response: str | Callable[[str, Messages], str] = "fake answer",
        model: str = "fake",
    ):
        self.model = model
        self._response = response
        self.calls: list[dict] = []

    def _text(self, system: str, messages: Messages) -> str:
        self.calls.append({"system": system, "messages": messages})
        r = self._response
        return r(system, messages) if callable(r) else r

    @staticmethod
    def _tokens(*texts: str) -> int:
        return sum(len(t.split()) for t in texts)

    def complete(
        self, system: str, messages: Messages, max_tokens: int = 1024, temperature: float = 0.0
    ) -> LLMResult:
        text = self._text(system, messages)
        pin = self._tokens(system, *(m["content"] for m in messages))
        return LLMResult(text, pin, self._tokens(text), self.model, 1.0)

    def stream(
        self, system: str, messages: Messages, max_tokens: int = 1024, temperature: float = 0.0
    ) -> Iterator[str | StreamUsage]:
        text = self._text(system, messages)
        words = text.split(" ")
        for i, w in enumerate(words):
            yield w if i == 0 else " " + w
        pin = self._tokens(system, *(m["content"] for m in messages))
        yield StreamUsage(pin, self._tokens(text), self.model, 1.0)
