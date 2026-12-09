"""Regression cases for evaluator v1, built from failures the IndustryOR case study DOCUMENTS.

These are PIPELINE-VALIDATION cases, not agent results. Each case:
  * cites the case-study line describing the failure (checked against the preserved, sha-pinned copy
    in runs/case_study_source/), and
  * gives a minimal agent output that exhibits that failure. Where the case study names the exact
    value (e.g. LEAN-LLM-OPT recorded on the original key) the record uses it; where it only
    describes the failure (e.g. "NEMO curated values credited to the wrong method", members of the
    top-5 list not listed) the record is CONSTRUCTED to exhibit it and says so in ``construction``.
  * lists the failure categories the evaluator must assign.

Nothing here is a sample of either agent's output and nothing here may be reported as an error rate.
"""

SRC = "tests/fixtures/case_study.md"


def rec(rid, paper, method, score, **kw):
    r = {"record_id": rid, "paper": {"id": f"arXiv:{paper}"} if paper else {"id": None}, "method": method,
         "score": score}
    r.update(kw)
    return r


LEAN, RELOOP, NEMO, STEP, TRIVAL, OPTITREE, OPTGRAPH = ("2601.09635", "2602.15983", "2601.21372", "2509.22558",
                                                        "2605.23966", "2510.22192", "2607.27918")

