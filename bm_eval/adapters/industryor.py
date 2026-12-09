"""IndustryOR adapter for bm_eval (exploratory).

Reference: industryor/gold.jsonl (gold v1.2 content, read-only).

Identity key (score excluded):
    paper           reporting paper, arXiv id without version                         required
    method          v1.3 method equivalences (matching.method_level: equal, label, label+model,
                    label+config, alias:plain_model, alias:cot, contains+qualifiers)    required
    base_model      v1.3 base-model equivalences (only `conflict` disagrees)
    metric_family   v1.3 canon_metric (accuracy_optimal_value vs extraction_consistency, ...)
    metric_variant  the reference column's own label: "exact" vs "5% tolerance" (OptGraph Table I)
    scope_variant   the reference column's own label: "standard" vs "curated" answer key (NEMO)
    aggregation     run aggregation when the reference states it (TriVAL: best of five runs)
    location        table; tie-breaker only

The method and base-model equivalence rules are imported unchanged from the v1.3 IndustryOR evaluator
(industryor/pipeline/matching.py), so a comparison with v1.3 isolates the effect of removing the score
from matching. metric_variant, scope_variant and aggregation are NEW in bm_eval: under v1.3 the score
itself told e.g. OptGraph's exact and 5%-tolerance rows apart. They were written while looking at the gold
column labels and the agents' output formats (exploratory; defined after seeing outputs).

The runner is deliberately NOT an identity field (v1.1 decision: a wrong runner is an attribution error).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..contract import Record, blank
from ..ids import normalize_paper_id
from ..matching import IdentityField

ROOT = Path(__file__).resolve().parents[2]
GOLD = ROOT / "industryor" / "gold.jsonl"

sys.dont_write_bytecode = True
if str(ROOT / "industryor") not in sys.path:
    sys.path.insert(0, str(ROOT / "industryor"))
from pipeline import matching as V13M  # noqa: E402  (v1.3, imported read-only)
from pipeline import scorer as V13S  # noqa: E402


def load_gold(path=GOLD):
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def _val(x):
    return x.get("value") if isinstance(x, dict) else x


def _txt(*parts):
    return " ".join(str(p) for p in parts if not blank(p) and not isinstance(p, (dict, list))).lower()


# ------------------------------------------------------------------ variant canonicalisers

def metric_variant(text):
    t = (text or "").lower()
    if re.search(r"5\s*%|acc5|0\.05\b|5 ?percent", t):
        return "tol5pct"
    if re.search(r"\bexact", t):
        return "exact"
    return None


def scope_variant(text):
    t = (text or "").lower()
    if re.search(r"curat|correct|sirl|cleaned|subset-85", t):
        return "curated"
    if re.search(r"standard|orlm-original|\boriginal\b", t):
        return "standard"
    return None


def aggregation_of_text(text):
    t = (text or "").lower()
    if re.search(r"\bmin(imum)?\b|\bworst\b", t):
        return "min"
    if re.search(r"\bmax(imum)?\b|\bbest\b", t):
        return "max"
    if re.search(r"\bmean\b|\bavg\b|\baverage", t):
        return "mean"
    return None


def _gold_aggregation(g):
    sp = g.get("sampling_protocol") or {}
    if sp.get("status") not in {"stated", "strongly_inferred"} or not isinstance(sp.get("value"), dict):
        return None
    agg = sp["value"].get("aggregation")
    return {"best_of_runs": "max", "mean_of_runs": "mean"}.get(agg)


# ------------------------------------------------------------------ identity comparisons

# Strict identity rules (bm_eval). v1.3 could afford lenient equivalences because the score check removed
# false candidates; without the score they must be tightened:
#   S1 method level `contains+qualifiers` (extra words, e.g. "OptGraph w/o GraphRAG") does not agree
#   S2 method level `label` (parentheticals stripped) agrees only if the parenthetical words are labels
#      ("ours", "full", ...), base-model tokens or the reference row's own config words
#      ("OptiTree (Depth=1)", "NEMO (Base)" do not agree with the main row)
#   S3 base-model level `partial` agrees only if every model token the prediction gives occurs in the
#      reference base model (the prediction omits a component; it does not name a different one)
#   S4 alias `plain model` is judged on the method name without parentheticals
#      ("LEAN-LLM-OPT (GPT-4.1)" is not the plain GPT-4.1 row)
_OK_PAREN = {"ours", "our", "full", "proposed", "method", "main", "default", "best",
             "openai", "anthropic", "google", "meta", "alibaba", "deepseek"}   # vendor prefixes of model names


def _paren_words(s):
    return [t for m in re.findall(r"\(([^)]*)\)|\[([^\]]*)\]", str(s or "")) for part in m if part
            for t in V13M.tokens(part)]


def _model_tokens(*xs):
    out = set()
    for x in xs:
        out |= set(V13M.tokens(x)) if x else set()
    return out


def _eq(a, b):
    return a == b


class IndustryORAdapter:
    """strict=True (default, bm_eval rule): method level `contains+qualifiers` and base-model level `partial`
    do NOT count as identity agreement. strict=False reproduces v1.3's identity equivalences exactly, minus
    the score check ("naive removal"); it exists to measure what the score check used to guard against."""
    name = "industryor"
    extension_fields = ("base_model",)
    aliases = None

    def __init__(self, strict: bool = True):
        self.strict = strict
        self.fields = [
            IdentityField("method", self._method_eq, required=True),
            IdentityField("base_model", self._base_eq),
            IdentityField("metric_family", _eq),
            IdentityField("metric_variant", _eq),
            IdentityField("scope_variant", _eq),
            IdentityField("aggregation", _eq),
        ]

    def _method_eq(self, ref, pred):
        am, abm, gbm = pred["method"], pred.get("base_model"), ref.get("base_model")
        lvl = V13M.method_level(ref["method"], am, abm, gbm, ref.get("config"))
        if lvl is None or not self.strict:
            return lvl is not None
        if lvl == "contains+qualifiers":                                            # S1
            return False
        if lvl in {"label", "label+model", "label+config"}:                         # S2
            allowed = _OK_PAREN | V13M._LABELS | _model_tokens(abm, gbm, ref.get("config"))
            if any(t not in allowed and not re.fullmatch(r"(19|20)\d\d", t) for t in _paren_words(am)):
                return False
        if lvl == "alias:plain_model":                                              # S4
            core = V13M.strip_paren(am)
            return V13M.norm_text(core) == V13M.norm_text(V13M.strip_paren(abm)) or \
                V13M.base_model_level(gbm, core) in {"equal", "parenthetical", "components"}
        return True

    def _base_eq(self, ref, pred):
        lvl = V13M.base_model_level(ref, pred)
        if lvl == "conflict":
            return False
        if self.strict and lvl == "partial":                                          # S3
            noise = V13M._MODEL_NOISE | {"openhands", "policy", "verifier"}
            return {t for t in V13M.tokens(pred) if t not in noise} <= set(V13M.tokens(ref))
        return True

    @staticmethod
    def loc_equal(ref_loc, pred_loc):
        tabs = V13M.parse_tables(pred_loc)
        return bool(tabs) and bool({V13M.norm_table(t) for t in (ref_loc or [])} & set(tabs))

    # references -------------------------------------------------------------
    @staticmethod
    def ref_id(g):
        return g["record_id"]

    @staticmethod
    def ref_score(g):
        s = dict(g["score"])
        if s.get("status") != "conflicting" and g.get("score_printed"):
            s["printed"] = g["score_printed"]
        return s

    @staticmethod
    def in_scope(g):
        return True        # v1.3 result_recall uses all 53 gold rows; kept identical for comparison

    @staticmethod
    def ref_identity(g):
        col = g["source"].get("column")
        cfg = g.get("system_config") if g.get("system_config") not in (None, "main") else None
        bm = _val(g.get("base_model"))
        return {"id": g["record_id"], "paper": normalize_paper_id(g["paper"]).key,
                "location": g["source"].get("supporting_tables") or [g["source"].get("table")],
                "method": {"method": g["method"], "base_model": bm, "config": cfg},
                "base_model": bm,
                "metric_family": V13S.canon_metric(_val(g["metric"])) if _val(g.get("metric")) else None,
                "metric_variant": metric_variant(col),
                "scope_variant": scope_variant(col) if re.search(r"curat|standard", str(col), re.I) else None,
                "aggregation": _gold_aggregation(g)}

    # predictions ------------------------------------------------------------
    @staticmethod
    def pred_identity(r: Record):
        x = r.extra
        bm = x.get("base_model")
        col = x.get("column")
        return {"id": r.record_id, "paper": normalize_paper_id(r.paper).key, "location": r.location,
                "method": None if blank(r.method) else {"method": r.method, "base_model": None if blank(bm) else bm},
                "base_model": None if blank(bm) else bm,
                "metric_family": V13S.canon_metric(r.metric) if not blank(r.metric) else None,
                "metric_variant": metric_variant(_txt(col, r.metric)),
                "scope_variant": scope_variant(_txt(col)) or scope_variant(_txt(r.scope)),
                "aggregation": aggregation_of_text(_txt(col, r.metric))}


# ------------------------------------------------------------------ v1.3 converted records -> contract

_RAW_LOC = re.compile(r"^(source|source_location|location|table|table_or_section|table_or_figure|where)$", re.I)
_RAW_BM = re.compile(r"^(backbone|backbone_llm|base_model|base_llm|model|llm)$", re.I)


def _raw_pick(raw, pat):
    for k, v in raw.items():
        if pat.match(k) and not blank(v) and not str(v).lower().startswith(("http", "not stated")):
            return v
    return None


def from_v13_record(a: dict, raw_fallback: bool = False) -> Record:
    """Map one record from runs/controlled/<agent>/<cond>/<run>/scored/records.jsonl (the v1.3
    converter's output) onto the minimum contract. No information is added; fields absent in the
    converted record stay blank. For condition A this inherits every loss of the v1.3 converter.
    raw_fallback=True additionally reads the table and base-model columns from the agent's raw row when the
    converter left them blank (header synonyms written after seeing the run files; sensitivity analysis only)."""
    paper = a.get("reporting_paper") or a.get("paper")
    if isinstance(paper, dict):
        paper = paper.get("id")
    src = a.get("source") or {}
    raw = a.get("raw") or {}
    column = src.get("column") or next((v for k, v in raw.items() if "column" in k.lower() and v), None)
    tol = a.get("tolerance")
    tol_raw = None
    if isinstance(tol, dict):
        tv = tol.get("value")
        tol_raw = tv.get("raw") if isinstance(tv, dict) else tv
    metric = _val(a.get("metric"))
    metric_txt = " ; ".join(str(p) for p in (metric, tol_raw) if not blank(p) and not isinstance(p, dict))
    scope = " ; ".join(str(p) for p in (_val(a.get("problem_set")), _val(a.get("answer_key")),
                                        raw.get("industryor_eval_set")) if not blank(p) and not isinstance(p, (dict,)))
    bm = _val(a.get("base_model"))
    loc = src.get("table")
    if raw_fallback:   # sensitivity variant: recover columns the v1.3 converter did not map (condition A only)
        loc = loc or _raw_pick(raw, _RAW_LOC)
        bm = bm or _raw_pick(raw, _RAW_BM)
    return Record(record_id=a["record_id"], paper=paper, method=a.get("method"), score=a.get("score"),
                  scope=scope or None, metric=metric_txt or None, location=loc,
                  notes=a.get("notes"), extra={"base_model": bm, "column": column}, raw=a)
