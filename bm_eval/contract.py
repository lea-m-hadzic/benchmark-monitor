"""Common minimum output contract and readers.

Every experimental condition must produce, at minimum, one row per extracted number with:

    paper    (required)  arXiv id, DOI, OpenReview URL, or a title listed in the alias map
    method   (required)  as named in the paper
    score    (required)  as printed
    scope    (required)  split / subset / answer-key variant, or "" if the paper has only one
    metric   (required)  including the cutoff / tolerance where applicable
    location (optional)  table / figure / section; tie-breaker only
    notes    (optional)

Benchmarks may declare further *identity extensions* (e.g. base_model for IndustryOR, n_demos for
robotics); they are optional columns of the same file. "Required" means the column must exist; an
empty cell is allowed and is reported (it makes a match at most `partial`).
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

REQUIRED = ("paper", "method", "score", "scope", "metric")
OPTIONAL = ("location", "notes")
UNKNOWN_WORDS = {"", "unknown", "not stated", "unstated", "n/a", "na", "none given", "not reported", "?", "-", "—"}


def blank(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip().lower() in UNKNOWN_WORDS)


@dataclass
class Record:
    """One predicted (or reference) number in contract form. `extra` holds identity extensions and any
    richer condition-specific fields; `raw` keeps the source row for audit."""
    record_id: str
    paper: object
    method: str | None
    score: object                  # printed string or number; parsed by bm_eval.scores
    scope: str | None
    metric: str | None
    location: str | None = None
    notes: str | None = None
    extra: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)

    def get(self, name, default=None):
        if name in REQUIRED + OPTIONAL:
            return getattr(self, name)
        return self.extra.get(name, default)


def record_from_row(row: dict, record_id: str) -> Record:
    known = set(REQUIRED + OPTIONAL + ("record_id",))
    return Record(record_id=str(row.get("record_id") or record_id),
                  paper=row.get("paper"), method=row.get("method"), score=row.get("score"),
                  scope=row.get("scope"), metric=row.get("metric"), location=row.get("location"),
                  notes=row.get("notes"), extra={k: v for k, v in row.items() if k not in known}, raw=dict(row))


def missing_columns(columns) -> list[str]:
    return [c for c in REQUIRED if c not in set(columns)]


def read_predictions(path: Path) -> tuple[list[Record], list[str]]:
    """Read a contract file (.csv or .jsonl). Returns (records, missing_required_columns)."""
    path = Path(path)
    if path.suffix == ".jsonl":
        rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
        cols = set().union(*(r.keys() for r in rows)) if rows else set()
    else:
        with path.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            cols = set(reader.fieldnames or [])
    recs = [record_from_row(r, f"{path.name}:{i + 1}") for i, r in enumerate(rows)]
    return recs, missing_columns(cols)


def write_predictions(path: Path, records: list[Record], extra_columns=()) -> None:
    cols = list(REQUIRED + OPTIONAL) + ["record_id"] + list(extra_columns)
    with Path(path).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in records:
            row = {c: r.get(c) if c != "record_id" else r.record_id for c in cols}
            w.writerow({k: ("" if v is None else v) for k, v in row.items()})
