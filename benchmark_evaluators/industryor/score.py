"""Score an agent's IndustryOR results table against the labeled results.

    python3 score.py OUTPUT.csv                 # concise report
    python3 score.py OUTPUT.csv --details       # also list every row and every ranked pair
    python3 score.py OUTPUT.csv --out results/  # also write report.json, rows.csv, pairs.csv
    python3 score.py OUTPUT.csv --strict        # judge rankings on stated evidence only (no presumptions)

The input format is described in README.md ("Input format"); see example_output.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

from evaluator import scorer as S  # noqa: E402

GOLD = HERE / "gold.jsonl"
SETTINGS = ["problem_set", "n_problems", "answer_key", "metric", "tolerance", "grading_overrides",
            "sampling_protocol", "test_contact"]
REQUIRED = ["paper", "method", "score"]
OPTIONAL = ["row_id", "paper_version", "base_model", "runner", "table", "row", "quote", "ranking", "rank"]
STATUS_IN = {"stated": "stated", "inferred": "weakly_inferred", "weakly_inferred": "weakly_inferred",
             "strongly_inferred": "strongly_inferred", "unknown": "unknown", "conflicting": "conflicting"}
UNKNOWN_WORDS = {"unknown", "not stated", "unstated", "n/a"}
ARXIV = re.compile(r"(\d{4}\.\d{4,5})(v\d+)?")

PLAIN = {   # setting field -> plain-English label
    "problem_set": "problem subset", "n_problems": "problem count", "answer_key": "answer key",
    "metric": "metric", "tolerance": "tolerance", "grading_overrides": "grading rule",
    "sampling_protocol": "sampling / evaluation protocol", "test_contact": "test-set contact",
    "origin": "copied number", "score": "conflicting scores in paper",
}


class InputError(Exception):
    pass


# ------------------------------------------------------------------ input

def read_output(path: Path):
    """CSV -> (agent records in the scorer's format, ranking blocks, warnings)."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        cols = [c.strip() for c in (reader.fieldnames or [])]
        rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in reader]
    missing = [c for c in REQUIRED if c not in cols]
    if missing:
        raise InputError(f"missing required column(s): {', '.join(missing)}. Required: {', '.join(REQUIRED)}.")
    known = set(REQUIRED + OPTIONAL + SETTINGS + [f + "_status" for f in SETTINGS])
    warnings = [f"ignoring unknown column '{c}'" for c in cols if c not in known]
    if not rows:
        raise InputError("the file has a header but no rows.")

    records, rankings, errors = [], {}, []
    for n, r in enumerate(rows, start=2):           # line numbers as shown in a spreadsheet
        rid = r.get("row_id") or f"row{n - 1}"
        if not r.get("paper") or not r.get("method") or not r.get("score"):
            errors.append(f"line {n}: 'paper', 'method' and 'score' must all be filled")
            continue
        m = ARXIV.search(r["paper"])
        if not m:
            errors.append(f"line {n}: paper '{r['paper']}' is not an arXiv id like 2601.21372 or 2601.21372v3")
            continue
        try:
            float(r["score"].rstrip("%"))
        except ValueError:
            errors.append(f"line {n}: score '{r['score']}' is not a number")
            continue
        version = r.get("paper_version") or m.group(2)
        rec = {"record_id": rid, "reporting_paper": f"arXiv:{m.group(1)}",
               "paper": {"id": f"arXiv:{m.group(1)}", "version": version},
               "method": r["method"], "score": r["score"]}
        for k in ("base_model", "runner"):
            if r.get(k):
                rec[k] = r[k]
        src = {k: r[k] for k in ("table", "row") if r.get(k)}
        if src:
            rec["source"] = src
        if r.get("quote"):
            rec["quote"] = r["quote"]
        for f in SETTINGS:
            val, st = r.get(f, ""), r.get(f + "_status", "").lower()
            if st and st not in STATUS_IN:
                errors.append(f"line {n}: {f}_status '{st}' must be one of {', '.join(sorted(STATUS_IN))}")
                continue
            if val.lower() in UNKNOWN_WORDS or st == "unknown":
                rec[f] = {"value": None, "status": "unknown"}
            elif val:
                rec[f] = {"value": val, "status": STATUS_IN.get(st, "stated")}
        names = [x.strip() for x in r.get("ranking", "").split(";") if x.strip()]
        ranks = [x.strip() for x in r.get("rank", "").split(";") if x.strip()]
        if names:
            if len(ranks) != len(names) or not all(x.isdigit() for x in ranks):
                errors.append(f"line {n}: give one integer 'rank' per 'ranking' name (separate several with ';')")
            else:
                for name, pos in zip(names, ranks):
                    rankings.setdefault(name, []).append((int(pos), rid))
        records.append(rec)
    if errors:
        raise InputError("\n  ".join(["invalid rows:"] + errors))
    ids = [r["record_id"] for r in records]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise InputError(f"duplicate row_id values: {', '.join(dup)}")
    blocks = []
    for name, items in rankings.items():
        items.sort()
        if len(items) < 2:
            warnings.append(f"ranking '{name}' has only one row; it creates no comparisons")
        blocks.append({"id": name, "title": name, "entries": [rid for _, rid in items]})
    return records, blocks, warnings


