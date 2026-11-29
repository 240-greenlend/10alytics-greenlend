"""Step 13: Global Findex 2025 microdata → harmonised features for A-Global.

Reads only the allowed columns (PLAN.md §2.2). Columns that follow from having an
account (`account_*`, `borrowed`, `saved`, `receive_*`, all `fin*` / `fh*`, …) are
never read, so they cannot leak into the model.

Output (local only, under data/processed/): data/processed/findex_clean.parquet

Usage:
    python -m greenlend.etl_findex
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from greenlend import schemas

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = ROOT / "dataset" / "findex_microdata_2025_labelled_update112425.csv"
DEFAULT_OUTPUT = ROOT / "data" / "processed" / "findex_clean.parquet"
DATA_SOURCE = "worldbank_findex_2025_microdata"

# The only raw columns we read. Everything else stays on disk.
RAW_COLUMNS = ["economy", "economycode", "regionwb", "wpid_random", "wgt", "female", "age",
               "educ", "inc_q", "emp_in", "urbanicity", "con1", "account"]
LEAKY_PREFIXES = ("account_", "dig_account", "borrowed", "saved", "receive_", "merchantpay",
                  "pay_utilities", "domestic_remittances", "anydigpayment", "fin", "fh")

URBANICITY = {1: "Rural", 2: "Urban"}
PHONE = {1: "Yes", 2: "No"}               # con1; 3 = don't know, 4 = refused → Unknown
EDUC = {1: "Primary or less", 2: "Secondary", 3: "Tertiary"}
EMP_IN = {1: "In workforce", 2: "Out of workforce"}
INC_Q = {1: "Q1 (poorest)", 2: "Q2", 3: "Q3", 4: "Q4", 5: "Q5 (richest)"}
FEMALE = {1: "Female", 2: "Male"}

OUTPUT_COLUMNS = ["profile_id", "economy_name", "region", *schemas.GLOBAL_FEATURES,
                  "gender", "wgt", schemas.GLOBAL_TARGET]

CLEAN_SCHEMA = pa.DataFrameSchema(
    {
        "profile_id": pa.Column(str, unique=True),
        "economy_name": pa.Column(str),
        "region": pa.Column(str),
        "economy": pa.Column(str, pa.Check.str_length(3, 3)),
        **{c: pa.Column(str, pa.Check.isin(v)) for c, v in schemas.GLOBAL_CATEGORIES.items()},
        "age": pa.Column(int, pa.Check.in_range(*schemas.GLOBAL_AGE_RANGE)),
        "gender": pa.Column(str, pa.Check.isin(["Female", "Male"])),
        "wgt": pa.Column(float, pa.Check.gt(0)),
        schemas.GLOBAL_TARGET: pa.Column(int, pa.Check.isin([0, 1])),
    },
    strict=True, ordered=True, coerce=True, name="findex_clean",
)


def load_raw(path: Path | str = DEFAULT_INPUT) -> pd.DataFrame:
    return pd.read_csv(path, usecols=RAW_COLUMNS, low_memory=False)


def _map(series: pd.Series, mapping: dict) -> pd.Series:
    """Map codes to labels; any other code (DK, refused, missing) → Unknown."""
    return series.map(mapping).fillna(schemas.UNKNOWN)


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    assert not any(c.startswith(LEAKY_PREFIXES) for c in raw.columns if c != "account"), \
        "account-derived columns must not be read"
    df = pd.DataFrame({
        "profile_id": raw["economycode"].astype(str) + "_" + raw["wpid_random"].astype(str),
        "economy_name": raw["economy"].astype(str),
        "region": raw["regionwb"].astype(str),
        "economy": raw["economycode"].astype(str),
        "location_type": _map(raw["urbanicity"], URBANICITY),
        "phone": _map(raw["con1"], PHONE),
        "education": _map(raw["educ"], EDUC),
        "work": _map(raw["emp_in"], EMP_IN),
        "income": _map(raw["inc_q"], INC_Q),
        "age": raw["age"],
        "gender": raw["female"].map(FEMALE),
        "wgt": raw["wgt"],
        schemas.GLOBAL_TARGET: raw["account"],
    })
    # Age is the only numeric feature: drop rows without it (or without gender), and count them.
    keep = df["age"].notna() & df["gender"].notna()
    report = {
        "rows_raw": int(len(df)),
        "rows_dropped_missing_age_gender": int((~keep).sum()),
        "economies": int(df["economy"].nunique()),
        "unknown_share": {c: float((df[c] == schemas.UNKNOWN).mean()) for c in schemas.GLOBAL_CATEGORIES},
    }
    df = df[keep].copy()
    df["age"] = df["age"].astype(int)
    df = CLEAN_SCHEMA.validate(df[OUTPUT_COLUMNS], lazy=True)
    report["rows_clean"] = int(len(df))
    return df.reset_index(drop=True), report


def run(input_path: Path | str = DEFAULT_INPUT, output_path: Path | str = DEFAULT_OUTPUT) -> dict:
    df, report = clean(load_raw(input_path))
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output_path, index=False)
    print(f"Findex 2025: {report['rows_clean']:,} rows · {report['economies']} economies · "
          f"dropped {report['rows_dropped_missing_age_gender']:,} (missing age/gender) · "
          f"Unknown: " + ", ".join(f"{k} {v:.1%}" for k, v in report["unknown_share"].items())
          + f" → {output_path}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Findex 2025 ETL for A-Global (Step 13)")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    run(args.input, args.output)


if __name__ == "__main__":
    main()
