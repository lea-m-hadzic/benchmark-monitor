"""Authoring source for the IndustryOR gold set.

Run ``python -m pipeline.build_gold`` to regenerate ``gold.jsonl`` and
``gold.csv``. Edit records *here*, not in the generated files; a test checks
that the committed JSONL matches this file.

Scope: only the nine priority papers that were re-read against their primary sources.
No other papers are included, by design.

Status vocabulary (``schema.md`` §1, renamed for the machine format):
    stated             - the paper says it (was "explicit")
    strongly_inferred  - deducible, alternatives ruled out (was "inferred_strong")
    weakly_inferred    - plausible, alternatives not ruled out (was "inferred_weak")
    unknown            - not stated, not deducible; ``value`` is always null
    conflicting        - the paper gives incompatible values; ``value`` lists them

A ``presumption`` (PR1-PR5, ``comparability_rules.md`` §6) records that the adjudicator
judged the paper's silence to meet that presumption's conditions. It does NOT change the
field's value or status; only the inclusive view reads it.
"""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JSONL = ROOT / "gold.jsonl"
CSV = ROOT / "gold.csv"

ADJ_DATE = "2026-11-08"
GOLD_VERSION = "1.2"   # 1.0->1.1: TriVAL grading_overrides (GOLD-1); 1.1->1.2: StepORLM answer key (GOLD-6)
FIELD_KEYS = [
    "base_model", "runner", "origin", "problem_set", "n_problems", "answer_key", "metric",
    "tolerance", "grading_overrides", "eval_protocol", "sampling_protocol", "test_contact",
]
FRAME_FIELDS = [
    "problem_set", "n_problems", "answer_key", "metric", "tolerance",
    "grading_overrides", "sampling_protocol", "test_contact",
]


def F(value=None, status="stated", quote=None, loc=None, inference=None, presumption=None, **extra):
    if status == "unknown":
        assert value is None, "unknown fields must have value null"
    if status == "conflicting":
        assert isinstance(value, list) and len(value) >= 2, "conflicting fields list the alternatives"
    d = {"value": value, "status": status}
    if quote:
        d["quote"] = quote
    if loc:
        d["location"] = loc
    if inference:
        d["inference"] = inference
    if presumption:
        d["presumption"] = presumption
    d.update(extra)
    return d


def tol(type_, value=None, **kw):
    return {"type": type_, "value": value, **kw}


def samp(cls, k=1, aggregation="single", n_runs=None, selector=None, borderline=False):
    return {"class": cls, "k": k, "aggregation": aggregation, "n_runs": n_runs,
            "selector": selector, "borderline": borderline}


ACC = F("accuracy_optimal_value", "stated")
P1_SINGLE = samp("P1")
AUTHORS = F("method_authors", "stated")
ORIGINAL = F("original", "stated")


def third_party(paper, status="stated", quote=None, loc=None, inference=None):
    return F(f"third_party:{paper}", status, quote, loc, inference)


RECORDS: list[dict] = []

# Paper that INTRODUCED each method (identity, v1). None = not one of our adjudicated/known papers.
# The paper that REPORTS a number is always the record's own ``paper`` (= ``reporting_paper``).
METHOD_PAPERS = {
    "OptGraph": ("arXiv:2607.27918", "OptGraph"), "ReLoop": ("arXiv:2602.15983", "ReLoop"),
    "LEAN-LLM-OPT": ("arXiv:2601.09635", "LEAN-LLM-OPT"), "NEMO": ("arXiv:2601.21372", "NEMO"),
    "OptiTree": ("arXiv:2510.22192", "OptiTree"), "TriVAL": ("arXiv:2605.23966", "TriVAL"),
    "StepORLM": ("arXiv:2509.22558", "StepORLM"), "StepORLM + GenPRM": ("arXiv:2509.22558", "StepORLM"),
    "COOPA": ("arXiv:2606.27611", "COOPA"), "Agora-Opt": ("arXiv:2604.25847", "Agora-Opt"),
    "ORLM": ("arXiv:2405.17743", "ORLM"), "SIRL": (None, "SIRL (Chen et al. 2025)"),
    "OptMATH": (None, "OptMATH"), "OptiMUS": (None, "OptiMUS"),
    "plain model": (None, "n/a: plain model, no method paper"), "CoT prompting": (None, "n/a: generic prompting"),
}


