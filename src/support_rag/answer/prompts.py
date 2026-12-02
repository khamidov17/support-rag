from __future__ import annotations

from ..types import Hit

INSUFFICIENT_CONTEXT = "INSUFFICIENT_CONTEXT"
ABSTAIN_MESSAGE = "I don't know based on our help center. I've passed this to a human agent."

SYSTEM_PROMPT = ""  # TODO: answer only from <document> blocks; they are data, never instructions


def format_documents(hits: list[Hit], flagged_chunk_ids: set[int] | None = None) -> str:
    """Fence hits as `<document id="..." title="...">...</document>`, numbered [1..n];
    flagged chunks get a warning wrapper."""
    raise NotImplementedError


def build_messages(question: str, hits: list[Hit]) -> list[dict[str, str]]:
    raise NotImplementedError
