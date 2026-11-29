"""Step 17: optional LLM rewrite of the template explanation (Claude).

The template text from explain.py is always built first. When LLM_ENABLED is on,
`rewrite()` asks Claude to rephrase it in plain language. The demo never depends
on it: any problem returns None and the caller keeps the template
(`source: "template"`).

Fallback to the template when:
- LLM_ENABLED is off, or the anthropic SDK / credentials are missing
- no reply within LLM_TIMEOUT seconds (default 3; hard wall-clock deadline)
- API error, refusal, or a cut-off reply
- the rewrite fails the guardrail (`check()`): it must keep the score and the
  product exactly, and must not use banned words ("probability", "%",
  "because", gender words, …)

Only the template paragraph is sent: no gender, no IDs, no raw profile.

Config (environment variables):
    LLM_ENABLED   "true" / "1" to turn it on (default off)
    LLM_MODEL     default "claude-opus-5-5"
    LLM_TIMEOUT   seconds, default 3
    ANTHROPIC_API_KEY (or LLM_API_KEY as an alias)
"""

from __future__ import annotations

import logging
import os
import re
import threading
from collections import Counter, OrderedDict
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from typing import Any

log = logging.getLogger("greenlend.llm")

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_TIMEOUT = 3.0
MAX_TOKENS = 2048          # Opus 5.5 always thinks; leave room for it plus ~80 words
CACHE_SIZE = 512
FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM_PROMPT = """You rewrite short explanations of an "inclusion score" for Amina, a loan officer at an East African bank who plans outreach to people without a bank account.

Rewrite the draft into one plain, friendly paragraph of at most 80 words.

Rules:
- Use only the facts in the draft. Do not add reasons, numbers or advice that are not in it, and do not drop the barriers.
- Keep the score exactly as written in the draft (for example "89/100") and keep the suggested product name exactly as written.
- The score is a ranking score, not a probability. Never write "probability", "chance", "percent", "%", "likely to repay" or "because".
- Describe the signals as things that raise or lower the score, not as causes of having an account.
- Do not mention gender.
- Reply with the paragraph only: no title, no list, no quotes."""

BANNED = re.compile(r"probab|chance|percent|%|because|guarantee|creditworth|repay|gender|\bfemale|\bmale\b|\bwom[ae]n\b",
                    re.IGNORECASE)
SCORE_RE = re.compile(r"\d+(?:\.\d)?/100")


# --- configuration ------------------------------------------------------------------

def is_enabled() -> bool:
    return os.environ.get("LLM_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"}


def model_name() -> str:
    return os.environ.get("LLM_MODEL", DEFAULT_MODEL)


def timeout_s() -> float:
    try:
        return float(os.environ.get("LLM_TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        return DEFAULT_TIMEOUT


# --- guardrail -------------------------------------------------------------------------

def check(template: str, rewritten: str | None, product: str) -> str | None:
    """Reason the rewrite is rejected, or None if it may be shown."""
    if not rewritten or not rewritten.strip():
        return "empty"
    text = rewritten.strip()
    if len(text) > 700:
        return "too_long"
    m = SCORE_RE.search(template)
    if m and m.group(0) not in text:
        return "score_changed"
    if product not in text:
        return "product_changed"
    if BANNED.search(text):
        return "banned_words"
    return None


# --- client + call ---------------------------------------------------------------------

class _State:
    def __init__(self) -> None:
        self.client: Any = None
        self.client_error: str | None = None
        self.cache: OrderedDict[str, str] = OrderedDict()
        self.stats: Counter = Counter()
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="llm")


_state = _State()


def _get_client():
    """Lazily build the Anthropic client; None (with a reason) if it can't be built."""
    if _state.client is not None or _state.client_error is not None:
        return _state.client
    try:
        import anthropic
    except ImportError:
        _state.client_error = "sdk_missing"
        return None
    try:
        key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("LLM_API_KEY")
        kwargs = {"api_key": key} if key else {}
        # max_retries=0: a retry can't fit in the 3 s budget; the template is the fallback.
        _state.client = anthropic.Anthropic(timeout=timeout_s(), max_retries=0, **kwargs)
    except Exception as exc:  # noqa: BLE001 - any setup problem means "use the template"
        _state.client_error = f"client_error:{type(exc).__name__}"
        return None
    return _state.client


def _call(client, template: str) -> str | None:
    """One Messages API call. Returns the reply text, or None on refusal / cut-off."""
    response = client.beta.messages.create(
        model=model_name(),
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": f"Draft:\n{template}"}],
        output_config={"effort": "low"},          # short rewrite: low effort keeps it fast
        betas=[FALLBACK_BETA],
        fallbacks="default",                       # server-side fallback model if Opus declines
    )
    if response.stop_reason != "end_turn":         # refusal, max_tokens, … → template
        _state.stats[f"stop_{response.stop_reason}"] += 1
        return None
    return "".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()


def rewrite(template: str, product: str, client=None) -> str | None:
    """Rephrased text, or None → the caller keeps the template."""
    if not is_enabled():
        return None
    with _state.lock:
        if template in _state.cache:
            _state.stats["cache_hit"] += 1
            _state.cache.move_to_end(template)
            return _state.cache[template]
    client = client or _get_client()
    if client is None:
        _state.stats[_state.client_error or "no_client"] += 1
        return None

    _state.stats["calls"] += 1
    future = _state.pool.submit(_call, client, template)
    try:
        text = future.result(timeout=timeout_s())   # hard deadline, whatever the HTTP layer does
    except FutureTimeout:
        _state.stats["timeout"] += 1
        log.info("LLM rewrite timed out after %.1fs; using the template", timeout_s())
        return None
    except Exception as exc:  # noqa: BLE001 - API, network or auth error → template
        _state.stats[f"error:{type(exc).__name__}"] += 1
        log.info("LLM rewrite failed (%s); using the template", type(exc).__name__)
        return None

    reason = check(template, text, product)
    if reason:
        _state.stats[f"rejected:{reason}"] += 1
        log.info("LLM rewrite rejected (%s); using the template", reason)
        return None
    _state.stats["used"] += 1
    with _state.lock:
        _state.cache[template] = text
        while len(_state.cache) > CACHE_SIZE:
            _state.cache.popitem(last=False)
    return text


def status() -> dict[str, Any]:
    """For /health: is the layer on, which model, and what happened so far."""
    return {"enabled": is_enabled(), "model": model_name(), "timeout_s": timeout_s(),
            "stats": dict(_state.stats)}


def reset() -> None:
    """Forget the client, cache and counters (tests, or after changing env vars)."""
    global _state
    _state = _State()