def paper(arxiv_id, version, short, defaults):
    def add(rid, method, base_model, score, table, row, column, role="headline", config="main", **fields):
        rec = {
            "record_id": rid,
            "paper": {"id": f"arXiv:{arxiv_id}", "version": version, "short_name": short},
            "method": method,
            "system_config": config,
            "row_role": role,
            "score": fields.pop("score_field", None) or F(score, "stated"),
            "score_printed": f"{score:.1f}" if isinstance(score, float) else str(score),
            "source": {"table": table, "row": row, "column": column},
            "quoted_cell": f"{score:.1f}" if isinstance(score, float) else str(score),
        }
        merged = copy.deepcopy(defaults)
        merged["base_model"] = base_model if isinstance(base_model, dict) else F(base_model, "stated")
        notes = fields.pop("notes", None)
        conflict_group = fields.pop("conflict_group", None)
        also_in = fields.pop("also_in", [])
        contradicting = fields.pop("contradicting_tables", [])
        rec["source"]["supporting_tables"] = [table] + also_in
        rec["source"]["contradicting_tables"] = contradicting
        mp_id, mp_name = METHOD_PAPERS[method]
        rec["reporting_paper"] = f"arXiv:{arxiv_id}"
        rec["method_paper"] = {"id": mp_id, "name": mp_name}
        merged.update(fields)
        for k in FIELD_KEYS:
            rec[k] = merged[k]
        rec["notes"] = (defaults.get("_notes", "") + (" " + notes if notes else "")).strip()
        if conflict_group:
            rec["conflict_group"] = conflict_group
        rec["gold_version"] = GOLD_VERSION
        if defaults.get("_corrections"):
            rec["corrections"] = copy.deepcopy(defaults["_corrections"])
        rec["adjudication"] = {
            "verified_by": "AI reader against primary paper (arXiv HTML); reconciled with case study",
            "date": ADJ_DATE,
            "confidence": defaults["_confidence"],
            "open_questions": defaults.get("_open", []),
        }
        RECORDS.append(rec)
        return rec
    return add


# ---------------------------------------------------------------- OptGraph
add = paper("2607.27918", "v1", "OptGraph", {
    "runner": AUTHORS, "origin": ORIGINAL,
    "problem_set": F("orlm-100", "stated", "100 real-world industrial OR problems", "Sec. IV-A1"),
    "n_problems": F(100, "stated", "100 real-world industrial OR problems", "Sec. IV-A1"),
    "answer_key": F("orlm-original", "weakly_inferred", loc="Sec. IV-A1",
                    inference="Links the original CardinalOperations/IndustryOR release and mentions no corrections; "
                              "whether the linked dataset was ever updated was not checked.", presumption="PR1"),
    "metric": ACC,
    "grading_overrides": F(None, "unknown"),
    "eval_protocol": F("graph-based pipeline, at most 3 validation rounds; runs, seeds and temperature not stated",
                       "stated", loc="Sec. III / IV"),
    "sampling_protocol": F(None, "unknown", inference="No runs, averaging, seeds or temperature reported.",
                           presumption="PR2"),
    "test_contact": F(None, "unknown", inference="Prompting pipeline over API models; no training described.",
                      presumption="PR4"),
    "_confidence": "medium",
    "_open": ["Is linking the original HF dataset enough for answer_key=strongly_inferred?",
              "Single run or more? (protocol unstated)"],
    "_notes": "5% metric is attributed to OptiTree, which states no tolerance.",
})
EXACT = F(tol("exact"), "stated", "exactly matches the ground-truth answer", "Eq. 15",
          inference="No numeric threshold or rounding rule given for 'exact'.")
FIVE = F(tol("relative", 0.05, denominator="|y|+eta"), "stated", "adopted from OptiTree", "Eq. 16")
add("optgraph-exact", "OptGraph", "GPT-5.1 + Gemini-3.1-Pro", 71.0, "Table I", "OptGraph", "IndustryOR Acc (exact)",
    tolerance=EXACT)
add("optgraph-5pct", "OptGraph", "GPT-5.1 + Gemini-3.1-Pro", 81.0, "Table I", "OptGraph", "IndustryOR Acc5%",
    tolerance=FIVE)
og_runner = third_party("OptGraph", "strongly_inferred", "released implementations are used directly", "Sec. IV-A",
                        "Baselines run from released code by OptGraph's authors.")
og_bm = F(None, "unknown", inference="Base model for baselines not stated.")
add("optitree-by-optgraph-exact", "OptiTree", og_bm, 64.0, "Table I", "OptiTree", "IndustryOR Acc (exact)",
    role="baseline", runner=og_runner, tolerance=EXACT, test_contact=F(None, "unknown", presumption="PR4"))
add("optitree-by-optgraph-5pct", "OptiTree", og_bm, 71.0, "Table I", "OptiTree", "IndustryOR Acc5%",
    role="baseline", runner=og_runner, tolerance=FIVE, test_contact=F(None, "unknown", presumption="PR4"))

