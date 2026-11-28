"""Step 3: Zindi "Financial Inclusion in Africa" ETL.

Reads the raw Train CSV, cleans it, validates it with Pandera and writes
data/processed/zindi_clean.parquet.

Encoding is NOT done here: it lives inside the model Pipeline (Step 5), so
training and the API share exactly the same transformation.

Usage:
    python -m greenlend.etl_zindi
    python -m greenlend.etl_zindi --input path/to/Train.csv --output out.parquet
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from greenlend import schemas

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = ROOT / "dataset" / "Financial_Inclusion_in_Africa_Train.csv"
DEFAULT_OUTPUT = ROOT / "data" / "processed" / "zindi_clean.parquet"

OUTPUT_COLUMNS: list[str] = (
    ["profile_id", "uniqueid"]
    + schemas.MODEL_FEATURES
    + list(schemas.AUDIT_ONLY)
    + [schemas.TARGET]
)


def _column_specs() -> dict[str, pa.Column]:
    specs: dict[str, pa.Column] = {
        "profile_id": pa.Column(str, unique=True, nullable=False),
        "uniqueid": pa.Column(str, nullable=False),
        "household_size": pa.Column(int, pa.Check.in_range(*schemas.HOUSEHOLD_RANGE)),
        "age_of_respondent": pa.Column(int, pa.Check.in_range(*schemas.AGE_RANGE)),
        schemas.TARGET: pa.Column(int, pa.Check.isin([0, 1])),
    }
    for name, values in {**schemas.CATEGORIES, **schemas.AUDIT_ONLY}.items():
        specs[name] = pa.Column(str, pa.Check.isin(values), nullable=False)
    # Same order as OUTPUT_COLUMNS, because the schema is `ordered=True`.
    return {name: specs[name] for name in OUTPUT_COLUMNS}


CLEAN_SCHEMA = pa.DataFrameSchema(
    _column_specs(),
    strict=True,  # no unexpected columns may slip into the model data
    ordered=True,
    coerce=True,
    name="zindi_clean",
)


def load_raw(path: Path | str = DEFAULT_INPUT) -> pd.DataFrame:
    return pd.read_csv(path)


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    """Turn raw Zindi rows into the validated model table."""
    df = raw.copy()

    # Strip stray whitespace from every text column.
    for col in df.select_dtypes(include=["object", "string"]).columns:
        df[col] = df[col].astype(str).str.strip()

    if schemas.TARGET not in df:
        raise ValueError(f"'{schemas.TARGET}' missing: this ETL is for the labelled Train file")
    unknown_target = set(df[schemas.TARGET].unique()) - set(schemas.TARGET_MAP)
    if unknown_target:
        raise ValueError(f"Unexpected {schemas.TARGET} values: {unknown_target}")
    df[schemas.TARGET] = df[schemas.TARGET].map(schemas.TARGET_MAP)

    # uniqueid repeats across countries, so the key combines both.
    df["profile_id"] = [schemas.make_profile_id(c, u) for c, u in zip(df["country"], df["uniqueid"])]

    df = df[OUTPUT_COLUMNS]
    return CLEAN_SCHEMA.validate(df, lazy=True)  # lazy: report every failure at once


def run(input_path: Path | str = DEFAULT_INPUT, output_path: Path | str = DEFAULT_OUTPUT) -> pd.DataFrame:
    df = clean(load_raw(input_path))
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output_path, index=False)
    return df


def _summary(df: pd.DataFrame) -> str:
    rate = df.groupby("country")[schemas.TARGET].agg(["size", "mean"])
    lines = [f"{len(df):,} rows · account rate {df[schemas.TARGET].mean():.1%}"]
    lines += [f"  {c:<9} {int(n):>6,} rows · {m:.1%}" for c, (n, m) in rate.iterrows()]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", default=DEFAULT_INPUT)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    df = run(args.input, args.output)
    print(f"Wrote {args.output}\n{_summary(df)}")


if __name__ == "__main__":
    main()
