"""Step 8: artifact registry in manifest.json.

`finalize(out_dir)` runs at the end of `train_a` and again at the end of
`priority`, the last pipeline step. It:
1. hashes every committed artifact (sha256 + bytes) into manifest["artifacts"],
   so a stale or hand-edited file is detected (tests/test_artifacts.py);
2. records the library versions the model was pickled with in
   manifest["environment"] (a joblib model must be loaded with the same
   scikit-learn / LightGBM versions; requirements.txt pins them);
3. checks the size budget (no Git LFS) and the data policy of every
   committed parquet.

It never touches manifest["data"] (raw-file hashes, scripts/check_data.py) or
manifest["models"] (written by train_a).
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import platform
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import pandas as pd

from greenlend.data_policy import check_table

# Same allow-list as .gitignore (keep in sync; tests/test_artifacts.py checks it).
COMMITTED_PATTERNS: tuple[str, ...] = (
    "model_a_*.joblib",
    "*.json",
    "green_matrix_country.parquet",
    "country_clusters.parquet",
    "priority_cohorts.parquet",
)
# Committed, but not pipeline output, so not in the manifest or `make verify`:
# reviewed Claude rewrites from scripts/build_llm_cache.py (a subfolder, so
# committed_files() never lists them).
COMMITTED_NOT_MANAGED: tuple[str, ...] = ("llm/", "llm/rewrites.json")
LOCAL_ONLY: tuple[str, ...] = ("priority_list.parquet", "decisions.sqlite")
MANIFEST = "manifest.json"

# Packages whose version changes how a pickled model loads or scores.
MODEL_PACKAGES: tuple[str, ...] = ("scikit-learn", "lightgbm", "numpy", "pandas", "shap", "joblib")
# A mismatch in one of these must fail loudly (pickle compatibility).
STRICT_PACKAGES: tuple[str, ...] = ("scikit-learn", "lightgbm")

MAX_TOTAL_BYTES = 50 * 1024 * 1024   # whole artifacts/ budget (PLAN §3.5)
MAX_FILE_BYTES = 25 * 1024 * 1024    # any single committed file


def is_committed(name: str) -> bool:
    return any(fnmatch.fnmatch(name, p) for p in COMMITTED_PATTERNS)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def library_versions(packages: tuple[str, ...] = MODEL_PACKAGES) -> dict[str, str]:
    out = {"python": platform.python_version()}
    for pkg in packages:
        try:
            out[pkg] = version(pkg)
        except PackageNotFoundError:
            out[pkg] = "not installed"
    return out


def version_mismatches(recorded: dict[str, str], strict_only: bool = False) -> dict[str, tuple[str, str]]:
    """{package: (recorded, running)} for every package whose version differs."""
    running = library_versions()
    keys = STRICT_PACKAGES if strict_only else tuple(k for k in recorded if k != "python")
    return {k: (recorded.get(k), running.get(k)) for k in keys
            if k in recorded and recorded.get(k) != running.get(k)}


def committed_files(out_dir: Path) -> list[Path]:
    """Committed artifacts present in out_dir, excluding the manifest itself."""
    return sorted(p for p in Path(out_dir).iterdir()
                  if p.is_file() and p.name != MANIFEST and is_committed(p.name))


def check_budget(files: list[Path]) -> list[str]:
    problems = [f"{p.name}: {p.stat().st_size / 1e6:.1f} MB > {MAX_FILE_BYTES / 1e6:.0f} MB per file"
                for p in files if p.stat().st_size > MAX_FILE_BYTES]
    total = sum(p.stat().st_size for p in files)
    if total > MAX_TOTAL_BYTES:
        problems.append(f"artifacts total {total / 1e6:.1f} MB > {MAX_TOTAL_BYTES / 1e6:.0f} MB")
    return problems


def finalize(out_dir: Path, manifest_path: Path | None = None, verbose: bool = True) -> dict:
    """Hash committed artifacts + record versions in the manifest (default out_dir/manifest.json)."""
    out_dir = Path(out_dir)
    files = committed_files(out_dir)

    problems = check_budget(files)
    for p in files:
        if p.suffix == ".parquet":
            problems += check_table(pd.read_parquet(p), p.name)
    if problems:
        raise ValueError("artifacts break the policy, not finalizing: " + "; ".join(problems))

    manifest_path = Path(manifest_path) if manifest_path else out_dir / MANIFEST
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"data": {}, "models": {}}
    manifest["artifacts"] = {p.name: {"sha256": sha256(p), "bytes": p.stat().st_size} for p in files}
    manifest["environment"] = library_versions()
    manifest["finalized_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

    if verbose:
        total = sum(v["bytes"] for v in manifest["artifacts"].values())
        print(f"Manifest: {len(files)} artifacts hashed ({total / 1e6:.1f} MB total), "
              f"env scikit-learn {manifest['environment']['scikit-learn']} · "
              f"lightgbm {manifest['environment']['lightgbm']}")
    return manifest


def verify(out_dir: Path) -> list[str]:
    """Problems with the artifacts in out_dir vs the manifest (empty list = OK)."""
    out_dir = Path(out_dir)
    manifest = json.loads((out_dir / MANIFEST).read_text())
    recorded = manifest.get("artifacts")
    if not recorded:
        return ["manifest has no 'artifacts' section: run `make train && make priority`"]
    problems = []
    on_disk = {p.name for p in committed_files(out_dir)}
    for name in sorted(on_disk - set(recorded)):
        problems.append(f"{name}: on disk but not in the manifest (run `make priority`)")
    for name, info in sorted(recorded.items()):
        path = out_dir / name
        if not path.exists():
            problems.append(f"{name}: in the manifest but missing")
        elif sha256(path) != info["sha256"]:
            problems.append(f"{name}: sha256 differs from the manifest (stale or edited; rerun the pipeline)")
    return problems
