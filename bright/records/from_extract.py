"""Convert AI extraction drafts (raw_extracts/<paper>.json) into schema v0 records.

The raw drafts keep the extractor's quotes, locations and quoted rows. Frame values are set here explicitly, per
record, by the normaliser (schema.md vocabulary). Wherever a value comes from a raw field, its quote and
location are carried over.
"""
import json
from pathlib import Path

from records.common import F, rec

RAW = Path(__file__).resolve().parent / "raw_extracts"
CORRECTION_DATE = "2026-11-07"

GPT4REL = {"type": "released_reasoning", "generator": "gpt-4-0125-preview", "prompt": "bright_default"}
ORIGINAL = {"type": "original"}
DATASETS = {"bio": "biology", "biology": "biology", "earth": "earth_science", "earth_science": "earth_science",
            "econ": "economics", "economics": "economics", "psy": "psychology", "psychology": "psychology",
            "rob": "robotics", "robotics": "robotics", "stack": "stackoverflow", "stackoverflow": "stackoverflow",
            "sus": "sustainable_living", "sustainable_living": "sustainable_living", "leet": "leetcode",
            "leetcode": "leetcode", "pony": "pony", "aops": "aops", "theoq": "theoremqa_questions",
            "theoremqa_questions": "theoremqa_questions", "theot": "theoremqa_theorems",
            "theoremqa_theorems": "theoremqa_theorems"}


def raw_records(short):
    return json.loads((RAW / f"{short}.json").read_text())["records"]


def _ev(raw, key):
    f = raw.get(key)
    if not isinstance(f, dict):
        return {}
    return {k: f[k] for k in ("quote", "location", "inference") if f.get(k)}


def carry(raw, key, value, status, **extra):
    """F() with the raw field's quote/location/inference carried over (extra overrides)."""
    ev = _ev(raw, key)
    ev.update({k: v for k, v in extra.items() if v is not None})
    return F(value, status, ev.get("quote"), ev.get("location"), ev.get("inference"), ev.get("presumption"))


def scope_from(raw):
    s = raw.get("subset") or {}
    v = str(s.get("value", "")).lower().strip()
    status = s.get("status", "unknown")
    status = "stated" if status in {"stated", "strongly_inferred"} else status
    if v == "avg12":
        return carry(raw, "subset", {"kind": "aggregate", "name": "avg12", "n_datasets": 12, "weighting": "macro"}, status)
    name = DATASETS.get(v)
    assert name, f"unmapped subset {v!r}"
    return carry(raw, "subset", {"kind": "dataset", "name": name}, "stated")


def revision_by_date(paper):
    assert paper["date"] < CORRECTION_DATE
    return F("pre_correction", "strongly_inferred",
             inference=f"Paper version dated {paper['date']} predates the {CORRECTION_DATE} label correction; "
                       "which earlier HF upload was used is not stated.")


def convert(raw, record_id, paper, row_role, stages, *, method=None, **fields):
    m = raw.get("metric") or {}
    mv = str(m.get("value", "")).lower().replace(" ", "")
    assert mv in {"ndcg@10"}, mv
    ds = raw.get("document_setting") or {}
    scope = scope_from(raw)
    sv = scope["value"]
    if ds.get("status") in {None, "unknown", "weakly_inferred"} and (
            sv.get("name") == "avg12" or sv.get("name") in {"leetcode", "aops", "theoremqa_questions", "theoremqa_theorems"}):
        # long_documents does not exist for leetcode/aops/theoremqa, so a 12-dataset average or a cell from those
        # datasets can only come from the passage ('short') setting.
        ds = {"value": "short", "status": "strongly_inferred"}
        raw = dict(raw, document_setting=dict(raw.get("document_setting") or {}, inference=
                   "long_documents does not exist for leetcode/aops/theoremqa, so this scope can only be the short setting."))
    d = dict(
        scope=scope,
        metric=carry(raw, "metric", mv, m.get("status", "unknown") if m.get("status") != "weakly_inferred" else "weakly_inferred"),
        document_setting=carry(raw, "document_setting", ds.get("value") if ds.get("status") != "unknown" else None,
                               ds.get("status", "unknown")),
        dataset_revision=revision_by_date(paper),
        excluded_ids_applied=carry(raw, "excluded_ids_applied", None, "unknown"),
        selection_protocol=F(None, "unknown", presumption="PB2",
                             inference="No runs, seeds or sampling over test queries reported."),
        adjudication={"status": "ai_verified_pending_human", "confidence": "medium", "date": "2026-11-16",
                      "verified_by": "AI extractor (scratch draft) + AI normaliser; headline cells re-checked against cached paper"},
    )
    d.update(fields)
    return rec(record_id, paper, method or raw.get("method"), raw["system_config"], row_role, raw["score_printed"],
               raw["source"], raw["quoted_row"], stages, notes=raw.get("notes") or None,
               base_model=raw.get("base_model") if isinstance(raw.get("base_model"), str) else None, **d)
