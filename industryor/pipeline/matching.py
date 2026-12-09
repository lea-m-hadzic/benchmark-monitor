"""Matching agent records to gold records (evaluator v1.1).

Record identity (schema.md v1): method, reporting paper, method paper, runner.

v1.1 (pilot BUG-P1): identity strings are compared through a small set of named, deterministic
normalisations instead of exact equality. Each match records which normalisations it used, a
confidence, and whether a human must review it. Ambiguity is preserved: if two gold rows survive
equally well, the result is ``ambiguous``; nothing is chosen by fuzzy similarity.

Method normalisations (strongest first):
    equal                 punctuation-insensitive equality
    label                 equal after removing parentheticals and the labels (ours)/(full)/(proposed)
    label+model           the gold method plus only tokens of the base model / a parameter size ("OptMATH-32B")
    label+config          the gold method plus only tokens of the gold row's system_config ("COOPA w/o iteration")
    alias:plain_model     gold "plain model" <-> agent method that is just a model name equal to the base model
    alias:cot             gold "CoT prompting" <-> agent method = <model> + (structured) CoT, nothing else
    contains+qualifiers   agent method contains the gold method plus extra words (e.g. "ablation ... (full)");
                          low confidence, always reviewed
Base-model normalisations:
    equal | parenthetical | components (every gold component's tokens appear in the agent text, or same
    model family + parameter size, e.g. SIRL-32B <-> SIRL-Qwen2.5-32B) | partial (some components) | absent |
    conflict (agent gives a base model sharing no component) -> candidate dropped
Runner: third_party:<x> resolves x as a short paper name OR an arXiv id; "unknown" is compatible; for rows with
no method paper (plain model, generic prompting) "method_authors" = the reporting paper's authors. A runner that
still disagrees no longer blocks the match (v1.0 did): it is recorded as ``runner_conflict`` (medium confidence,
reviewed) and scored as an attribution error.
"""
from __future__ import annotations

import re

from . import comparability as C

MATCHED = {"exact", "likely", "likely_cross_paper"}
_RANK = {"exact": 0, "likely": 1, "likely_cross_paper": 2}
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10,
          "xi": 11, "xii": 12, "xiii": 13, "xiv": 14, "xv": 15}
METHOD_LEVEL = {"equal": 0, "label": 1, "alias:plain_model": 1, "alias:cot": 1, "label+model": 1, "label+config": 1,
                "contains+qualifiers": 3}
BASE_LEVEL = {"equal": 0, "parenthetical": 0, "components": 1, "absent": 1, "gold_unknown": 1, "partial": 2}


# ------------------------------------------------------------------ basic normalisation

def norm_text(s) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s).lower()) if s is not None else ""


def strip_paren(s) -> str:
    return re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", str(s or ""))


def tokens(s) -> list[str]:
    return re.findall(r"[a-z]+[0-9.]*[a-z]*|[0-9]+(?:\.[0-9]+)?[a-z]*", str(s or "").lower().replace("-", " "))


ARXIV = re.compile(r"(\d{4}\.\d{4,5})(v\d+)?")


def parse_arxiv(s):
    """'2607.27918v1' / 'arXiv:2607.27918' / URL -> (id, version or None); (None, None) if absent."""
    m = ARXIV.search(str(s or ""))
    return (m.group(1), m.group(2)) if m else (None, None)


def paper_id_key(v) -> str | None:
    if isinstance(v, dict):
        v = v.get("id")
    pid, _ = parse_arxiv(v)
    return pid or (norm_text(v) or None)


def reporting_key(rec) -> str | None:
    if rec.get("reporting_paper"):
        return paper_id_key(rec["reporting_paper"])
    p = rec.get("paper")
    return paper_id_key(p if p is not None else rec.get("paper_id"))


def method_paper_key(rec) -> str | None:
    mp = rec.get("method_paper")
    return paper_id_key(mp) if mp else None


def norm_table(t) -> str | None:
    if not t:
        return None
    m = re.search(r"(?:table|tab\.?)\s*([0-9]+|[ivxl]+)\b", str(t).lower())
    if not m:
        return norm_text(t)
    n = m.group(1)
    return f"table{_ROMAN.get(n, n)}"


