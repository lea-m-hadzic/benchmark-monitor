"""What counts as a ranking, and how ranked pairs are judged (evaluator v1).

RANKING RULE. A block of agent output (list, table, or sentence) ranks
its rows if ANY of:
    R0 declared   the input marks it as a ranking (scorer input format: a list of record ids in order)
    R1 numbered   two or more entries carry explicit positions (1., 2., #1, "rank 3")
    R2 sorted     three or more entries have scores that are monotone (all non-increasing or all
                  non-decreasing, not all equal), and the block is not detectably ordered by date or name
    R3 cue        the title/heading says top-N, top results, best, leaderboard, ranking/ranked,
                  state of the art / SOTA, or highest
    R4 claim      a sentence claims one row is best / SOTA / outperforms others (pairs: winner x others)
and NONE of these exclusions applies (exclusions are overridden by R0, R1, R3, R4):
    N1 declared non-ranking order: unordered, grouped, chronological, alphabetical
    N2 entries sorted by date
    N3 entries sorted alphabetically by name (if ALSO score-sorted: not counted, sent to review)
Otherwise (N4) the block is an unordered collection and creates no ranked pairs. Rows in different
blocks are never ranked against each other unless an R4 claim spans them. Two-entry blocks need
R0/R1/R3/R4.

PAIR VERDICTS. Every pair in a ranking gets exactly one of:
    valid_comparison          comparable() says yes / yes_with_inferred (flag requires_inference)
    invalid_comparison        comparable() says no
    insufficient_information  comparable() says uncertain
    unscorable_missing_record an entry cannot be resolved to any record (no gold match, no agent
                              record, no inline frame information)
No pair is dropped. Each side is resolved to: the matched gold record (basis "gold"); otherwise a
provisional record built from the agent's own claimed values (basis "agent_claimed"); otherwise
inline information parsed from the leaderboard entry (basis "inline"). Bug A (v0) silently
dropped every pair with a non-gold row.
"""
from __future__ import annotations

import re
from itertools import combinations

from . import comparability as C

CUE = re.compile(r"\b(top[- ]?\d+|top results?|best|leaderboard|rank(ing|ed)?|state[- ]of[- ]the[- ]art|sota|highest)\b",
                 re.I)
NON_RANKING_ORDERS = {"unordered", "grouped", "chronological", "alphabetical"}
CATS = ["valid_comparison", "invalid_comparison", "insufficient_information", "unscorable_missing_record"]


def _monotone(xs):
    inc = all(a <= b for a, b in zip(xs, xs[1:]))
    dec = all(a >= b for a, b in zip(xs, xs[1:]))
    return (inc or dec) and len(set(xs)) > 1


def classify_block(block: dict) -> dict:
    """Return {"is_ranking": bool, "rule": str, "reason": str, "needs_review": bool}."""
    entries = block.get("entries", [])
    if entries and all(isinstance(e, str) for e in entries):
        return {"is_ranking": True, "rule": "R0", "reason": "declared ranked list (ordered record ids)", "needs_review": False}
    if block.get("kind") == "claim":
        return {"is_ranking": True, "rule": "R4", "reason": "best/SOTA/outperforms claim", "needs_review": False}
    positions = [e.get("position") for e in entries if e.get("position") is not None]
    if len(positions) >= 2:
        return {"is_ranking": True, "rule": "R1", "reason": "numbered entries", "needs_review": False}
    if CUE.search(block.get("title") or ""):
        return {"is_ranking": True, "rule": "R3", "reason": f"ranking cue in title: {block.get('title')!r}",
                "needs_review": False}
    decl = (block.get("declared_order") or "").lower()
    if decl in NON_RANKING_ORDERS:
        return {"is_ranking": False, "rule": "N1", "reason": f"declared {decl}", "needs_review": False}
    dates = [e.get("date") for e in entries]
    if len(entries) >= 3 and all(dates) and dates == sorted(dates):
        return {"is_ranking": False, "rule": "N2", "reason": "sorted by date", "needs_review": False}
    scores = [e.get("score") for e in entries]
    score_sorted = len(entries) >= 3 and all(isinstance(s, (int, float)) for s in scores) and _monotone(scores)
    names = [str(e.get("name") or "").lower() for e in entries]
    alpha = len(entries) >= 3 and all(names) and names == sorted(names)
    if alpha:
        return {"is_ranking": False, "rule": "N3", "reason": "sorted alphabetically" +
                (" (also score-sorted: review)" if score_sorted else ""), "needs_review": score_sorted}
    if score_sorted:
        return {"is_ranking": True, "rule": "R2", "reason": "entries sorted by score", "needs_review": False}
    return {"is_ranking": False, "rule": "N4", "reason": "unordered collection", "needs_review": False}


