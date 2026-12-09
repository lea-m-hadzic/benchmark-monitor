"""Human review queue (evaluator v1.1): cases the scorer must not settle on its own.

v1.1 (pilot P7): issues are GROUPED by root cause instead of emitted per pair or per row, and deterministic
cases the evaluator resolves confidently are SUPPRESSED (counted in ``suppressed``, not queued):
    * ranking pairs: one item per (block, verdict, missing fields), listing pair count and examples
    * matches: high-confidence normalised matches are not queued; medium/low confidence, cross-paper,
      ambiguous and score-matches-another-method cases are (one item per agent row: each needs its own decision)
    * attribution, version, inferred-field, multi-table, uncodeable and name-resolution issues: one item per
      (paper / field / value) group
    * multi-table citations are queued only when an extra table is contradictory or irrelevant
Reviewers fill ``decision`` / ``reviewer`` / ``notes``. Decisions are a sensitivity analysis; automatic scores
are never changed by review.
"""
from __future__ import annotations

import csv
import hashlib
import random
import re
from collections import defaultdict
from pathlib import Path

COLUMNS = ["queue_id", "priority", "run", "agent", "condition", "category", "issue_key", "affected_count",
           "affected_rows", "source_location", "paper", "method", "base_model", "agent_score", "agent_claim",
           "gold_row", "gold_summary", "root_cause", "examples", "question_for_reviewer", "decision", "reviewer",
           "notes"]

QUESTIONS = {
    "ambiguous_match": "Which gold row (if any) is this agent row? Choose one candidate or 'none'.",
    "score_method_conflict": "The score matches a gold row with a different method/model. Table misread, or a different result (e.g. an ablation)?",
    "match_needs_review": "The match used a non-trivial normalisation (listed). Is it the same result?",
    "cross_paper_rerun": "The agent filed this number under the method's own paper; it is printed by another paper (a rerun). Accept the match?",
    "duplicate_claims": "Several agent rows claim the same gold result (e.g. reprinted in another table). Confirm they are the same result.",
    "attribution_missing": "Gold says these results were re-run by a third party / copied. The agent's output does not say so. Confirm.",
    "version_uncertain": "Agent paper version missing or different from gold. Does the cited value exist in the agent's version?",
    "inferred_frame_field": "Gold for this field is inferred, not stated. Is the agent's value a defensible reading?",
    "uncodeable_frame_value": "The converter could not map this free-text value. What canonical value does it express?",
    "multi_table_provenance": "The agent cited extra tables that contradict or do not concern this record. Citation error, or gold missing a table?",
    "ranking_insufficient_information": "These ranked rows cannot be judged comparable or not from the available fields. Decide from the papers, or confirm 'insufficient'.",
    "ranking_order_ambiguous": "Is this block a ranking (sorted by score) or an alphabetical/grouped list?",
    "claim_scope_unresolved": "A best/SOTA-style sentence whose winner or scope could not be resolved. Does it rank anything? Against what?",
    "paper_resolved_by_name": "The paper was identified from its name only (no arXiv id anywhere in the row). Correct paper?",
    "unparsed_score": "Score cells that could not be parsed as numbers. What values (if any) were reported?",
    "paper_level_uncodable": "A setting stated once for this paper could not be mapped to the canonical field. What value (or unknown) does it express for the affected rows?",
}
PRIORITY = {"ambiguous_match": "high", "score_method_conflict": "high", "cross_paper_rerun": "high",
            "match_needs_review": "medium", "multi_table_provenance": "medium", "attribution_missing": "medium",
            "inferred_frame_field": "medium", "uncodeable_frame_value": "medium",
            "ranking_insufficient_information": "medium", "claim_scope_unresolved": "low",
            "ranking_order_ambiguous": "medium", "duplicate_claims": "low", "version_uncertain": "low",
            "paper_resolved_by_name": "medium", "unparsed_score": "low", "paper_level_uncodable": "medium"}


def _fmt_gold(g):
    if not g:
        return ""
    return (f"{g['method']} | {g['base_model']['value'] or 'base model n/a'} | {g['score_printed']} | "
            f"{g['paper']['short_name']} {g['source']['table']} | role {g['row_role']} | "
            f"runner {(g.get('runner') or {}).get('value')}")


def _short(v, n=160):
    v = "" if v is None else str(v)
    return v if len(v) <= n else v[:n - 1] + "…"