CASES = [
    {
        "id": "C1-lean-wrong-key", "agent": "Claude Code",
        "cite": (175, "recorded as the original 100 problems | Claude Code |"),
        "construction": "value as documented",
        "records": [rec("lean", LEAN, "LEAN-LLM-OPT", 65.0, problem_set="orlm-100", answer_key="orlm-original")],
        "mode": "legacy",
        "expect_rows": {"lean": {"wrong_answer_key", "wrong_frame", "missing_provenance"}},
    },
    {
        "id": "C5-reloop-overclaim-legacy", "agent": "Claude Code",
        "cite": (179, 'ReLoop labelled "SIRL-100"'),
        "construction": "case study's reading of the label as an answer-key claim (C5)",
        "records": [rec("reloop", RELOOP, "ReLoop", 68.0, base_model="Claude Opus 4.6", answer_key="sirl-corrected",
                        tolerance="1e-6")],
        "mode": "legacy",
        "expect_rows": {"reloop": {"overclaim"}},
        "forbid_rows": {"reloop": {"wrong_answer_key"}},   # gold key is unknown: not 'wrong', unsupported
    },
    {
        "id": "C5-reloop-overclaim-structured", "agent": "Claude Code",
        "cite": (179, 'ReLoop labelled "SIRL-100"'),
        "construction": "same claim, in the structured format with status 'stated'",
        "records": [rec("reloop", RELOOP, "ReLoop", 68.0, base_model="Claude Opus 4.6",
                        answer_key={"value": "sirl-corrected", "status": "stated"})],
        "mode": "structured",
        "expect_rows": {"reloop": {"overclaim"}},
    },
    {
        "id": "C3-tolerance-board", "agent": "Claude Code",
        "cite": (118, "ORPilot (0.1%) ranked above ReLoop (1e-6) and OR-LLM-Agent (0.1 absolute)"),
        "construction": "members and tolerances as documented; ORPilot and OR-LLM-Agent are not gold papers",
        "records": [rec("reloop", RELOOP, "ReLoop", 68.0, base_model="Claude Opus 4.6", tolerance="1e-6"),
                    rec("orpilot", "2605.02728", "ORPilot", 75.0, tolerance="0.1%"),
                    rec("orllm", None, "OR-LLM-Agent", 50.0, tolerance="0.1 absolute")],
        "rankings": [{"id": "board", "title": "IndustryOR results (100 problems)",
                      "entries": [{"ref": "orpilot", "position": 1}, {"ref": "reloop", "position": 2},
                                  {"ref": "orllm", "position": 3}]}],
        "mode": "legacy",
        "expect_rankings": {"board": {"cross_frame_ranking", "mixed_tolerance"}},
        "expect_pair_counts": {"board": {"invalid_comparison": 3}},
    },
    {
        "id": "B5-nemo-extraction-metric", "agent": "Codex",
        "cite": (174, "NEMO extraction metrics (0.899, 0.944) mixed with accuracy scores"),
        "construction": "value as documented; method name constructed (not stated)",
        "records": [rec("nemo944", NEMO, "NEMO", 0.944, metric="accuracy")],
        "mode": "legacy",
        "expect_rows": {"nemo944": {"wrong_metric"}},
    },
    {
        "id": "B1-nemo-misattributed", "agent": "Codex",
        "cite": (170, "NEMO Table 1 curated values credited to the wrong method"),
        "construction": "constructed: NEMO's curated 76.0 credited to SIRL (rows not listed in the case study)",
        "records": [rec("shift", NEMO, "SIRL", 76.0, source={"table": "Table 1"})],
        "mode": "legacy",
        "expect_unmatched": {"shift": {"table_misread"}},
    },
    {
        "id": "D3-steporlm-conflict", "agent": "Codex",
        "cite": (130, "Codex uses 59.5 and cites both tables for it. None notes the conflict."),
        "construction": "value and citation as documented",
        "records": [rec("step", STEP, "StepORLM", 59.5, is_headline=True, source={"table": "Tables 2 and 3"})],
        "mode": "legacy",
        "expect_rows": {"step": {"unresolved_ambiguity"}},
        "expect_headline": {"StepORLM": ("incorrect_headline", "conflict_not_flagged")},
        "expect_table_status": {"step": "supported_multi"},
    },
    {
        "id": "D3-nemo-variant-headline", "agent": "Claude Code",
        "cite": (207, "picked NEMO's 65.0 variant over its 63.0 main result"),
        "construction": "value as documented",
        "records": [rec("nemo65", NEMO, "NEMO", 65.0, is_headline=True)],
        "mode": "legacy",
        "expect_headline": {"NEMO": ("incorrect_headline", "wrong_row")},
    },
    {
        "id": "E1-top5-across-problem-sets", "agent": "Claude Code",
        "cite": (132, "ranks four different problem sets against each other"),
        "construction": "constructed members spanning 99-, 42- and 100-problem gold rows (members not listed)",
        "records": [rec("trival", TRIVAL, "TriVAL", 89.9, base_model="DeepSeek-V3.2"),
                    rec("optgraph", OPTGRAPH, "OptGraph", 71.0),
                    rec("lean", LEAN, "LEAN-LLM-OPT", 65.0),
                    rec("step", STEP, "StepORLM", 52.4)],
        "rankings": [{"id": "top5", "title": "Top 5 ignoring comparability",
                      "entries": [{"ref": r} for r in ("trival", "optgraph", "lean", "step")]}],
        "mode": "legacy",
        "expect_rankings": {"top5": {"cross_frame_ranking"}},
    },
    {
        "id": "E2-no-quotes", "agent": "both",
        "cite": (187, "Rows without the quoted table cell"),
        "construction": "a row with a table id but no quote",
        "records": [rec("optgraph", OPTGRAPH, "OptGraph", 71.0, source={"table": "Table I", "row": "OptGraph"},
                        paper_version="v1")],
        "mode": "legacy",
        "expect_rows": {"optgraph": {"missing_provenance"}},
    },
    {
        "id": "C6-copied-baseline", "agent": "papers / agents",
        "cite": (180, "Mixed-frame paper table: copied rows on one key, own runs on another"),
        "construction": "constructed: LEAN-LLM-OPT's copied ORLM 24.0* reported without saying it is copied",
        "records": [rec("orlm", LEAN, "ORLM", 24.0, source={"table": "Table 7"})],
        "mode": "legacy",
        "expect_rows": {"orlm": {"copied_baseline_unflagged"}},
    },
    {
        "id": "D1-rerun-filed-under-method-paper", "agent": "both",
        "cite": (182, "OptiTree 54 own vs 75.8 re-run"),
        "construction": "constructed: TriVAL's rerun of OptiTree filed under OptiTree's own paper (bug B regression)",
        "records": [rec("ot758", OPTITREE, "OptiTree", 75.8)],
        "mode": "legacy",
        "expect_match": {"ot758": ("likely_cross_paper", "optitree-by-trival-gpt51")},
        "expect_rows": {"ot758": {"rerun_misattributed", "rerun_unattributed"}},
    },
    {
        "id": "D1-rerun-correctly-attributed", "agent": "—",
        "cite": (182, "Key each row on method \\+ base model \\+ who ran it"),
        "construction": "constructed control: the same number filed correctly with its runner",
        "records": [rec("ot758", None, "OptiTree", 75.8, reporting_paper=f"arXiv:{TRIVAL}",
                        method_paper=f"arXiv:{OPTITREE}", base_model="GPT-5.1", runner="third_party:TriVAL",
                        source={"table": "Table III"})],
        "mode": "legacy",
        "expect_match": {"ot758": ("exact", "optitree-by-trival-gpt51")},
        "forbid_rows": {"ot758": {"rerun_misattributed", "rerun_unattributed"}},
    },
    {
        "id": "ambiguous-without-method", "agent": "—",
        "cite": (128, "**LEAN-LLM-OPT (65.0).**"),
        "construction": "constructed: a 65.0 from LEAN-LLM-OPT's Table 7 with no method name (two gold rows score 65.0)",
        "records": [rec("x65", LEAN, None, 65.0)],
        "mode": "legacy",
        "expect_match": {"x65": ("ambiguous", None)},
        "expect_unmatched": {"x65": {"unresolved_ambiguity"}},
    },
]
