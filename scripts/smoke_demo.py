# import json
# m = json.load(open("artifacts/metrics.json"))
# p = m["priority"]

# print("bar_policy:", m["bar_policy"])
# print("bars by country:", m["bankable_bar_by_country"])
# print("global bar (reference):", m["bankable_bar"])

# print("X overall:", p["x_pct_unbanked_look_bankable"])      # ~0.0696
# print("X by country:", {c: v["x_pct"] for c, v in p["by_country"].items()})
# print("X sensitivity:", {q: v["x_pct"] for q, v in p["x_pct_sensitivity"].items()})
# print("cohorts kept/suppressed:",
#       p["suppression"]["n_cohorts_kept"], p["suppression"]["n_cohorts_suppressed"])

# from greenlend.service import get_service
# svc = get_service()
# for p in svc.presets():
#     r = svc.explain(p["profile"])
#     print(p["name"], r["inclusion_score"], r["segment"], r["suggested_product"])
#     print("  ", r["text"])

"""Manual end-to-end check of the GreenLend demo flow (Component A).

Run from the repo root:
    python scripts/smoke_demo.py            # summary output
    python scripts/smoke_demo.py -v         # also print every explanation
    python scripts/smoke_demo.py --country Rwanda

Exit code 0 = every hard check passed (warnings allowed), 1 = at least one failure.

Flow (mirrors the live demo):
  0. Health: no stubs left, per-country bars, versions match metrics.json
  1. Score + explain every preset customer; gender must not change anything
  2. Cohort list for one country: filter, order, size, units, data source
  3. Click-through: explain the representative profile of top / middle / bottom cohorts
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from greenlend.service import get_service

# --- tiny reporting helpers ----------------------------------------------------

FAILS: list[str] = []
WARNS: list[str] = []


def ok(msg: str) -> None:
    print(f"  PASS  {msg}")


def fail(msg: str) -> None:
    FAILS.append(msg)
    print(f"  FAIL  {msg}")


def warn(msg: str) -> None:
    WARNS.append(msg)
    print(f"  WARN  {msg}")


def check(cond: bool, msg: str) -> bool:
    (ok if cond else fail)(msg)
    return cond


def section(title: str) -> None:
    print(f"\n=== {title} " + "=" * max(0, 70 - len(title)))


# --- checks ----------------------------------------------------------------------

EXPECTED_PRODUCT_KEYWORDS = {
    # job_type -> keyword expected in suggested_product (rule order: formal job first)
    "Formally employed Government": "salary",
    "Formally employed Private": "salary",
    "Self employed": "loan",
    "Farming and Fishing": "loan",
}


def check_health(svc) -> None:
    section("0. Health")
    h = svc.health()
    print(json.dumps(h, indent=2))
    check(h.get("status") == "ok", "status == ok")
    check(h.get("stubs") == [], f"no stubs left (stubs={h.get('stubs')})")
    check(h.get("bar_policy") == "per_country", f"bar_policy == per_country (got {h.get('bar_policy')})")

    bars = h.get("bankable_bar_by_country", {})
    countries = {"Kenya", "Rwanda", "Tanzania", "Uganda"}
    check(set(bars) == countries, f"a bar for every country ({sorted(bars)})")
    check(all(0 < v < 1 for v in bars.values()), "every bar is in (0, 1)")

    metrics_path = Path(svc.artifact_dir) / "metrics.json"
    if metrics_path.exists():
        m = json.loads(metrics_path.read_text())
        check(h["model_versions"].get("africa") == m.get("model_version"),
              "model_version in /health matches metrics.json")
    else:
        warn("metrics.json not found next to the model; skipped version check")


def check_explanation(svc, profile: dict, label: str, verbose: bool) -> dict | None:
    try:
        r = svc.explain(profile)
    except Exception as e:  # noqa: BLE001 - report any failure, keep going
        fail(f"{label}: explain() raised {type(e).__name__}: {e}")
        return None

    try:
        json.dumps(r)
        ok(f"{label}: response is JSON-serialisable")
    except TypeError as e:
        fail(f"{label}: response not JSON-serialisable ({e})")

    s, bar = r.get("inclusion_score"), r.get("bankable_bar")
    check(isinstance(s, float) and 0 <= s <= 1, f"{label}: inclusion_score is a float in [0, 1] ({s})")
    check(r.get("score_type") == "ranking_score", f"{label}: score_type == ranking_score")
    check(bar == round(svc.bar_for(profile["country"]), 4),
          f"{label}: bankable_bar is the {profile['country']} bar ({bar})")

    expected_segment = "underserved_likely" if s >= svc.bar_for(profile["country"]) else "low"
    check(r.get("segment") == expected_segment, f"{label}: segment == {expected_segment}")

    pos, neg = r.get("positives", []), r.get("negatives", [])
    check(len(pos) <= 3 and len(neg) <= 3, f"{label}: at most 3 positives / 3 negatives")
    check(all(x["impact"] > 0 for x in pos), f"{label}: every positive has impact > 0")
    check(all(x["impact"] < 0 for x in neg), f"{label}: every negative has impact < 0")
    check([x["impact"] for x in pos] == sorted((x["impact"] for x in pos), reverse=True),
          f"{label}: positives sorted by impact")
    check([x["impact"] for x in neg] == sorted(x["impact"] for x in neg),
          f"{label}: negatives sorted by impact")

    text = r.get("text", "")
    check(bool(text) and "[placeholder" not in text and "None" not in text,
          f"{label}: text is filled in (no placeholder / None)")
    # The text states the side of the bar ("… at or above the bankable bar …" / "… below …").
    # An LLM rewrite may rephrase it, so a mismatch is only a warning.
    side = "at or above" if r.get("segment") == "underserved_likely" else "below"
    if side not in text.lower():
        warn(f"{label}: text does not say the score is '{side}' the bar, as the segment suggests")

    check(r.get("source") in {"template", "llm"}, f"{label}: source is template/llm ({r.get('source')})")

    kw = EXPECTED_PRODUCT_KEYWORDS.get(profile.get("job_type"))
    if kw:
        check(kw in r.get("suggested_product", "").lower(),
              f"{label}: {profile['job_type']} -> product mentions '{kw}' ({r.get('suggested_product')})")

    # gender must change nothing
    try:
        r_g = svc.explain({**profile, "gender_of_respondent": "Female"})
        check(r_g == r, f"{label}: adding gender changes nothing")
    except Exception as e:  # noqa: BLE001
        fail(f"{label}: explain() with gender raised {type(e).__name__}: {e}")

    if verbose:
        print(f"        score={s:.3f}  bar={bar}  segment={r.get('segment')}")
        print(f"        + {[x['phrase'] for x in pos]}")
        print(f"        - {[x['phrase'] for x in neg]}")
        print(f"        product: {r.get('suggested_product')}")
        print(f"        text: {text}")
    return r


def check_presets(svc, verbose: bool) -> None:
    section("1. Preset customers: score + explain")
    presets = svc.presets()
    check(len(presets) >= 3, f"at least 3 presets ({len(presets)})")
    for i, p in enumerate(presets):
        name = p.get("name") or p.get("label") or f"preset[{i}]"
        prof = p["profile"]
        print(f"\n  -- {name} | {prof['country']} | {prof['location_type']} | {prof['job_type']}")
        check_explanation(svc, prof, name, verbose)


def check_cohorts(svc, country: str) -> list[dict]:
    section(f"2. Cohorts for {country}")
    rows = svc.cohorts(country=country, limit=1000)
    if not check(len(rows) > 0, f"{country} has cohorts ({len(rows)})"):
        return rows

    print(f"\n  {'cohort_id':<48} {'n':>5} {'share':>7} {'avg':>5} {'people':>7}  product")
    for c in rows[:10]:
        people = c["share_look_bankable"] * c["n_unbanked"]
        print(f"  {c['cohort_id']:<48} {c['n_unbanked']:>5} {c['share_look_bankable']:>7.1%} "
              f"{c['avg_score']:>5.2f} {people:>7.0f}  {c['suggested_product']}")
    if len(rows) > 10:
        print(f"  ... {len(rows) - 10} more")
    print()

    check(all(c["country"] == country for c in rows), f"only {country} rows")
    people = [c["share_look_bankable"] * c["n_unbanked"] for c in rows]
    check(people == sorted(people, reverse=True), "sorted by estimated bankable people (share × n)")
    check(all(c["n_unbanked"] >= 20 for c in rows), "every cohort has n_unbanked >= 20")
    check(all(0 <= c["share_look_bankable"] <= 1 for c in rows), "share_look_bankable in [0, 1]")
    check(all(0 <= c["avg_score"] <= 1 for c in rows), "avg_score in [0, 1]")
    check(all(c["data_source"] != "stub_example" for c in rows), "real data, not stub rows")
    try:
        json.dumps(rows)
        ok("cohort rows are JSON-serialisable")
    except TypeError as e:
        fail(f"cohort rows not JSON-serialisable ({e})")

    # plausibility: phone + urban cohorts should beat rural no-phone cohorts on average
    def mean_share(pred):
        xs = [c["share_look_bankable"] for c in rows if pred(c)]
        return sum(xs) / len(xs) if xs else None

    hi = mean_share(lambda c: c["location_type"] == "Urban" and c["cellphone_access"] == "Yes")
    lo = mean_share(lambda c: c["location_type"] == "Rural" and c["cellphone_access"] == "No")
    if hi is not None and lo is not None:
        if hi > lo:
            ok(f"urban+phone cohorts ({hi:.1%}) > rural+no-phone cohorts ({lo:.1%})")
        else:
            warn(f"urban+phone ({hi:.1%}) not above rural+no-phone ({lo:.1%}); check the model/cohorts")

    # rural campaign filter
    rural = svc.cohorts(country=country, location="Rural", limit=1000)
    check(all(c["location_type"] == "Rural" for c in rural), f"location=Rural filter works ({len(rural)} rows)")
    r_people = [c["share_look_bankable"] * c["n_unbanked"] for c in rural]
    check(r_people == sorted(r_people, reverse=True), "rural list is sorted too")

    # limit
    check(len(svc.cohorts(country=country, limit=3)) <= 3, "limit=3 returns at most 3 rows")
    return rows


def check_click_through(svc, rows: list[dict], verbose: bool) -> None:
    section("3. Click a cohort -> explain its representative profile")
    if not rows:
        warn("no cohorts to click through")
        return
    picks = {"top": rows[0], "middle": rows[len(rows) // 2], "bottom": rows[-1]}
    for where, c in picks.items():
        rep = c["representative_profile"]
        label = f"{where} cohort {c['cohort_id']}"
        print(f"\n  -- {label}  (share={c['share_look_bankable']:.1%}, avg={c['avg_score']:.2f})")

        for k in ("country", "location_type", "cellphone_access", "job_type"):
            check(rep.get(k) == c[k], f"{where}: representative_profile.{k} matches the cohort ({rep.get(k)})")

        e = check_explanation(svc, rep, f"{where} rep", verbose)
        if e is None:
            continue

        check(e["suggested_product"] == c["suggested_product"],
              f"{where}: product matches the cohort ({e['suggested_product']})")

        diff = abs(e["inclusion_score"] - c["avg_score"])
        msg = f"{where}: |rep score {e['inclusion_score']:.2f} - cohort avg {c['avg_score']:.2f}| = {diff:.2f}"
        if diff <= 0.15:
            ok(msg + " (same ballpark)")
        elif diff <= 0.30:
            warn(msg + " (acceptable; mixed cohort?)")
        else:
            fail(msg + " (too far: check representative_profile or model/cohort versions)")

        share = c["share_look_bankable"]
        if share > 0.30 and e["segment"] != "underserved_likely":
            warn(f"{where}: high-share cohort ({share:.0%}) but representative is '{e['segment']}'")
        if share < 0.02 and e["segment"] != "low":
            warn(f"{where}: near-zero-share cohort ({share:.1%}) but representative is '{e['segment']}'")


# --- main -----------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--country", default="Kenya", choices=["Kenya", "Rwanda", "Tanzania", "Uganda"])
    ap.add_argument("-v", "--verbose", action="store_true", help="print every explanation")
    args = ap.parse_args()

    svc = get_service()
    check_health(svc)
    check_presets(svc, args.verbose)
    rows = check_cohorts(svc, args.country)
    check_click_through(svc, rows, args.verbose)

    section("Summary")
    print(f"  {len(FAILS)} failure(s), {len(WARNS)} warning(s)")
    for f in FAILS:
        print(f"  FAIL  {f}")
    for w in WARNS:
        print(f"  WARN  {w}")
    print("\n  DEMO FLOW OK" if not FAILS else "\n  DEMO FLOW HAS FAILURES")
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())