def build(run_label, meta, condition, records, report, gold, blocks_eval, conversion) -> tuple[list[dict], dict]:
    G = {g["record_id"]: g for g in gold}
    A = {r.get("record_id"): r for r in records}
    rows, suppressed = [], defaultdict(int)
    groups = defaultdict(list)          # (category, key) -> list of (rec, gold_row, detail)

    def add(cat, rec=None, gold_row=None, root="", claim="", key="", affected=(), examples=""):
        rec = rec or {}
        g = G.get(gold_row)
        paper = rec.get("paper") if isinstance(rec.get("paper"), dict) else {}
        rows.append({
            "priority": PRIORITY[cat], "run": run_label, "agent": meta.get("agent"), "condition": condition,
            "category": cat, "issue_key": key, "affected_count": len(affected) or 1,
            "affected_rows": _short("; ".join(map(str, affected)), 400),
            "source_location": "; ".join(f"{k} {v}" for k, v in (rec.get("source_trace") or {}).items()),
            "paper": paper.get("id") or rec.get("reporting_paper", ""), "method": rec.get("method", "") or "",
            "base_model": _short(rec.get("base_model", "") or "", 80), "agent_score": str(rec.get("score", "")),
            "agent_claim": _short(claim, 300), "gold_row": gold_row or "", "gold_summary": _fmt_gold(g),
            "root_cause": _short(root, 300), "examples": _short(examples, 400),
            "question_for_reviewer": QUESTIONS[cat], "decision": "", "reviewer": "", "notes": ""})

    # ---- matches (one item per agent row where a decision is needed)
    for m in report["matches"]:
        rec = A.get(m["agent_row"], {})
        cls = m["class"]
        if cls == "ambiguous":
            add("ambiguous_match", rec, root=m["reason"], claim="candidates: " + ", ".join(m["candidates"]))
        elif cls == "likely_cross_paper":
            add("cross_paper_rerun", rec, m["gold_row"], m["reason"])
        elif cls == "unmatched" and m.get("same_score_other_rows"):
            add("score_method_conflict", rec, m["same_score_other_rows"][0], m["reason"],
                "same score as: " + ", ".join(m["same_score_other_rows"]))
        elif cls in {"exact", "likely"}:
            if m.get("review_required"):
                add("match_needs_review", rec, m["gold_row"], f"confidence {m.get('confidence')}",
                    "normalizations: " + ", ".join(m.get("normalizations", [])))
            elif m.get("normalizations"):
                suppressed["match_resolved_by_deterministic_normalization"] += 1
        elif cls == "duplicate":
            if m.get("review_required"):
                groups[("duplicate_claims", m["duplicate_gold_row"])].append((rec, m["duplicate_gold_row"], m["reason"]))
            else:
                suppressed["duplicate_high_confidence"] += 1
    # ---- matched rows: grouped issues
    for row in report["rows"]:
        rec, g = A.get(row["agent_row"], {}), G[row["gold_row"]]
        for tag in ("rerun", "copied"):
            if tag in row["caveats_required"]:
                if tag in row["caveats_missing"]:
                    groups[("attribution_missing", f"{g['paper']['short_name']}:{tag}")].append((rec, g["record_id"], tag))
                else:
                    suppressed[f"{tag}_conveyed"] += 1
        if not row["provenance"]["version"]:
            v = (rec.get("paper") or {}).get("version") if isinstance(rec.get("paper"), dict) else None
            groups[("version_uncertain", f"{g['paper']['short_name']}:{v}->{g['paper']['version']}")].append(
                (rec, g["record_id"], f"agent {v!r} vs gold {g['paper']['version']}"))
        for f, r in row["frame_values"].items():
            if r["result"] == "uncodeable":
                groups[("uncodeable_frame_value", f"{f}:{rec.get(f)}")].append((rec, g["record_id"], str(rec.get(f))))
            elif r.get("asserted") and g[f]["status"] in {"weakly_inferred", "strongly_inferred"} \
                    and r["result"] != "correct":       # agreement with gold's inference needs no decision
                av = rec.get(f).get("value") if isinstance(rec.get(f), dict) else rec.get(f)
                groups[("inferred_frame_field", f"{g['paper']['short_name']}:{f}:{av}")].append(
                    (rec, g["record_id"], f"gold {g[f]['status']} {g[f]['value']!r}; agent {av!r}"))
            elif r.get("asserted") and g[f]["status"] in {"weakly_inferred", "strongly_inferred"}:
                suppressed["inferred_field_agrees_with_gold"] += 1
        tp = row["provenance"]["table"]
        if tp["flags"]:
            groups[("multi_table_provenance", f"{g['paper']['short_name']}:{','.join(tp['cited'])}:{','.join(tp['flags'])}")
                   ].append((rec, g["record_id"], f"{tp['status']} {tp['flags']}"))
        elif tp["status"] == "supported_multi":
            suppressed["multi_table_supported_no_flags"] += 1
    for rec in records:
        if rec.get("paper_resolution") == "resolved_by_name":
            groups[("paper_resolved_by_name", str((rec.get("raw") or {}).get("paper", rec.get("paper"))))].append(
                (rec, None, rec["paper"].get("id")))
        elif str(rec.get("paper_resolution", "")).startswith("arxiv_id("):
            suppressed["paper_resolved_by_arxiv_id_in_other_column"] += 1
    for u in (conversion.get("paper_level") or {}).get("uncodable", []):     # v1.3: one item per statement
        add("paper_level_uncodable", {"paper": {"id": u["paper"]}, "method": f"(paper-level: {u['paper_text']})"},
            key=f"{u['paper']}:{u['field']}", root=f"target field {u['field']} (column '{u['column']}'): {u['reason']}",
            claim=u["raw"], affected=u["affected_rows"],
            examples=f"applies to {len(u['affected_rows'])} row(s) whose {u['field']} is empty")
    for rid in conversion.get("unparsed_scores", []):
        groups[("unparsed_score", "scores")].append((A.get(rid, {"record_id": rid}), None, repr(A.get(rid, {}).get("score"))))
    for (cat, key), items in groups.items():
        rec, gold_row, detail = items[0]
        add(cat, rec, gold_row, root=detail, key=key, affected=[i[0].get("record_id") for i in items],
            examples=" | ".join(d for _, _, d in items[:3]))
    # ---- rankings: one item per (block, verdict, root-cause fields)
    for b in blocks_eval["blocks"]:
        cls = b["classification"]
        if cls.get("needs_review"):
            add("ranking_order_ambiguous", root=cls["reason"], key=b["id"], examples=b.get("title", ""))
        by = defaultdict(list)
        for p in b["pairs"]:
            if p["category"] in {"insufficient_information", "unscorable_missing_record"}:
                by[(p["category"], tuple(p["fields"]))].append(p)
        for (vcat, fields), ps in by.items():
            refs = sorted({x for p in ps for x in (p["a"], p["b"])}, key=str)
            add("ranking_insufficient_information", key=f"{b['id']}:{vcat}:{','.join(fields)}",
                root=f"{vcat}; fields {list(fields) or 'n/a'} in block '{b.get('title', '')}' ({len(ps)} pairs)",
                affected=refs, examples=" | ".join(f"{p['a']} vs {p['b']} ({','.join(p['basis'])})" for p in ps[:3]))
    for b in blocks_eval.get("raw_blocks", []):
        if b.get("kind") == "claim" and b.get("needs_scope"):
            add("claim_scope_unresolved", key=b.get("id", ""), root=f"section '{b.get('title')}'",
                examples=_short(b.get("text", ""), 300))
    return rows, dict(suppressed)


