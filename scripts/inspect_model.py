#!/usr/bin/env python3
"""Show what is inside artifacts/model_a_africa.joblib.

Usage:
    python scripts/inspect_model.py                       # default model
    python scripts/inspect_model.py path/to/model.joblib
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from greenlend import schemas  # noqa: E402

path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "artifacts" / "model_a_africa.joblib"
pipe = joblib.load(path)
pre, model = pipe.named_steps["pre"], pipe.named_steps["model"]

print(f"== File: {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path} ({path.stat().st_size / 1e6:.1f} MB)\n")
print("== 1. Pipeline structure")
print(pipe, "\n")

print("== 2. Inputs the model expects (no gender)")
print("  categorical:", schemas.CAT_FEATURES)
print("  numeric:    ", schemas.NUM_FEATURES, "\n")

print("== 3. Encoder: categories learned per feature (rare ones grouped as 'infrequent')")
enc = pre.named_transformers_["cat"]
for col, cats, infreq in zip(schemas.CAT_FEATURES, enc.categories_, enc.infrequent_categories_):
    note = f"  → infrequent: {list(infreq)}" if infreq is not None else ""
    print(f"  {col:<24} {len(cats)} levels{note}")
names = pre.get_feature_names_out()
print(f"  → {len(names)} columns after one-hot encoding\n")

print("== 4. Model settings")
params = model.get_params()
for k in ["n_estimators", "learning_rate", "num_leaves", "min_child_samples", "scale_pos_weight", "random_state"]:
    if k in params:
        print(f"  {k:<18} {params[k]}")
print()

if hasattr(model, "booster_"):
    print("== 5. Feature importance (total gain, one-hot columns summed back to the original feature)")
    gain = pd.Series(model.booster_.feature_importance("gain"), index=names)
    def original(col: str) -> str:
        body = col.split("__", 1)[1]
        return next((f for f in schemas.MODEL_FEATURES if body == f or body.startswith(f + "_")), body)
    imp = gain.groupby(gain.index.map(original)).sum().sort_values(ascending=False)
    for feat, g in (imp / imp.sum()).items():
        print(f"  {feat:<24} {g:6.1%}  {'█' * int(g * 50)}")
    print()

print("== 6. Try it on two hand-made profiles")
examples = pd.DataFrame([
    {"country": "Kenya", "location_type": "Urban", "cellphone_access": "Yes", "household_size": 3,
     "age_of_respondent": 34, "relationship_with_head": "Head of Household",
     "marital_status": "Married/Living together", "education_level": "Secondary education",
     "job_type": "Self employed"},
    {"country": "Uganda", "location_type": "Rural", "cellphone_access": "No", "household_size": 7,
     "age_of_respondent": 52, "relationship_with_head": "Spouse",
     "marital_status": "Married/Living together", "education_level": "Primary education",
     "job_type": "Other Income"},
], index=["Urban trader, Kenya", "Rural spouse, Uganda"])
scores = pipe.predict_proba(examples[schemas.MODEL_FEATURES])[:, 1]

metrics_path = path.parent / "metrics.json"
bar = json.loads(metrics_path.read_text())["bankable_bar"] if metrics_path.exists() else None
for name, s in zip(examples.index, scores):
    seg = "" if bar is None else ("  → underserved_likely" if s >= bar else "  → low")
    print(f"  {name:<22} inclusion score {s * 100:5.1f} / 100{seg}")
if bar is not None:
    print(f"  (bankable_bar = {bar * 100:.1f}; a ranking score, not a probability)")
