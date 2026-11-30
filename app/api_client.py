"""API first, in-process fallback (BUILD_STEPS Step 10, PLAN §3.3 rule 8).

`call()` always tries the FastAPI service first. If it is asleep or broken, that one
request is served by `greenlend.service` in this process, and the API is marked down
for RETRY_AFTER seconds while a background thread waits for it to wake. As soon as
`/health` answers, the API is used again: local mode is a short detour, not the rest
of the session. The UI never waits on a Render cold start and never fails silently.

The API's state is shared by every session on this server (it is one API), so one
user's wake-up ping brings the API back for everyone.

Input is validated with the same Pydantic `ProfileIn` as the API, so local mode
rejects bad input exactly like the API does.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import requests
import streamlit as st

# Let `import greenlend` work on Streamlit Cloud without `pip install -e .`
_SRC = str(Path(__file__).resolve().parents[1] / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

CONNECT_TIMEOUT = 3  # seconds
READ_TIMEOUT = 8
RETRY_AFTER = 30  # seconds in local mode before the API is tried again
WAKE_TIMEOUT = 90  # how long the background thread waits for a cold start
MODE_API = "api"
MODE_LOCAL = "local"

# method -> (HTTP verb, path)
ROUTES: dict[str, tuple[str, str]] = {
    "health": ("GET", "/health"),
    "score": ("POST", "/score"),
    "explain": ("POST", "/explain"),
    "cohorts": ("GET", "/cohorts"),
    "presets": ("GET", "/presets"),
    "decisions": ("POST", "/decisions"),
    "decision_history": ("GET", "/decisions"),
}


class InputError(ValueError):
    """The user's input was rejected (the API's 422, or local validation)."""


@dataclass
class ApiStatus:
    """Shared health of one API URL. `down_until` = 0 means "try the API"."""

    url: str
    down_until: float = 0.0
    last_error: str = ""
    waking: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock)

    def is_up(self) -> bool:
        return time.time() >= self.down_until

    def mark_up(self) -> None:
        with self.lock:
            self.down_until = 0.0
            self.last_error = ""

    def mark_down(self, error: str) -> None:
        with self.lock:
            self.down_until = time.time() + RETRY_AFTER
            self.last_error = error
        self.wake()

    def wake(self) -> None:
        """Ping /health in a thread until it answers; then the API is used again."""
        with self.lock:
            if self.waking:
                return
            self.waking = True

        def _ping() -> None:
            try:
                r = requests.get(f"{self.url}/health", timeout=(CONNECT_TIMEOUT, WAKE_TIMEOUT))
                if r.ok:
                    self.mark_up()
            except requests.RequestException:
                pass
            finally:
                with self.lock:
                    self.waking = False

        threading.Thread(target=_ping, daemon=True).start()


def api_url() -> str:
    """API_URL from the environment or Streamlit secrets; empty means local mode only."""
    url = os.environ.get("API_URL", "")
    if not url:
        try:
            url = str(st.secrets.get("API_URL", ""))
        except Exception:  # no secrets file: normal on a laptop
            url = ""
    return url.rstrip("/")


@st.cache_resource
def _status_for(url: str) -> ApiStatus:
    return ApiStatus(url)


def status() -> ApiStatus | None:
    """The shared status for the configured API, or None when no API_URL is set."""
    url = api_url()
    return _status_for(url) if url else None


def wake_api_in_background() -> None:
    """Called on every page load: start waking a sleeping Render service. Never waits."""
    s = status()
    if s and not st.session_state.get("wake_sent"):
        st.session_state["wake_sent"] = True
        s.wake()


def retry_api() -> None:
    """The "Retry API" button: try the API on the next request."""
    s = status()
    if s:
        s.mark_up()


def current_mode() -> str:
    """What the next request will try: "api" or "local"."""
    s = status()
    return MODE_API if s and s.is_up() else MODE_LOCAL


def validated_profile(profile: dict[str, Any], model: str = "africa") -> dict[str, Any]:
    """Check a profile with the API's own `ProfileIn`; raise InputError with readable messages."""
    from pydantic import ValidationError

    from greenlend.api import ProfileIn

    try:
        return ProfileIn(**profile, model=model).model_dump()
    except ValidationError as exc:
        msgs = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
        raise InputError("; ".join(msgs)) from exc