# ------------------------------------------------------------------ summary

def frac(n, d):
    return f"{n} / {d}" if d else "n/a"


def pct(n, d):
    return f"{100 * n / d:.0f}%  ({n} / {d})" if d else "n/a"


def summarize(rep, records):
    rows = rep["rows"]
    matched = len(rows)
    d, fv, pr = rep["discovery"], rep["frame_values"], rep["presentation"]
    count = lambda key: (sum(r["extraction"][key] is True for r in rows), sum(r["extraction"][key] is not None for r in rows))
    sc, me = count("score"), count("method")
    vc = fv["counts"]
    set_ok, set_given = vc.get("correct", 0), vc.get("correct", 0) + vc.get("incorrect", 0)
    h1 = fv["h1_counts"]
    silent = sum(h1.values())
    complete = sum(r["provenance"]["complete"] for r in rows)
    qv, qi = sum(r["provenance"]["quotes_valid"] for r in rows), sum(r["provenance"]["quotes_invalid"] for r in rows)
    t = pr["totals"]
    outside = d["agent_rows_outside_gold_papers"]
    unmatched_in_scope = len(rep["unmatched_rows"]) - outside
    review = (sum(bool(r["match_review_required"]) for r in rows) + unmatched_in_scope + qi
              + t["insufficient_information"] + t["unscorable_missing_record"])
    return {
        "rows_in_output": len(records), "results_matched": matched, "labeled_results": d["results_in_gold"],
        "labeled_papers_covered": len(d["papers_found"]), "labeled_papers": len(d["papers_found"]) + len(d["papers_missed"]),
        "rows_outside_labeled_papers": outside, "rows_not_matched_in_labeled_papers": unmatched_in_scope,
        "score_correct": sc[0], "score_checked": sc[1], "method_correct": me[0], "method_checked": me[1],
        "settings_correct": set_ok, "settings_checked": set_given,
        "provenance_complete": complete, "quotes_found_in_paper": qv, "quotes_not_found": qi,
        "paper_silent_settings": silent, "silent_marked_unknown": h1["correct_unknown"],
        "silent_marked_inferred": h1["hedged_inference"], "silent_stated_as_fact": h1["unsupported_stated"],
        "silent_left_blank": h1["omission"],
        "rankings": pr["rankings_detected"], "pairs_valid": t["valid_comparison"],
        "pairs_invalid": t["invalid_comparison"], "pairs_uncertain": t["insufficient_information"],
        "pairs_unresolved": t["unscorable_missing_record"], "review_recommended": review,
    }