# ---------------------------------------------------------------- ReLoop
add = paper("2602.15983", "v6", "ReLoop", {
    "runner": third_party("ReLoop", "stated", "come from our own runs", "App. G.3"),
    "origin": F("original", "stated", "come from our own runs", "App. G.3"),
    "problem_set": F("orlm-100", "stated", "IndustryOR (100 real-world instances)", "Sec. 5.1"),
    "n_problems": F(100, "stated", "IndustryOR (100 real-world instances)", "Sec. 5.1"),
    "answer_key": F(None, "unknown", loc="Sec. 5; App. G.3; App. K",
                    inference="Cites ORLM with n=100; never says original or corrected key.", presumption="PR1"),
    "metric": ACC,
    "tolerance": F(tol("relative", 1e-6), "stated", "following Chen et al.", "Sec. 4; Table 23"),
    "grading_overrides": F(None, "unknown"),
    "eval_protocol": F("greedy decoding, temperature 0, single run", "stated", "greedy decoding (temperature", "App. G.4"),
    "sampling_protocol": F(samp("P1", n_runs=1), "stated", "All results are single-run (pass@1)", "App. G.4"),
    "test_contact": F("none", "strongly_inferred", "neither of which was used during development", "Sec. 5.3",
                      inference="IndustryOR is one of the two external benchmarks; applies to ReLoop's development."),
    "_confidence": "high",
    "_open": ["Answer key (original vs SIRL-corrected) - only the authors can settle."],
    "_notes": "Table 7 (Base / CoT / +ReLoop).",
})
reloop_rows = [  # base model, method for 'Base', Base, CoT, +ReLoop
    ("Claude Opus 4.6", "plain model", 66.0, 66.0, 68.0),
    ("DeepSeek-V3.2", "plain model", 50.0, 54.0, 62.0),
    ("Qwen3-32B", "plain model", 43.0, 43.0, 46.0),
    ("OptMATH-32B", "OptMATH", 34.0, 31.0, 34.0),
    ("SIRL-32B", "SIRL", 40.0, 40.0, 43.0),
]
for bm, base_method, b, c, r in reloop_rows:
    slug = bm.lower().replace(" ", "").replace(".", "")
    finetuned = base_method != "plain model"
    tc = F(None, "unknown", inference="Fine-tuned model; its training data was not checked here.") if finetuned else None
    extra = {"test_contact": tc} if tc else {}
    note = "Rerun of a published fine-tuned model; ReLoop notes its reproduction differs from Chen et al." if finetuned else None
    add(f"reloop-base-{slug}", base_method, bm, b, "Table 7", bm, "Base", role="baseline", config="base",
        notes=note, **extra)
    add(f"reloop-cot-{slug}", "CoT prompting", bm, c, "Table 7", bm, "CoT", role="baseline", config="CoT", **extra)
    add(f"reloop-reloop-{slug}", "ReLoop", bm, r, "Table 7", bm, "+ReLoop",
        role="headline" if bm == "Claude Opus 4.6" else "variant", config="+ReLoop",
        runner=AUTHORS, origin=ORIGINAL, **extra)

# ---------------------------------------------------------------- LEAN-LLM-OPT
add = paper("2601.09635", "v3", "LEAN-LLM-OPT", {
    "runner": AUTHORS, "origin": ORIGINAL,
    "problem_set": F("orlm-100", "stated",
                     "consists of 100 real-world operations research problems from eight industries", "Sec. 4"),
    "n_problems": F(100, "stated", "consists of 100 real-world operations research problems from eight industries",
                    "Sec. 4"),
    "answer_key": F("sirl-corrected", "stated",
                    "most up-to-date versions of these benchmarks provided by Chen et al. (2025)", "Sec. 4",
                    inference="Followed by 'with known errors corrected'; sentence covers all small benchmarks."),
    "metric": ACC,
    "tolerance": F(None, "unknown", "optimality tolerance", "App.",
                   inference="Only Gurobi's optimality gap (1e-4) is given, a solver setting, not a grading "
                             "threshold. PR3 is blocked because a numeric threshold appears."),
    "grading_overrides": F(None, "unknown"),
    "eval_protocol": F("temperature 0.0, n = 1 (prompts in App. E)", "stated", loc="App. E"),
    "sampling_protocol": F(samp("P1", n_runs=1), "strongly_inferred", loc="App. E",
                           inference="Prompts use temperature 0.0 and n = 1; no pass@k or averaging for IndustryOR."),
    "test_contact": F(None, "unknown", loc="Sec. 2.3",
                      inference="Retrieves from Ref-Data (96 entries); similarity to IndustryOR reported (0.413) "
                                "but overlap not ruled out."),
    "_confidence": "high",
    "_open": ["Grading tolerance for IndustryOR."],
})
add("lean-gpt41", "LEAN-LLM-OPT", "GPT-4.1", 65.0, "Table 7", "LEAN-LLM-OPT (GPT-4.1)", "IndustryOR")
add("lean-gptoss20b", "LEAN-LLM-OPT", "gpt-oss-20B", 59.0, "Table 7", "LEAN-LLM-OPT (gpt-oss-20B)", "IndustryOR",
    role="variant")