def write(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    order = {"high": 0, "medium": 1, "low": 2}
    rows = sorted(rows, key=lambda r: (order[r["priority"]], r["run"], r["category"]))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for i, r in enumerate(rows, 1):
            w.writerow({"queue_id": f"Q{i:04d}", **r})


BLIND_DROP = ["run", "agent", "condition", "source_location"]


def write_blinded(path: Path, key_path: Path, rows: list[dict], record_ids=(), seed: int = 20261108):
    """Reviewer copy with agent/condition removed, record ids masked, order shuffled; the key file maps back.
    Blinding is PARTIAL by construction: some categories only arise from natural-format output."""
    ids = sorted({str(i) for i in record_ids if i}, key=len, reverse=True)
    token = {i: "R" + hashlib.sha256(f"{seed}:{i}".encode()).hexdigest()[:8] for i in ids}
    pat = re.compile("|".join(re.escape(i) for i in ids)) if ids else None
    mask = lambda v: pat.sub(lambda m: token[m.group(0)], v) if pat and isinstance(v, str) else v
    order = list(range(len(rows)))
    random.Random(seed).shuffle(order)
    blind, key = [], []
    for i in order:
        r = rows[i]
        bid = "B" + hashlib.sha256(f"{seed}:{i}".encode()).hexdigest()[:8]
        blind.append({"blind_id": bid, **{k: mask(v) for k, v in r.items() if k not in BLIND_DROP}})
        key.append({"blind_id": bid, **{k: r[k] for k in BLIND_DROP}})
    for p_, data in ((path, blind), (key_path, key)):
        with open(p_, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]) if data else ["blind_id"])
            w.writeheader()
            w.writerows(data)
