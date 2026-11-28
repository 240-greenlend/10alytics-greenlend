#!/usr/bin/env python3
"""Step 8 "done when": the pipeline recreates every committed artifact.

Reruns train + priority into a temporary folder (from data/processed, so run
`make etl` first) and compares the result with artifacts/:
- model_a_africa.joblib and priority_cohorts.parquet: identical sha256
- metrics.json: identical after dropping run-specific keys (model_version,
  which contains the git commit)

Usage:  python scripts/verify_pipeline.py      (or `make verify`, ~1 min)
Exit code 1 if anything differs.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from greenlend import artifacts, priority, train_a  # noqa: E402

ART = ROOT / "artifacts"
RUN_SPECIFIC = {"model_version"}


def _strip(obj):
    if isinstance(obj, dict):
        return {k: _strip(v) for k, v in obj.items() if k not in RUN_SPECIFIC}
    if isinstance(obj, list):
        return [_strip(v) for v in obj]
    return obj


def _diff_keys(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            yield from _diff_keys(a.get(k), b.get(k), f"{path}.{k}" if path else k)
    elif a != b:
        yield path


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        shutil.copy(ART / "manifest.json", out / "manifest.json")  # keeps the raw-data hashes
        print("Re-running train + priority into a temporary folder…")
        train_a.train(out_dir=out, verbose=False)
        priority.run(out_dir=out, verbose=False)

        problems = []
        for name in ["model_a_africa.joblib", "priority_cohorts.parquet"]:
            same = artifacts.sha256(ART / name) == artifacts.sha256(out / name)
            print(f"  {'OK      ' if same else 'DIFFERS '} {name}")
            if not same:
                problems.append(name)
        a = _strip(json.loads((ART / "metrics.json").read_text()))
        b = _strip(json.loads((out / "metrics.json").read_text()))
        keys = list(_diff_keys(a, b))
        print(f"  {'OK      ' if not keys else 'DIFFERS '} metrics.json" + (f" ({', '.join(keys[:5])})" if keys else ""))
        if keys:
            problems.append("metrics.json")

    if problems:
        print(f"\n{len(problems)} artifact(s) not reproduced: {problems}. Same data (`make check-data`) "
              "and pinned versions (`pip install -r requirements.txt`)? Then commit fresh artifacts.")
        return 1
    print("\nAll committed artifacts are reproduced by the pipeline.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
