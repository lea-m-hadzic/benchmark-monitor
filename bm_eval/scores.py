"""Score parsing and score correctness.

Used ONLY after matching. bm_eval.matching never imports this module.

correct  = the predicted number equals the reference number at the reference's printed precision,
           after unit normalisation (a fraction 0-1 vs a percentage 0-100).
A reference whose score is `conflicting` (several printed values) counts a prediction as correct if it
equals any of them; such cases are flagged so they can be reported separately.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

_NUM = re.compile(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")


def parse_score(v):
    """'34.2', '34.2%', '34.2±1.3', '0.899', 71 -> (value: float | None, decimals: int | None).
    A '±' spread is ignored here (it is a separate field). Returns (None, None) if no number."""
    if v is None:
        return None, None
    if isinstance(v, bool):
        return None, None
    if isinstance(v, (int, float)):
        s = repr(float(v)) if isinstance(v, float) else str(v)
    else:
        s = str(v).split("±")[0].split("+-")[0].replace(",", "").strip()
    m = _NUM.search(s)
    if not m:
        return None, None
    txt = m.group(0)
    try:
        d = Decimal(txt)
    except InvalidOperation:
        return None, None
    decimals = max(0, -d.as_tuple().exponent) if "e" not in txt.lower() else None
    if isinstance(v, float):
        decimals = None          # a float carries no printed precision
    return float(d), decimals


def _scales(pred: float, ref: float):
    """Unit normalisation: try the prediction as-is, and x100 / /100 when the two are on different scales."""
    out = [pred]
    if abs(pred) <= 1.0 < abs(ref):
        out.append(pred * 100)
    if abs(ref) <= 1.0 < abs(pred):
        out.append(pred / 100)
    return out


def equal_at_precision(pred, ref_value: float, ref_decimals: int | None) -> bool:
    p, _ = parse_score(pred)
    if p is None or ref_value is None:
        return False
    half = 0.5 * 10 ** (-(ref_decimals if ref_decimals is not None else 3))
    tol = max(half, 1e-9) + 1e-9
    return any(abs(c - ref_value) <= tol for c in _scales(p, ref_value))


def reference_values(ref_score) -> tuple[list[tuple[float, int | None]], bool]:
    """Reference score -> ([(value, decimals)], is_conflicting). Accepts the IndustryOR/BRIGHT gold shape
    {"value": x | [x, y], "status": ..., "printed": "71.0"} or a plain printed value. A printed string
    gives the precision; a bare JSON float falls back to its shortest repr (71.0 -> 1 decimal)."""
    conflicting = False
    if isinstance(ref_score, dict):
        v = ref_score.get("value")
        conflicting = ref_score.get("status") == "conflicting" or isinstance(v, list)
        vals = v if isinstance(v, list) else [v]
        printed = ref_score.get("printed")
        if printed is not None and not isinstance(v, list):
            vals = [str(printed)]
    else:
        vals = [ref_score]
    out = []
    for x in vals:
        val, dec = parse_score(x)
        if isinstance(x, float):        # gold JSON floats: recover printed precision from the shortest repr
            s = repr(x)
            dec = len(s.split(".")[1]) if "." in s and "e" not in s else 0
        if val is not None:
            out.append((val, dec))
    return out, conflicting


def score_correct(pred, ref_score) -> dict:
    vals, conflicting = reference_values(ref_score)
    hit = [v for v, d in vals if equal_at_precision(pred, v, d)]
    p, _ = parse_score(pred)
    return {"correct": bool(hit), "parsed": p is not None, "reference_conflicting": conflicting,
            "matched_value": hit[0] if hit else None}
