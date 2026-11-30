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

Pre-built rewrites (scripts/build_llm_cache.py): rewrites for the presets and top
cohorts are generated once, read by a person, and committed to
artifacts/llm/rewrites.json. The service loads them at startup (`load_prebuilt`),
so those answers are instant, free and survive a restart. Only entries marked
"reviewed": true are served, and each is re-checked by the guardrail. If the model
is retrained and the template changes, its hash no longer matches and the live
call is used instead.

Config (environment variables):
    LLM_ENABLED   "true" / "1" to turn it on (default off)
    LLM_MODEL     default "claude-opus-5-5"
    LLM_TIMEOUT   seconds, default 3
    ANTHROPIC_API_KEY (or LLM_API_KEY as an alias)
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
from collections import Counter, OrderedDict
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from pathlib import Path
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
        self.prebuilt: dict[str, str] = {}          # template sha256 -> reviewed rewrite
        self.prebuilt_file: str | None = None
        self.last_error: str | None = None           # message of the last API error (never the key)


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


def template_key(template: str) -> str:
    """Stable key for a template paragraph (pre-built file and cache)."""
    return hashlib.sha256(template.encode("utf-8")).hexdigest()


def generate(template: str, product: str, client=None, timeout: float | None = None) -> tuple[str | None, str]:
    """One live rewrite, no cache. Returns (text, "ok") or (None, reason)."""
    client = client or _get_client()
    if client is None:
        return None, _state.client_error or "no_client"
    limit = timeout_s() if timeout is None else timeout
    _state.stats["calls"] += 1
    future = _state.pool.submit(_call, client, template)
    try:
        text = future.result(timeout=limit)          # hard deadline, whatever the HTTP layer does
    except FutureTimeout:
        log.info("LLM rewrite timed out after %.1fs; using the template", limit)
        return None, "timeout"
    except Exception as exc:  # noqa: BLE001 - API, network or auth error → template
        _state.last_error = str(getattr(exc, "message", None) or exc)[:300]
        log.info("LLM rewrite failed (%s: %s); using the template", type(exc).__name__, _state.last_error)
        return None, f"error:{type(exc).__name__}"
    if text is None:
        return None, "stopped"                       # refusal / cut-off, counted in _call
    reason = check(template, text, product)
    if reason:
        log.info("LLM rewrite rejected (%s); using the template", reason)
        return None, f"rejected:{reason}"
    return text, "ok"


def rewrite(template: str, product: str, client=None) -> str | None:
    """Rephrased text, or None → the caller keeps the template."""
    if not is_enabled():
        return None
    key = template_key(template)
    if key in _state.prebuilt:                       # reviewed, committed rewrite: no call
        _state.stats["prebuilt_hit"] += 1
        return _state.prebuilt[key]
    with _state.lock:
        if template in _state.cache:
            _state.stats["cache_hit"] += 1
            _state.cache.move_to_end(template)
            return _state.cache[template]

    text, reason = generate(template, product, client=client)
    if text is None:
        if reason != "stopped":
            _state.stats[reason] += 1
        return None
    _state.stats["used"] += 1
    with _state.lock:
        _state.cache[template] = text
        while len(_state.cache) > CACHE_SIZE:
            _state.cache.popitem(last=False)
    return text


def load_prebuilt(path: str | Path) -> int:
    """Load reviewed rewrites from scripts/build_llm_cache.py. Returns how many are served.

    Skips entries that are not reviewed, whose hash doesn't match their template,
    or that fail the guardrail (e.g. after a hand edit). A missing file is fine.
    """
    path = Path(path)
    _state.prebuilt, _state.prebuilt_file = {}, None
    if not path.exists():
        return 0
    try:
        entries = json.loads(path.read_text(encoding="utf-8")).get("entries", [])
    except (OSError, ValueError, AttributeError) as exc:
        log.warning("could not read %s (%s); no pre-built rewrites", path, exc)
        return 0
    skipped = Counter()
    for e in entries:
        template, text, product = e.get("template", ""), e.get("text", ""), e.get("suggested_product", "")
        if not e.get("reviewed"):
            skipped["not_reviewed"] += 1
        elif e.get("template_sha256") != template_key(template):
            skipped["hash_mismatch"] += 1
        elif check(template, text, product):
            skipped["guardrail"] += 1
        else:
            _state.prebuilt[template_key(template)] = text.strip()
    _state.prebuilt_file = str(path)
    if skipped:
        log.info("pre-built rewrites: %d loaded, skipped %s", len(_state.prebuilt), dict(skipped))
    return len(_state.prebuilt)


def status() -> dict[str, Any]:
    """For /health: is the layer on, which model, and what happened so far."""
    return {"enabled": is_enabled(), "model": model_name(), "timeout_s": timeout_s(),
            "prebuilt": len(_state.prebuilt), "stats": dict(_state.stats)}


def reset() -> None:
    """Forget the client, cache, pre-built rewrites and counters (tests, or after changing env vars)."""
    global _state
    _state = _State()
