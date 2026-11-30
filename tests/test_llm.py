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


def test_global_model_explanations_are_rewritten_too(svc, monkeypatch):
    if "global" not in svc.models:
        pytest.skip("A-Global not loaded")
    profile = {"economy": "KEN", "location_type": "Rural", "phone": "Yes", "education": "Secondary",
               "work": "In workforce", "income": "Q2", "age": 34}
    monkeypatch.setenv("LLM_ENABLED", "false")
    base = svc.explain(profile, model="global")
    assert base["source"] == "template" and "bankable bar for Kenya" in base["text"]
    monkeypatch.setenv("LLM_ENABLED", "true")
    good = base["text"].replace("Signals that raise the score", "What lifts the score")
    llm._state.client = FakeClient(text=good)
    r = svc.explain(profile, model="global")
    assert r["source"] == "llm" and r["text"] == good and r["model"] == "global"


def test_service_keeps_the_template_when_the_llm_fails(svc):
    llm._state.client = FakeClient(error=RuntimeError("down"))
    r = svc.explain(PRESETS[0]["profile"])
    assert r["source"] == "template" and r["text"].startswith("Inclusion score")


def test_health_reports_the_llm_layer(svc):
    h = svc.health()["llm"]
    assert h["enabled"] is True and h["model"] == "claude-opus-5-5" and h["timeout_s"] == 3.0


# --- pre-built, reviewed rewrites (scripts/build_llm_cache.py) ------------------------------

def _entry(template=TEMPLATE, text=GOOD, reviewed=True, sha=None):
    return {"id": "preset:0", "label": "Wanjiru", "reviewed": reviewed, "suggested_product": PRODUCT,
            "template_sha256": sha or llm.template_key(template), "template": template, "text": text}


def _write(path, *entries):
    import json
    path.write_text(json.dumps({"entries": list(entries)}))
    return path


def test_prebuilt_is_served_without_a_call(tmp_path):
    assert llm.load_prebuilt(_write(tmp_path / "r.json", _entry())) == 1
    fake = FakeClient(text="should not be used")
    assert llm.rewrite(TEMPLATE, PRODUCT, client=fake) == GOOD
    assert fake.requests == [] and llm.status()["stats"]["prebuilt_hit"] == 1
    assert llm.status()["prebuilt"] == 1


def test_prebuilt_respects_llm_enabled(tmp_path, monkeypatch):
    llm.load_prebuilt(_write(tmp_path / "r.json", _entry()))
    monkeypatch.setenv("LLM_ENABLED", "false")
    assert llm.rewrite(TEMPLATE, PRODUCT) is None


@pytest.mark.parametrize("entry", [
    _entry(reviewed=False),                                        # nobody read it yet
    _entry(sha="0" * 64),                                          # template changed since
    _entry(text=GOOD.replace("89/100", "90/100")),                 # hand edit broke the guardrail
])
def test_prebuilt_skips_unsafe_entries(tmp_path, entry):
    assert llm.load_prebuilt(_write(tmp_path / "r.json", entry)) == 0


def test_prebuilt_missing_or_broken_file_is_fine(tmp_path):
    assert llm.load_prebuilt(tmp_path / "nope.json") == 0
    (tmp_path / "bad.json").write_text("{not json")
    assert llm.load_prebuilt(tmp_path / "bad.json") == 0


@pytest.fixture
def builder():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "scripts" / "build_llm_cache.py"
    spec = importlib.util.spec_from_file_location("build_llm_cache", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class EchoClient(FakeClient):
    """Returns a guardrail-safe rewrite of whatever template it gets."""

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        draft = kwargs["messages"][0]["content"].removeprefix("Draft:\n")
        text = draft.replace("Signals that raise the score", "What lifts the score")
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)])


def test_build_writes_unreviewed_entries_then_reuses_them(svc, builder, tmp_path):
    out, fake = tmp_path / "llm" / "rewrites.json", EchoClient()
    counts = builder.build(svc, out, n_cohorts=2, client=fake, log=lambda *_: None)
    assert counts == {"kept": 0, "new": 7, "failed": 0} and len(fake.requests) == 7
    import json
    entries = json.loads(out.read_text())["entries"]
    assert [e["id"] for e in entries][:5] == [f"preset:{i}" for i in range(5)]
    assert not any(e["reviewed"] for e in entries)
    assert llm.load_prebuilt(out) == 0                              # unreviewed: not served

    again = builder.build(svc, out, n_cohorts=2, client=fake, log=lambda *_: None)
    assert again["kept"] == 7 and len(fake.requests) == 7            # no new calls
    assert builder.build(svc, out, n_cohorts=2, client=fake, force=True, log=lambda *_: None)["new"] == 7


def test_build_skips_failures_and_dry_run_calls_nothing(svc, builder, tmp_path):
    out = tmp_path / "rewrites.json"
    counts = builder.build(svc, out, n_cohorts=0, client=FakeClient(text="off-script"), log=lambda *_: None)
    assert counts == {"kept": 0, "new": 0, "failed": 5}
    fake = EchoClient()
    builder.build(svc, tmp_path / "dry.json", n_cohorts=0, dry_run=True, client=fake, log=lambda *_: None)
    assert fake.requests == [] and not (tmp_path / "dry.json").exists()


def test_approved_prebuilt_reaches_the_service(svc, builder, tmp_path):
    out = tmp_path / "rewrites.json"
    builder.build(svc, out, n_cohorts=0, client=EchoClient(), log=lambda *_: None)
    assert builder.approve(out) == 5 and llm.load_prebuilt(out) == 5
    llm._state.client = FakeClient(error=RuntimeError("must not be called"))
    r = svc.explain(PRESETS[0]["profile"])
    assert r["source"] == "llm" and "What lifts the score" in r["text"]


def test_build_stops_early_on_api_errors_and_keeps_the_file(svc, builder, tmp_path):
    out = tmp_path / "rewrites.json"
    out.write_text('{"entries": []}')
    msgs = []
    counts = builder.build(svc, out, n_cohorts=2, client=FakeClient(error=RuntimeError("credit balance is too low")),
                           log=msgs.append)
    assert counts["stopped"] and counts["failed"] == 3
    assert "credit balance is too low" in msgs[0] and out.read_text() == '{"entries": []}'
