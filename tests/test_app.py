"""Streamlit UI tests (Step 10), run headless with streamlit.testing, in local mode
(no API_URL), plus the API-first / local-fallback logic of app/api_client.py."""

import sys
import time
from pathlib import Path

import pytest
import requests

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))

from streamlit.testing.v1 import AppTest  # noqa: E402

import api_client  # noqa: E402

TIMEOUT = 60


@pytest.fixture(autouse=True)
def local_mode(monkeypatch):
    monkeypatch.delenv("API_URL", raising=False)
    api_client._status_for.clear()


def run(page: str | None = None, officer: str | None = "Test Officer") -> AppTest:
    """Open the app through its entry point (signed in), then switch to `page`."""
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=TIMEOUT)
    if officer:
        at.session_state["officer"] = officer
    at.run()
    if page:
        at.switch_page(page).run()
    assert not at.exception, at.exception
    return at


def score_button(at: AppTest):
    return at.button(key="score_btn")


# --- sign-in and layout -----------------------------------------------------------

def test_sign_in_asks_for_a_name_then_welcomes():
    at = run(officer=None)
    assert not at.title  # pages stay hidden until signed in
    at.text_input(key="sign_in_name").input("Ramsey")
    at.button(key="sign_in_btn").click().run()
    assert at.session_state["officer"] == "Ramsey"
    assert at.title[0].value == "Home"
    assert any("Welcome, **Ramsey**" in m.value for m in at.markdown)


def test_sign_out_returns_to_sign_in():
    at = run()
    menu = at.menu_button(key="account_menu")
    assert menu.label == "Test Officer"
    menu.click(menu.options[0]).run()
    assert "officer" not in at.session_state
    assert not at.title


def test_app_opens_on_home_with_local_footer():
    at = run()
    assert at.title[0].value == "Home"
    assert any("Local mode" in c.value for c in at.caption)
    assert not at.sidebar.children  # one navigation only: no sidebar


def test_home_shows_top_groups_and_headline():
    at = run()
    assert any(s.value == "Top groups to approach" for s in at.subheader)
    assert at.button(key="open_0") and not at.button(key="home_score").value
    assert any("look bankable" in m.label for m in at.metric)


def test_home_quick_score_opens_score_page_with_a_result():
    at = run()
    at.selectbox(key="home_pick").set_value("preset-wanjiru").run()
    at.button(key="home_score").click().run()
    assert not at.exception
    assert at.title[0].value == "Score a profile"
    assert at.session_state["form_country"] == "Kenya"
    assert any("/ 100" in m.value for m in at.metric)


def test_home_open_group_filters_the_portfolio():
    at = run()
    at.button(key="open_0").click().run()
    assert not at.exception
    assert at.title[0].value == "Priority portfolio"
    assert at.session_state["f_country"] in ("Kenya", "Rwanda", "Tanzania", "Uganda")


def test_no_persona_in_the_ui():
    at = run("app_pages/score.py")
    text = " ".join(str(e.value) for e in [*at.markdown, *at.caption, *at.title])
    labels = " ".join(s.label for s in at.selectbox)
    assert "Amina" not in text + labels


def test_single_nav_has_one_link_per_page():
    at = run()
    nav = at.get_by_key("app_nav")
    assert len(nav.children) == 4  # Home, Score, Portfolio, Country lens


def test_country_lens_is_in_the_nav_and_renders():
    at = run("app_pages/country_lens.py")
    assert not at.exception
    assert at.title[0].value == "Country lens"


# --- score page -------------------------------------------------------------------

def test_score_page_preset_then_score_then_accept():
    at = run("app_pages/score.py")
    at.selectbox(key="preset_pick").set_value("preset-wanjiru").run()
    assert at.session_state["form_country"] == "Kenya"
    score_button(at).click().run()
    assert not at.exception
    assert any("/ 100" in m.value for m in at.metric)
    assert not any("%" in m.value for m in at.metric)  # the score is never a percentage
    assert any("Not a probability" in c.value for c in at.caption)
    at.button(key="accept").click().run()
    assert not at.exception
    saved = at.session_state["decisions"][0]
    assert saved["subject_id"] == "preset-wanjiru" and saved["decision"] == "accept"
    assert saved["officer"] == "Test Officer"