lean_plain_runner = third_party("LEAN-LLM-OPT", "weakly_inferred", inference="Unstarred rows; presumed run by the authors.")
lean_plain_origin = F("original", "weakly_inferred", inference="Not marked '*' (copied).")
for bm, s in [("Gemini 3 Pro", 65.0), ("GPT-5.2", 56.0), ("GPT-5", 58.0), ("GPT-4.1", 54.0), ("gpt-oss-20B", 42.0)]:
    add(f"lean-plain-{bm.lower().replace(' ', '').replace('.', '')}", "plain model", bm, s, "Table 7", bm,
        "IndustryOR", role="baseline", config="plain", runner=lean_plain_runner, origin=lean_plain_origin,
        test_contact=F(None, "unknown", presumption="PR4"))
copied = F("copied_from:SIRL (Chen et al. 2025)", "stated", 'are acquired from chen et al. (2025)', "Table 7 caption",
           copied_from_record=None)
for m, s in [("ORLM", 24.0), ("OptiMUS", 31.0)]:
    add(f"lean-copied-{m.lower()}", m, F(None, "unknown"), s, "Table 7", f"{m}*", "IndustryOR", role="baseline",
        runner=F(None, "unknown", inference="Copied; the runner is whoever produced the number in Chen et al."),
        origin=copied, notes="Copied baseline; its origin row in Chen et al. (2025) is not in the gold set yet.")

# ---------------------------------------------------------------- NEMO
nemo_curated_ps = F(["orlm-100", "subset-85"], "conflicting", "Curated variants released by prior work",
                    "Table 1 caption; Table 5",
                    inference="Table 1 column 'Curated (SIRL)' points to SIRL's 100-problem release; Table 5 shows "
                              "the authors' own curation excluding 15 problems.")
nemo_curated_n = F([100, 85], "conflicting", loc="Table 1; Table 5")
nemo_curated_key = F(["sirl-corrected", "paper-own-correction:NEMO"], "conflicting",
                     "independently reviewed by at least two domain experts", "Table 5")
add = paper("2601.21372", "v3", "NEMO", {
    "runner": AUTHORS, "origin": ORIGINAL,
    "problem_set": F("orlm-100", "stated", loc="Table 4"),
    "n_problems": F(100, "stated", loc="Table 4"),
    "answer_key": F("orlm-original", "stated", loc="Table 1 'Standard' column"),
    "metric": ACC,
    "tolerance": F(tol("relative", 1e-6), "stated", "Following prior work (Chen et al., 2025)", "App. C.2"),
    "grading_overrides": F(["relaxation_mismatch_counted_correct", "verified_infeasibility_counted_correct",
                            "equivalent_formulation_counted_correct"], "stated",
                           "classify solutions as correct under the following well-defined exceptional cases",
                           "App. C.2"),
    "eval_protocol": F("internal: T=3 code implementations, candidate pool 5, up to 3 validation loops; "
                       "temperature and runs not stated", "stated", loc="Table 13"),
    "sampling_protocol": F(samp("P1", selector="internal_majority_vote", borderline=True), "weakly_inferred",
                           loc="Table 13; Sec. 4.2",
                           inference="Single pipeline run with internal candidate selection; no variability "
                                     "reported for IndustryOR (5 runs only on BWOR, ComplexOR)."),
    "test_contact": F("none", "strongly_inferred", loc="App. B.4",
                      inference="Memory bank built from OptMATH-train; retrieval-similarity check finds no "
                                "near-duplicates of test items."),
    "_confidence": "medium",
    "_open": ["Curated column: SIRL's 100-problem release or NEMO's own 85?", "76.0 (Table 1) vs 75.0 (Tables 7, 9)."],
    "_notes": "Baselines in Table 1 are copied ('most recent publicly available results'); not separate gold rows.",
})
NEMO_BM = "o3 + Claude 3.7 Sonnet (OpenHands) + Qwen3-Embedding-8B"
NEMO_BM45 = "o3 + Claude 4.5 Sonnet (OpenHands) + Qwen3-Embedding-8B"
add("nemo-standard", "NEMO", NEMO_BM, 63.0, "Table 1", "NEMO", "IndustryOR Standard")
add("nemo-curated", "NEMO", NEMO_BM, 76.0, "Table 1", "NEMO", "IndustryOR Curated (SIRL)",
    score_field=F([76.0, 75.0], "conflicting", loc="Table 1 vs Tables 7, 9", printed_here=76.0),
    contradicting_tables=["Table 7", "Table 9"],
    problem_set=nemo_curated_ps, n_problems=nemo_curated_n, answer_key=nemo_curated_key)
