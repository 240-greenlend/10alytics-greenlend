"""Step 8: artifacts are complete, consistent, pinned and within budget."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from greenlend import artifacts

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"


def _load(name):
    return json.loads((ART / name).read_text())


@pytest.fixture(scope="module")
def manifest():
    if not (ART / "manifest.json").exists():
        pytest.skip("no artifacts")
    return _load("manifest.json")


# --- the committed artifacts ---------------------------------------------------

def test_artifacts_match_the_manifest(manifest):
    """Every committed artifact is hashed in the manifest and unchanged since."""
    assert artifacts.verify(ART) == []


def test_pipeline_ran_in_order(manifest):
    """train → priority: one model_version everywhere, priority section present."""
    m = _load("metrics.json")
    assert "priority" in m, "metrics.json has no 'priority' section: run `make priority` after `make train`"
    assert m["priority"]["model_version"] == m["model_version"] == manifest["models"]["africa"]["model_version"]
    assert manifest["models"]["africa"]["bankable_bar"] == m["bankable_bar"]
    assert manifest["models"]["africa"].get("bankable_bar_by_country") == m.get("bankable_bar_by_country")
    assert m["bankable_bar_check"]["ok"]


def test_expected_artifacts_exist(manifest):
    for name in ["model_a_africa.joblib", "metrics.json", "priority_cohorts.parquet"]:
        assert name in manifest["artifacts"], name


def test_running_versions_match_the_saved_model(manifest):
    """The pickle must load with the versions it was saved with (pinned in requirements.txt)."""
    assert artifacts.version_mismatches(manifest["environment"], strict_only=True) == {}


def test_size_budget(manifest):
    files = artifacts.committed_files(ART)
    assert artifacts.check_budget(files) == []


# --- allow-list, git and pins ----------------------------------------------------

def test_allow_list_matches_gitignore():
    lines = (ROOT / ".gitignore").read_text().splitlines()
    negated = {ln[len("!artifacts/"):] for ln in lines if ln.startswith("!artifacts/")}
    assert negated == set(artifacts.COMMITTED_PATTERNS)


def _git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        pytest.skip("git not available")


def test_local_only_files_are_ignored_and_committed_ones_are_not():
    for name in artifacts.LOCAL_ONLY:
        assert _git("check-ignore", "-q", f"artifacts/{name}").returncode == 0, name
    for name in ["model_a_africa.joblib", "metrics.json", "manifest.json", "priority_cohorts.parquet"]:
        assert _git("check-ignore", "-q", f"artifacts/{name}").returncode == 1, name


def test_tracked_artifacts_are_all_allow_listed():
    tracked = _git("ls-files", "artifacts").stdout.split()
    for path in tracked:
        name = Path(path).name
        assert name == ".gitkeep" or name == "manifest.json" or artifacts.is_committed(name), path
        assert name not in artifacts.LOCAL_ONLY, path


def test_requirements_are_pinned():
    pins = {}
    for line in (ROOT / "requirements.txt").read_text().splitlines():
        line = line.split("#")[0].strip()
        if line:
            m = re.fullmatch(r"([A-Za-z0-9_.\-]+)(\[[^\]]+\])?==([\w.]+)", line)
            assert m, f"not pinned with ==: {line!r}"
            pins[m.group(1).lower()] = m.group(3)
    for pkg in artifacts.MODEL_PACKAGES:
        assert pkg in pins, f"{pkg} missing from requirements.txt"


def test_pins_match_the_saved_model(manifest):
    pins = dict(re.findall(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?==([\w.]+)",
                           (ROOT / "requirements.txt").read_text(), flags=re.M))
    for pkg in artifacts.STRICT_PACKAGES:
        assert pins[pkg] == manifest["environment"][pkg], pkg


# --- finalize / verify on a copy -----------------------------------------------------

def test_verify_detects_edits_and_missing_entries(manifest, tmp_path):
    for name in ["model_a_africa.joblib", "metrics.json", "priority_cohorts.parquet", "manifest.json"]:
        shutil.copy(ART / name, tmp_path / name)
    assert artifacts.verify(tmp_path) == []

    m = json.loads((tmp_path / "metrics.json").read_text())
    m["bankable_bar"] += 0.01
    (tmp_path / "metrics.json").write_text(json.dumps(m))
    assert any("metrics.json" in p for p in artifacts.verify(tmp_path))

    artifacts.finalize(tmp_path, verbose=False)
    assert artifacts.verify(tmp_path) == []

    shutil.copy(tmp_path / "priority_cohorts.parquet", tmp_path / "country_clusters.parquet")
    assert any("country_clusters.parquet" in p for p in artifacts.verify(tmp_path))


def test_finalize_keeps_data_and_models_sections(manifest, tmp_path):
    for name in ["model_a_africa.joblib", "metrics.json", "priority_cohorts.parquet", "manifest.json"]:
        shutil.copy(ART / name, tmp_path / name)
    out = artifacts.finalize(tmp_path, verbose=False)
    assert out["data"] == manifest["data"] and out["models"] == manifest["models"]
    assert "manifest.json" not in out["artifacts"]


def test_finalize_refuses_a_policy_violation(tmp_path):
    import pandas as pd
    pd.DataFrame({"profile_id": ["x"], "data_source": ["zindi"]}).to_parquet(tmp_path / "priority_cohorts.parquet")
    with pytest.raises(ValueError, match="policy"):
        artifacts.finalize(tmp_path, verbose=False)
