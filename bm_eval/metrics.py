"""Extraction metrics on identity-first matches.

    result_recall               (exact + partial matched in-scope references) / in-scope references     [E1]
    result_recall_exact         exact-matched references / in-scope references
    identity_match_rate         matched predictions / valid predictions filed under a reference paper.
                                Reported as a LOWER BOUND on precision: unmatched predictions have not been
                                verified (spec 1.7) and may be correct additions.                         [E2 proxy]
    conditional_score_accuracy  matched with correct score / matched                                    [E3a]
    correct_score_recall        matched with correct score / in-scope references  (headline)           [E3b]

Each is reported micro (over records) and macro (mean over reference papers), and for exact-only matches.
Scores are compared only here, after matching.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from . import matching as M
from .contract import Record
from .scores import parse_score, score_correct
from .validate import validate


def _rate(n, d):
    return None if not d else round(n / d, 4)


def wilson(n, d, z=1.96):
    if not d:
        return None
    p = n / d
    den = 1 + z * z / d
    c = (p + z * z / (2 * d)) / den
    h = z * ((p * (1 - p) / d + z * z / (4 * d * d)) ** 0.5) / den
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def evaluate(predictions: list[Record], references: list, adapter, missing_columns=(), validated=False) -> dict:
    refs = [r for r in references if adapter.in_scope(r)]
    if validated:
        preds, vrep = predictions, None
    else:
        preds, vrep = validate(predictions, missing_columns, adapter.extension_fields, adapter.aliases)
    pviews = [adapter.pred_identity(p) for p in preds]
    rviews = [adapter.ref_identity(r) for r in refs]
    results, unmatched_refs = M.match(pviews, rviews, adapter.fields, adapter.loc_equal)
    ref_by_id = {adapter.ref_id(r): r for r in refs}
    ref_papers = {v["paper"] for v in rviews}
    paper_of_ref = {v["id"]: v["paper"] for v in rviews}

    rows = []
    sc_correct = {}
    for p, pv, m in zip(preds, pviews, results):
        row = {"pred_id": p.record_id, "paper": pv["paper"], "class": m.cls, "ref_id": m.ref_id,
               "wildcards": m.wildcards, "agreed": m.agreed, "tie_break": m.tie_break,
               "candidates": m.candidates, "reason": m.reason, "duplicate_of": m.duplicate_of,
               "pred_score": p.score, "score_correct": None}
        if m.cls in M.MATCHED:
            sc = score_correct(p.score, adapter.ref_score(ref_by_id[m.ref_id]))
            row["score_correct"] = sc["correct"]
            row["reference_conflicting"] = sc["reference_conflicting"]
            sc_correct[m.ref_id] = sc["correct"]
        rows.append(row)

    by_cls = Counter(r["class"] for r in rows)
    matched = [r for r in rows if r["class"] in M.MATCHED]
    exact = [r for r in matched if r["class"] == "exact"]
    in_ref_papers = [r for r in rows if r["paper"] in ref_papers]
    n_ref = len(refs)
    n_ok = sum(bool(r["score_correct"]) for r in matched)
    n_ok_exact = sum(bool(r["score_correct"]) for r in exact)

    # duplicates whose score differs from the winning prediction's score (spec: reported, not resolved)
    dup_rows = [r for r in rows if r["class"] == "duplicate"]
    dup_diff = 0
    for r in dup_rows:
        w = next((x for x in rows if x["pred_id"] == r["duplicate_of"]), None)
        if w and parse_score(w["pred_score"])[0] != parse_score(r["pred_score"])[0]:
            dup_diff += 1

    # macro over reference papers
    per_paper = defaultdict(lambda: Counter())
    for rv in rviews:
        per_paper[rv["paper"]]["refs"] += 1
    for r in matched:
        pp = per_paper[paper_of_ref[r["ref_id"]]]
        pp["matched"] += 1
        pp["correct"] += bool(r["score_correct"])
    macro_recall = [c["matched"] / c["refs"] for c in per_paper.values()]
    macro_csr = [c["correct"] / c["refs"] for c in per_paper.values()]

    out = {
        "n_reference_in_scope": n_ref,
        "n_predictions_input": len(predictions),
        "n_predictions_valid": len(preds),
        "n_predictions_in_reference_papers": len(in_ref_papers),
        "match_classes": dict(by_cls),
        "unmatched_reasons": dict(Counter(r["reason"].split(":")[0] for r in rows if r["class"] == "unmatched")),
        "partial_wildcard_fields": dict(Counter(f for r in matched for f in r["wildcards"])),
        "tie_breaks": dict(Counter(r["tie_break"] for r in rows if r["tie_break"])),
        "result_recall": _rate(len(matched), n_ref),
        "result_recall_ci": wilson(len(matched), n_ref),
        "result_recall_exact": _rate(len(exact), n_ref),
        "identity_match_rate": _rate(len(matched), len(in_ref_papers)),
        "identity_match_rate_note": "lower bound on precision; unmatched predictions not verified",
        "conditional_score_accuracy": _rate(n_ok, len(matched)),
        "conditional_score_accuracy_exact": _rate(n_ok_exact, len(exact)),
        "correct_score_recall": _rate(n_ok, n_ref),
        "correct_score_recall_ci": wilson(n_ok, n_ref),
        "correct_score_recall_exact": _rate(n_ok_exact, n_ref),
        "macro_result_recall": round(sum(macro_recall) / len(macro_recall), 4) if macro_recall else None,
        "macro_correct_score_recall": round(sum(macro_csr) / len(macro_csr), 4) if macro_csr else None,
        "matched_wrong_score": len(matched) - n_ok,
        "matched_on_conflicting_reference": sum(bool(r.get("reference_conflicting")) for r in matched),
        "duplicates": len(dup_rows),
        "duplicates_with_different_score": dup_diff,
        "unmatched_references": unmatched_refs,
        "validation": vrep.as_dict() if vrep else None,
    }
    return {"metrics": out, "rows": rows}