def _http(url: str, method: str, payload: dict[str, Any]) -> Any:
    verb, path = ROUTES[method]
    kwargs: dict[str, Any] = {"timeout": (CONNECT_TIMEOUT, READ_TIMEOUT)}
    if verb == "GET":
        kwargs["params"] = {k: v for k, v in payload.items() if v is not None}
    else:
        kwargs["json"] = payload
    r = requests.request(verb, f"{url}{path}", **kwargs)
    if r.status_code in (400, 422):
        raise InputError(_detail(r))
    r.raise_for_status()  # 5xx -> HTTPError -> treated as "API down"
    return r.json()


def _detail(r: requests.Response) -> str:
    try:
        detail = r.json().get("detail", r.text)
    except ValueError:
        return r.text
    if isinstance(detail, list):
        return "; ".join(f"{'.'.join(str(p) for p in d.get('loc', []))}: {d.get('msg')}" for d in detail)
    return str(detail)


def _local(method: str, payload: dict[str, Any]) -> Any:
    from greenlend.service import InvalidProfileError, UnknownModelError, get_service

    svc = get_service()
    try:
        if method in ("score", "explain"):
            body = dict(payload)
            model = body.pop("model", "africa")
            return getattr(svc, method)(body, model=model)
        if method == "cohorts":
            return svc.cohorts(**payload)
        if method in ("health", "presets"):
            return getattr(svc, method)()
    except (InvalidProfileError, UnknownModelError) as exc:
        raise InputError(str(exc)) from exc
    raise KeyError(f"{method!r} has no local implementation")


def call(method: str, **payload: Any) -> tuple[Any, str]:
    """Return (result, mode), mode being "api" or "local".

    `score`/`explain` take the 9 profile fields (plus optional `model`) as keyword
    arguments. `cohorts` takes country/location/phone/job/limit. Raises InputError
    for rejected input; never raises for an unreachable API.
    """
    if method in ("score", "explain"):
        payload = validated_profile({k: v for k, v in payload.items() if k != "model"},
                                    payload.get("model", "africa"))
    s = status()
    if s and s.is_up():
        try:
            result = _http(s.url, method, payload)
            st.session_state["last_mode"] = MODE_API
            return result, MODE_API
        except InputError:
            raise
        except (requests.RequestException, ValueError) as exc:  # ValueError: bad JSON
            s.mark_down(type(exc).__name__)
    st.session_state["last_mode"] = MODE_LOCAL
    return _local(method, payload), MODE_LOCAL


def save_decision(decision: dict[str, Any]) -> str:
    """Append to the session list (always) and POST /decisions if the API is up.

    `decision` holds subject_id, decision, edited_text, officer, model_version.
    Returns "api" if the server stored it, "session" if only this session did.
    """
    st.session_state.setdefault("decisions", []).append(
        {"time": time.strftime("%Y-%m-%d %H:%M:%S"), **decision})
    s = status()
    if s and s.is_up():
        try:
            _http(s.url, "decisions", {k: v for k, v in decision.items() if v is not None})
            return MODE_API
        except InputError:
            pass  # the server rejected it; the session copy is still kept
        except (requests.RequestException, ValueError) as exc:
            s.mark_down(type(exc).__name__)
    return "session"


def decision_history(officer: str, limit: int = 200) -> list[dict[str, Any]] | None:
    """This officer's saved decisions, oldest first, in the session-list shape.
    None when the API can't be asked (no API_URL, asleep, or an older API without the
    route); the decision store lives only on the API, so there is no local fallback."""
    s = status()
    if not (s and s.is_up()):
        return None
    try:
        rows = _http(s.url, "decision_history", {"officer": officer, "limit": limit})
    except InputError:
        return None
    except requests.HTTPError:
        return None  # e.g. 404 from an API deployed before this route existed
    except (requests.RequestException, ValueError) as exc:
        s.mark_down(type(exc).__name__)
        return None
    keep = ("subject_id", "decision", "edited_text", "officer", "model_version")
    return [{"time": r["saved_at"].replace("T", " ")[:19], **{k: r.get(k) for k in keep}}
            for r in reversed(rows)]


def artifact_dir() -> Path:
    return Path(os.environ.get("ARTIFACT_DIR") or Path(__file__).resolve().parents[1] / "artifacts")


def load_metrics() -> dict[str, Any]:
    """metrics.json for the fairness table. Read from disk: it is a committed artifact
    with the same hash the API reports in /health."""
    path = artifact_dir() / "metrics.json"
    return json.loads(path.read_text()) if path.exists() else {}
