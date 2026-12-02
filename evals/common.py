"""Small shared helpers (no LLM, no DB)."""

from __future__ import annotations

import re
import subprocess

import numpy as np


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    return float(np.percentile(np.asarray(values, dtype=float), p))


def latency_stats(values: list[float]) -> dict[str, float]:
    return {"p50": round(percentile(values, 50), 2), "p95": round(percentile(values, 95), 2)}


def mean(values: list[float]) -> float:
    return float(sum(values) / len(values)) if values else 0.0


def norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def git_sha() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except Exception:
        return "unknown"
