"""Concurrency limit + on-disk cache shared by all providers."""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Iterator
from pathlib import Path

from .base import LLM, LLMResult, Messages, StreamUsage

CACHE_DIR = Path(".cache/llm")
_sems: dict[int, threading.BoundedSemaphore] = {}
_lock = threading.Lock()


def _sem(n: int) -> threading.BoundedSemaphore:
    with _lock:
        return _sems.setdefault(n, threading.BoundedSemaphore(n))


def cache_key(
    provider: str, model: str, system: str, messages: Messages, temperature: float
) -> str:
    blob = json.dumps([provider, model, system, messages, temperature], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


class WrappedLLM:
    def __init__(self, inner: LLM, max_concurrency: int = 8, cache: bool = False):
        self.inner = inner
        self.provider = inner.provider
        self.model = inner.model
        self._sem = _sem(max_concurrency)
        self._cache = cache

    def _path(self, system: str, messages: Messages, temperature: float) -> Path:
        return (
            CACHE_DIR
            / f"{cache_key(self.provider, self.model, system, messages, temperature)}.json"
        )

    def complete(
        self, system: str, messages: Messages, max_tokens: int = 1024, temperature: float = 0.0
    ) -> LLMResult:
        path = self._path(system, messages, temperature)
        if self._cache and path.exists():
            try:
                return LLMResult(**json.loads(path.read_text()))
            except (OSError, ValueError, TypeError):
                pass
        with self._sem:
            r = self.inner.complete(system, messages, max_tokens, temperature)
        if self._cache:
            try:
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(r.__dict__))
            except OSError:
                pass
        return r

    def stream(
        self, system: str, messages: Messages, max_tokens: int = 1024, temperature: float = 0.0
    ) -> Iterator[str | StreamUsage]:
        path = self._path(system, messages, temperature)
        if self._cache and path.exists():
            try:
                r = LLMResult(**json.loads(path.read_text()))
                yield r.text
                yield StreamUsage(r.input_tokens, r.output_tokens, r.model, 0.0)
                return
            except (OSError, ValueError, TypeError):
                pass
        parts: list[str] = []
        usage = StreamUsage()
        with self._sem:
            for item in self.inner.stream(system, messages, max_tokens, temperature):
                if isinstance(item, StreamUsage):
                    usage = item
                else:
                    parts.append(item)
                    yield item
        if self._cache:
            try:
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    json.dumps(
                        LLMResult(
                            "".join(parts),
                            usage.input_tokens,
                            usage.output_tokens,
                            usage.model,
                            usage.latency_ms,
                        ).__dict__
                    )
                )
            except OSError:
                pass
        yield usage
