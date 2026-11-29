"""Step 17: optional LLM rewrite. Offline only: a fake client stands in for Claude."""

import time
from types import SimpleNamespace

import pytest

from greenlend import llm
from greenlend.presets import PRESETS

TEMPLATE = ("Inclusion score 89/100, at or above the bankable bar for Kenya (82). Signals that raise the "
            "score: the person has secondary education, has access to a mobile phone and is self-employed. "
            "No strong barriers. Suggested first product: Micro-loan (via mobile money).")
PRODUCT = "Micro-loan (via mobile money)"
GOOD = ("Wanjiru scores 89/100, above Kenya's bankable bar of 82. Her secondary education, mobile phone and "
        "own business all raise the score, and nothing pulls it down. A good first offer: Micro-loan (via mobile money).")


class FakeClient:
    """Mimics client.beta.messages.create(...) and records every request."""

    def __init__(self, text=GOOD, stop_reason="end_turn", delay=0.0, error=None):
        self.text, self.stop_reason, self.delay, self.error = text, stop_reason, delay, error
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        if self.delay:
            time.sleep(self.delay)
        if self.error:
            raise self.error
        content = [SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=self.text)]
        return SimpleNamespace(stop_reason=self.stop_reason, content=content)


@pytest.fixture(autouse=True)
def clean_llm(monkeypatch):
    llm.reset()
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.delenv("LLM_TIMEOUT", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    yield
    llm.reset()


def test_success_returns_the_rewrite_and_sends_only_the_paragraph():
    fake = FakeClient()
    assert llm.rewrite(TEMPLATE, PRODUCT, client=fake) == GOOD
    req = fake.requests[0]
    assert req["model"] == "claude-opus-5-5"
    assert req["output_config"] == {"effort": "low"}
    assert req["fallbacks"] == "default" and llm.FALLBACK_BETA in req["betas"]
    sent = str(req["messages"])
    assert TEMPLATE in sent and "gender" not in sent.lower()
    assert llm.status()["stats"]["used"] == 1


def test_disabled_makes_no_call(monkeypatch):
    monkeypatch.setenv("LLM_ENABLED", "false")
    fake = FakeClient()
    assert llm.rewrite(TEMPLATE, PRODUCT, client=fake) is None
    assert fake.requests == []


def test_timeout_falls_back(monkeypatch):
    monkeypatch.setenv("LLM_TIMEOUT", "0.2")
    t0 = time.time()
    assert llm.rewrite(TEMPLATE, PRODUCT, client=FakeClient(delay=1.0)) is None
    assert time.time() - t0 < 0.8                       # hard deadline, not the slow reply
    assert llm.status()["stats"]["timeout"] == 1


def test_api_error_falls_back():
    assert llm.rewrite(TEMPLATE, PRODUCT, client=FakeClient(error=RuntimeError("boom"))) is None
    assert llm.status()["stats"]["error:RuntimeError"] == 1


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_refusal_or_cut_off_falls_back(stop):
    assert llm.rewrite(TEMPLATE, PRODUCT, client=FakeClient(stop_reason=stop)) is None


@pytest.mark.parametrize("bad,reason", [
    ("", "empty"),
    (GOOD.replace("89/100", "90/100"), "score_changed"),
    (GOOD.replace("Micro-loan (via mobile money)", "a bank loan"), "product_changed"),
    (GOOD + " There is a 70% probability she opens an account.", "banned_words"),
    (GOOD.replace("raise the score", "raise the score because she is a woman"), "banned_words"),
    (GOOD * 5, "too_long"),
])
def test_guardrail_rejects_bad_rewrites(bad, reason):
    assert llm.check(TEMPLATE, bad, PRODUCT) == reason
    assert llm.rewrite(TEMPLATE, PRODUCT, client=FakeClient(text=bad)) is None


def test_good_rewrite_passes_the_guardrail():
    assert llm.check(TEMPLATE, GOOD, PRODUCT) is None


def test_cache_avoids_a_second_call():
    fake = FakeClient()
    llm.rewrite(TEMPLATE, PRODUCT, client=fake)
    llm.rewrite(TEMPLATE, PRODUCT, client=fake)
    assert len(fake.requests) == 1 and llm.status()["stats"]["cache_hit"] == 1


# --- through the service: contract unchanged, source flips to "llm" -------------------------

@pytest.fixture
def svc():
    from greenlend.service import get_service
    try:
        return get_service()
    except FileNotFoundError:
        pytest.skip("artifacts missing")


def test_service_uses_the_rewrite_when_it_passes(svc, monkeypatch):
    profile = PRESETS[0]["profile"]
    monkeypatch.setenv("LLM_ENABLED", "false")
    base = svc.explain(profile)
    monkeypatch.setenv("LLM_ENABLED", "true")
    good = base["text"].replace("Signals that raise the score", "What lifts the score")
    llm._state.client = FakeClient(text=good)
    r = svc.explain(profile)
    assert r["source"] == "llm" and r["text"] == good
    assert set(r) == set(base)                                    # no new keys: contract unchanged
    assert {k: r[k] for k in r if k not in ("text", "source")} == {k: base[k] for k in base if k not in ("text", "source")}


def test_service_keeps_the_template_when_the_llm_fails(svc):
    llm._state.client = FakeClient(error=RuntimeError("down"))
    r = svc.explain(PRESETS[0]["profile"])
    assert r["source"] == "template" and r["text"].startswith("Inclusion score")


def test_health_reports_the_llm_layer(svc):
    h = svc.health()["llm"]
    assert h["enabled"] is True and h["model"] == "claude-opus-5-5" and h["timeout_s"] == 3.0
