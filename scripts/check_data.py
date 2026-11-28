#!/usr/bin/env python3
"""Verify local dataset files against the sha256 hashes in artifacts/manifest.json.

Raw data is never committed (see README "Get the data"). Run this after
downloading to make sure everyone trains on byte-identical files.

Usage:
    python scripts/check_data.py                 # verify; exit 1 on any problem
    python scripts/check_data.py --update FILE   # record a new/changed file's hash
                                                 # (only after a deliberate re-download)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "artifacts" / "manifest.json"


def sha256(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def check(manifest_path: Path, root: Path) -> list[tuple[str, str, str]]:
    """Return (status, relative_path, detail) for every file in the manifest."""
    entries = json.loads(manifest_path.read_text())["data"]
    results = []
    for rel, meta in entries.items():
        path = root / rel
        if not path.exists():
            results.append(("MISSING", rel, f"download from: {meta.get('source', '?')}"))
            continue
        size = path.stat().st_size
        if size != meta["bytes"]:
            results.append(("MISMATCH", rel, f"size {size:,} != expected {meta['bytes']:,}"))
            continue
        digest = sha256(path)
        if digest != meta["sha256"]:
            results.append(("MISMATCH", rel, f"sha256 {digest[:12]}… != expected {meta['sha256'][:12]}…"))
        else:
            results.append(("OK", rel, f"{size:,} bytes"))
    return results


def update(manifest_path: Path, root: Path, rel: str, source: str | None) -> None:
    manifest = json.loads(manifest_path.read_text())
    path = root / rel
    if not path.exists():
        sys.exit(f"{rel} not found")
    old = manifest["data"].get(rel, {})
    manifest["data"][rel] = {
        "source": source or old.get("source", "unknown"),
        "downloaded": date.today().isoformat(),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Updated {rel} in {manifest_path.name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--root", type=Path, default=ROOT, help="repo root that manifest paths are relative to")
    parser.add_argument("--update", metavar="FILE", help="record the hash of FILE (path relative to --root)")
    parser.add_argument("--source", help="source id to store with --update")
    args = parser.parse_args(argv)

    if args.update:
        update(args.manifest, args.root, args.update, args.source)
        return 0

    results = check(args.manifest, args.root)
    width = max(len(r[1]) for r in results)
    for status, rel, detail in results:
        print(f"{status:<8} {rel:<{width}}  {detail}")
    bad = [r for r in results if r[0] != "OK"]
    print(f"\n{len(results) - len(bad)}/{len(results)} files OK")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