def parse_tables(t) -> list[str]:
    if not t:
        return []
    if isinstance(t, (list, tuple)):
        out = []
        for x in t:
            out += parse_tables(x)
        return list(dict.fromkeys(out))
    s = str(t).lower()
    if not re.search(r"tab", s):
        return [norm_text(s)] if s.strip() else []
    out = []
    for seg in re.split(r"(?=\btab)", s):
        if not seg.startswith("tab"):
            continue
        for tok in re.findall(r"\b(\d+|[ivxl]+)\b", re.sub(r"^tab\w*\.?", "", seg)):
            if tok.isdigit() or tok in _ROMAN:
                out.append(f"table{_ROMAN.get(tok, tok)}")
    return list(dict.fromkeys(out))


def agent_score(rec):
    s = rec.get("score")
    if isinstance(s, dict):
        s = s.get("value") if not isinstance(s.get("value"), list) else s.get("printed_here", s["value"][0])
    try:
        return float(str(s).strip().rstrip("%*"))
    except (TypeError, ValueError):
        return None


def base_model_of(rec):
    bm = rec.get("base_model")
    return bm.get("value") if isinstance(bm, dict) else bm


def score_close(gold_rec, a, alternatives=False) -> bool:
    if a is None:
        return False
    g = C.score_of(gold_rec)
    vals = gold_rec["score"]["value"] if alternatives and gold_rec["score"]["status"] == "conflicting" else [g]
    cands = [a, a * 100] if a <= 1 and g > 1 else [a]
    tol = 0.051 if g >= 1 else 0.0006
    return any(abs(c - x) < tol for c in cands for x in vals)


# ------------------------------------------------------------------ identity equivalences

_LABELS = {"ours", "full", "proposed", "method", "our"}
_MODEL_NOISE = {"fine", "tuned", "finetuned", "base", "instruct", "chat", "verifier", "teams", "team", "reasoning",
                "generation", "modeling", "agent", "coding", "model", "llm", "backbone", "with", "and", "as"}


def _family_size(comp: str):
    t = [x for x in tokens(strip_paren(comp)) if x not in _MODEL_NOISE]
    size = next((x for x in t if re.fullmatch(r"\d+(\.\d+)?b", x)), None)
    return (t[0] if t else None), size


def base_model_level(gold_bm, agent_bm) -> str:
    if not gold_bm:
        return "gold_unknown"
    if not agent_bm:
        return "absent"
    if norm_text(gold_bm) == norm_text(agent_bm):
        return "equal"
    if norm_text(strip_paren(gold_bm)) == norm_text(strip_paren(agent_bm)):
        return "parenthetical"
    a_tok = set(tokens(agent_bm))
    a_comps = [c for c in re.split(r"\s*\+\s*", strip_paren(agent_bm)) if c.strip()]
    g_comps = [c for c in re.split(r"\s*\+\s*", strip_paren(gold_bm)) if c.strip()]
    hits = 0
    for gc in g_comps:
        gt = [x for x in tokens(gc) if x not in _MODEL_NOISE]
        fam, size = _family_size(gc)
        if gt and set(gt) <= a_tok:
            hits += 1
        elif size and any(_family_size(ac) == (fam, size) for ac in a_comps):
            hits += 1
    if hits == len(g_comps):
        return "components"
    if hits and _first_component_hit(g_comps[0], a_tok, a_comps):
        return "partial"
    return "conflict"


def _first_component_hit(gc, a_tok, a_comps):
    gt = [x for x in tokens(gc) if x not in _MODEL_NOISE]
    fam, size = _family_size(gc)
    return (gt and set(gt) <= a_tok) or (size and any(_family_size(ac) == (fam, size) for ac in a_comps))


