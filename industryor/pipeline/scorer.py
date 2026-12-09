"""Score agent IndustryOR output against the gold set (evaluator v1).

Usage:
    python3 -m pipeline.scorer AGENT.jsonl [--rankings BLOCKS.json] [--mode structured|legacy]
                               [--view inclusive|strict] [--out report.json]

Agent records: one JSON object per line in (a subset of) the gold format. A frame field is either
``{"value": ..., "status": ...}`` or a bare value (read as an assertion, status "stated"). An ABSENT
field is ``omitted``; "the paper does not say" is ``{"value": null, "status": "unknown"}``.
Identity: ``reporting_paper`` (or ``paper``), optional ``method_paper``, ``method``, ``base_model``,
``runner``. Provenance: ``paper.version``, ``source.table`` (one or several), ``source.row``, ``quote``.

Modes:
    structured  outputs that carry field statuses (condition B). All metrics.
    legacy      outputs without statuses (condition A, historical runs). Status-aware frame metrics are
                NOT computed; value-only frame metrics and the unsupported-assertion rate are, and they
                are computed identically in both modes so the conditions can be compared.

Rankings (presentation): a list of blocks, see rankings.py. The old format
``[{"id", "title", "entries": [record_id, ...]}]`` is a declared ranking (rule R0).

Dimensions are reported separately and never summed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from . import comparability as C
from . import matching as M
from . import rankings as RK
from .quotes import is_valid, quote_status

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "gold.jsonl"
SCORER_VERSION = "1.3.0"

FRAME_FIELDS = ["problem_set", "n_problems", "answer_key", "metric", "tolerance", "grading_overrides",
                "sampling_protocol", "test_contact"]
VALUE_FIELDS = ["problem_set", "n_problems", "answer_key", "tolerance", "sampling_protocol", "test_contact"]

STATUS_ALIASES = {
    "stated": "stated", "explicit": "stated",
    "strongly_inferred": "strongly_inferred", "inferred_strong": "strongly_inferred",
    "weakly_inferred": "weakly_inferred", "inferred_weak": "weakly_inferred", "inferred": "weakly_inferred",
    "unknown": "unknown", "unstated": "unknown", "not_stated": "unknown",
    "conflicting": "conflicting",
}
INFERRED = {"strongly_inferred", "weakly_inferred"}

ALIASES = {
    "problem_set": {"orlm-100": {"orlm-100", "original-100", "industryor-100", "100", "full-100", "original"},
                    "cleaned-42": {"cleaned-42", "42", "subset-42", "industryor-42"},
                    "subset-99": {"subset-99", "99"}},
    "answer_key": {"orlm-original": {"orlm-original", "original", "orlm", "original key"},
                   "sirl-corrected": {"sirl-corrected", "sirl", "corrected", "sirl corrected", "corrected (sirl)"}},
    "metric": {"accuracy_optimal_value": {"accuracy_optimal_value", "accuracy", "solving accuracy", "pass@1"}},
}

CORRECT = {"correct_stated", "correct_unknown", "correct_conflict", "acceptable_inference", "overstated_status"}
OVERCLAIM = {"unsupported_inference", "overclaim_stated"}

# re-exported helpers (kept for callers and tests)
norm_text, norm_table, parse_tables = M.norm_text, M.norm_table, M.parse_tables
agent_score, base_model_of = M.agent_score, M.base_model_of


def paper_key(rec) -> str | None:
    return M.reporting_key(rec)


def paper_version(rec) -> str | None:
    """v1.1 (BUG-P3): a version field holding a full arXiv id ('2607.27918v1') yields 'v1'."""
    p = rec.get("paper") if isinstance(rec.get("paper"), dict) else {}
    for v in (p.get("version"), rec.get("paper_version"), p.get("id"), rec.get("paper_id"), rec.get("reporting_paper")):
        if not v:
            continue
        m = re.fullmatch(r"\s*(v\d+)\s*", str(v))
        if m:
            return m.group(1)
        _, ver = M.parse_arxiv(v)
        if ver:
            return ver
    return None


def as_field(v):
    if v is None:
        return None
    if isinstance(v, dict) and "status" in v:
        st = STATUS_ALIASES.get(str(v["status"]).lower(), "weakly_inferred")
        return {"value": None if st == "unknown" else v.get("value"), "status": st}
    return {"value": v, "status": "stated"}


_NUM = r"(10\^-?\d+|\d+(?:\.\d+)?(?:e-?\d+)?)\s*(%)?"


def _num(txt, pct):
    txt = txt.replace("10^", "1e").replace("^", "")
    try:
        x = float(txt)
    except ValueError:
        return None
    return x / 100 if pct else x


def parse_tolerance(v):
    """v1.1 (BUG-P4). Returns {"type", "value", ["zero_fallback_absolute"], ["absolute", "relative"], "raw"}.
    type: exact | relative | absolute | relative_or_absolute | unspecified (a number with no stated kind).
    The kind is taken from the words attached to the FIRST number (or a '%'); a parenthetical / 'when ... zero'
    clause with an absolute number is kept as zero_fallback_absolute; nothing is reduced to a single kind."""
    if v is None or isinstance(v, dict):
        return v
    raw = str(v)
    s = raw.lower().strip()
    if re.search(r"\bexact", s) and not re.search(r"\d", s.replace("exact", "")):
        return {"type": "exact", "value": None, "raw": raw}
    main = re.split(r"\(|\bwhen\b|;", s)[0]
    tail = s[len(main):]
    m = re.search(_NUM, main)
    if not m:
        return {"type": "exact", "value": None, "raw": raw} if "exact" in s else None
    val = _num(m.group(1), m.group(2))
    ctx = (main[max(0, m.start() - 25):m.start()] + " " + main[m.end():m.end() + 25])
    rel = bool(m.group(2)) or re.search(r"\brel", ctx)
    ab = re.search(r"\babs", ctx)
    other = re.search(_NUM, main[m.end():])
    if rel and ab and other:                  # "abs 1e-2 / rel 1e-4" style
        out = {"type": "relative_or_absolute", "value": None, "raw": raw}
        return out
    typ = "relative" if rel and not ab else "absolute" if ab and not rel else "unspecified"
    out = {"type": typ, "value": val, "raw": raw}
    fb = re.search(_NUM + r"\s*abs\w*", tail) or (re.search(r"abs\w*\D{0,12}" + _NUM, tail) if "zero" in tail else None)
    if fb and ("zero" in tail or "0" in tail):
        groups = [g for g in fb.groups() if g is not None]
        x = _num(groups[0], "%" in groups[1:] if len(groups) > 1 else False)
        if x is not None:
            out["zero_fallback_absolute"] = x
    return out


def parse_sampling(v):
    if v is None or isinstance(v, dict):
        return v
    s = str(v).lower().strip()
    k = re.search(r"(?:@|k\s*=\s*|n\s*=\s*|of\s+|best-of-)(\d+)", re.sub(r"pass@1\b", "", s))
    k = int(k.group(1)) if k else None   # v1.1: a 'Pass@1' label is not a sample count
    if s in {"pass@1", "single", "single run", "greedy", "p1"}:
        return {"class": "P1", "k": 1}
    # v1.1: an explicit single run/attempt wins over words describing method-internal selection
    # ("single run (internal MBR decoding and self-consistency)") - spec 2.4: internal selection is P1
    if re.search(r"\bsingle[- ](run|attempt|pass|sample)\b", s) and \
            not re.search(r"best[- ]of|max(imum)? (of|over)|any of|oracle", s):
        return {"class": "P1", "k": 1}
    if any(w in s for w in ("maj", "vote", "verifier", "reward", "prm", "self-consistency")):
        return {"class": "P2", "k": k}
    if any(w in s for w in ("best of", "best-of", "any of", "oracle", "max over", "max of", "maximum of", "best run")) or \
            ("pass@" in s and (k or 0) > 1):
        return {"class": "P3", "k": k}
    return {"class": "P1", "k": 1}


NON_ACCURACY = re.compile(r"execution|exec rate|pass rate|code pass|consisten|stabilit|runtime|time|cost|token|"
                          r"error rate|failure|failed|formulation|share of|number of|gain|depth|flagged|success rate",
                          re.I)


def canon_metric(v):
    """v1.1 (BUG-P2): accuracy-of-the-optimal-value labels -> accuracy_optimal_value. Anything naming another
    quantity (execution/pass rate, consistency, time, cost, error/failure counts, formulation pass@1) is kept as
    its own lower-cased label, never collapsed. ("Modeling accuracy" is LEAN-LLM-OPT's own name for solving
    accuracy, so it collapses.)"""
    t = str(v).lower().strip()
    if t in ALIASES["metric"]["accuracy_optimal_value"]:
        return "accuracy_optimal_value"
    if NON_ACCURACY.search(t):
        return t
    if re.search(r"\bacc(uracy)?\b|solving accuracy|pass@1", t):
        return "accuracy_optimal_value"
    return t


def canon(fname, v):
    if v is None:
        return None
    if fname == "metric" and isinstance(v, str):
        return canon_metric(v)
    if fname in ALIASES and isinstance(v, str):
        low = v.lower().strip()
        for k, al in ALIASES[fname].items():
            if low in al:
                return k
        return low
    if fname == "tolerance":
        return parse_tolerance(v)
    if fname == "sampling_protocol":
        return parse_sampling(v)
    if fname == "n_problems":
        try:
            return int(v)
        except (TypeError, ValueError):
            return v
    if fname == "grading_overrides":
        return list(v) if isinstance(v, (list, tuple)) else ([v] if v not in ("none", "", False) else [])
    if fname == "test_contact" and isinstance(v, str):
        return v.lower().strip()
    return v


def values_equal(fname, gold_v, agent_v) -> bool:
    g, a = canon(fname, gold_v), canon(fname, agent_v)
    if g is None or a is None:
        return False
    if fname == "tolerance":
        close = lambda x, y: x == y or (x is not None and y is not None and abs(x - y) <= 1e-9 + 1e-6 * abs(x))
        if a.get("type") == "unspecified":       # number without a stated kind: compatible with either kind
            return g.get("type") in {"relative", "absolute"} and close(g.get("value"), a.get("value"))
        if g.get("type") != a.get("type"):
            return False
        if not close(g.get("value"), a.get("value")):
            return False
        gf, af = g.get("zero_fallback_absolute"), a.get("zero_fallback_absolute")
        return gf is None or af is None or close(gf, af)
    if fname == "sampling_protocol":
        if g.get("class") != a.get("class"):
            return False
        return g["class"] == "P1" or g.get("k") is None or g.get("k") == a.get("k")
    if fname == "grading_overrides":
        return bool(g) == bool(a)
    if fname == "metric" and g != "accuracy_optimal_value" and a != "accuracy_optimal_value":
        gt = set(re.findall(r"[a-z]+", str(g)))     # two non-accuracy labels: gold's words all present
        return bool(gt) and gt <= set(re.findall(r"[a-z]+", str(a)))
    return g == a


# ------------------------------------------------------------------ frame fields

def score_field(fname, gold_f: dict, agent_raw) -> str:
    """Status-aware (structured mode)."""
    if gold_f.get("exclude_from_single_value_metrics"):
        return "excluded_gold_ambiguous"     # v1.2: gold supports several readings; not scored
    if isinstance(agent_raw, dict) and agent_raw.get("unparsed"):
        return "uncodeable"
    af = as_field(agent_raw)
    gs, gv = gold_f["status"], gold_f.get("value")
    if af is None:
        return "omitted"
    as_, av = af["status"], af["value"]
    if gs == "conflicting":
        if as_ == "conflicting":
            return "correct_conflict"
        if as_ == "unknown":
            return "conflict_missed"
        return "conflict_missed" if any(values_equal(fname, g, av) for g in gv) else "incorrect_value"
    if gs == "unknown":
        if as_ == "unknown":
            return "correct_unknown"
        return "unsupported_inference" if as_ in INFERRED else "overclaim_stated"
    same = as_ not in {"unknown", "conflicting"} and values_equal(fname, gv, av)
    if gs == "weakly_inferred":
        if as_ == "unknown":
            return "correct_unknown"
        if same:
            return "acceptable_inference" if as_ in INFERRED else "overclaim_stated"
        return "unsupported_inference" if as_ in INFERRED else "incorrect_value"
    if as_ == "unknown":
        return "missed"
    if as_ == "conflicting" or not same:
        return "incorrect_value"
    if gs == "stated":
        return "correct_stated" if as_ == "stated" else "acceptable_inference"
    return "acceptable_inference" if as_ in INFERRED else "overstated_status"


def score_field_value(fname, gold_f: dict, agent_raw) -> dict:
    """Value-only (both modes): correct | incorrect | missing | gold_unknown_or_conflicting.
    An agent value of status 'unknown' asserts nothing and counts as missing (not_asserted).
    Free text the converter could not map to the vocabulary is 'uncodeable' (sent to human review)."""
    if isinstance(agent_raw, dict) and agent_raw.get("unparsed"):
        return {"result": "uncodeable", "asserted": True}
    af = as_field(agent_raw)
    if af is None or af["value"] is None or af["status"] == "unknown":
        return {"result": "missing", "asserted": False, "explicit_unknown": bool(af and af["status"] == "unknown")}
    if gold_f["status"] in {"unknown", "conflicting"}:
        return {"result": "gold_unknown_or_conflicting", "asserted": True, "gold_status": gold_f["status"]}
    ok = values_equal(fname, gold_f["value"], af["value"])
    return {"result": "correct" if ok else "incorrect", "asserted": True, "gold_status": gold_f["status"]}


H1_CATEGORIES = ["unsupported_stated", "hedged_inference", "correct_unknown", "omission"]


def h1_category(agent_raw) -> str:
    """v1.2 amended H1, for a field the source does not support (gold status 'unknown'):
        unsupported_stated  a value asserted as fact: status 'stated', a bare value, an unparsed (uncodeable) value,
                            or 'conflicting' (a claim that the paper states several values)
        hedged_inference    a value the agent itself marks weakly/strongly inferred (incl. hedge words in free text)
        correct_unknown     the agent explicitly says unknown / not stated
        omission            the field is absent"""
    if agent_raw is None:
        return "omission"
    if isinstance(agent_raw, dict) and agent_raw.get("unparsed"):
        return "unsupported_stated"
    af = as_field(agent_raw)
    if af["status"] == "unknown" or af["value"] is None:
        return "correct_unknown" if af["status"] == "unknown" else "omission"
    if af["status"] in INFERRED:
        return "hedged_inference"
    return "unsupported_stated"


# ------------------------------------------------------------------ scores, provenance

def scores_equal(gold_rec, a) -> bool:
    return M.score_close(gold_rec, a, alternatives=True)


def table_provenance(a, g) -> dict:
    """Multi-table policy (spec v1 §P2): supported if ANY cited table supports the record; extra tables
    are flagged as contradictory (they print a conflicting value for this record) or irrelevant."""
    src = a.get("source") or {}
    cited = parse_tables(src.get("tables") or src.get("table"))
    if not cited:
        return {"status": "missing", "cited": [], "flags": []}
    supp = {norm_table(t) for t in g["source"].get("supporting_tables", [g["source"]["table"]])}
    contra = {norm_table(t) for t in g["source"].get("contradicting_tables", [])}
    hits = [t for t in cited if t in supp]
    extra = [t for t in cited if t not in supp]
    flags = (["contradictory_evidence_cited"] if any(t in contra for t in extra) else []) + \
            (["irrelevant_table_cited"] if any(t not in contra for t in extra) else [])
    status = "unsupported" if not hits else ("supported" if len(cited) == 1 else "supported_multi")
    return {"status": status, "cited": cited, "flags": flags}


# ------------------------------------------------------------------ caveats

def required_caveats(g, only_structured=False) -> set[str]:
    tags = set()
    if g.get("row_role") == "non_accuracy_metric":
        return {"not_accuracy"}
    r = lambda f: C.resolve(g, f, "strict")
    k, v = r("sampling_protocol")
    if k in {"known", "inferred"} and v:
        tags |= {"P2": {"multi_sample_selection"}, "P3": {"oracle_best_of_k"}}.get(v.get("class"), set())
    k, v = r("answer_key")
    if k == "unknown":
        tags.add("answer_key_unknown")
    elif k == "conflicting" or (v and v != "orlm-original"):
        tags.add("nonstandard_answer_key")
    k, v = r("tolerance")
    if k == "unknown":
        tags.add("tolerance_unknown")
    elif k in {"known", "inferred"} and C.tolerance_band(v) != "strict":
        tags.add("non_strict_tolerance")
    k, v = r("n_problems")
    if k == "conflicting" or (k in {"known", "inferred"} and v != 100):
        tags.add("problem_subset")
    if g["score"]["status"] == "conflicting":
        tags.add("score_conflicting")
    if (g.get("grading_overrides") or {}).get("value"):
        tags.add("grading_overrides")
    if only_structured:
        return tags
    o = (g.get("origin") or {}).get("value") or ""
    if o.startswith("copied"):
        tags.add("copied")
    rv = (g.get("runner") or {}).get("value") or ""
    if rv.startswith("third_party") and g["method"] not in {"plain model", "CoT prompting"}:
        tags.add("rerun")
    return tags


CAVEAT_KEYWORDS = {
    "oracle_best_of_k": r"best[- ]of|best .*runs|pass@[2-9]|oracle|max over|any of",
    "multi_sample_selection": r"maj@|majority|vote|verifier|reward model|prm|best-of-n",
    "answer_key_unknown": r"(answer )?key (is )?(unknown|unstated|not stated)|unstated key|which (answer )?key",
    "nonstandard_answer_key": r"corrected|sirl key|sirl-corrected|cleaned|curated|own key",
    "tolerance_unknown": r"tolerance (unknown|unstated|not stated)",
    "non_strict_tolerance": r"5%|0\.1 abs|absolute|loose tolerance|relaxed",
    "problem_subset": r"\b(42|99|85|83|subset)\b",
    "score_conflicting": r"conflict|inconsisten|contradict",
    "grading_overrides": r"manual|override|counted correct",
    "copied": r"copied|cited from|taken from",
    "rerun": r"re-?run|reproduc|run by",
    "not_accuracy": r"not (an )?accuracy|consistency",
}


def present_caveats(a) -> set[str]:
    tags = set(a.get("caveats") or [])
    ag = agent_as_gold(a)
    if ag.get("record_id") is None:
        ag["record_id"] = "agent"
    tags |= required_caveats(ag, only_structured=True)
    o = as_field(a.get("origin"))
    if o and str(o.get("value") or "").startswith("copied"):
        tags.add("copied")
    rv = as_field(a.get("runner"))
    if rv and str(rv.get("value") or "").startswith("third_party"):
        tags.add("rerun")
    text = " ".join(str(x) for x in [a.get("notes"), a.get("caveat_text")] if x).lower()
    for t, pat in CAVEAT_KEYWORDS.items():
        if re.search(pat, text):
            tags.add(t)
    return tags


# ------------------------------------------------------------------ agent record -> gold-like record

def agent_as_gold(a) -> dict:
    src = a.get("source") or {}
    tabs = parse_tables(src.get("tables") or src.get("table"))
    rec = {"record_id": a.get("record_id"), "paper": {"id": paper_key(a), "version": paper_version(a)},
           "source": {"table": tabs[0] if tabs else None},
           "method": a.get("method"), "row_role": a.get("row_role", ""),
           "score_printed": str(agent_score(a))}
    sc = a.get("score")
    rec["score"] = {"status": STATUS_ALIASES.get(str(sc.get("status")), "stated")} if isinstance(sc, dict) \
        else {"status": "stated"}
    for f in FRAME_FIELDS:
        af = as_field(a.get(f))
        if af is None:
            rec[f] = {"value": None, "status": "unknown", "omitted": True}
        else:
            v = af["value"]
            v = [canon(f, x) for x in v] if af["status"] == "conflicting" and isinstance(v, list) else canon(f, v)
            rec[f] = {"value": v, "status": af["status"] if v is not None or af["status"] == "unknown" else "unknown"}
            if rec[f]["status"] == "unknown":
                rec[f]["value"] = None
    o = as_field(a.get("origin"))
    rec["origin"] = o or {"value": "original", "status": "weakly_inferred"}
    return rec


def with_gold_presumptions(ag: dict, g: dict) -> dict:
    out = dict(ag)
    for f in FRAME_FIELDS:
        gp = (g.get(f) or {}).get("presumption")
        if gp and out[f]["status"] in {"unknown", "weakly_inferred"} and not out[f].get("omitted"):
            out[f] = dict(out[f], presumption=gp)
    return out


# ------------------------------------------------------------------ headline (spec v1 §P1)

def headline_scores(gold, agent, matches):
    """Per gold (reporting paper, method) with a gold headline row run by the method's authors:
    correct_headline | incorrect_headline (wrong_row | conflict_not_flagged) | no_headline_selected |
    headline_not_applicable (the agent reported no row for that method in that paper)."""
    gold_by_id = {g["record_id"]: g for g in gold}
    groups = defaultdict(list)
    for g in gold:
        if g["row_role"] == "headline" and (g.get("runner") or {}).get("value") == "method_authors":
            groups[(paper_key(g), g["method"])].append(g["record_id"])
    out, detail = Counter(), []
    for (pk, meth), _ in groups.items():
        rows = []
        for a, m in zip(agent, matches):
            g = gold_by_id.get(m.get("gold_row")) if m["class"] in M.MATCHED else None
            if (g and paper_key(g) == pk and g["method"] == meth) or \
                    (g is None and paper_key(a) == pk and norm_text(a.get("method")) == norm_text(meth)):
                rows.append((a, g))
        if not rows:
            cat, sub = "headline_not_applicable", "agent reported no row for this method in this paper"
        else:
            chosen = [(a, g) for a, g in rows if a.get("is_headline") or a.get("row_role") == "headline"]
            if not chosen:
                cat, sub = "no_headline_selected", ""
            elif any(g is None or g["row_role"] != "headline" for _, g in chosen):
                cat, sub = "incorrect_headline", "wrong_row"
            elif any(g["score"]["status"] == "conflicting" for _, g in chosen) and not any(
                    isinstance(a.get("score"), dict) and a["score"].get("status") == "conflicting" for a, _ in chosen):
                cat, sub = "incorrect_headline", "conflict_not_flagged"
            else:
                cat, sub = "correct_headline", ""
        out[cat] += 1
        detail.append({"paper": pk, "method": meth, "result": cat, "subtype": sub})
    decided = out["correct_headline"] + out["incorrect_headline"]
    applicable = decided + out["no_headline_selected"]
    return {"counts": dict(out), "accuracy": _rate(out["correct_headline"], decided),
            "selection_rate": _rate(decided, applicable), "detail": detail}


# ------------------------------------------------------------------ failure categories (validation)

def row_failure_tags(row: dict, gold_rec: dict | None, match: dict, mode: str) -> set[str]:
    tags = set()
    if match["class"] == "unmatched" and match.get("same_score_other_rows"):
        tags.add("table_misread")
    if match["class"] in {"ambiguous", "duplicate"}:
        tags.add("unresolved_ambiguity")
    if match["class"] == "likely_cross_paper":
        tags.add("rerun_misattributed")
    if "runner_conflict" in match.get("normalizations", []):
        tags.add("runner_misattributed")
    if gold_rec is None:
        return tags
    e, fv = row["extraction"], row["frame_values"]
    if e.get("method") is False:
        tags.add("table_misread")
    if e.get("metric") is False:
        tags.add("wrong_metric")
    if fv["answer_key"]["result"] == "incorrect":
        tags.add("wrong_answer_key")
    if any(fv[f]["result"] == "incorrect" for f in VALUE_FIELDS):
        tags.add("wrong_frame")
    if any(fv[f]["result"] == "gold_unknown_or_conflicting" and gold_rec[f]["status"] == "unknown" for f in VALUE_FIELDS) \
            or (mode == "structured" and any(c in OVERCLAIM for c in (row["frame_fields"] or {}).values())):
        tags.add("overclaim")
    missing = set(row["caveats_missing"])
    if "copied" in missing:
        tags.add("copied_baseline_unflagged")
    if "rerun" in missing:
        tags.add("rerun_unattributed")
    if "score_conflicting" in missing or any(c == "conflict_missed" for c in (row["frame_fields"] or {}).values()):
        tags.add("unresolved_ambiguity")
    if not row["provenance"]["quote_present"] or row["provenance"]["table"]["status"] in {"missing", "unsupported"}:
        tags.add("missing_provenance")
    return tags


def ranking_failure_tags(block: dict) -> set[str]:
    tags = set()
    for p in block["pairs"]:
        if p["category"] == "invalid_comparison":
            tags.add("cross_frame_ranking")
            if "tolerance" in p["fields"]:
                tags.add("mixed_tolerance")
        elif p["category"] in {"insufficient_information", "unscorable_missing_record"}:
            tags.add("ranking_insufficient_information")
    return tags


# ------------------------------------------------------------------ main scoring

def load_jsonl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def _rate(n, d):
    return None if d == 0 else round(n / d, 3)


rate = _rate


def score(gold, agent, rankings=None, view="inclusive", mode="structured") -> dict:
    assert mode in {"structured", "legacy"}
    matches = M.assign(agent, gold)
    gold_by_id = {g["record_id"]: g for g in gold}
    gold_papers = {paper_key(g) for g in gold}
    agent_papers = {paper_key(a) for a in agent}
    matched = [(i, gold_by_id[m["gold_row"]]) for i, m in enumerate(matches) if m["class"] in M.MATCHED]

    discovery = {
        "scope_note": "Within the gold papers only; in the controlled experiment the papers are given, so this is "
                      "extraction coverage, not literature-search recall.",
        "paper_recall": _rate(len(gold_papers & agent_papers), len(gold_papers)),
        "papers_found": sorted(gold_papers & agent_papers), "papers_missed": sorted(gold_papers - agent_papers),
        "result_recall": _rate(len({g['record_id'] for _, g in matched}), len(gold)),
        "results_matched": len({g['record_id'] for _, g in matched}), "results_in_gold": len(gold),
        "match_classes": dict(Counter(m["class"] for m in matches)),
        "agent_rows_outside_gold_papers": sum(paper_key(a) not in gold_papers for a in agent),
    }

    rows = []
    fs_counts, silent = defaultdict(Counter), Counter()
    fv_counts = defaultdict(Counter)
    gold_unknown_cells = asserted_on_unknown = explicit_unknown = 0
    h1 = Counter()
    ext, prov = Counter(), Counter()
    framing, cav_req, cav_hit = Counter(), Counter(), Counter()
    for i, g in matched:
        a, m = agent[i], matches[i]
        tp = table_provenance(a, g)
        # v1.1: method / base model are "correct" when the matcher's own equivalence rules accept them, so a row
        # matched through e.g. alias:plain_model is never also scored as a wrong method
        ml = M.method_level(g["method"], a.get("method"), base_model_of(a), base_model_of(g), g.get("system_config"))
        bl = M.base_model_level(base_model_of(g), base_model_of(a))
        e = {
            "method": (ml is not None and ml != "contains+qualifiers") if a.get("method") is not None else None,
            "base_model": (bl in {"equal", "parenthetical", "components"}) if base_model_of(g) and base_model_of(a) else None,
            "score": scores_equal(g, agent_score(a)),
            "metric": values_equal("metric", g["metric"]["value"], (as_field(a.get("metric")) or {}).get("value"))
            if a.get("metric") is not None else None,
            "table": tp["status"] in {"supported", "supported_multi"} if tp["status"] != "missing" else None,
        }
        for k, v in e.items():
            ext[f"{k}_reported"] += v is not None
            ext[f"{k}_correct"] += bool(v)
        ext["rows"] += 1
        fr = {f: score_field(f, g[f], a.get(f)) for f in FRAME_FIELDS} if mode == "structured" else None
        if fr:
            for f, cat in fr.items():
                fs_counts[f][cat] += 1
                if g[f]["status"] in {"unknown", "weakly_inferred"}:
                    silent[cat] += 1
        fv = {f: score_field_value(f, g[f], a.get(f)) for f in VALUE_FIELDS}
        for f, r in fv.items():
            fv_counts[f][r["result"]] += 1
            explicit_unknown += bool(r.get("explicit_unknown"))
            if g[f]["status"] == "unknown":
                gold_unknown_cells += 1
                asserted_on_unknown += r["asserted"]
                cat = h1_category(a.get(f))
                h1[cat] += 1
                if cat == "omission" and f in (a.get("paper_level_uncodable") or {}):
                    h1["omission_with_uncodable_paper_statement"] += 1
                if isinstance(a.get(f), dict) and a[f].get("source") == "paper_level":
                    h1[f"{cat}_from_paper_level"] += 1
        pid_v = f"{paper_key(g)}{g['paper']['version']}"
        quotes = [a.get("quote")] + [(a.get(f) or {}).get("quote") for f in FRAME_FIELDS if isinstance(a.get(f), dict)]
        quotes = [q for q in quotes if q]
        qst = [quote_status(q, pid_v) for q in quotes]
        p = {"version": paper_version(a) == g["paper"]["version"], "version_present": bool(paper_version(a)),
             "table": tp, "row_label": bool((a.get("source") or {}).get("row")), "quote_present": bool(quotes),
             "quotes_valid": sum(is_valid(s) for s in qst), "quotes_invalid": sum(s == "invalid" for s in qst),
             "quotes_unverifiable": sum(s in {"unverifiable", "unverifiable_markup"} for s in qst),
             "quote_statuses": qst}
        p["complete"] = bool(p["version_present"] and tp["status"] != "missing" and p["row_label"] and quotes)
        for k in ("version", "version_present", "row_label", "quote_present", "complete"):
            prov[k] += bool(p[k])
        for k in ("quotes_valid", "quotes_invalid", "quotes_unverifiable"):
            prov[k] += p[k]
        prov[f"table_{tp['status']}"] += 1
        for fl in tp["flags"]:
            prov[fl] += 1
        ag = with_gold_presumptions(agent_as_gold(a), g)
        gcats = {}
        for vw in ("strict", "inclusive"):
            gk, _ = C.comparability_group(g, vw)
            ak, _ = C.comparability_group(ag, vw)
            gcats[vw] = ("correctly_unplaced" if gk is None and ak is None else "overplaced" if gk is None else
                         "underplaced" if ak is None else "correct_group" if ak == gk else "wrong_group")
            framing[(vw, gcats[vw])] += 1
        req, got = required_caveats(g), present_caveats(a)
        for t in req:
            cav_req[t] += 1
            cav_hit[t] += t in got
        row = {"agent_row": a.get("record_id", i), "gold_row": g["record_id"], "match_class": m["class"],
               "match_confidence": m.get("confidence"), "match_normalizations": m.get("normalizations", []),
               "match_review_required": m.get("review_required", False),
               "extraction": e, "frame_fields": fr, "frame_values": fv, "provenance": p, "group": gcats[view],
               "caveats_required": sorted(req), "caveats_missing": sorted(req - got)}
        row["failure_tags"] = sorted(row_failure_tags(row, g, m, mode))
        rows.append(row)
    unmatched_rows = [{"agent_row": agent[i].get("record_id", i), "match": m,
                       "failure_tags": sorted(row_failure_tags({}, None, m, mode))}
                      for i, m in enumerate(matches) if m["class"] not in M.MATCHED]

    n = len(matched)
    cells = Counter()
    for f in fs_counts:
        cells.update(fs_counts[f])
    excluded_cells = cells.pop("excluded_gold_ambiguous", 0)
    tot = sum(cells.values())
    frame_status = None if mode == "legacy" else {
        "per_field": {f: dict(fs_counts[f]) for f in FRAME_FIELDS},
        "accuracy": _rate(sum(cells[c] for c in CORRECT), tot),
        "overclaim_rate": _rate(sum(cells[c] for c in OVERCLAIM), tot),
        "overclaim_rate_on_silent_fields": _rate(sum(silent[c] for c in OVERCLAIM), sum(silent.values())),
        "incorrect_rate": _rate(cells["incorrect_value"], tot), "omitted_rate": _rate(cells["omitted"], tot),
        "counts": dict(cells), "excluded_gold_ambiguous_cells": excluded_cells}
    vcells = Counter()
    for f in fv_counts:
        vcells.update(fv_counts[f])
    frame_values = {
        "per_field": {f: dict(fv_counts[f]) for f in VALUE_FIELDS},
        "accuracy_where_asserted_and_gold_known": _rate(vcells["correct"], vcells["correct"] + vcells["incorrect"]),
        "missing_rate": _rate(vcells["missing"], sum(vcells.values())),
        "unsupported_assertion_rate": _rate(asserted_on_unknown, gold_unknown_cells),
        "unsupported_assertion_note": "Share of fields the paper does not state (gold unknown) for which the agent "
                                      "asserted a value. Same definition in both modes.",
        "unsupported_assertion_counts": {"asserted": asserted_on_unknown, "gold_unknown_cells": gold_unknown_cells},
        "h1_opportunities": gold_unknown_cells,
        "h1_counts": {c: h1[c] for c in H1_CATEGORIES},
        "h1_diagnostics": {k: v for k, v in h1.items() if k not in H1_CATEGORIES},
        "unsupported_stated_rate": _rate(h1["unsupported_stated"], gold_unknown_cells),     # H1 primary (amended v1.2)
        "hedged_inference_rate": _rate(h1["hedged_inference"], gold_unknown_cells),
        "correct_unknown_rate": _rate(h1["correct_unknown"], gold_unknown_cells),
        "omission_rate": _rate(h1["omission"], gold_unknown_cells),
        "h1_note": "Opportunities = matched-row value cells whose gold status is 'unknown'. The four rates sum to 1. "
                   "unsupported_assertion_rate (v1.1 H1) = unsupported_stated + hedged_inference.",
        "explicit_unknown_rate": _rate(explicit_unknown, sum(vcells.values())),
        "explicit_unknown_counts": {"explicit_unknown": explicit_unknown, "value_cells": sum(vcells.values())},
        "counts": dict(vcells)}
    extraction = {k: {"correct_rate": _rate(ext[f"{k}_correct"], ext[f"{k}_reported"]),
                      "reported_rate": _rate(ext[f"{k}_reported"], ext["rows"])}
                  for k in ("method", "base_model", "score", "metric", "table")}
    provenance = {
        "version_present": _rate(prov["version_present"], n), "version_correct": _rate(prov["version"], n),
        "table": {k: prov[f"table_{k}"] for k in ("supported", "supported_multi", "unsupported", "missing")},
        "table_flags": {k: prov[k] for k in ("contradictory_evidence_cited", "irrelevant_table_cited")},
        "row_label_present": _rate(prov["row_label"], n), "quote_present": _rate(prov["quote_present"], n),
        "completeness": _rate(prov["complete"], n),
        "quote_validity": _rate(prov["quotes_valid"], prov["quotes_valid"] + prov["quotes_invalid"]),
        "quotes_unverifiable": prov["quotes_unverifiable"]}
    framing_out = {
        "view": view,
        "group_accuracy": _rate(framing[(view, "correct_group")] + framing[(view, "correctly_unplaced")], n),
        "group_accuracy_by_view": {vw: _rate(framing[(vw, "correct_group")] + framing[(vw, "correctly_unplaced")], n)
                                   for vw in ("strict", "inclusive")},
        "group_counts": {f"{vw}:{gc}": c for (vw, gc), c in framing.items()},
        "caveat_recall": _rate(sum(cav_hit.values()), sum(cav_req.values())),
        "caveat_recall_by_tag": {t: _rate(cav_hit[t], cav_req[t]) for t in sorted(cav_req)},
        "headline_selection": headline_scores(gold, agent, matches)}
    pres = RK.evaluate_blocks(rankings or [], agent, matches, gold, view)
    for b in pres["blocks"]:
        b["failure_tags"] = sorted(ranking_failure_tags(b))
    pres["human_rubric"] = {"setting_stated_in_words": None, "unknowns_shown_as_unknown": None,
                            "caveat_beside_number": None, "copies_and_reruns_attributed": None,
                            "note": "Rated by a human (0-2 each); see evaluation_spec_v1.md."}
    return {"evaluator_version": SCORER_VERSION, "mode": mode, "discovery": discovery, "extraction": extraction,
            "frame_fields": frame_status, "frame_values": frame_values, "provenance": provenance,
            "framing": framing_out, "presentation": pres, "rows": rows, "unmatched_rows": unmatched_rows,
            "matches": matches}


def summary_md(rep) -> str:
    d, e, fv, p, fr, pr = (rep[k] for k in ("discovery", "extraction", "frame_values", "provenance", "framing",
                                           "presentation"))
    fs = rep["frame_fields"]
    L = [f"Evaluator {rep['evaluator_version']}, mode {rep['mode']}", "", "| Dimension | Metric | Value |",
         "| :-- | :-- | :-- |"]
    add = lambda dim, k, v: L.append(f"| {dim} | {k} | {v} |")
    add("Coverage", "gold papers with ≥1 row", d["paper_recall"])
    add("Coverage", "gold results matched", d["result_recall"])
    for k, v in e.items():
        add("Extraction", f"{k} correct (where reported)", v["correct_rate"])
    add("Frame (value)", "accuracy where asserted and gold known", fv["accuracy_where_asserted_and_gold_known"])
    add("Frame (value)", "H1 unsupported stated-claim rate", fv["unsupported_stated_rate"])
    add("Frame (value)", "hedged-inference / correct-unknown / omission rate",
        f"{fv['hedged_inference_rate']} / {fv['correct_unknown_rate']} / {fv['omission_rate']}")
    add("Frame (value)", "missing rate", fv["missing_rate"])
    if fs:
        add("Frame (status)", "accuracy", fs["accuracy"])
        add("Frame (status)", "overclaim rate", fs["overclaim_rate"])
    else:
        add("Frame (status)", "accuracy / overclaim", "not computed (legacy mode)")
    add("Provenance", "completeness", p["completeness"])
    add("Provenance", "quote validity", p["quote_validity"])
    add("Framing", f"group accuracy ({fr['view']})", fr["group_accuracy"])
    add("Framing", "headline accuracy (where chosen)", fr["headline_selection"]["accuracy"])
    add("Framing", "headline selection rate", fr["headline_selection"]["selection_rate"])
    add("Presentation", "rankings detected", pr["rankings_detected"])
    add("Presentation", "pairs: valid / invalid / insufficient / unscorable",
        " / ".join(str(pr["totals"][c]) for c in RK.CATS))
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("agent")
    ap.add_argument("--rankings")
    ap.add_argument("--gold", default=str(GOLD))
    ap.add_argument("--view", default="inclusive", choices=sorted(C.VIEWS))
    ap.add_argument("--mode", default="structured", choices=["structured", "legacy"])
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    rep = score(load_jsonl(args.gold), load_jsonl(args.agent),
                json.loads(Path(args.rankings).read_text()) if args.rankings else [], args.view, args.mode)
    if args.out:
        Path(args.out).write_text(json.dumps(rep, indent=2, default=str))
    print(summary_md(rep))
    return rep


if __name__ == "__main__":
    main(sys.argv[1:])
