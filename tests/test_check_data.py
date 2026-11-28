"""Tests for scripts/check_data.py."""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_data.py"
spec = importlib.util.spec_from_file_location("check_data", SCRIPT)
check_data = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_data)


@pytest.fixture()
def repo(tmp_path):
    (tmp_path / "dataset").mkdir()
    good = tmp_path / "dataset" / "good.csv"
    good.write_text("a,b\n1,2\n")
    changed = tmp_path / "dataset" / "changed.csv"
    changed.write_text("x\n1\n")
    manifest = tmp_path / "manifest.json"

    def entry(text):
        data = text.encode()
        return {"source": "test", "downloaded": "2026-11-28", "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest()}

    manifest.write_text(json.dumps({"data": {
        "dataset/good.csv": entry("a,b\n1,2\n"),
        "dataset/changed.csv": entry("x\n2\n"),   # same size, different content
        "dataset/missing.csv": entry("zzz"),
    }, "models": {}}))
    return tmp_path, manifest


def test_reports_ok_mismatch_and_missing(repo):
    root, manifest = repo
    status = {rel: s for s, rel, _ in check_data.check(manifest, root)}
    assert status == {"dataset/good.csv": "OK", "dataset/changed.csv": "MISMATCH",
                      "dataset/missing.csv": "MISSING"}


def test_exit_code_is_nonzero_on_problems(repo):
    root, manifest = repo
    assert check_data.main(["--manifest", str(manifest), "--root", str(root)]) == 1


def test_update_then_check_passes(repo):
    root, manifest = repo
    check_data.main(["--manifest", str(manifest), "--root", str(root), "--update", "dataset/changed.csv"])
    data = json.loads(manifest.read_text())
    del data["data"]["dataset/missing.csv"]
    manifest.write_text(json.dumps(data))
    assert check_data.main(["--manifest", str(manifest), "--root", str(root)]) == 0
    assert "models" in json.loads(manifest.read_text())  # other keys preserved