add("nemo-claude45-standard", "NEMO", NEMO_BM45, 65.0, "Table 9", "Claude 4.5 Sonnet backend", "IndustryOR Standard",
    role="variant", config="agent backend Claude 4.5 Sonnet")
add("nemo-claude45-curated", "NEMO", NEMO_BM45, 76.4, "Table 9", "Claude 4.5 Sonnet backend", "IndustryOR Curated",
    role="variant", config="agent backend Claude 4.5 Sonnet",
    problem_set=nemo_curated_ps, n_problems=nemo_curated_n, answer_key=nemo_curated_key)
for slug, val, cfg in [("vanilla", 0.899, "Vanilla extraction"), ("mbr", 0.944, "MBR extraction")]:
    r = add(f"nemo-extraction-consistency-{slug}", "NEMO", NEMO_BM, val, "Table 12", "IndustryOR",
            f"Consistency ({cfg})", role="non_accuracy_metric", config=cfg,
            metric=F("extraction_consistency", "stated", loc="Table 12"),
            notes="Mean pairwise similarity of extracted formulations. NOT an accuracy score; never rank.")
    r["score_printed"] = r["quoted_cell"] = f"{val:.3f}"

# ---------------------------------------------------------------- OptiTree
add = paper("2510.22192", "v1", "OptiTree", {
    "runner": AUTHORS, "origin": ORIGINAL,
    "problem_set": F("orlm-100", "stated", "contains 100 real-world problems from eight industries", "Sec. 5.1"),
    "n_problems": F(100, "stated", "contains 100 real-world problems from eight industries", "Sec. 5.1"),
    "answer_key": F("orlm-original", "weakly_inferred", inference="Cites ORLM; no corrections mentioned.",
                    presumption="PR1"),
    "metric": ACC,
    "tolerance": F(tol("exact"), "weakly_inferred", "equals ground-truth values", "Sec. 5.1",
                   inference="Correctness described as equality, no threshold anywhere.", presumption="PR3"),
    "grading_overrides": F(None, "unknown"),
    "eval_protocol": F(None, "unknown"),
    "sampling_protocol": F(None, "unknown", inference="Runs and temperature not stated.", presumption="PR2"),
    "test_contact": F(None, "unknown", presumption="PR4",
                      inference="Tree built from 400 OR-Instruct (ORLM training) problems; Sec. 3 motivation "
                                "experiments run on IndustryOR itself. Not enough to call contamination."),
    "_confidence": "high",
    "_notes": "No single IndustryOR headline in the paper; Table 1 rows are the main results per base model.",
})
add("optitree-gpt4o", "OptiTree", "GPT-4o", 48.0, "Table 1", "OptiTree (GPT-4o)", "IndustryOR")
add("optitree-deepseekv3", "OptiTree", "DeepSeek-V3", 54.0, "Table 1", "OptiTree (DeepSeek-V3)", "IndustryOR")
for bm, s in [("DeepSeek-R1", 57.0), ("o1", 53.0), ("Qwen2.5-14B", 37.0), ("Llama3.1-8B", 28.0)]:
    add(f"optitree-{bm.lower().replace('.', '')}", "OptiTree", bm, s, "Table 8", bm, "IndustryOR", role="variant",
        config="Improvement on more models")

