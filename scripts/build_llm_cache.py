"""Step 17: pre-build Claude rewrites for the presets and top cohorts.

Run once before the demo, read the output, mark the good ones reviewed, commit:

    python scripts/build_llm_cache.py --dry-run          # what would be sent, no API call
    python scripts/build_llm_cache.py                    # presets + top 10 cohorts
    python scripts/build_llm_cache.py --cohorts all      # every cohort
    # read artifacts/llm/rewrites.json, then either edit "reviewed": true per entry or:
    python scripts/build_llm_cache.py --approve          # mark every entry reviewed
    git add artifacts/llm/rewrites.json

The service serves only entries with "reviewed": true whose template hash still
matches (llm.load_prebuilt). Entries whose template is unchanged are kept as they
are (no new call, review kept); --force regenerates them. Needs ANTHROPIC_API_KEY
(the Makefile loads .env). No latency limit here: the default timeout is 60 s.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from greenlend import llm  # noqa: E402
from greenlend.service import LLM_PREBUILT_FILE, GreenLendService  # noqa: E402

DEFAULT_COHORTS = 10
BUILD_TIMEOUT = 60.0


def targets(svc: GreenLendService, n_cohorts: int | None) -> list[dict]:
    """Presets first, then cohorts in the order the UI shows them (cohorts())."""
    items = [{"id": f"preset:{i}", "label": p["name"], "profile": p["profile"]}
             for i, p in enumerate(svc.presets())]
    if n_cohorts != 0:
        rows = svc.cohorts(limit=n_cohorts if n_cohorts is not None else 10**6)
        items += [{"id": f"cohort:{r['cohort_id']}",
                   "label": f"{r['country']} · {r['location_type']} · phone {r['cellphone_access']} · {r['job_type']}",
                   "profile": r["representative_profile"]} for r in rows]
    return items


def template_for(svc: GreenLendService, profile: dict) -> dict:
    """The template explanation, with the LLM layer off."""
    saved = os.environ.get("LLM_ENABLED")
    os.environ["LLM_ENABLED"] = "false"
    try:
        return svc.explain(profile)
    finally:
        if saved is None:
            os.environ.pop("LLM_ENABLED", None)
        else:
            os.environ["LLM_ENABLED"] = saved


def build(svc: GreenLendService, out: Path, n_cohorts: int | None = DEFAULT_COHORTS, force: bool = False,
          dry_run: bool = False, client=None, timeout: float = BUILD_TIMEOUT, log=print) -> dict:
    old = {}
    if out.exists():
        old = {e["template_sha256"]: e for e in json.loads(out.read_text(encoding="utf-8")).get("entries", [])}

    entries, counts = [], {"kept": 0, "new": 0, "failed": 0}
    for item in targets(svc, n_cohorts):
        t = template_for(svc, item["profile"])
        key = llm.template_key(t["text"])
        if dry_run:
            log(f"- {item['id']}  {item['label']}\n    {t['text']}")
            continue
        if key in old and not force:
            entries.append({**old[key], "id": item["id"], "label": item["label"]})
            counts["kept"] += 1
            continue
        text, reason = llm.generate(t["text"], t["suggested_product"], client=client, timeout=timeout)
        if text is None:
            counts["failed"] += 1
            detail = f" - {llm._state.last_error}" if reason.startswith("error:") and llm._state.last_error else ""
            log(f"✗ {item['id']}  {item['label']}: {reason}{detail} (template will be used)")
            if reason.startswith("error:") and counts["new"] == 0 and counts["failed"] >= 3:
                log("Stopping: the first calls all failed with an API error. File left unchanged; fix it, then re-run.")
                return {**counts, "stopped": True}
            continue
        counts["new"] += 1
        entries.append({
            "id": item["id"], "label": item["label"], "reviewed": False,
            "suggested_product": t["suggested_product"], "template_sha256": key,
            "template": t["text"], "text": text, "model": llm.model_name(),
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
        log(f"✓ {item['id']}  {item['label']}\n    {text}")

    if dry_run:
        return counts
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {"note": "Pre-built Claude rewrites (scripts/build_llm_cache.py). Served only when "
                       "\"reviewed\": true and the template hash matches. Shown with the AI-written tag.",
               "model_version": svc.model_versions["africa"], "entries": entries}
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return counts


def approve(out: Path) -> int:
    data = json.loads(out.read_text(encoding="utf-8"))
    for e in data["entries"]:
        e["reviewed"] = True
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(data["entries"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cohorts", default=str(DEFAULT_COHORTS),
                    help=f"how many top cohorts besides the presets: a number or 'all' (default {DEFAULT_COHORTS})")
    ap.add_argument("--out", type=Path, default=None, help=f"default artifacts/{LLM_PREBUILT_FILE}")
    ap.add_argument("--force", action="store_true", help="regenerate entries even if the template is unchanged")
    ap.add_argument("--dry-run", action="store_true", help="print the templates, call nothing")
    ap.add_argument("--approve", action="store_true", help="mark every entry in the file reviewed, then exit")
    args = ap.parse_args()

    svc = GreenLendService()
    out = args.out or svc.artifact_dir / LLM_PREBUILT_FILE
    if args.approve:
        print(f"marked {approve(out)} entries reviewed in {out}")
        return
    n = None if args.cohorts == "all" else int(args.cohorts)
    if not args.dry_run:
        os.environ["LLM_TIMEOUT"] = str(BUILD_TIMEOUT)   # no 3 s limit offline (HTTP timeout of the client)
        if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("LLM_API_KEY")):
            sys.exit("ANTHROPIC_API_KEY is not set (put it in .env and run via make, or export it)")
    counts = build(svc, out, n_cohorts=n, force=args.force, dry_run=args.dry_run)
    if not args.dry_run:
        print(f"\n{counts} -> {out}\nRead every new entry, then set \"reviewed\": true (or run --approve).")


if __name__ == "__main__":
    main()