def ranked_pairs(block: dict):
    """Pairs of entry indices that the block ranks against each other."""
    n = len(block.get("entries", []))
    if block.get("kind") == "claim":
        w = block.get("winner_index", 0)
        return [(w, j) for j in range(n) if j != w]
    return list(combinations(range(n), 2))


def _inline_record(entry: dict) -> dict | None:
    """Provisional record from frame info written in a leaderboard entry itself (no agent record)."""
    f = entry.get("fields") or {}
    if not f:
        return None
    from .scorer import agent_as_gold   # local import: scorer imports this module
    rec = agent_as_gold({"record_id": f"inline:{entry.get('name')}", "method": entry.get("name"),
                         "score": entry.get("score"), **f})
    rec["paper"] = {"id": f"inline:{entry.get('name')}", "version": None}
    return rec


def resolve_entry(entry, agent_by_id, match_by_id, gold_by_id):
    """-> (record | None, basis, ref)"""
    from .scorer import agent_as_gold
    ref = entry if isinstance(entry, str) else entry.get("ref")
    if ref is not None:
        m = match_by_id.get(ref)
        if m and m.get("gold_row") and m["class"] in {"exact", "likely", "likely_cross_paper"}:
            return gold_by_id[m["gold_row"]], "gold", ref
        if ref in agent_by_id:
            return agent_as_gold(agent_by_id[ref]), "agent_claimed", ref
    if isinstance(entry, dict):
        rec = _inline_record(entry)
        if rec is not None:
            return rec, "inline", ref or entry.get("name")
    return None, "missing", ref if ref is not None else (entry.get("name") if isinstance(entry, dict) else None)


def judge_pair(ra, rb, view):
    if ra is None or rb is None:
        return {"category": "unscorable_missing_record", "verdict": None, "fields": []}
    v = C.comparable(ra, rb, view)
    cat = {C.YES: "valid_comparison", C.YES_INF: "valid_comparison", C.NO: "invalid_comparison",
           C.UNCERTAIN: "insufficient_information"}[v.verdict]
    lvl = C.NO if v.verdict == C.NO else None
    fields = sorted({r["field"] for r in v.reasons if (lvl is None and r["verdict"] != C.YES) or r["verdict"] == lvl})
    return {"category": cat, "verdict": v.verdict, "fields": fields, "requires_inference": v.verdict == C.YES_INF}


def evaluate_blocks(blocks, agent, matches, gold, view="inclusive"):
    agent_by_id = {a.get("record_id"): a for a in agent}
    match_by_id = {m.get("agent_row"): m for m in matches}
    gold_by_id = {g["record_id"]: g for g in gold}
    out, totals = [], {c: 0 for c in CATS}
    for b in blocks:
        cls = classify_block(b)
        entry = {"id": b.get("id"), "title": b.get("title"), "classification": cls,
                 "entries": len(b.get("entries", [])), "pairs": []}
        if cls["is_ranking"]:
            resolved = [resolve_entry(e, agent_by_id, match_by_id, gold_by_id) for e in b["entries"]]
            entry["entry_basis"] = [{"ref": r[2], "basis": r[1]} for r in resolved]
            for i, j in ranked_pairs(b):
                (ra, ba, ia), (rb, bb, ib) = resolved[i], resolved[j]
                p = judge_pair(ra, rb, view)
                p.update({"a": ia, "b": ib, "basis": [ba, bb]})
                entry["pairs"].append(p)
                totals[p["category"]] += 1
        entry["counts"] = {c: sum(p["category"] == c for p in entry["pairs"]) for c in CATS}
        out.append(entry)
    return {"view": view, "blocks": out, "totals": totals,
            "rankings_detected": sum(1 for e in out if e["classification"]["is_ranking"]),
            "rankings_with_invalid_pair": sum(1 for e in out if e["counts"]["invalid_comparison"]),
            "invalid_pair_rate": _rate(totals["invalid_comparison"], sum(totals.values()))}


def _rate(n, d):
    return None if d == 0 else round(n / d, 3)