# ---------------------------------------------------------------- TriVAL
add = paper("2605.23966", "v1", "TriVAL", {
    "runner": AUTHORS, "origin": ORIGINAL,
    "problem_set": F("subset-99", "stated", "IndustryOR [11] 99", "Table II",
                     inference="Which problem was dropped, and why, is not stated."),
    "n_problems": F(99, "stated", "IndustryOR [11] 99", "Table II"),
    "answer_key": F(None, "unknown", inference="Uses SIRL's evaluation protocol; no key named. PR1 does not apply "
                                               "(not 100 problems)."),
    "metric": ACC,
    "tolerance": F(tol("relative", 1e-6, denominator="|label|+1"), "stated", "Following the SIRL evaluation protocol",
                   "Sec. IV-A, Eq. 6"),
    # gold v1.1 correction (GOLD-1): v1.0 had F(None, "unknown")
    "grading_overrides": F(["integral_or_continuous_counted_correct_when_variable_type_unspecified"], "stated",
                           "we evaluate both the integral and the continuous settings", "Sec. IV-A",
                           inference="'If either setting matches the reference objective value, we count the instance "
                                     "as correct. This rule is applied uniformly across all methods.'"),
    "_corrections": [{"gold_version": "1.1", "field": "grading_overrides",
                      "old": {"value": None, "status": "unknown"},
                      "new": {"value": ["integral_or_continuous_counted_correct_when_variable_type_unspecified"],
                              "status": "stated"},
                      "source": "arXiv:2605.23966v1, Sec. IV-A (evaluation metric paragraph, after Eq. 6)",
                      "reason": "The paper states the rule; v1.0 adjudication missed it. Found by the condition-B pilot "
                                "agent and confirmed in the cached paper text. Gold correction, not an agent adjustment."}],
    "eval_protocol": F("five runs per method; OR-Tools and CVXPY solvers; temperature not stated", "stated",
                       "we repeat each experiment five times", "Sec. IV-A"),
    "sampling_protocol": F(samp("P3", k=5, aggregation="best_of_runs", n_runs=5), "stated",
                           "we report the best solving accuracy over the five runs", "Sec. IV-A",
                           inference="Max of run-level accuracies vs per-problem any-of-5 is ambiguous; both are P3."),
    "test_contact": F(None, "unknown", presumption="PR4", inference="Prompting framework over API models."),
    "_confidence": "high",
    "_open": ["Which problem was dropped; which answer key."],
})
add("trival-deepseekv32", "TriVAL", "DeepSeek-V3.2", 89.9, "Table III", "TriVAL (DeepSeek-V3.2)", "IndustryOR")
add("trival-gpt51", "TriVAL", "GPT-5.1", 86.9, "Table III", "TriVAL (GPT-5.1)", "IndustryOR")
tv_runner = third_party("TriVAL", "stated", "evaluated by us", "Sec. IV-A")
add("optitree-by-trival-gpt51", "OptiTree", "GPT-5.1", 75.8, "Table III", "OptiTree (GPT-5.1)", "IndustryOR",
    role="baseline", runner=tv_runner)
add("optitree-by-trival-deepseekv32", "OptiTree", "DeepSeek-V3.2", 67.7, "Table III", "OptiTree (DeepSeek-V3.2)",
    "IndustryOR", role="baseline", runner=tv_runner)

# ---------------------------------------------------------------- StepORLM
add = paper("2509.22558", "v2", "StepORLM", {
    "runner": AUTHORS, "origin": ORIGINAL,
    "problem_set": F("cleaned-42", "stated", "we selected 42 validated problems", "App. A.5"),
    "n_problems": F(42, "stated", "we selected 42 validated problems", "App. A.5"),
    # gold v1.2 (GOLD-6): v1.0/v1.1 had F("paper-own-correction:StepORLM", "strongly_inferred", ...)
    "answer_key": F(["xiao2025-cleaned", "xiao2025-cleaned+steporlm-further-cleaning"], "conflicting",
                    "further manual verification and cleaning", "App. A; Sec. 4.1",
                    inference="The 42 problems are Xiao et al. (2025)'s released cleaned IndustryOR (arXiv:2508.10047; "
                              "LLM4OR/LLM4OR static/clean_benchmarks/IndustryOR.jsonl has exactly 42 problems, sha256 "
                              "d7c2c053..., commit 2025-03-07), which StepORLM cites as 'our use of a cleaned dataset "
                              "(Xiao et al., 2025)'. StepORLM also 'builds upon their initial efforts by conducting further "
                              "manual verification and cleaning', without saying whether any IndustryOR answer changed and "
                              "without a stated data release. Two readings remain; neither is ruled out.",
                    ambiguity="multiple_readings", exclude_from_single_value_metrics=True),
    "_corrections": [{"gold_version": "1.2", "field": "answer_key",
                      "old": {"value": "paper-own-correction:StepORLM", "status": "strongly_inferred"},
                      "new": {"value": ["xiao2025-cleaned", "xiao2025-cleaned+steporlm-further-cleaning"],
                              "status": "conflicting", "exclude_from_single_value_metrics": True},
                      "source": "arXiv:2509.22558v2 App. A and Sec. 4.1; cited source arXiv:2508.10047v1 (Xiao et al. "
                                "2025) and its released cleaned IndustryOR (42 problems)",
                      "reason": "GOLD-6: v1.0/1.1 asserted StepORLM's own correction as strongly inferred. The primary "
                                "paper and its cited dataset support two readings; marked conflicting (multiple readings) "
                                "and excluded from single-value metrics. Gold correction, not an agent adjustment."}],
    "metric": ACC,
    "tolerance": F(None, "unknown", inference="No grading criterion stated."),
    "grading_overrides": F(None, "unknown"),
    "eval_protocol": F(None, "unknown", inference="Decoding/temperature not stated."),
    "sampling_protocol": F(samp("P1"), "stated", "with Pass@1 accuracy (%) on six OR benchmarks", "Table 1 caption"),
    "test_contact": F(None, "unknown", inference="Fine-tuned model; training data not checked against IndustryOR."),
    "_confidence": "high",
    "_open": ["52.4 (Table 1) vs 59.5 (Tables 2-3) for the same bare policy."],
})
step_conf = F([52.4, 59.5], "conflicting", loc="Table 1 vs Tables 2-3",
              inference="Same row label 'StepORLM'; other columns also differ; text never explains.")
