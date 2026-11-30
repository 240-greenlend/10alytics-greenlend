"""FastAPI wrapper around greenlend.service (Step 9).

Thin on purpose: every endpoint validates input, calls ONE service method and
returns its dict untouched. No scoring logic lives here, so the API and the
Streamlit local fallback always give the same answer.
Contract: docs/api_contract.md. Field names are final; do not rename them here.

Run:  uvicorn greenlend.api:app --reload      (or `make api`)
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Literal, Union

from fastapi import FastAPI, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag

from greenlend import schemas
from greenlend.service import (
    InvalidProfileError,
    UnknownModelError,
    get_service,
)

DECISIONS_DB_ENV = "DECISIONS_DB"  # override for tests; default artifacts/decisions.sqlite


# --- Input models ---------------------------------------------------------------
# Literal[...] fields are built from schemas.py, never typed by hand, so the API
# accepts exactly the values the model was trained on (dataset typos included).

class ProfileIn(BaseModel):
    """One person's 9 model features. Gender is NOT a field: extra="forbid" turns
    any unknown key (gender_of_respondent included) into a 422."""

    model_config = ConfigDict(extra="forbid")

    country: Literal[tuple(schemas.COUNTRIES)]  # type: ignore[valid-type]
    location_type: Literal[tuple(schemas.LOCATION)]  # type: ignore[valid-type]
    cellphone_access: Literal[tuple(schemas.YES_NO)]  # type: ignore[valid-type]
    relationship_with_head: Literal[tuple(schemas.RELATIONSHIP)]  # type: ignore[valid-type]
    marital_status: Literal[tuple(schemas.MARITAL)]  # type: ignore[valid-type]
    education_level: Literal[tuple(schemas.EDUCATION)]  # type: ignore[valid-type]
    job_type: Literal[tuple(schemas.JOB)]  # type: ignore[valid-type]
    age_of_respondent: int = Field(strict=True, ge=schemas.AGE_RANGE[0], le=schemas.AGE_RANGE[1])
    household_size: int = Field(strict=True, ge=schemas.HOUSEHOLD_RANGE[0], le=schemas.HOUSEHOLD_RANGE[1])
    model: Literal["africa", "global"] = "africa"

    def features(self) -> dict[str, Any]:
        """The 9 profile fields, without `model`."""
        return self.model_dump(exclude={"model"})


class GlobalProfileIn(BaseModel):
    """A-Global (Step 13): the 7 Findex 2025 features, sent with model="global".

    Different field names from ProfileIn on purpose (Findex has no job type or household
    role), so a Zindi profile sent with model="global" is a 422, not a silent mismatch.
    `economy` is an ISO3 code; the service checks it against the 140 trained economies
    (GET /economies). extra="forbid": gender is still rejected."""

    model_config = ConfigDict(extra="forbid", protected_namespaces=())

    model: Literal["global"]
    economy: str = Field(pattern=r"^[A-Z]{3}$")
    location_type: Literal[tuple(schemas.GLOBAL_CATEGORIES["location_type"])]  # type: ignore[valid-type]
    phone: Literal[tuple(schemas.GLOBAL_CATEGORIES["phone"])]  # type: ignore[valid-type]
    education: Literal[tuple(schemas.GLOBAL_CATEGORIES["education"])]  # type: ignore[valid-type]
    work: Literal[tuple(schemas.GLOBAL_CATEGORIES["work"])]  # type: ignore[valid-type]
    income: Literal[tuple(schemas.GLOBAL_CATEGORIES["income"])]  # type: ignore[valid-type]
    age: int = Field(strict=True, ge=schemas.GLOBAL_AGE_RANGE[0], le=schemas.GLOBAL_AGE_RANGE[1])

    def features(self) -> dict[str, Any]:
        """The 7 profile fields, without `model`."""
        return self.model_dump(exclude={"model"})


def _which_model(body: Any) -> str:
    """Pick the input model from `model`: "global" → GlobalProfileIn, anything else → ProfileIn
    (so Model A Africa requests and their 422s are exactly as before)."""
    value = body.get("model") if isinstance(body, dict) else getattr(body, "model", None)
    return "global" if value == "global" else "africa"


ScoreBody = Annotated[
    Union[Annotated[ProfileIn, Tag("africa")], Annotated[GlobalProfileIn, Tag("global")]],
    Discriminator(_which_model),
]


class DecisionIn(BaseModel):
    """A loan officer's call on one subject. Stores the subject id only, never a profile."""

    model_config = ConfigDict(extra="forbid", protected_namespaces=())

    subject_id: str = Field(min_length=1, max_length=120)  # preset id or cohort_id
    decision: Literal["accept", "edit", "reject"]
    edited_text: str | None = Field(default=None, max_length=5000)
    officer: str | None = Field(default=None, max_length=120)
    model_version: str = Field(min_length=1, max_length=120)