def test_changed_preset_is_saved_as_custom():
    at = run("app_pages/score.py")
    at.selectbox(key="preset_pick").set_value("preset-wanjiru").run()
    at.number_input(key="form_age_of_respondent").set_value(60)  # form: commits on submit
    score_button(at).click().run()
    assert at.session_state["form_age_of_respondent"] == 60
    at.button(key="reject").click().run()
    assert at.session_state["decisions"][0]["subject_id"].startswith("custom-")


def test_edit_saves_the_edited_text():
    at = run("app_pages/score.py")
    score_button(at).click().run()
    at.button(key="edit").click().run()
    at.text_area(key="edited_text").set_value("Call on Monday.").run()
    at.button(key="save_edit").click().run()
    saved = at.session_state["decisions"][0]
    assert saved["decision"] == "edit" and saved["edited_text"] == "Call on Monday."


@pytest.mark.parametrize("score,bar,expected", [
    (0.6761, 0.6809, ("67.6", "68.1")),  # UG-Urban-Yes-Formally_employed_Private
    (0.8912, 0.8237, ("89", "82")),
    (0.4049, 0.6035, ("40", "60")),
])
def test_score_and_bar_use_a_decimal_only_when_they_round_equal(score, bar, expected):
    import ui
    assert ui.score_and_bar(score, bar) == expected


def test_score_card_matches_the_template_text():
    from greenlend.service import get_service

    import ui
    svc = get_service()
    for c in svc.cohorts(limit=500):
        r = svc.explain(c["representative_profile"])
        score, bar = ui.score_and_bar(r["inclusion_score"], r["bankable_bar"])
        assert f"Inclusion score {score}/100" in r["text"]
        assert f"({bar})" in r["text"]


# --- portfolio page ---------------------------------------------------------------

def test_portfolio_renders_headline_and_cohorts():
    at = run("app_pages/portfolio.py")
    assert any("of the unbanked in this sample look bankable" in s.value for s in at.subheader)
    assert any("fewer than 20 people" in c.value for c in at.caption)
    assert at.dataframe


def test_shared_fairness_table_renders_with_the_gap_warning():
    def script():
        import sys
        from pathlib import Path

        sys.path.insert(0, str(Path.cwd() / "app"))
        from components.green_matrix import render_fairness_table

        render_fairness_table()

    at = AppTest.from_function(script, default_timeout=TIMEOUT).run()
    assert not at.exception, at.exception
    assert at.dataframe
    assert any("Recall gap above 10 points" in w.value for w in at.warning)


def test_portfolio_filters_run_without_errors():
    at = run("app_pages/portfolio.py")
    at.selectbox(key="f_country").select("Kenya").run()
    at.segmented_control(key="f_location").set_value("Urban").run()
    at.segmented_control(key="f_phone").set_value("No").run()
    assert not at.exception


# --- API first, local fallback ----------------------------------------------------

@pytest.fixture
def state(monkeypatch):
    class _S(dict):
        __getattr__ = dict.get

    fake = type("St", (), {"session_state": _S(), "secrets": {}})()
    monkeypatch.setattr(api_client, "st", fake)
    wakes = []
    monkeypatch.setattr(api_client.ApiStatus, "wake", lambda self: wakes.append(self.url))
    fake.session_state["_wakes"] = wakes
    return fake.session_state


PROFILE = {
    "country": "Kenya", "location_type": "Urban", "cellphone_access": "Yes",
    "household_size": 4, "age_of_respondent": 34,
    "relationship_with_head": "Head of Household", "marital_status": "Married/Living together",
    "education_level": "Secondary education", "job_type": "Self employed",
}


class OK:
    status_code = 200
    ok = True

    def __init__(self, body=None):
        self.body = body or {"inclusion_score": 0.5}

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


def test_api_answer_is_used_when_it_works(monkeypatch, state):
    monkeypatch.setenv("API_URL", "https://api.example")
    seen = {}

    def fake(verb, url, **kw):
        seen.update(verb=verb, url=url, timeout=kw["timeout"])
        return OK()

    monkeypatch.setattr(api_client.requests, "request", fake)
    result, mode = api_client.call("score", **PROFILE)
    assert (result, mode) == ({"inclusion_score": 0.5}, "api")
    assert seen == {"verb": "POST", "url": "https://api.example/score", "timeout": (3, 8)}
    assert state["last_mode"] == "api"