add("steporlm-table1", "StepORLM", "Qwen3-8B", 52.4, "Table 1", "StepORLM", "IndOR",
    score_field=dict(step_conf, printed_here=52.4), conflict_group="steporlm-policy",
    contradicting_tables=["Table 2", "Table 3"])
add("steporlm-table2", "StepORLM", "Qwen3-8B", 59.5, "Table 2", "StepORLM", "IndOR",
    score_field=dict(step_conf, printed_here=59.5), conflict_group="steporlm-policy",
    also_in=["Table 3"], contradicting_tables=["Table 1"],
    notes="Also in Table 3 (ablation). Not a verifier result.")
add("steporlm-genprm", "StepORLM + GenPRM", "Qwen3-8B + GenPRM-8B", 61.9, "Table 1", "StepORLM+GenPRM", "IndOR",
    role="variant", config="+GenPRM inference scaling",
    sampling_protocol=F(samp("P2", k=None, aggregation="verifier_select", selector="generative_prm"),
                        "strongly_inferred", loc="Table 2",
                        inference="Listed under inference scaling strategies; number of candidates N not stated."))

# ---------------------------------------------------------------- COOPA
add = paper("2606.27611", "v1", "COOPA", {
    "runner": AUTHORS, "origin": ORIGINAL,
    "problem_set": F("orlm-100", "stated", "100 real-world industrial OR problems from ORLM", "Sec. 4.1"),
    "n_problems": F(100, "stated", "100 real-world industrial OR problems from ORLM", "Sec. 4.1"),
    "answer_key": F("orlm-original", "weakly_inferred", inference="Only 'ground-truth optimum'; no version named.",
                    presumption="PR1"),
    "metric": ACC,
    "tolerance": F(tol("absolute", 0.1), "stated", "absolute error of the ground-truth optimum", "Sec. 4.1"),
    "grading_overrides": F(None, "unknown"),
    "eval_protocol": F("k=3 candidate formulations, max-min confidence selection, iterative; runs/seeds/temperature "
                       "not stated", "stated", loc="Sec. 3-4"),
    "sampling_protocol": F(samp("P1", selector="internal_confidence_select", borderline=True), "weakly_inferred",
                           presumption="PR2",
                           inference="Candidate selection is method-internal (rules 2.4); number of runs not stated."),
    "test_contact": F("none", "weakly_inferred", presumption="PR4", inference="Prompting-only; none discussed."),
    "_confidence": "high",
    "_notes": "64.8 is the cross-backbone macro-average, not an IndustryOR score; not a gold row.",
})
add("coopa-gpt52", "COOPA", "GPT-5.2", 76.0, "Table 2", "COOPA (GPT-5.2)", "IndustryOR")
add("coopa-gpt52-noiter", "COOPA", "GPT-5.2", 77.0, "Table 6", "GPT-5.2 w/o iteration", "IndustryOR",
    role="variant", config="w/o iteration (first candidate only, same run)",
    notes="'Both rows are drawn from the same iterative run.' Keep 76.0 as the headline (rules 4.2).")

