"""All configuration, read from environment / .env."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# USD per 1M tokens: (input, output). Used to compute cost per answer.
# claude_cli / unknown models cost 0 here (CLI reports its own cost, not used for the price table).
MODEL_PRICES: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (1.00, 5.00),
    "claude-sonnet-5-5": (3.00, 15.00),
    "haiku": (1.00, 5.00),
    "sonnet": (3.00, 15.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-pro": (1.25, 10.00),
}


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    pin, pout = MODEL_PRICES.get(model, (0.0, 0.0))
    return (input_tokens * pin + output_tokens * pout) / 1_000_000


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    database_url: str = "postgresql://support:support@localhost:5432/support_rag"
    redis_url: str = "redis://localhost:6379"

    llm_provider: str = "claude_cli"  # anthropic | openai | gemini | claude_cli
    llm_model: str = "haiku"
    judge_provider: str = "claude_cli"
    judge_model: str = "sonnet"

    anthropic_api_key: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""

    llm_cache: bool = False  # LLM_CACHE=1: disk cache in .cache/llm/
    llm_max_concurrency: int = 8

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    rerank_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    rerank_max_chars: int = 1200  # ~256 tokens: cross-encoder cost grows with passage length
    rerank_threads: int | None = None  # None = onnxruntime default (all cores)
    embedding_dim: int = 384

    chunk_strategy: str = "fixed"  # fixed | recursive | semantic; best measured nDCG@10
    rerank: bool = False  # cross-encoder rerank lowered nDCG@10 in every config (see README)
    abstain_threshold: float = -3.0  # on the raw cross-encoder logit; provisional, tuned by evals
    # Pre-LLM floor on the best vector cosine similarity (used when rerank is off). Tuned with
    # `python -m evals.tune --vector fixed`: vector similarity alone separates answerable from
    # unanswerable poorly (best F1 0.27 at 0.64 for 1 lost answer), so this is only a safe floor:
    # 0.60 = precision 1.0, zero answerable loss. The INSUFFICIENT_CONTEXT sentinel does the rest.
    min_vector_similarity: float = 0.60
    top_k: int = 8
    candidates: int = 20

    model_prices: dict[str, tuple[float, float]] = Field(default_factory=lambda: dict(MODEL_PRICES))

    def cost_usd(self, model: str, input_tokens: int, output_tokens: int) -> float:
        pin, pout = self.model_prices.get(model, (0.0, 0.0))
        return (input_tokens * pin + output_tokens * pout) / 1_000_000


@lru_cache
def get_settings() -> Settings:
    return Settings()