def test_unreachable_api_falls_back_and_starts_waking(monkeypatch, state):
    monkeypatch.setenv("API_URL", "http://127.0.0.1:9")  # nothing listens here
    result, mode = api_client.call("score", **PROFILE)
    assert mode == "local" and 0 <= result["inclusion_score"] <= 1
    assert state["_wakes"] == ["http://127.0.0.1:9"]
    calls = []
    monkeypatch.setattr(api_client.requests, "request", lambda *a, **k: calls.append(a))
    api_client.call("score", **PROFILE)
    assert calls == []  # inside the retry window: no new wait on a sleeping API


def test_api_is_used_again_after_the_retry_window(monkeypatch, state):
    monkeypatch.setenv("API_URL", "https://api.example")
    api_client.status().mark_down("Timeout")
    later = time.time() + api_client.RETRY_AFTER + 1
    monkeypatch.setattr(api_client.time, "time", lambda: later)
    monkeypatch.setattr(api_client.requests, "request", lambda *a, **k: OK())
    _, mode = api_client.call("score", **PROFILE)
    assert mode == "api"


def test_wake_success_switches_back_to_the_api(monkeypatch):
    monkeypatch.setenv("API_URL", "https://api.example")
    monkeypatch.setattr(api_client.requests, "get", lambda *a, **k: OK())
    s = api_client.ApiStatus("https://api.example", down_until=time.time() + 999)
    s.wake()
    for _ in range(50):
        if s.is_up():
            break
        time.sleep(0.02)
    assert s.is_up()


def test_retry_button_tries_the_api_again(monkeypatch, state):
    monkeypatch.setenv("API_URL", "https://api.example")
    api_client.status().mark_down("Timeout")
    assert api_client.current_mode() == "local"
    api_client.retry_api()
    assert api_client.current_mode() == "api"


def test_api_422_is_input_error_not_a_fallback(monkeypatch, state):
    monkeypatch.setenv("API_URL", "https://api.example")

    class R:
        status_code = 422
        text = "bad"

        def json(self):
            return {"detail": "model 'global' is not available"}

    monkeypatch.setattr(api_client.requests, "request", lambda *a, **k: R())
    with pytest.raises(api_client.InputError, match="global"):
        api_client.call("score", **PROFILE)
    assert api_client.current_mode() == "api"


def test_api_5xx_falls_back(monkeypatch, state):
    monkeypatch.setenv("API_URL", "https://api.example")

    class R:
        status_code = 503

        def raise_for_status(self):
            raise requests.HTTPError("503")

    monkeypatch.setattr(api_client.requests, "request", lambda *a, **k: R())
    _, mode = api_client.call("score", **PROFILE)
    assert mode == "local" and api_client.current_mode() == "local"


@pytest.mark.parametrize("change", [{"job_type": "Astronaut"}, {"age_of_respondent": 15}])
def test_bad_input_is_rejected_before_any_call(change, state):
    with pytest.raises(api_client.InputError):
        api_client.call("score", **{**PROFILE, **change})


def test_gender_is_rejected_locally_like_the_api(state):
    with pytest.raises(api_client.InputError):
        api_client.call("score", **PROFILE, gender_of_respondent="Female")


# --- sign-in kept across a refresh, customer reference ------------------------------

def test_sign_in_is_kept_in_the_url_and_restored_on_refresh():
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=TIMEOUT)
    at.run()
    at.text_input(key="sign_in_name").input("Ramsey")
    at.button(key="sign_in_btn").click().run()
    assert at.query_params["officer"] in ("Ramsey", ["Ramsey"])
    fresh = AppTest.from_file(str(APP / "Home.py"), default_timeout=TIMEOUT)
    fresh.query_params["officer"] = "Ramsey"
    fresh.run()
    assert fresh.session_state["officer"] == "Ramsey"
    assert fresh.title[0].value == "Home"


def test_customer_reference_becomes_the_subject_id():
    at = run("app_pages/score.py")
    at.text_input(key="form_ref").input("KE-0042")
    score_button(at).click().run()
    assert not at.exception
    assert at.session_state["subject_id"] == "custom-KE-0042"


def test_custom_profile_without_reference_gets_one_generated():
    at = run("app_pages/score.py")
    at.number_input(key="form_age_of_respondent").set_value(44).run()
    score_button(at).click().run()
    sid = at.session_state["subject_id"]
    assert sid.startswith("custom-KE-") and sid != "custom"
    assert len(sid.removeprefix("custom-KE-")) == 6


def test_customer_reference_rejects_a_name():
    at = run("app_pages/score.py")
    at.text_input(key="form_ref").input("Wanjiru Kamau")
    score_button(at).click().run()
    assert any("Never a name" in e.value for e in at.error)
    assert "result" not in at.session_state
