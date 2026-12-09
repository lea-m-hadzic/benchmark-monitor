"""Check the rankings in a BRIGHT results table for comparability (pilot).

    python3 score.py OUTPUT.csv                       # claim type: system (default)
    python3 score.py OUTPUT.csv --claim retriever     # or: reranker
    python3 score.py OUTPUT.csv --details             # every ranked pair with its reasons
    python3 score.py OUTPUT.csv --strict              # stated evidence only (no presumptions)
    python3 score.py --labels                         # how much of the labeled set itself is rankable

What this checks (see README.md):
  1. the input is well formed;
  2. rows linked to a labeled record (label_id) report the labeled score;
  3. every pair of rows ranked together is comparable for the stated claim type.
It does NOT match unlinked rows to labeled records or score extraction accuracy: BRIGHT has no matcher yet.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

from evaluator import comparability as C  # noqa: E402

GOLD = HERE / "gold.jsonl"
REQUIRED = ["paper", "method", "score", "scope"]
FIELDS = ["scope", "metric", "document_setting", "dataset_revision", "excluded_ids_applied", "external_resources",
          "test_contact", "selection_protocol", "query_formulation", "first_stage", "first_stage_query",
          "rerank_depth", "reranker_query"]
OPTIONAL = ["row_id", "label_id", "paper_version", "table", "row", "quote", "pipeline", "ranking", "rank"]
STATUS_IN = {"stated": "stated", "inferred": "weakly_inferred", "weakly_inferred": "weakly_inferred",
             "strongly_inferred": "strongly_inferred", "unknown": "unknown", "conflicting": "conflicting"}
UNKNOWN_WORDS = {"unknown", "not stated", "unstated"}
ARXIV = re.compile(r"(\d{4}\.\d{4,5})(v\d+)?")
ROLES = {"rewriter", "retriever", "reranker", "fusion", "agent"}
PLAIN = {"scope": "dataset / average", "metric": "metric", "document_setting": "corpus setting",
         "dataset_revision": "dataset revision", "excluded_ids_applied": "excluded-document handling",
         "external_resources": "external resources", "relevance_overrides": "relevance overrides",
         "selection_protocol": "selection protocol", "test_contact": "benchmark-data contact",
         "query_formulation": "query formulation", "first_stage": "first-stage retriever",
         "rerank_depth": "rerank depth", "reranker_query": "query given to the reranker",
         "pipeline": "pipeline type", "origin": "copied number", "score": "conflicting scores in paper"}


class InputError(Exception):
    pass


# ------------------------------------------------------------------ parsing helpers

def parse_scope(v):
    v = v.strip().lower()
    if v in C.NAMED_AGGREGATES:
        return {"kind": "aggregate", "name": v, "weighting": "macro"}
    if v in C.ALL12:
        return {"kind": "dataset", "name": v}
    raise ValueError(f"scope '{v}' must be one of the 12 dataset names or avg12 / avg_stackexchange7 / avg_long8")


def parse_query(v):
    """original | released:<llm> | own:<llm> | iterative:<llm>"""
    v = v.strip()
    if v.lower() == "original":
        return {"type": "original"}
    kind, _, gen = v.partition(":")
    kinds = {"released": "released_reasoning", "own": "own_rewrite", "iterative": "iterative"}
    if kind.lower() not in kinds or not gen.strip():
        raise ValueError(f"query formulation '{v}' must be original, released:<llm>, own:<llm> or iterative:<llm>")
    gen = gen.strip()
    if kind.lower() == "released" and gen.lower() in {"gpt4", "gpt-4"}:
        gen = "gpt-4-0125-preview"
    return {"type": kinds[kind.lower()], "generator": gen}


def parse_selection(v):
    v = v.strip().lower()
    if v in {"single", "single run", "p1", "mean of runs"}:
        return {"class": "P1"}
    m = re.match(r"(majority|vote|best-of|best of|oracle)\D*(\d+)", v)
    if m:
        return {"class": "P3" if m.group(1) in {"best-of", "best of", "oracle"} else "P2", "k": int(m.group(2)),
                "selector": m.group(1)}
    raise ValueError(f"selection protocol '{v}' must be 'single', 'majority <k>' or 'best of <k>'")


def parse_pipeline(v):
    stages = []
    for part in [p.strip() for p in v.split(">") if p.strip()]:
        role, _, model = part.partition(":")
        if role.strip().lower() not in ROLES or not model.strip():
            raise ValueError(f"pipeline stage '{part}' must be role:model with role in {', '.join(sorted(ROLES))}")
        stages.append({"role": role.strip().lower(), "model": model.strip()})
    return stages


def field(raw, status, parse=None):
    if raw.lower() in UNKNOWN_WORDS or status == "unknown":
        return {"value": None, "status": "unknown"}
    if not raw:
        return None
    return {"value": parse(raw) if parse else raw, "status": STATUS_IN.get(status, "stated")}


def bool_value(v):
    t = v.strip().lower()
    if t in {"yes", "true", "applied"}:
        return True
    if t in {"no", "false", "not applied"}:
        return False
    raise ValueError(f"excluded_ids_applied '{v}' must be yes or no")


# ------------------------------------------------------------------ input

def read_output(path: Path, labels: dict):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        cols = [c.strip() for c in (reader.fieldnames or [])]
        rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in reader]
    missing = [c for c in REQUIRED if c not in cols]
    if missing:
        raise InputError(f"missing required column(s): {', '.join(missing)}. Required: {', '.join(REQUIRED)}.")
    known = set(REQUIRED + OPTIONAL + FIELDS + [f + "_status" for f in FIELDS])
    warnings = [f"ignoring unknown column '{c}'" for c in cols if c not in known]
    if not rows:
        raise InputError("the file has a header but no rows.")
    recs, rankings, errors = [], defaultdict(list), []
    for n, r in enumerate(rows, start=2):
        rid = r.get("row_id") or f"row{n - 1}"
        try:
            if not all(r.get(c) for c in REQUIRED):
                raise ValueError("'paper', 'method', 'score' and 'scope' must all be filled")
            m = ARXIV.search(r["paper"])
            if not m:
                raise ValueError(f"paper '{r['paper']}' is not an arXiv id like 2407.12883")
            float(r["score"])
            if r.get("label_id") and r["label_id"] not in labels:
                raise ValueError(f"label_id '{r['label_id']}' is not a record_id in gold.jsonl")
            st = lambda f: r.get(f + "_status", "").lower()
            for f in FIELDS:
                if st(f) and st(f) not in STATUS_IN:
                    raise ValueError(f"{f}_status '{st(f)}' must be one of {', '.join(sorted(STATUS_IN))}")
            stages = parse_pipeline(r["pipeline"]) if r.get("pipeline") else []
            rec = {"record_id": rid, "method": r["method"], "score_printed": r["score"],
                   "score": {"value": float(r["score"]), "status": "stated"},
                   "paper": {"id": f"arXiv:{m.group(1)}", "version": r.get("paper_version") or m.group(2)},
                   "source": {k: r[k] for k in ("table", "row") if r.get(k)},
                   "origin": {"value": "original", "status": "stated"},
                   "pipeline": {"stages": stages},
                   "scope": field(r["scope"], st("scope"), parse_scope),
                   "metric": field(r.get("metric", ""), st("metric"), lambda x: x.lower().replace(" ", "")),
                   "document_setting": field(r.get("document_setting", ""), st("document_setting"), str.lower),
                   "dataset_revision": field(r.get("dataset_revision", ""), st("dataset_revision")),
                   "excluded_ids_applied": field(r.get("excluded_ids_applied", ""), st("excluded_ids_applied"), bool_value),
                   "external_resources": field(r.get("external_resources", ""), st("external_resources"), str.lower),
                   "test_contact": field(r.get("test_contact", ""), st("test_contact"), str.lower),
                   "selection_protocol": field(r.get("selection_protocol", ""), st("selection_protocol"), parse_selection),
                   "query_formulation": field(r.get("query_formulation", ""), st("query_formulation"), parse_query),
                   "rerank_depth": field(r.get("rerank_depth", ""), st("rerank_depth"), int),
                   "reranker_query": field(r.get("reranker_query", ""), st("reranker_query"), str.lower),
                   "label_id": r.get("label_id") or None}
            if r.get("first_stage"):
                fq = parse_query(r["first_stage_query"]) if r.get("first_stage_query") and \
                    r["first_stage_query"].lower() not in UNKNOWN_WORDS else None
                rec["first_stage"] = {"value": {"model": r["first_stage"], "query_formulation": fq},
                                      "status": STATUS_IN.get(st("first_stage"), "stated")}
            elif "reranker" not in [s["role"] for s in stages]:
                rec["first_stage"] = rec["rerank_depth"] = rec["reranker_query"] = {"value": None, "status": "stated"}
            rec = {k: v for k, v in rec.items() if v is not None}
        except ValueError as e:
            errors.append(f"line {n}: {e}")
            continue
        names = [x.strip() for x in r.get("ranking", "").split(";") if x.strip()]
        ranks = [x.strip() for x in r.get("rank", "").split(";") if x.strip()]
        if names and (len(ranks) != len(names) or not all(x.isdigit() for x in ranks)):
            errors.append(f"line {n}: give one integer 'rank' per 'ranking' name (separate several with ';')")
        for name, pos in zip(names, ranks):
            rankings[name].append((int(pos), rid))
        recs.append(rec)
    if errors:
        raise InputError("\n  ".join(["invalid rows:"] + errors))
    return recs, {k: [rid for _, rid in sorted(v)] for k, v in rankings.items()}, warnings


# ------------------------------------------------------------------ checks

def check(recs, rankings, labels, claim, view):
    by_id = {r["record_id"]: r for r in recs}
    linked = [r for r in recs if r.get("label_id")]
    score_ok = [r for r in linked if abs(r["score"]["value"] - float(labels[r["label_id"]]["score_printed"])) < 1e-9]
    pairs = []
    for name, ids in rankings.items():
        for a, b in itertools.combinations(ids, 2):
            ra, rb = by_id[a], by_id[b]
            # a row linked to a labeled record is judged on the labeled settings, otherwise on its own claims
            ja, jb = (labels[x["label_id"]] if x.get("label_id") else x for x in (ra, rb))
            v = C.comparable(ja, jb, claim=claim, view=view)
            fields = sorted({x["field"] for x in v.reasons if x["verdict"] in {C.NO, C.UNCERTAIN}
                             and (v.verdict != C.NO or x["verdict"] == C.NO)})
            pairs.append({"ranking": name, "a": a, "b": b, "verdict": v.verdict, "fields": fields,
                          "basis": ["label" if x.get("label_id") else "row" for x in (ra, rb)]})
    return {"rows": len(recs), "linked": len(linked), "linked_score_ok": len(score_ok),
            "score_mismatch": [r for r in linked if r not in score_ok], "pairs": pairs}


def describe(rec):
    return f"[{rec['record_id']}] {rec['method']} {rec['score_printed']}"


def print_report(res, recs, claim, view, details):
    by_id = {r["record_id"]: r for r in recs}
    W = 36
    line = lambda k, v: print(f"  {k:<{W}}{v}")
    c = Counter(p["verdict"] for p in res["pairs"])
    print("BRIGHT Evaluation (pilot labels: see README)")
    print("---------------------------------------------")
    line("Rows read:", res["rows"])
    line("Rows linked to a labeled result:", res["linked"])
    if res["linked"]:
        line("Linked rows with correct score:", f"{res['linked_score_ok']} / {res['linked']}")
    line("Not checked:", "extraction accuracy of unlinked rows (no BRIGHT matcher yet)")
    print()
    print(f"  Comparability for claim type '{claim}' "
          f"({'stated evidence only' if view == 'strict' else 'with standard presumptions'}):")
    line("  Valid ranked pairs:", c[C.YES] + c[C.YES_INF])
    line("  Invalid ranked pairs:", c[C.NO])
    line("  Uncertain:", c[C.UNCERTAIN])
    problems = [p for p in res["pairs"] if p["verdict"] in {C.NO, C.UNCERTAIN}]
    if res["score_mismatch"] or problems:
        print("\nImportant issues:")
        for r in res["score_mismatch"]:
            print(f"  - {describe(r)}: labeled score for {r['label_id']} differs.")
        shown = problems if details else [p for p in problems if p["verdict"] == C.NO][:8]
        for p in shown:
            why = ", ".join(PLAIN.get(f, f) for f in p["fields"]) or "see --details"
            word = "differ in" if p["verdict"] == C.NO else "cannot be confirmed comparable:"
            print(f"  - Ranking '{p['ranking']}': {describe(by_id[p['a']])} vs {describe(by_id[p['b']])} {word} {why}.")
        hidden = len(problems) - len(shown)
        if hidden > 0:
            print(f"  ... {hidden} more (use --details)")
    if details and res["pairs"]:
        print("\nAll ranked pairs:")
        for p in res["pairs"]:
            print(f"  {p['ranking']}: {p['a']} vs {p['b']}: {p['verdict']} "
                  f"(judged on {p['basis'][0]} / {p['basis'][1]} settings)"
                  + (f" [{', '.join(PLAIN.get(f, f) for f in p['fields'])}]" if p["fields"] else ""))
    print("\nSee README.md, 'Reading the report' and 'Limitations'.")


def label_summary(labels, view):
    """Rankability of the labeled set itself, per claim type."""
    recs = list(labels.values())
    print(f"BRIGHT labeled set: {len(recs)} records from {len({r['paper']['id'] for r in recs})} papers "
          f"(pilot, pending human sign-off). View: {view}.")
    for claim in ("system", "retriever", "reranker"):
        elig = [r for r in recs if claim == "system" or not C._claim_blocks(r, claim)]
        groups, blockers = defaultdict(list), Counter()
        for r in elig:
            k, info = C.group_key(r, claim, view)
            if k:
                groups[k].append(r)
            else:
                blockers.update({i["field"] for i in info})
        ranked = sum(len(g) for g in groups.values() if len(g) > 1)
        top = ", ".join(f"{PLAIN.get(f, f)} ({n})" for f, n in blockers.most_common(3))
        print(f"  {claim:<9} {ranked:>3} / {len(elig)} records rankable against another; main blockers: {top}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check comparability of ranked BRIGHT results (pilot).")
    ap.add_argument("output", nargs="?", help="CSV in the format of example_output.csv")
    ap.add_argument("--claim", default="system", choices=["system", "retriever", "reranker"])
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--strict", action="store_true", help="stated evidence only")
    ap.add_argument("--labels", action="store_true", help="summarize the labeled set instead of an output file")
    a = ap.parse_args(argv)
    view = "strict" if a.strict else "inclusive"
    labels = {r["record_id"]: r for r in C.load(GOLD)}
    if a.labels:
        label_summary(labels, view)
        return 0
    if not a.output:
        ap.error("give an OUTPUT.csv, or --labels")
    try:
        recs, rankings, warnings = read_output(Path(a.output), labels)
    except InputError as e:
        print(f"Input error: {e}", file=sys.stderr)
        return 2
    except FileNotFoundError:
        print(f"Input error: file not found: {a.output}", file=sys.stderr)
        return 2
    for w in warnings:
        print(f"Warning: {w}", file=sys.stderr)
    print_report(check(recs, rankings, labels, a.claim, view), recs, a.claim, view, a.details)
    return 0


if __name__ == "__main__":
    sys.exit(main())