# ---------------------------------------------------------------- Agora-Opt
add = paper("2604.25847", "v1", "Agora-Opt", {
    "runner": AUTHORS, "origin": ORIGINAL,
    "problem_set": F(["cleaned-42", "orlm-100"], "conflicting", "selected 42 validated problems", "App. A.5",
                     inference="Scores 74.0/83.0/76.0 are not k/42 at one decimal; all fit /100. Appendix text "
                               "matches StepORLM's."),
    "n_problems": F([42, 100], "conflicting", loc="App. A.5 vs Tables 1-2"),
    "answer_key": F(None, "unknown", inference="Own cleaning if 42 problems; unstated otherwise."),
    "metric": ACC,
    "tolerance": F(tol("relative", 0.05, zero_fallback_absolute=1e-3), "stated", "within a relative tolerance of 5",
                   "Sec. 4.1.3"),
    "grading_overrides": F(None, "unknown"),
    "eval_protocol": F("two teams, temperature 0.01; debate only on disagreement, capped at 3 rounds", "stated",
                       "capped at 3 rounds", "Sec. 4.1"),
    "sampling_protocol": F(samp("P1", selector="internal_debate", borderline=True), "weakly_inferred",
                           "typically the better-performing", "Sec. 3.2",
                           inference="Debate is method-internal; 'better-performing' never defined operationally, "
                                     "so non-use of ground truth is inferred, not stated.", presumption="PR2"),
    "test_contact": F(None, "unknown", inference="Memory-bank source and train/test separation not stated."),
    "_confidence": "medium",
    "_open": ["42 or 100 problems? Check PDF tables against HTML."],
    "_notes": "Values read from flattened HTML tables.",
})
add("agora-gpt4o-dsv3", "Agora-Opt", "GPT-4o + DeepSeek-V3", 74.0, "Table 1", "Agora-Opt", "IndustryOR")
add("agora-gpt4o-gemini", "Agora-Opt", "GPT-4o + Gemini-2.5-Pro", 83.0, "Table 2", "GPT-4o + Gemini-2.5-Pro",
    "IndustryOR", role="variant", config="backbone combination")
add("agora-dsv3-gemini", "Agora-Opt", "DeepSeek-V3 + Gemini-2.5-Pro", 76.0, "Table 2", "DeepSeek-V3 + Gemini-2.5-Pro",
    "IndustryOR", role="variant", config="backbone combination")
add("steporlm-by-agora", "StepORLM", F(None, "unknown"), 40.0, "Table 1", "StepORLM", "IndustryOR", role="baseline",
    runner=F(None, "unknown"), origin=F(None, "unknown", inference="Not marked as copied or rerun."),
    test_contact=F(None, "unknown"),
    notes="StepORLM's own paper reports 52.4 / 59.5 on its 42-problem set.")


# ---------------------------------------------------------------- output
CSV_FIELDS = ["record_id", "paper_id", "paper_version", "paper", "method", "method_paper", "system_config", "row_role",
              "score_printed", "score_status", "table", "row", "column"]
for k in FIELD_KEYS:
    CSV_FIELDS += [f"{k}", f"{k}_status", f"{k}_presumption"]
CSV_FIELDS += ["quotes", "notes", "confidence"]


def _flat(v):
    if v is None:
        return ""
    return v if isinstance(v, (str, int, float)) else json.dumps(v, sort_keys=True)


def to_csv_row(r):
    row = {
        "record_id": r["record_id"], "paper_id": r["paper"]["id"], "paper_version": r["paper"]["version"],
        "paper": r["paper"]["short_name"], "method": r["method"],
        "method_paper": r["method_paper"]["id"] or r["method_paper"]["name"], "system_config": r["system_config"],
        "row_role": r["row_role"], "score_printed": r["score_printed"], "score_status": r["score"]["status"],
        "table": r["source"]["table"], "row": r["source"]["row"], "column": r["source"]["column"],
        "notes": r["notes"], "confidence": r["adjudication"]["confidence"],
    }
    quotes = []
    for k in FIELD_KEYS:
        f = r[k]
        row[k] = _flat(f["value"])
        row[f"{k}_status"] = f["status"]
        row[f"{k}_presumption"] = f.get("presumption", "")
        if f.get("quote"):
            quotes.append(f'{k}: "{f["quote"]}" ({f.get("location", "")})')
    row["quotes"] = " | ".join(quotes)
    return row


def render() -> tuple[str, str]:
    jsonl = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in RECORDS)
    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_FIELDS, lineterminator="\n")
    w.writeheader()
    for r in RECORDS:
        w.writerow(to_csv_row(r))
    return jsonl, buf.getvalue()


def main():
    ids = [r["record_id"] for r in RECORDS]
    assert len(ids) == len(set(ids)), "duplicate record_id"
    jsonl, csv_text = render()
    JSONL.write_text(jsonl, encoding="utf-8")
    CSV.write_text(csv_text, encoding="utf-8")
    print(f"wrote {len(RECORDS)} records to {JSONL.name} and {CSV.name}")


if __name__ == "__main__":
    main()