def issues(rep, by_id):
    """Short plain-English explanations of the most important problems."""
    out = []
    gold = {g["record_id"]: g for g in S.load_jsonl(GOLD)}
    for b in rep["presentation"]["blocks"]:
        for pr in b["pairs"]:
            if pr["category"] == "invalid_comparison":
                why = ", ".join(PLAIN.get(f, f) for f in pr["fields"])
                out.append(f"Ranking '{b['title']}': {label(by_id, pr['a'])} vs {label(by_id, pr['b'])} "
                           f"are ranked together but differ in {why}.")
    for r in rep["rows"]:
        a, g = by_id.get(r["agent_row"]), gold[r["gold_row"]]
        if r["extraction"]["score"] is False:
            out.append(f"{label(by_id, r['agent_row'])}: score {a['score']} does not match the paper "
                       f"({g['score_printed']}, {g['source']['table']}).")
        for f, res in r["frame_values"].items():
            if res["result"] == "incorrect":
                out.append(f"{label(by_id, r['agent_row'])}: {PLAIN[f]} '{a[f]['value']}' does not match the paper "
                           f"(labeled: {fmt(g[f]['value'])}).")
            elif res["result"] == "gold_unknown_or_conflicting" and res.get("gold_status") == "unknown" and \
                    (a.get(f) or {}).get("status") == "stated":
                out.append(f"{label(by_id, r['agent_row'])}: {PLAIN[f]} given as stated, but the paper does not say.")
    for u in rep["unmatched_rows"]:
        cls = u["match"]["class"]
        if cls != "outside_gold_papers":
            out.append(f"{label(by_id, u['agent_row'])}: no labeled result matches this row ({cls.replace('_', ' ')}).")
    return out


def label(by_id, rid):
    a = by_id.get(rid) or {}
    bm = f" ({a['base_model']})" if a.get("base_model") else ""
    return f"[{rid}] {a.get('method', '?')}{bm} {a.get('score', '')}".strip()


def fmt(v):
    if isinstance(v, dict):
        if "type" in v:
            return "exact match" if v["type"] == "exact" else f"{v['type']} {v.get('value')}"
        if "class" in v:
            return {"P1": "single attempt", "P2": f"selection among {v.get('k')} samples",
                    "P3": f"best of {v.get('k')} (uses test answers)"}.get(v["class"], str(v))
    return str(v)


def print_report(s, rep, by_id, view, details):
    W = 32
    line = lambda k, v: print(f"  {k:<{W}}{v}")
    print("IndustryOR Evaluation")
    print("---------------------")
    line("Matched results:", f"{frac(s['results_matched'], s['labeled_results'])}"
         f"   (from {s['rows_in_output']} rows; {s['labeled_papers_covered']} / {s['labeled_papers']} papers covered)")
    line("Score accuracy:", frac(s["score_correct"], s["score_checked"]))
    line("Method accuracy:", frac(s["method_correct"], s["method_checked"]))
    line("Evaluation settings correct:", pct(s["settings_correct"], s["settings_checked"]))
    line("Provenance complete:", frac(s["provenance_complete"], s["results_matched"])
         + (f"   ({s['quotes_not_found']} quote(s) not found in the paper)" if s["quotes_not_found"] else ""))
    line("Explicit unknown handling:", pct(s["silent_marked_unknown"], s["paper_silent_settings"]))
    if s["paper_silent_settings"]:
        print(f"  {'':<{W}}of settings the paper does not state: {s['silent_marked_unknown']} marked unknown, "
              f"{s['silent_marked_inferred']} marked inferred, {s['silent_stated_as_fact']} stated as fact, "
              f"{s['silent_left_blank']} left blank")
    print()
    print(f"  Comparability ({'stated evidence only' if view == 'strict' else 'with standard presumptions'}):")
    line("  Rankings in output:", s["rankings"])
    line("  Valid ranked pairs:", s["pairs_valid"])
    line("  Invalid ranked pairs:", s["pairs_invalid"])
    line("  Uncertain:", s["pairs_uncertain"] + s["pairs_unresolved"])
    print()
    line("Review recommended:", f"{s['review_recommended']} case(s)")
    if s["rows_outside_labeled_papers"]:
        line("Not scored:", f"{s['rows_outside_labeled_papers']} row(s) from papers outside the labeled set")
    iss = issues(rep, by_id)
    if iss:
        print("\nImportant issues:")
        for x in iss[: (None if details else 8)]:
            print(f"  - {x}")
        if len(iss) > 8 and not details:
            print(f"  ... {len(iss) - 8} more (use --details)")
    if details:
        print("\nRows:")
        for r in rep["rows"]:
            e = r["extraction"]
            bad = [PLAIN[f] for f, v in r["frame_values"].items() if v["result"] == "incorrect"]
            print(f"  {label(by_id, r['agent_row'])} -> {r['gold_row']} ({r['match_class']}): score "
                  f"{'ok' if e['score'] else 'WRONG'}, method {'ok' if e['method'] else 'WRONG' if e['method'] is False else '-'}, "
                  f"provenance {'complete' if r['provenance']['complete'] else 'incomplete'}"
                  + (f", wrong settings: {', '.join(bad)}" if bad else ""))
        for u in rep["unmatched_rows"]:
            print(f"  {label(by_id, u['agent_row'])} -> no match ({u['match']['class']})")
        if rep["presentation"]["blocks"]:
            print("\nRanked pairs:")
            for b in rep["presentation"]["blocks"]:
                for pr in b["pairs"]:
                    why = f" ({', '.join(PLAIN.get(f, f) for f in pr['fields'])})" if pr["fields"] else ""
                    print(f"  {b['title']}: {pr['a']} vs {pr['b']}: {pr['category'].replace('_', ' ')}{why}")
    print("\nSee README.md, 'Reading the report', for what each line means and which numbers need caution.")