class DecisionOut(BaseModel):
    id: int
    saved_at: str


class DecisionRow(BaseModel):
    """One saved decision, as returned by GET /decisions. No profile data exists to return."""

    id: int
    subject_id: str
    decision: str
    edited_text: str | None
    officer: str | None
    model_version: str
    saved_at: str


# --- SQLite for /decisions ------------------------------------------------------

def _db_path() -> Path:
    override = os.environ.get(DECISIONS_DB_ENV)
    return Path(override) if override else get_service().artifact_dir / "decisions.sqlite"


def _init_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as con, con:
        con.execute(
            """CREATE TABLE IF NOT EXISTS decisions (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   subject_id TEXT NOT NULL,
                   decision TEXT NOT NULL,
                   edited_text TEXT,
                   officer TEXT,
                   model_version TEXT NOT NULL,
                   saved_at TEXT NOT NULL)"""
        )


# --- App ------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    get_service()  # fail at startup, not on the first request, if artifacts are broken
    _init_db(_db_path())
    yield


app = FastAPI(
    title="GreenLend API",
    version="1.0.0",
    description="Thin wrapper over greenlend.service. See docs/api_contract.md.",
    lifespan=lifespan,
)

app.add_middleware(  # demo setting: any origin, no cookies
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def _validation(_, exc: RequestValidationError) -> JSONResponse:
    """FastAPI's default 422, minus the union tag ScoreBody adds to `loc`, so errors still
    read ["body", "country"] (as before Step 13), not ["body", "africa", "country"]."""
    errors = []
    for err in exc.errors():
        loc = list(err.get("loc", ()))
        if len(loc) > 1 and loc[0] == "body" and loc[1] in ("africa", "global"):
            del loc[1]
        errors.append({**err, "loc": loc})
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


@app.exception_handler(InvalidProfileError)
async def _invalid_profile(_, exc: InvalidProfileError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(UnknownModelError)
async def _unknown_model(_, exc: UnknownModelError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.get("/health")
def health() -> dict[str, Any]:
    return get_service().health()


@app.post("/score")
def score(body: ScoreBody) -> dict[str, Any]:
    return get_service().score(body.features(), model=body.model)


@app.post("/explain")
def explain(body: ScoreBody) -> dict[str, Any]:
    return get_service().explain(body.features(), model=body.model)


@app.get("/economies")
def economies() -> list[dict[str, Any]]:
    """Economies accepted by model="global" (ISO3, name, bar). Empty if A-Global is not loaded."""
    return get_service().economies_list()


@app.get("/cohorts")
def cohorts(
    country: Literal[tuple(schemas.COUNTRIES)] | None = None,  # type: ignore[valid-type]
    location: Literal[tuple(schemas.LOCATION)] | None = None,  # type: ignore[valid-type]
    phone: Literal[tuple(schemas.YES_NO)] | None = None,  # type: ignore[valid-type]
    job: Literal[tuple(schemas.JOB)] | None = None,  # type: ignore[valid-type]
    limit: int = Query(50, ge=0, le=500),
) -> list[dict[str, Any]]:
    return get_service().cohorts(country=country, location=location, phone=phone, job=job, limit=limit)


@app.get("/presets")
def presets() -> list[dict[str, Any]]:
    return get_service().presets()


@app.post("/decisions", response_model=DecisionOut)
def decisions(body: DecisionIn) -> DecisionOut:
    saved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with closing(sqlite3.connect(_db_path())) as con, con:
            cur = con.execute(
                "INSERT INTO decisions (subject_id, decision, edited_text, officer, model_version, saved_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (body.subject_id, body.decision, body.edited_text, body.officer, body.model_version, saved_at),
            )
            row_id = int(cur.lastrowid)
    except sqlite3.Error as exc:
        raise HTTPException(status_code=503, detail="decision store unavailable") from exc
    return DecisionOut(id=row_id, saved_at=saved_at)


@app.get("/decisions", response_model=list[DecisionRow])
def decision_history(
    officer: str = Query(min_length=1, max_length=120),
    limit: int = Query(default=50, ge=1, le=500),
) -> list[DecisionRow]:
    """One officer's decisions, newest first. Public in this demo: anyone who knows a
    name can list that officer's subject ids and calls (see docs/LIMITS.md)."""
    try:
        with closing(sqlite3.connect(_db_path())) as con:
            con.row_factory = sqlite3.Row
            rows = con.execute(
                "SELECT id, subject_id, decision, edited_text, officer, model_version, saved_at "
                "FROM decisions WHERE officer = ? ORDER BY id DESC LIMIT ?",
                (officer, limit),
            ).fetchall()
    except sqlite3.Error as exc:
        raise HTTPException(status_code=503, detail="decision store unavailable") from exc
    return [DecisionRow(**dict(r)) for r in rows]