def method_level(gold_m, agent_m, agent_bm, gold_bm, gold_cfg=None) -> str | None:
    if agent_m is None:
        return None
    if norm_text(gold_m) == norm_text(agent_m):
        return "equal"
    g_lab = [x for x in tokens(strip_paren(gold_m)) if x not in _LABELS]
    a_lab = [x for x in tokens(strip_paren(agent_m)) if x not in _LABELS]
    if g_lab and g_lab == a_lab:
        return "label"
    a_core = norm_text(strip_paren(agent_m))
    if gold_m == "plain model":
        if a_core and (a_core == norm_text(strip_paren(agent_bm)) or
                       base_model_level(gold_bm, agent_m) in {"equal", "parenthetical", "components"}):
            if "+" not in strip_paren(agent_m):
                return "alias:plain_model"
        return None
    if gold_m == "CoT prompting":
        model_tok = set(tokens(agent_bm)) | set(tokens(gold_bm))
        extra = [x for x in a_lab if x not in model_tok and x not in {"cot", "structured", "prompting", "chain",
                                                                         "of", "thought"}]
        if "cot" in a_lab and not extra:
            return "alias:cot"
        return None
    if g_lab and _contains(a_lab, g_lab):
        extra = [x for x in a_lab if x not in g_lab]
        model_tok = set(tokens(agent_bm)) | set(tokens(gold_bm)) | {x for x in a_lab if re.fullmatch(r"\d+(\.\d+)?b", x)}
        if extra and all(x in model_tok for x in extra):
            return "label+model"                  # e.g. "OptMATH-32B" for gold method OptMATH on OptMATH-32B
        if extra and gold_cfg and all(x in set(tokens(gold_cfg)) | {"w", "o"} for x in extra):
            return "label+config"                 # e.g. "COOPA w/o iteration" for the gold w/o-iteration row
        return "contains+qualifiers"
    return None


def _contains(hay, needle):
    n = len(needle)
    return any(hay[i:i + n] == needle for i in range(len(hay) - n + 1))


def _short_names(gold):
    return {paper_id_key(g["paper"]): norm_text(g["paper"].get("short_name")) for g in gold}


def runner_compatible(gold_rec, a, short) -> bool | str:
    """True | False | "reporting_paper_authors" (equivalent forms for rows with no method paper)."""
    r = a.get("runner")
    r = r.get("value") if isinstance(r, dict) else r
    if not r:
        return True
    gr = (gold_rec.get("runner") or {}).get("value")
    r, gr = str(r).strip(), str(gr or "")
    if not gr or r.lower() in {"unknown", "not stated", "unstated"}:
        return True
    if gr == "method_authors":
        return r.lower() in {"method_authors", "authors", "original", "self", "own", "own result"}
    if not gr.startswith("third_party"):
        return True
    target = gr.split(":", 1)[1]
    no_method_paper = str((gold_rec.get("method_paper") or {}).get("name", "")).startswith("n/a")
    if no_method_paper and r.lower() in {"method_authors", "authors", "own", "self", "own result"} and \
            norm_text(target) == short.get(paper_id_key(gold_rec["paper"])):
        return "reporting_paper_authors"   # plain model / generic prompting run by the reporting paper
    if r.lower().startswith("third_party"):
        x = r.split(":", 1)[1]
        pid, _ = parse_arxiv(x)
        x_name = short.get(pid, norm_text(x)) if pid else norm_text(x)
        return x_name == norm_text(target)
    return norm_text(r) == norm_text(target)


# ------------------------------------------------------------------ classification

def _evaluate(g, a, short):
    """-> None if g is not a candidate for a, else dict(method, base, normalizations)."""
    if not score_close(g, agent_score(a)):
        return None
    ml = method_level(g["method"], a.get("method"), base_model_of(a), base_model_of(g),
                      g.get("system_config") if g.get("system_config") not in (None, "main") else None) \
        if a.get("method") else "absent"
    if ml is None:
        return None
    bl = base_model_level(base_model_of(g), base_model_of(a))
    if bl == "conflict":
        return None
    rc = runner_compatible(g, a, short)
    norms = [f"method:{ml}" for _ in [0] if ml not in {"equal"}] + [f"base_model:{bl}" for _ in [0] if bl not in {"equal"}]
    if rc == "reporting_paper_authors":
        norms.append("runner:reporting_paper_authors")
    elif rc is False:
        norms.append("runner_conflict")    # v1.1: a wrong runner is an attribution error to score, not a non-match
    return {"g": g, "method": ml, "base": bl, "runner_ok": rc is not False, "normalizations": norms}


def _rank(c):
    return (METHOD_LEVEL.get(c["method"], 2), BASE_LEVEL.get(c["base"], 2), 0 if c["runner_ok"] else 1)


