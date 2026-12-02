"""Dev-only provider: shells out to the `claude` CLI (no API key needed).

The prompt goes on stdin; `system` is passed via --system-prompt. Stripped down: default system
prompt replaced, no tools, no MCP, no settings/CLAUDE.md/hooks,
temp cwd. `max_tokens` / `temperature` are not supported by the CLI and are ignored.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import time
from collections.abc import Iterator

from .base import LLMResult, Messages, StreamUsage

_CWD = tempfile.mkdtemp(prefix="support_rag_cli_")  # no project CLAUDE.md is picked up


def _prompt(messages: Messages) -> str:
    if len(messages) == 1:
        return messages[0]["content"]
    return "\n\n".join(f"[{m['role']}]\n{m['content']}" for m in messages)


def _usage(u: dict) -> tuple[int, int]:
    pin = (
        u.get("input_tokens", 0)
        + u.get("cache_creation_input_tokens", 0)
        + u.get("cache_read_input_tokens", 0)
    )
    return pin, u.get("output_tokens", 0)


class ClaudeCLILLM:
    provider = "claude_cli"

    def __init__(self, model: str = "haiku", binary: str = "claude", timeout: float = 300.0):
        self.model = model
        self.binary = binary
        self.timeout = timeout

    def _cmd(self, system: str, fmt: str) -> list[str]:
        cmd = [
            self.binary, "-p", "--model", self.model, "--output-format", fmt,
            "--tools", "", "--no-session-persistence", "--disable-slash-commands",
            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--setting-sources", "",
        ]  # fmt: skip
        # --system-prompt replaces Claude Code's default prompt (~42k -> ~0.8k input tokens).
        # Always pass it, even if empty, so the default prompt never loads.
        if fmt == "stream-json":
            cmd += ["--verbose"]
        cmd += ["--system-prompt", system or "You are a helpful assistant."]
        return cmd

    def complete(
        self, system: str, messages: Messages, max_tokens: int = 1024, temperature: float = 0.0
    ) -> LLMResult:
        t0 = time.perf_counter()
        p = subprocess.run(
            self._cmd(system, "json"),
            input=_prompt(messages),
            capture_output=True,
            text=True,
            timeout=self.timeout,
            cwd=_CWD,
        )
        if p.returncode != 0:
            raise RuntimeError(f"claude CLI failed ({p.returncode}): {p.stderr.strip()[:500]}")
        data = json.loads(p.stdout)
        if data.get("is_error"):
            raise RuntimeError(f"claude CLI error: {data.get('result')}")
        pin, pout = _usage(data.get("usage", {}))
        return LLMResult(
            text=data.get("result", ""),
            input_tokens=pin,
            output_tokens=pout,
            model=self.model,
            latency_ms=(time.perf_counter() - t0) * 1000,
        )

    def stream(
        self, system: str, messages: Messages, max_tokens: int = 1024, temperature: float = 0.0
    ) -> Iterator[str | StreamUsage]:
        t0 = time.perf_counter()
        cmd = self._cmd(system, "stream-json") + ["--include-partial-messages"]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=_CWD,
        )
        assert proc.stdin and proc.stdout
        proc.stdin.write(_prompt(messages))
        proc.stdin.close()
        streamed = False
        final_text = ""
        pin = pout = 0
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("type") == "stream_event":
                d = ev.get("event", {})
                if (
                    d.get("type") == "content_block_delta"
                    and d["delta"].get("type") == "text_delta"
                ):
                    streamed = True
                    yield d["delta"]["text"]
            elif ev.get("type") == "result":
                final_text = ev.get("result", "")
                pin, pout = _usage(ev.get("usage", {}))
        proc.wait()
        if proc.returncode not in (0, None) and not (streamed or final_text):
            raise RuntimeError(
                f"claude CLI failed: {(proc.stderr.read() if proc.stderr else '')[:500]}"
            )
        if not streamed and final_text:  # fallback: no partial events, yield the whole text
            yield final_text
        yield StreamUsage(pin, pout, self.model, (time.perf_counter() - t0) * 1000)
