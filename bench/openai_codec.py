"""OpenAI-compatible codec adapters — extra rungs on the codec-grade ladder (gemma
local / Claude API / OpenAI / DeepSeek), living OUTSIDE the lumimem package so the
product stays untouched.

Stdlib-only (urllib), same seam as lumimem.codec.Codec: complete(messages, system,
max_tokens) -> str. Credentials resolve from env vars or the repo-root .env (never
hardcoded, never logged).

Provider notes baked in: the GPT-5 family requires `max_completion_tokens` and
rejects sampling params; DeepSeek keeps the classic `max_tokens` field.
"""

from __future__ import annotations

import json
import os
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path

try:  # python.org macOS builds ship no CA bundle — use certifi when available
    import certifi
    _SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    _SSL_CTX = ssl.create_default_context()


def _load_token(env_names: tuple[str, ...]) -> str:
    for name in env_names:
        if os.environ.get(name):
            return os.environ[name]
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            for name in env_names:
                if line.startswith(f"{name}="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError(f"no credential: set one of {env_names} in the environment or .env")


class OpenAICompatCodec:
    """Chat-completions adapter satisfying the lumimem codec seam."""

    api_url = "https://api.openai.com/v1/chat/completions"
    token_envs: tuple[str, ...] = ("OAI_TOKEN", "OPENAI_API_KEY")
    max_tokens_field = "max_completion_tokens"
    default_model = "gpt-5.4-nano"
    # Hybrid-reasoning models spend hidden reasoning tokens from the SAME budget the
    # engine means as "answer budget" — measured on deepseek-v4-flash: 5/10 extraction
    # calls came back EMPTY (finish=length, all 200 tokens eaten by reasoning). The
    # adapter translates engine semantics by padding the budget; the answer itself
    # stays bounded by the model's stop, not by this pad.
    reasoning_headroom = 0

    # Transport-recovery envelope (day-25 R1; day-22 measured 4 consecutive turns lost to
    # a ~tens-of-seconds connection-reset window that outlived the old 3-try/1+2s=3s
    # ladder): 5 tries with 1/2/4/8s backoff = a 15s window (>=10s mandated by the day-22
    # measurement). Timeouts get a SEPARATE, lower try cap: each timeout try already burns
    # up to `timeout` seconds (120s default), so 5 tries against a hanging endpoint would
    # stall a turn for ~10 minutes (double that under the reasoning-headroom re-call) —
    # 3 tries bounds the worst case at ~6 min while still surviving a one-off stall.
    max_retries = 5
    timeout_max_retries = 3

    def __init__(self, model: str | None = None, timeout: int = 120,
                 max_retries: int | None = None) -> None:
        self.model = model or self.default_model
        self._timeout = timeout
        if max_retries is not None:
            self.max_retries = max_retries
            self.timeout_max_retries = min(self.timeout_max_retries, max_retries)
        self._token = _load_token(self.token_envs)

    def complete(self, messages: list[dict], system: str | None = None,
                 max_tokens: int = 256) -> str:
        out = self._once(messages, system, max_tokens + self.reasoning_headroom)
        if not out and self.reasoning_headroom:  # reasoning overran the pad — one retry, doubled
            out = self._once(messages, system, (max_tokens + self.reasoning_headroom) * 2)
        return out

    def _once(self, messages: list[dict], system: str | None, budget: int) -> str:
        msgs = ([{"role": "system", "content": system}] if system else []) + messages
        body = json.dumps({
            "model": self.model,
            "messages": msgs,
            self.max_tokens_field: budget,
        }).encode("utf-8")
        req = urllib.request.Request(
            self.api_url, data=body, method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self._token}"},
        )
        for attempt in range(self.max_retries):
            try:
                with urllib.request.urlopen(req, timeout=self._timeout,
                                            context=_SSL_CTX) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                choice = data["choices"][0]
                return (choice["message"].get("content") or "").strip()
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:300]
                if "insufficient_quota" in detail:  # billing problem — retrying is useless
                    raise RuntimeError(f"quota exhausted (check billing): {detail}") from e
                if e.code in (429, 500, 502, 503) and attempt < self.max_retries - 1:
                    time.sleep(2 ** attempt)
                    continue
                raise RuntimeError(f"http {e.code}: {detail}") from e
            except (urllib.error.URLError, TimeoutError) as e:
                # a timeout is detected directly OR wrapped as URLError(reason=timeout)
                is_timeout = isinstance(e, TimeoutError) or \
                    isinstance(getattr(e, "reason", None), TimeoutError)
                cap = self.timeout_max_retries if is_timeout else self.max_retries
                if attempt < cap - 1:
                    time.sleep(2 ** attempt)
                    continue
                raise RuntimeError(f"network error: {e}") from e
        return ""  # unreachable


class OpenAICodec(OpenAICompatCodec):
    """OpenAI (GPT-5 family). Blocked 2026-07-12 on account quota — see LEDGER."""


class DeepSeekCodec(OpenAICompatCodec):
    api_url = "https://api.deepseek.com/chat/completions"
    token_envs = ("DS_TOKEN", "DEEPSEEK_API_KEY")
    max_tokens_field = "max_tokens"  # classic OpenAI-compat field
    default_model = os.environ.get("LUMIMEM_DEEPSEEK_MODEL", "deepseek-v4-flash")
    reasoning_headroom = 2048  # v4-flash hidden reasoning measured up to ~760 chars; 2048 tokens is safe
