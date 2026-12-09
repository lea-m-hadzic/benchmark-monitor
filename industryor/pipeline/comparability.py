"""Executable version of ``comparability_rules.md``.

    comparable(a, b, view="strict") -> Verdict(verdict, reasons, flags)
    comparability_group(rec, view="strict") -> (group_key | None, blocking_reasons)
    group_rows(records, view) -> {"groups": {key: [rec, ...]}, "ungrouped": [(rec, reasons), ...]}

``view`` is ``"strict"`` (stated + strongly inferred only) or ``"inclusive"`` (adds the
presumptions PR1-PR4 recorded on each field). Records use the gold format written by
``build_gold.py``.

Invariant (tested): for every pair, ``comparable`` returns yes / yes_with_inferred exactly
when both records have the same non-null group key. Groups are therefore safe to rank.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

YES, YES_INF, UNCERTAIN, NO = "yes", "yes_with_inferred", "uncertain", "no"
_ORDER = {YES: 0, YES_INF: 1, UNCERTAIN: 2, NO: 3}

STATUSES = {"stated", "strongly_inferred", "weakly_inferred", "unknown", "conflicting"}
VIEWS = {"strict", "inclusive"}

PRESUMED = {
    "PR1": ("answer_key", "orlm-original"),
    "PR2": ("sampling_protocol", {"class": "P1", "k": 1, "aggregation": "single", "n_runs": None,
                                  "selector": None, "borderline": False}),
    "PR3": ("tolerance", {"type": "exact", "value": None}),
    "PR4": ("test_contact", "none"),
}

# Order matters only for the order of reasons.
FRAME_FIELDS = ["problem_set", "n_problems", "answer_key", "tolerance", "grading_overrides",
                "sampling_protocol", "test_contact"]

ACCURACY = "accuracy_optimal_value"


@dataclass
class Verdict:
    verdict: str
    reasons: list = field(default_factory=list)   # [{"field": ..., "verdict": ..., "detail": ...}]
    flags: list = field(default_factory=list)     # informational, never change the verdict

    def __iter__(self):  # allows `v, reasons = comparable(...)`
        yield self.verdict
        yield self.reasons


# ------------------------------------------------------------------ field resolution

def resolve(rec: dict, fname: str, view: str = "strict"):
    """Return (kind, value): kind in known | inferred | unknown | conflicting."""
    assert view in VIEWS
    f = rec.get(fname) or {"value": None, "status": "unknown"}
    status, value = f.get("status", "unknown"), f.get("value")
    if fname == "grading_overrides" and status == "unknown":
        # comparability_rules.md 2.6: papers essentially never state "no manual overrides", so silence is
        # read as none in BOTH views (PR5). Treated as known so it never downgrades a verdict on its own.
        return "known", []
    if status == "stated":
        return "known", value
    if status == "strongly_inferred":
        return "inferred", value
    if status == "conflicting":
        return "conflicting", value
    pr = f.get("presumption")
    if view == "inclusive" and pr in PRESUMED and status in {"unknown", "weakly_inferred"}:
        target, presumed = PRESUMED[pr]
        assert target == fname, f"{rec.get('record_id')}: {pr} is not a presumption for {fname}"
        return "inferred", presumed
    return "unknown", None


def tolerance_band(t) -> str | None:
    """Map a tolerance spec to strict / moderate / loose (comparability_rules.md 2.3)."""
    if t is None:
        return None
    typ, v = t.get("type"), t.get("value")
    if typ == "exact" or typ == "exact_after_rounding":
        return "strict"
    if typ == "relative_or_absolute":
        return "moderate"
    if v is None:
        return None
    if typ == "relative":
        return "strict" if v <= 1e-4 else "moderate" if v <= 1e-2 else "loose"
    if typ == "absolute":
        return "strict" if v <= 1e-2 else "loose" if v >= 0.1 else "moderate"
    if typ == "unspecified":
        # v1.1: a number whose kind (relative/absolute) is not stated is banded only when both readings agree
        return "strict" if v <= 1e-4 else "loose" if v >= 0.1 else None
    return None


def _cmp_value(fname, v):
    """Project a field value onto what matters for comparison (hashable)."""
    if v is None:
        return None
    if fname == "tolerance":
        return tolerance_band(v)
    if fname == "grading_overrides":
        return tuple(sorted(v))
    if fname == "sampling_protocol":
        cls = v.get("class")
        if cls == "P1":
            return ("P1",)
        if cls == "P2":
            return ("P2", v.get("k"), v.get("selector"))
        if cls == "P3":
            return ("P3", v.get("k"))
        return (cls,)
    return v


def _incomplete(fname, cv) -> bool:
    """A resolved value that is still too vague to compare (e.g. P2 with unknown k)."""
    if cv is None:
        return True
    if fname == "sampling_protocol" and cv[0] in {"P2", "P3"} and cv[1] is None:
        return True
    return False


def field_verdict(a: dict, b: dict, fname: str, view: str):
    ka, va = resolve(a, fname, view)
    kb, vb = resolve(b, fname, view)
    detail = {"a": va, "b": vb, "a_kind": ka, "b_kind": kb}

    def project(kind, v):
        if kind == "conflicting":
            return {_cmp_value(fname, x) for x in v}
        if kind == "unknown":
            return None
        return {_cmp_value(fname, v)}

    pa, pb = project(ka, va), project(kb, vb)
    if fname == "grading_overrides" and pa and pb:
        # 2.6: any override present on either side and not identical -> cannot quantify
        if pa != pb or pa != {()}:
            return (UNCERTAIN if pa != pb else YES), detail
    if pa is not None and pb is not None:
        if not (pa & pb):
            return NO, detail                          # a known difference; no resolution can fix it
        if ka == "conflicting" or kb == "conflicting":
            return UNCERTAIN, detail
        cv = next(iter(pa))
        if _incomplete(fname, cv):
            return UNCERTAIN, detail
        if fname == "tolerance" and va != vb:
            detail["note"] = "same band, different tolerance spec"
        return (YES_INF if "inferred" in (ka, kb) else YES), detail
    return UNCERTAIN, detail


# ------------------------------------------------------------------ record-level checks

def _hard_blocks(rec: dict, view: str):
    """Reasons that make a record unrankable against *anything* except an identical frame."""
    out = []
    mk, mv = resolve(rec, "metric", view)
    if mk in {"known", "inferred"} and mv != ACCURACY:
        out.append({"field": "metric", "verdict": NO, "detail": {"value": mv}})
    origin = (rec.get("origin") or {})
    ov, os_ = origin.get("value"), origin.get("status")
    if os_ == "unknown":
        out.append({"field": "origin", "verdict": UNCERTAIN,
                    "detail": "origin unknown: may be a copy carrying another paper's frame"})
    elif isinstance(ov, str) and ov.startswith("copied"):
        out.append({"field": "origin", "verdict": UNCERTAIN,
                    "detail": "copied number; origin row not in gold set (rules 3)"})
    sc = rec.get("score") or {}
    if sc.get("status") == "conflicting":
        out.append({"field": "score", "verdict": UNCERTAIN, "detail": {"alternatives": sc.get("value")}})
    return out


def comparable(a: dict, b: dict, view: str = "strict") -> Verdict:
    if a.get("record_id") is not None and a.get("record_id") == b.get("record_id"):
        return Verdict(NO, [{"field": "record", "verdict": NO, "detail": "same observation"}])
    reasons, worst = [], YES
    for rec, side in ((a, "a"), (b, "b")):
        for r in _hard_blocks(rec, view):
            r = dict(r, side=side)
            reasons.append(r)
            worst = max(worst, r["verdict"], key=_ORDER.get)
    for fname in FRAME_FIELDS:
        v, detail = field_verdict(a, b, fname, view)
        if v != YES:
            reasons.append({"field": fname, "verdict": v, "detail": detail})
        worst = max(worst, v, key=_ORDER.get)
    # test contact (2.5): a non-'none' value differs from 'none' -> field_verdict already returns no;
    # rows sharing the same non-'none' value form their own (test-adapted) group.
    flags = []
    if worst == UNCERTAIN and _same_harness(a, b):
        flags.append("same_harness")
    return Verdict(worst, reasons, flags)


def _same_harness(a, b) -> bool:
    """Same paper, same table, both run by that paper, identical frame field records."""
    if a["paper"]["id"] != b["paper"]["id"] or a["source"]["table"] != b["source"]["table"]:
        return False
    for rec in (a, b):
        o = (rec.get("origin") or {}).get("value")
        if o != "original":
            return False
    return all(_strip(a.get(f)) == _strip(b.get(f)) for f in FRAME_FIELDS + ["metric"])


def _strip(f):
    return None if f is None else {k: f.get(k) for k in ("value", "status", "presumption")}


# ------------------------------------------------------------------ groups

def comparability_group(rec: dict, view: str = "strict"):
    """Return (group_key, inferred_fields) or (None, blocking_reasons)."""
    blocks = [r for r in _hard_blocks(rec, view)]
    key, missing, inferred = [], [], []
    for fname in FRAME_FIELDS:
        k, v = resolve(rec, fname, view)
        cv = _cmp_value(fname, v) if k in {"known", "inferred"} else None
        if k in {"unknown", "conflicting"} or _incomplete(fname, cv):
            missing.append({"field": fname, "kind": k})
            continue
        if k == "inferred":
            inferred.append(fname)
        key.append((fname, cv))
    if blocks or missing:
        return None, blocks + missing
    return tuple(key), inferred


def group_rows(records, view: str = "strict"):
    groups, ungrouped = {}, []
    for r in records:
        key, info = comparability_group(r, view)
        if key is None:
            ungrouped.append((r, info))
        else:
            groups.setdefault(key, []).append((r, info))
    for k in groups:
        groups[k].sort(key=lambda x: -score_of(x[0]))
    return {"groups": groups, "ungrouped": ungrouped}


def score_of(rec) -> float:
    try:
        return float(rec["score_printed"])
    except (KeyError, ValueError):
        return math.nan


# ------------------------------------------------------------------ descriptions (for presentation)

_PS = {"orlm-100": "original 100 problems", "subset-99": "99 of the 100 problems",
       "cleaned-42": "42-problem cleaned subset", "subset-85": "85-problem curated subset"}
_KEY = {"orlm-original": "original ORLM answer key", "sirl-corrected": "SIRL-corrected answer key"}
_SAMP = {"P1": "single attempt", "P2": "selection among k samples", "P3": "best of k (uses test accuracy)"}


def describe_key(key) -> str:
    d = dict(key)
    parts = [_PS.get(d["problem_set"], d["problem_set"]),
             _KEY.get(d["answer_key"], str(d["answer_key"]).replace("paper-own-correction:", "own key of ")),
             f"{d['tolerance']} tolerance",
             _SAMP.get(d["sampling_protocol"][0], str(d["sampling_protocol"]))
             + (f" (k={d['sampling_protocol'][1]})" if len(d["sampling_protocol"]) > 1 else "")]
    if d["test_contact"] != "none":
        parts.append(f"test contact: {d['test_contact']}")
    if d["grading_overrides"]:
        parts.append("manual grading overrides")
    return " · ".join(parts)


FIELD_LABEL = {
    "problem_set": "problem set", "n_problems": "problem count", "answer_key": "answer key",
    "tolerance": "tolerance", "grading_overrides": "grading overrides", "sampling_protocol": "sampling protocol",
    "test_contact": "test-set exposure", "metric": "metric", "origin": "origin (copied?)", "score": "score",
}


def describe_reason(r) -> str:
    f = FIELD_LABEL.get(r["field"], r["field"])
    if r["field"] == "score":
        return "paper reports conflicting scores for this row"
    if r["field"] == "origin":
        return r["detail"] if isinstance(r["detail"], str) else "origin"
    if r["field"] == "grading_overrides" and r.get("verdict") == UNCERTAIN:
        return "counts some answers correct by manual judgement"
    d = r.get("detail") if isinstance(r.get("detail"), dict) else {}
    kinds = {d.get("a_kind"), d.get("b_kind")}
    if r.get("verdict") == UNCERTAIN and "conflicting" in kinds:
        return f"{f}: paper contradicts itself"
    if r.get("verdict") == UNCERTAIN and "unknown" in kinds:
        return f"{f}: not stated (or only weakly inferred)"
    if r.get("kind") == "conflicting":
        return f"{f}: paper contradicts itself"
    if r.get("kind") == "unknown":
        return f"{f}: not stated"
    if r.get("verdict") == NO:
        return f"different {f}"
    return f"{f}: cannot be confirmed"
