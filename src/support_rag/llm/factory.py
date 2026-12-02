from __future__ import annotations

from ..config import get_settings
from .base import LLM

DEFAULT_MODELS = {
    "anthropic": "claude-haiku-5-5",
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.5-flash",
    "claude_cli": "haiku",
}


def _build(provider: str | None = None, model: str | None = None) -> LLM:
    s = get_settings()
    provider = provider or s.llm_provider
    model = (
        model
        or (s.llm_model if provider == s.llm_provider else None)
        or DEFAULT_MODELS.get(provider, "")
    )
    if provider == "anthropic":
        from .anthropic import AnthropicLLM

        return AnthropicLLM(model, api_key=s.anthropic_api_key)
    if provider == "openai":
        from .openai import OpenAILLM

        return OpenAILLM(model, api_key=s.openai_api_key)
    if provider == "gemini":
        from .gemini import GeminiLLM

        return GeminiLLM(model, api_key=s.gemini_api_key)
    if provider == "claude_cli":
        from .claude_cli import ClaudeCLILLM

        return ClaudeCLILLM(model)
    if provider == "fake":
        from .fake import FakeLLM

        return FakeLLM()
    raise ValueError(f"unknown LLM provider: {provider!r}")


def get_llm(provider: str | None = None, model: str | None = None) -> LLM:
    """Provider LLM wrapped with a concurrency limit and (LLM_CACHE=1) a disk cache."""
    from .wrap import WrappedLLM

    s = get_settings()
    llm = _build(provider, model)
    if llm.provider == "fake":
        return llm
    return WrappedLLM(llm, max_concurrency=s.llm_max_concurrency, cache=s.llm_cache)


def get_judge_llm() -> LLM:
    s = get_settings()
    return get_llm(s.judge_provider, s.judge_model)