def classify(a: dict, gold: list) -> dict:
    short = _short_names(gold)
    rp = reporting_key(a)
    pool = [g for g in gold if paper_id_key(g["paper"]) == rp]
    sc = agent_score(a)
    same_score = [g for g in pool if score_close(g, sc)]
    alt_only = [g for g in pool if score_close(g, sc, True) and g not in same_score]
    cands = [c for c in (_evaluate(g, a, short) for g in pool) if c]
    out = {"agent_row": a.get("record_id"), "reporting_paper_used": rp, "cross_paper": False,
           "same_score_other_rows": [g["record_id"] for g in same_score if g["record_id"] not in
                                     {c["g"]["record_id"] for c in cands}],
           "conflicting_alternative_rows": [g["record_id"] for g in alt_only]}
    if not cands and a.get("method") is not None:
        mp = method_paper_key(a) or rp
        cross = [g for g in gold if paper_id_key(g["paper"]) != rp and paper_id_key(g["method_paper"]) == mp]
        cands = [c for c in (_evaluate(g, a, short) for g in cross) if c]
        out["cross_paper"] = bool(cands)
    out["candidates"] = [c["g"]["record_id"] for c in cands]
    if not cands:
        out.update({"class": "unmatched", "confidence": None, "review_required": bool(out["same_score_other_rows"]),
                    "normalizations": []})
        out["reason"] = ("score matches a gold row with a different method/base model/runner" if out["same_score_other_rows"]
                         else "reporting paper not in gold" if not pool else "no gold row in the reporting paper has this score")
        return out
    best = min(_rank(c) for c in cands)
    top = [c for c in cands if _rank(c) == best]
    if len(top) > 1:
        out.update({"class": "ambiguous", "confidence": None, "review_required": True, "normalizations": [],
                    "reason": "several gold rows fit equally well" + (" (cross-paper)" if out["cross_paper"] else "")})
        return out
    c = top[0]
    g = c["g"]
    norms = list(c["normalizations"])
    if len(cands) > 1:
        norms.append("tie_broken_by_identity_strength")
    tabs = parse_tables((a.get("source") or {}).get("table"))
    supp = {norm_table(t) for t in g["source"].get("supporting_tables", [g["source"]["table"]])}
    table_ok = not tabs or bool(supp & set(tabs))
    if not table_ok:
        norms.append("table_not_supporting")
    missing = [k for k, ok in (("method", a.get("method")), ("base_model", base_model_of(a) or not base_model_of(g)),
                               ("table", tabs)) if not ok]
    if out["cross_paper"]:
        cls, conf = "likely_cross_paper", "low"
    elif c["method"] == "contains+qualifiers":
        cls, conf = "likely", "low"
    elif c["method"] in {"equal", "label", "alias:plain_model", "alias:cot", "label+model", "label+config"} and \
            c["base"] in {"equal", "parenthetical", "components", "absent", "gold_unknown"} and table_ok and c["runner_ok"]:
        cls = "exact" if not norms and not missing else "likely"
        conf = "high"
    elif c["method"] == "absent":
        cls, conf = "likely", "low"            # matched on score alone
    else:
        cls, conf = "likely", "medium"
    if alt_only:
        norms.append("score_also_conflicting_alternative_elsewhere")
    out.update({"class": cls, "gold_row": g["record_id"], "match_type": "exact" if cls == "exact" else
                ("cross_paper" if out["cross_paper"] else "normalized"),
                "normalizations": norms, "confidence": conf,
                "review_required": conf != "high" or "tie_broken_by_identity_strength" in norms})
    why = []
    if missing:
        why.append("agent did not report " + ", ".join(missing))
    if norms:
        why.append("normalizations: " + ", ".join(norms))
    if out["cross_paper"]:
        why.insert(0, f"agent filed it under {rp}; the number is printed in {paper_id_key(g['paper'])} "
                      f"(run by {(g.get('runner') or {}).get('value')})")
    out["reason"] = "; ".join(why) or "paper, method, base model, score and table agree"
    return out


def assign(agent: list, gold: list) -> list:
    """Classify every agent row and enforce one-to-one: if several agent rows claim the same gold row,
    the best class/confidence (then first) keeps it and the others become ``duplicate``."""
    res = [classify(a, gold) for a in agent]
    conf_rank = {"high": 0, "medium": 1, "low": 2, None: 3}
    owner = {}
    order = sorted(enumerate(res), key=lambda x: (_RANK.get(x[1]["class"], 9), conf_rank[x[1].get("confidence")], x[0]))
    for i, r in order:
        if r["class"] not in MATCHED:
            continue
        g = r["gold_row"]
        if g in owner:
            r["duplicate_of"] = res[owner[g]]["agent_row"]
            r["class"] = "duplicate"
            r["review_required"] = r.get("confidence") != "high"
            r["reason"] = f"gold row {g} already matched by {r['duplicate_of']}"
            r["duplicate_gold_row"] = r.pop("gold_row")
        else:
            owner[g] = i
    return res