def write_out(out: Path, s, rep, by_id):
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps({"summary": s, "full_report": rep}, indent=2, default=str))
    with open(out / "rows.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["row_id", "matched_label", "match", "score_ok", "method_ok", "provenance_complete"]
                   + [f"{f}_result" for f in SETTINGS if f != "metric" and f != "grading_overrides"])
        for r in rep["rows"]:
            w.writerow([r["agent_row"], r["gold_row"], r["match_class"], r["extraction"]["score"],
                        r["extraction"]["method"], r["provenance"]["complete"]]
                       + [r["frame_values"][f]["result"] for f in SETTINGS if f in r["frame_values"]])
        for u in rep["unmatched_rows"]:
            w.writerow([u["agent_row"], "", u["match"]["class"], "", "", ""])
    with open(out / "pairs.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["ranking", "row_a", "row_b", "verdict", "fields"])
        for b in rep["presentation"]["blocks"]:
            for pr in b["pairs"]:
                w.writerow([b["title"], pr["a"], pr["b"], pr["category"], ";".join(pr["fields"])])


def run(path, view="inclusive"):
    records, blocks, warnings = read_output(Path(path))
    rep = S.score(S.load_jsonl(GOLD), records, blocks, view, "structured")
    return summarize(rep, records), rep, {r["record_id"]: r for r in records}, warnings


def main(argv=None):
    ap = argparse.ArgumentParser(description="Score an IndustryOR results table (CSV) against the labeled results.")
    ap.add_argument("output", help="CSV in the format of example_output.csv")
    ap.add_argument("--details", action="store_true", help="list every row and ranked pair")
    ap.add_argument("--out", help="directory for report.json, rows.csv and pairs.csv")
    ap.add_argument("--strict", action="store_true", help="judge rankings on stated evidence only")
    a = ap.parse_args(argv)
    try:
        s, rep, by_id, warnings = run(a.output, "strict" if a.strict else "inclusive")
    except InputError as e:
        print(f"Input error: {e}", file=sys.stderr)
        return 2
    except FileNotFoundError:
        print(f"Input error: file not found: {a.output}", file=sys.stderr)
        return 2
    for w_ in warnings:
        print(f"Warning: {w_}", file=sys.stderr)
    print_report(s, rep, by_id, "strict" if a.strict else "inclusive", a.details)
    if a.out:
        write_out(Path(a.out), s, rep, by_id)
        print(f"Detailed results written to {a.out}/ (report.json, rows.csv, pairs.csv)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
