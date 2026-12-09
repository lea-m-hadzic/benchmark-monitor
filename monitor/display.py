"""Display helpers that turn a reference/operational record into the dictionary the monitor UI renders.

Values are formatted for display only; every verdict, group and rank comes from the
IndustryOR evaluator (``industryor/pipeline/comparability.py``), imported read-only via ``monitor.core``.
"""
from __future__ import annotations

import math

from monitor.core import C

SETTINGS = ["problem_set", "n_problems", "answer_key", "metric", "tolerance", "grading_overrides",
            "sampling_protocol", "test_contact"]
STATUS_LABEL = {"stated": "stated", "strongly_inferred": "inferred", "weakly_inferred": "weakly inferred",
                "unknown": "unknown", "conflicting": "conflicting"}


def fmt_value(fname, v):
    if v is None:
        return "not reported"
    if fname == "problem_set":
        return C._PS.get(v, str(v))
    if fname == "answer_key":
        return C._KEY.get(v, str(v).replace("paper-own-correction:", "own corrected key of "))
    if fname == "metric":
        return "accuracy (optimal value)" if v == C.ACCURACY else str(v).replace("_", " ")
    if fname == "tolerance":
        t, x = v.get("type"), v.get("value")
        band = C.tolerance_band(v)
        if t == "exact":
            s = "exact match"
        elif t == "exact_after_rounding":
            s = "exact after rounding"
        elif t == "relative" and x is not None:
            s = f"{x * 100:g} % relative" if x >= 1e-3 else f"1e{round(math.log10(x))} relative"
        elif t == "absolute" and x is not None:
            s = f"{x:g} absolute"
        else:
            s = t.replace("_", " ") + (f" {x:g}" if x is not None else "")
        return s + (f"  ({band} band)" if band else "")
    if fname == "grading_overrides":
        return "none" if not v else "; ".join(str(x).replace("_", " ") for x in v)
    if fname == "sampling_protocol":
        cls = v.get("class")
        if cls == "P1":
            return "single attempt"
        if cls == "P3":
            return f"best of {v.get('k')} runs (selected on test accuracy)"
        if cls == "P2":
            return f"selection among {v.get('k')} samples"
        return str(cls)
    if fname == "test_contact":
        return "none" if v == "none" else str(v).replace("_", " ")
    return str(v)


def field_entry(rec, fname):
    f = rec.get(fname) or {"status": "unknown", "value": None}
    st = f.get("status", "unknown")
    val = f.get("value")
    if st == "conflicting" and isinstance(val, list):
        shown = " vs ".join(fmt_value(fname, x) for x in val)
    elif fname == "grading_overrides" and st == "unknown":
        shown = "none stated (read as none)"
    elif st in {"unknown", "weakly_inferred"} and val is None:
        shown = "not reported"
    else:
        shown = fmt_value(fname, val)
    pr = f.get("presumption")
    presumed = None
    if pr in C.PRESUMED and st in {"unknown", "weakly_inferred"}:
        presumed = fmt_value(fname, C.PRESUMED[pr][1])
    return {
        "field": fname, "label": C.FIELD_LABEL.get(fname, fname), "status": st,
        "status_label": STATUS_LABEL.get(st, st), "value": shown,
        "quote": f.get("quote"), "location": f.get("location"), "inference": f.get("inference"),
        "presumption": pr if presumed else None, "presumed_value": presumed,
    }


def record_entry(r):
    bm = (r.get("base_model") or {}).get("value")
    runner = (r.get("runner") or {}).get("value")
    origin = (r.get("origin") or {}).get("value")
    return {
        "id": r["record_id"], "method": r["method"], "base_model": bm,
        "score": r["score_printed"], "score_num": C.score_of(r),
        "paper": r["paper"]["short_name"], "arxiv": r["paper"]["id"].replace("arXiv:", "") + (r["paper"].get("version") or ""),
        "table": r["source"]["table"], "row": r["source"].get("row"), "column": r["source"].get("column"),
        "runner": runner, "origin": origin,
        "settings": [field_entry(r, f) for f in SETTINGS],
    }
