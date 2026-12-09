"""Reproducible maintenance scenarios for the monitor MVP.

    python3 -B -m monitor.scenarios [--db monitor/var/demo.db] [--report monitor/scenarios_report.md]

S1  SEEDED-ERROR TEST SCENARIO (not a research finding). A transcription error is injected into the
    operational copy of `optitree-by-optgraph-5pct`: its tolerance is set to "exact match", as if the
    Acc5% column had been read as the exact-accuracy column. That moves the 71.0 into the strict-tolerance
    comparability group. A contributor flags it and proposes the correction without a location; the
    reviewer requests evidence; the contributor adds the paper's own quote and location; the reviewer
    accepts. The record moves back to the loose-tolerance group and the rankings change. The correction
    restores the reference value, using the quote the reference itself cites (pre-checked against the
    cached paper).
S2  A correction whose quote is not in the paper is rejected; the operational record does not change.
S3  Two corrections propose different values for the same field; once one is accepted, the other is
    refused as stale (no silent overwrite).
S4  Missing-paper queue: a paper already in the reference, a new paper, a duplicate submission, triage.
Each scenario runs in its own fresh database, created from the read-only reference.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

from monitor.core import REFERENCE, Monitor, MonitorError, sha256_file  # noqa: E402

TARGET = "optitree-by-optgraph-5pct"
SEEDED_TOLERANCE = {"value": {"type": "exact", "value": None}, "status": "stated",
                    "quote": "exactly matches the ground-truth answer", "location": "Eq. 15"}
CORRECT_TOLERANCE = {"value": {"type": "relative", "value": 0.05, "denominator": "|y|+eta"}, "status": "stated",
                     "quote": "adopted from OptiTree", "location": "Eq. 16"}
PAPER = "arXiv:2607.27918"


def s1_seeded_correction(db: Path) -> dict:
    m = Monitor(db, allow_seeding=True)
    m.seed_error("test-harness", "S1", TARGET, "tolerance", SEEDED_TOLERANCE,
                 "Acc5% value recorded with the exact-match tolerance of the neighbouring column")
    seeded_place = {v: _place(m, v) for v in ("strict", "inclusive")}
    fid = m.flag("contributor-1", TARGET, "Table I prints this 71.0 in the Acc5% column, but the record says "
                 "exact-match tolerance; it is ranked against exact-match scores.", field="tolerance")
    cid = m.propose("contributor-1", TARGET, "tolerance", CORRECT_TOLERANCE,
                    {"paper": PAPER, "quote": "adopted from OptiTree"}, "Column header is Acc5%; Eq. 16 defines it.",
                    flag_id=fid)
    refused = None
    try:
        m.accept("reviewer-1", cid, "looks right")
    except MonitorError as e:
        refused = str(e)
    m.request_evidence("reviewer-1", cid, "Please give the location of the quote.")
    m.add_evidence("contributor-1", cid, {"paper": PAPER, "location": "Eq. 16", "quote": "adopted from OptiTree"})
    diff = m.accept("reviewer-1", cid, "Quote found at Eq. 16; the Acc5% metric uses a 5% relative tolerance.")
    st = m.state
    out = {"scenario": "S1", "label": "SEEDED TEST ERROR - not a research finding", "record": TARGET,
           "flag": fid, "correction": cid, "accept_without_location_refused": refused,
           "placement_after_seed": seeded_place, "placement_after_correction": {v: _place(m, v) for v in ("strict", "inclusive")},
           "diff": diff, "history": st.history[TARGET],
           "operational_equals_reference": st.records[TARGET]["tolerance"] == st.reference[TARGET]["tolerance"],
           "events": len(m.store.events()), "chain_problems": m.store.verify_chain()}
    m.close()
    return out


def s2_rejected(db: Path) -> dict:
    m = Monitor(db)
    rid = "coopa-gpt52"
    before = json.dumps(m.state.records[rid], sort_keys=True)
    cid = m.propose("contributor-2", rid, "problem_set",
                    {"value": "cleaned-42", "status": "stated", "quote": "we evaluate on the 42 cleaned problems",
                     "location": "Sec. 4"},
                    {"paper": "arXiv:2604.25847", "location": "Sec. 4", "quote": "we evaluate on the 42 cleaned problems"},
                    "Thinks COOPA used the cleaned subset.")
    pre = m.state.corrections[cid]
    from monitor.core import quote_precheck
    check = quote_precheck(pre["evidence"][-1])
    m.reject("reviewer-1", cid, f"Quote pre-check: {check['result']}; the paper's setup section does not say this.")
    after = json.dumps(m.state.records[rid], sort_keys=True)
    out = {"scenario": "S2", "record": rid, "correction": cid, "quote_precheck": check,
           "status": m.state.corrections[cid]["status"], "record_unchanged": before == after,
           "history_entries": len(m.state.history.get(rid, []))}
    m.close()
    return out


def s3_stale(db: Path) -> dict:
    m = Monitor(db)
    rid = "lean-gpt41"
    ev = {"paper": "arXiv:2601.09635", "location": "App.", "quote": "optimality tolerance"}
    c1 = m.propose("contributor-1", rid, "tolerance", {"value": {"type": "relative", "value": 1e-4}, "status": "weakly_inferred",
                                                       "inference": "solver gap read as grading tolerance"}, ev, "first")
    c2 = m.propose("contributor-2", rid, "tolerance", {"value": {"type": "absolute", "value": 1e-4}, "status": "weakly_inferred",
                                                       "inference": "solver gap read as absolute"}, ev, "second")
    m.accept("reviewer-1", c1, "illustration only")
    try:
        m.accept("reviewer-1", c2, "illustration only")
        stale = None
    except MonitorError as e:
        stale = str(e)
    out = {"scenario": "S3", "first": m.state.corrections[c1]["status"], "second": m.state.corrections[c2]["status"],
           "second_refused": stale, "history": len(m.state.history[rid])}
    m.close()
    return out


def s4_submissions(db: Path) -> dict:
    m = Monitor(db)
    a = m.submit_paper("contributor-1", "2607.27918", "OptGraph", "check coverage")
    b = m.submit_paper("contributor-1", "https://arxiv.org/abs/2612.00001", "A new IndustryOR paper (placeholder id)",
                       "reports IndustryOR accuracy")
    c = m.submit_paper("contributor-2", "arXiv:2612.00001v2", "same paper again", "duplicate")
    m.triage("reviewer-1", b[0], "accepted_for_annotation", "in scope; annotate before any result is ranked")
    st = m.state
    out = {"scenario": "S4", "statuses": [a[1], b[1], c[1]], "after_triage": st.submissions[b[0]]["status"],
           "results_status": st.submissions[b[0]]["results_status"],
           "ranked_records_unchanged": len(st.records) == len(st.reference)}
    m.close()
    return out


def _place(m, view):
    from monitor.core import placement, rankings
    return placement(rankings(m.state.records, view)).get(TARGET)


def run_all(workdir: Path) -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    for f in workdir.glob("S*.db"):
        f.unlink()
    h0 = sha256_file(REFERENCE)
    res = {"S1": s1_seeded_correction(workdir / "S1.db"), "S2": s2_rejected(workdir / "S2.db"),
           "S3": s3_stale(workdir / "S3.db"), "S4": s4_submissions(workdir / "S4.db")}
    res["reference_sha256_before"] = h0
    res["reference_sha256_after"] = sha256_file(REFERENCE)
    return res


def report_md(res: dict) -> str:
    s1 = res["S1"]
    d = s1["diff"]["rankings"]["inclusive"]["changed"]
    lines = ["# Monitor MVP: maintenance scenario results", "",
             "Generated by `python3 -B -m monitor.scenarios`. Each scenario uses a fresh operational database built "
             "from the read-only reference `industryor/gold.jsonl`.", "",
             f"Reference SHA-256 before: `{res['reference_sha256_before']}`  ",
             f"Reference SHA-256 after:  `{res['reference_sha256_after']}`  ",
             f"Byte-identical: **{res['reference_sha256_before'] == res['reference_sha256_after']}**", "",
             "## S1. Seeded-error test scenario (not a research finding)", "",
             f"- Seeded: `{TARGET}` tolerance set to exact match (labelled test event).",
             f"- After seeding (inclusive view): {_fmt_place(s1['placement_after_seed']['inclusive'])}",
             f"- Accepting a correction whose evidence lacks a location was refused: `{s1['accept_without_location_refused']}`",
             "- Reviewer requested evidence; contributor added `Eq. 16`, quote \"adopted from OptiTree\" "
             f"(pre-check: {s1['diff']['quote_precheck']['result']}).",
             f"- After acceptance (inclusive view): {_fmt_place(s1['placement_after_correction']['inclusive'])}",
             f"- Operational value equals the reference value again: {s1['operational_equals_reference']}",
             f"- Revision history entries for the record: {len(s1['history'])} (seed + correction; reference value kept in each)",
             f"- Event chain problems: {s1['chain_problems'] or 'none'}", "",
             "Ranking changes caused by the correction (inclusive view):", "",
             "| Record | Before | After |", "| :-- | :-- | :-- |"]
    for c in d:
        lines.append(f"| {c['id']} | {_fmt_place(c['before'])} | {_fmt_place(c['after'])} |")
    pc = s1["diff"]["pairs"]["inclusive"]
    lines += ["", f"Pairwise verdict changes for `{TARGET}` (inclusive view): {len(pc)}", ""]
    for p in pc[:12]:
        lines.append(f"- vs `{p['other']}`: {p['before']} -> {p['after']}")
    s2, s3, s4 = res["S2"], res["S3"], res["S4"]
    lines += ["", "## S2. Rejected correction", "",
              f"- Quote pre-check: {s2['quote_precheck']['result']}; status: {s2['status']}; "
              f"operational record unchanged: {s2['record_unchanged']}; history entries: {s2['history_entries']}", "",
              "## S3. Stale correction (no silent overwrite)", "",
              "The two proposed values are test inputs used to exercise the conflict rule, not proposed research corrections.", "",
              f"- First: {s3['first']}; second: {s3['second']} (refused: `{s3['second_refused']}`); "
              f"history entries: {s3['history']}", "",
              "## S4. Missing-paper queue", "",
              f"- Submission statuses: {', '.join(s4['statuses'])}; after triage: {s4['after_triage']}; "
              f"results status: {s4['results_status']}; ranked records unchanged: {s4['ranked_records_unchanged']}", ""]
    return "\n".join(lines)


def _fmt_place(p):
    if not p or p.get("group") is None:
        return "not placed in any comparable group"
    return f"rank {p['rank']} of {p['group_size']} in group \"{p['setting']}\""


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=str(Path(__file__).resolve().parent / "var" / "scenarios"))
    ap.add_argument("--report", default=str(Path(__file__).resolve().parent / "SCENARIO_RESULTS.md"))
    a = ap.parse_args(argv)
    res = run_all(Path(a.workdir))
    Path(a.report).write_text(report_md(res))
    print(report_md(res))


if __name__ == "__main__":
    main()
