"""Comparability rules for BRIGHT results (see ../README.md, "What counts as comparable").

    comparable(a, b, claim="system", view="strict") -> Verdict(verdict, reasons, flags)
    group_key(rec, claim="system", view="strict") -> (key | None, info)

claim:
    "system"    - "pipeline A scores higher than pipeline B on BRIGHT". Only the benchmark frame must match;
                  pipeline choices (query rewriting, reranking, models) are identity and shown beside the number.
    "retriever" - "retriever A beats retriever B". Both rows must be retriever-only (no reranker, no fusion or
                  agent stage), with the same query formulation.
    "reranker"  - "reranker A beats reranker B". Both rows must end in a reranker over the same first stage,
                  with the same first-stage query formulation, rerank depth and reranker query.
view: "strict" (stated + strongly inferred) or "inclusive" (adds presumptions PB1-PB4; PB5 applies in both).

Verdicts: yes / yes_with_inferred / uncertain / no, plus field-level reasons.
Invariant (tested): comparable(...) is yes or yes_with_inferred exactly when both records have the same non-null
group_key under the same claim and view.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

YES, YES_INF, UNCERTAIN, NO = "yes", "yes_with_inferred", "uncertain", "no"
_ORDER = {YES: 0, YES_INF: 1, UNCERTAIN: 2, NO: 3}
CLAIMS = {"system", "retriever", "reranker"}
VIEWS = {"strict", "inclusive"}

# Dataset-revision eras. Every Hugging Face upload before the 2026-11-07 label correction is treated as one era
# (a policy choice: earlier uploads are not distinguishable from what papers report).
CORRECTION_SHA = "c12d4458a136"
PRE_CORRECTION_SHAS = {"3066d29c9651", "083c8d8cb06f", "eff4df61a67a", "3ad1b594bca9", "65e455eba1e6",
                       "0dc152a5d693", "1c9ff4a40903", "c641383c7e77", "95d97a196787", "3ee09c744d11",
                       "58e507630059"}

ALL12 = ["biology", "earth_science", "economics", "psychology", "robotics", "stackoverflow", "sustainable_living",
         "leetcode", "pony", "aops", "theoremqa_questions", "theoremqa_theorems"]
NAMED_AGGREGATES = {
    "avg12": ALL12,
    "avg_stackexchange7": ALL12[:7],
    "avg_long8": ALL12[:7] + ["pony"],
}

PRESUMED = {   # presumptions applied in the inclusive view only (README, 'Strict and inclusive views')
    "PB1": ("excluded_ids_applied", True),
    "PB2": ("selection_protocol", {"class": "P1"}),
    "PB3": ("external_resources", "none"),
    "PB4": ("test_contact", "none"),
}

SOFT_CONTACT = {"same_source_training", "tuned_on_test"}
HARD_CONTACT = {"synthetic_from_bright_corpus", "train_on_test"}

BENCHMARK_FRAME = ["scope", "document_setting", "metric", "dataset_revision", "excluded_ids_applied",
                   "external_resources", "relevance_overrides", "selection_protocol", "test_contact"]
RETRIEVER_FRAME = ["query_formulation"]
RERANKER_FRAME = ["first_stage", "rerank_depth", "reranker_query"]


@dataclass
class Verdict:
    verdict: str
    reasons: list = field(default_factory=list)   # [{"field", "verdict", "detail"}]
    flags: list = field(default_factory=list)     # informational only

    def __iter__(self):
        yield self.verdict
        yield self.reasons


# ------------------------------------------------------------------ resolution

def resolve(rec: dict, fname: str, view: str):
    """(kind, value) with kind in known | inferred | unknown | conflicting."""
    f = rec.get(fname) or {"value": None, "status": "unknown"}
    status, value = f.get("status", "unknown"), f.get("value")
    if fname == "relevance_overrides" and status == "unknown":
        return "known", "none"                       # PB5: both views
    if status == "stated":
        return "known", value
    if status == "strongly_inferred":
        return "inferred", value
    if status == "conflicting":
        return "conflicting", value
    pr = f.get("presumption")
    if view == "inclusive" and pr in PRESUMED and status in {"unknown", "weakly_inferred"}:
        target, presumed = PRESUMED[pr]
        assert target == fname, f"{rec.get('record_id')}: {pr} is not a presumption for {fname}"
        return "inferred", presumed
    return "unknown", None


def _era(v):
    if v is None:
        return None
    if v in {"pre_correction", "post_correction"}:
        return v
    if isinstance(v, str) and v.startswith("hf:"):
        sha = v[3:15]
        if sha == CORRECTION_SHA[:len(sha)]:
            return "post_correction"
        if any(s.startswith(sha) or sha.startswith(s) for s in PRE_CORRECTION_SHAS):
            return "pre_correction"
    if isinstance(v, str) and v.startswith("custom:"):
        return v
    return None


def _scope_key(v):
    if not v:
        return None
    if v.get("kind") == "dataset":
        return ("dataset", v["name"])
    members = v.get("members") or NAMED_AGGREGATES.get(v.get("name"))
    if members is None:
        return None
    return ("aggregate", tuple(sorted(members)), v.get("weighting", "macro"))


def _qf_key(v):
    if not v:
        return None
    t = v.get("type")
    if t == "original":
        return ("original",)
    gen = v.get("generator")
    if gen is None:
        return None
    # A released rewrite and the paper's own rewrite are different query sets even with the same LLM.
    return (t, gen)


def project(fname, v):
    """Map a field value to what comparison uses (hashable), or None if too vague to compare."""
    if v is None:
        return None
    if fname == "scope":
        return _scope_key(v)
    if fname == "dataset_revision":
        return _era(v)
    if fname == "selection_protocol":
        c = v.get("class")
        if c == "P1":
            return ("P1",)
        if c in {"P2", "P3"}:
            return (c, v.get("k"), v.get("selector")) if v.get("k") is not None else None
        return None
    if fname == "query_formulation":
        return _qf_key(v)
    if fname == "first_stage":
        m = v.get("model")
        qf = _qf_key(v.get("query_formulation"))
        return (m, qf) if m and qf else None
    if fname == "test_contact":
        return v
    if isinstance(v, (dict, list)):
        return json.dumps(v, sort_keys=True)
    return v


def field_verdict(a, b, fname, view):
    ka, va = resolve(a, fname, view)
    kb, vb = resolve(b, fname, view)
    detail = {"a": va, "b": vb, "a_kind": ka, "b_kind": kb}

    def proj(kind, v):
        if kind == "unknown":
            return None
        if kind == "conflicting":
            s = {project(fname, x) for x in v}
            return None if None in s else s
        p = project(fname, v)
        return None if p is None else {p}

    pa, pb = proj(ka, va), proj(kb, vb)
    if pa is not None and pb is not None:
        if fname == "test_contact" and pa != pb and (pa | pb) & SOFT_CONTACT and not (pa | pb) & HARD_CONTACT:
            # tuning on BRIGHT or training on its source sites is a warning whose effect
            # cannot be recovered from the paper -> uncertain, not a known difference.
            detail["note"] = "soft test contact on one side; size of effect unknown"
            return UNCERTAIN, detail
        if not (pa & pb):
            return NO, detail
        if "conflicting" in (ka, kb):
            return UNCERTAIN, detail
        cv = next(iter(pa))
        if fname == "test_contact" and cv == "same_source_training":
            detail["note"] = "training on BRIGHT's source sites without stated decontamination"
            return UNCERTAIN, detail
        if fname == "test_contact" and cv == "tuned_on_test":
            detail["note"] = "configuration chosen on BRIGHT test scores"
            return UNCERTAIN, detail
        return (YES_INF if "inferred" in (ka, kb) else YES), detail
    # one or both unknown: a known hard difference elsewhere is handled by other fields; here we cannot decide
    return UNCERTAIN, detail


# ------------------------------------------------------------------ pipeline roles

def roles(rec):
    return [s.get("role") for s in (rec.get("pipeline") or {}).get("stages", [])]


def _claim_blocks(rec, claim):
    """Reasons a record cannot support a component claim at all."""
    r = roles(rec)
    if not r:
        return [{"field": "pipeline", "verdict": UNCERTAIN, "detail": "pipeline stages not recorded"}]
    if claim == "retriever":
        bad = [x for x in r if x in {"reranker", "fusion", "agent"}]
        if bad:
            return [{"field": "pipeline", "verdict": NO,
                     "detail": f"not a retriever-only score (has {', '.join(sorted(set(bad)))} stage)"}]
    if claim == "reranker":
        if "agent" in r:
            return [{"field": "pipeline", "verdict": NO, "detail": "agentic pipeline"}]
        if r[-1] != "reranker":
            return [{"field": "pipeline", "verdict": NO,
                     "detail": "row does not end in a reranker (e.g. reranker score fused with first-stage score)"}]
        if r.count("reranker") > 1:
            return [{"field": "pipeline", "verdict": NO, "detail": "cascade of several rerankers"}]
        # fusion *before* the reranker (a hybrid first stage) is part of the first stage and allowed
    return []


def _hard_blocks(rec):
    out = []
    o = rec.get("origin") or {}
    ov, os_ = o.get("value"), o.get("status")
    if os_ == "unknown" or ov == "unknown":
        out.append({"field": "origin", "verdict": UNCERTAIN,
                    "detail": "origin unknown: may be a copy carrying another paper's frame"})
    elif isinstance(ov, str) and ov.startswith("copied_untraced"):
        out.append({"field": "origin", "verdict": UNCERTAIN, "detail": "copied number with no traceable source"})
    elif isinstance(ov, str) and ov.startswith("copied_from:"):
        # A copy is not an independent observation and carries
        # its source's frame. Compare the origin record instead.
        out.append({"field": "origin", "verdict": UNCERTAIN,
                    "detail": f"copied number ({ov[len('copied_from:'):]}); compare the origin record instead"})
    sc = rec.get("score") or {}
    if sc.get("status") == "conflicting":
        out.append({"field": "score", "verdict": UNCERTAIN, "detail": {"alternatives": sc.get("value")}})
    return out


def frame_fields(claim):
    assert claim in CLAIMS
    f = list(BENCHMARK_FRAME)
    if claim in {"retriever", "reranker"}:
        f += RETRIEVER_FRAME
    if claim == "reranker":
        f += RERANKER_FRAME
    return f


# ------------------------------------------------------------------ comparable

def comparable(a: dict, b: dict, claim: str = "system", view: str = "strict") -> Verdict:
    assert claim in CLAIMS and view in VIEWS
    if a.get("record_id") is not None and a.get("record_id") == b.get("record_id"):
        return Verdict(NO, [{"field": "record", "verdict": NO, "detail": "same observation"}])
    reasons, worst = [], YES
    for rec, side in ((a, "a"), (b, "b")):
        blocks = _hard_blocks(rec) + (_claim_blocks(rec, claim) if claim != "system" else [])
        for r in blocks:
            reasons.append(dict(r, side=side))
            worst = max(worst, r["verdict"], key=_ORDER.get)
    for fname in frame_fields(claim):
        v, detail = field_verdict(a, b, fname, view)
        if v != YES:
            reasons.append({"field": fname, "verdict": v, "detail": detail})
        worst = max(worst, v, key=_ORDER.get)
    flags = []
    if claim == "system" and _pipeline_signature(a) != _pipeline_signature(b):
        flags.append("different_pipelines: show pipeline_class beside each score")
    pa_, pb_ = a.get("paper") or {}, b.get("paper") or {}
    if (pa_.get("id") == pb_.get("id") and pa_.get("version") != pb_.get("version")
            and a.get("method") == b.get("method")
            and (a.get("source") or {}).get("table") == (b.get("source") or {}).get("table")
            and (a.get("source") or {}).get("column") == (b.get("source") or {}).get("column")):
        flags.append(f"paper_version_drift: same cell in {pa_.get('version')} and {pb_.get('version')}; rank only the latest version")
    if worst == UNCERTAIN and _same_harness(a, b, claim):
        flags.append("same_harness")
    return Verdict(worst, reasons, flags)


def _pipeline_signature(rec):
    return tuple((s.get("role"), s.get("model")) for s in (rec.get("pipeline") or {}).get("stages", []))


def _same_harness(a, b, claim):
    pa, pb = a.get("paper") or {}, b.get("paper") or {}
    if pa.get("id") != pb.get("id") or (a.get("source") or {}).get("table") != (b.get("source") or {}).get("table"):
        return False
    if any((r.get("origin") or {}).get("value") != "original" for r in (a, b)):
        return False
    strip = lambda f: None if f is None else {k: f.get(k) for k in ("value", "status", "presumption")}
    return all(strip(a.get(f)) == strip(b.get(f)) for f in frame_fields(claim))


# ------------------------------------------------------------------ groups

def group_key(rec: dict, claim: str = "system", view: str = "strict"):
    blocks = _hard_blocks(rec) + (_claim_blocks(rec, claim) if claim != "system" else [])
    key, missing, inferred = [], [], []
    for fname in frame_fields(claim):
        k, v = resolve(rec, fname, view)
        if k in {"unknown", "conflicting"}:
            missing.append({"field": fname, "kind": k})
            continue
        p = project(fname, v)
        if p is None:
            missing.append({"field": fname, "kind": "too_vague"})
            continue
        if fname == "test_contact" and p in {"same_source_training", "tuned_on_test"}:
            missing.append({"field": fname, "kind": p})
            continue
        if k == "inferred":
            inferred.append(fname)
        key.append((fname, p))
    if blocks or missing:
        return None, blocks + missing
    return tuple(key), inferred


def load(path):
    return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]
