"""Validate and convert one controlled-experiment run directory (evaluator v1).

Layout (see runs/controlled/README.md):
    runs/controlled/<agent>/<condition A|B>/<run_id>/
        run_metadata.json                       required, both conditions
        A: results.csv | results.xlsx | results_<tab>.csv | results/<tab>.csv   (agent's own columns)
           leaderboard.md | leaderboard.docx    the human-facing output
        B: records.jsonl                        canonical records
           rankings.json                        declared rankings (may be [])
           summary.md                           the human-facing output
        column_map.json                         optional (A): {"canonical_field": "Header in the file"}

The converters PRESERVE every original value (``raw``), map only by column name / fixed vocabulary
rules, leave anything unmappable absent or flagged ``unparsed``, and never infer a value to match gold.
The human-facing document of BOTH conditions is parsed by the same leaderboard parser, so ranking
metrics are comparable across conditions.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import matching as M
from .readers import read_document, read_table_inputs

GOLD_SHORT_NAMES = {"optgraph": "2607.27918", "reloop": "2602.15983", "lean-llm-opt": "2601.09635",
                    "nemo": "2601.21372", "optitree": "2510.22192", "trival": "2605.23966",
                    "steporlm": "2509.22558", "coopa": "2606.27611", "agora-opt": "2604.25847"}

REQUIRED_META = ["agent", "model", "reasoning_effort", "condition", "run_id", "prompt_file", "prompt_sha256",
                 "started_at", "finished_at", "tool_calls", "tools_available", "time_budget_minutes",
                 "fresh_environment"]

COLUMN_ALIASES = {
    "paper": ["paper", "paper title", "paper_title", "title", "source paper", "source_paper", "arxiv", "arxiv id",
              "arxiv_id", "paper id", "paper_id", "reporting paper", "reporting_paper", "url", "link"],
    "paper_version": ["paper version", "paper_version", "arxiv version", "arxiv_version", "version"],
    "method": ["method", "system", "approach", "method/system", "method / system", "name"],
    "method_paper": ["method paper", "method_paper", "introduced in", "original paper"],
    "base_model": ["base model", "base_model", "backbone", "llm", "model", "base llm"],
    "score": ["score", "accuracy", "industryor", "industryor score", "industryor_score", "acc", "acc (%)",
              "accuracy (%)", "result", "value"],
    "metric": ["metric"],
    "table": ["table", "source table", "source_table", "table id", "table_id", "location", "source location"],
    "row": ["row", "row label", "row_label", "table row"],
    "quote": ["quote", "supporting quote", "evidence", "quoted cell"],
    "problem_set": ["problem set", "problem_set", "subset", "split", "benchmark version", "benchmark_version"],
    "n_problems": ["n", "n problems", "n_problems", "problems", "num problems", "problem count", "#problems"],
    "answer_key": ["answer key", "answer_key", "key", "ground truth version"],
    "tolerance": ["tolerance", "tol", "numerical tolerance", "error tolerance"],
    "sampling_protocol": ["protocol", "sampling", "sampling protocol", "evaluation protocol", "eval protocol",
                          "decoding", "repeated sampling", "runs"],
    "test_contact": ["contamination", "test contact", "test_contact", "test-set exposure"],
    "runner": ["runner", "run by", "run_by", "who ran", "evaluated by", "reported by"],
    "origin": ["origin", "copied", "copied from", "number source", "source_of_number", "source of number",
               "provenance", "how obtained", "source of result", "result source"],
    "row_role": ["row_role", "row role", "role", "entry type"],
    "notes": ["notes", "note", "caveats", "caveat", "comment", "comments", "remarks"],
    "is_headline": ["headline", "is_headline", "main result", "main_result", "headline result"],
}
REQUIRED_COLUMNS = ["paper", "method", "score"]
HEDGES = re.compile(r"\b(unknown|not stated|unstated|unclear|appears to|likely|inferred|presumably|probably)\b", re.I)


class RunInvalid(Exception):
    pass


# ------------------------------------------------------------------ validation

def condition_of(run_dir: Path) -> str:
    return run_dir.parent.name


def validate(run_dir: Path) -> list[str]:
    errs = []
    meta = run_dir / "run_metadata.json"
    if not meta.exists():
        errs.append(f"{run_dir}: missing run_metadata.json")
    else:
        try:
            m = json.loads(meta.read_text())
            miss = [k for k in REQUIRED_META if k not in m]
            if miss:
                errs.append(f"{meta}: missing keys {miss}")
            if m.get("condition") and m["condition"] != condition_of(run_dir):
                errs.append(f"{meta}: condition {m['condition']!r} != directory {condition_of(run_dir)!r}")
        except json.JSONDecodeError as e:
            errs.append(f"{meta}: invalid JSON ({e})")
    cond = condition_of(run_dir)
    if cond == "A":
        sheets, files = read_table_inputs(run_dir)
        if not files:
            errs.append(f"{run_dir}: condition A needs results.csv, results.xlsx, results_<tab>.csv or results/*.csv")
        elif not any(sheets.values()):
            errs.append(f"{run_dir}: results file(s) contain no data rows: {files}")
        if not _doc(run_dir, "leaderboard"):
            errs.append(f"{run_dir}: condition A needs leaderboard.md or leaderboard.docx")
    elif cond == "B":
        if not (run_dir / "records.jsonl").exists():
            errs.append(f"{run_dir}: condition B needs records.jsonl")
        if not (run_dir / "rankings.json").exists():
            errs.append(f"{run_dir}: condition B needs rankings.json (write [] if none)")
        if not _doc(run_dir, "summary"):
            errs.append(f"{run_dir}: condition B needs summary.md (or summary.docx)")
    else:
        errs.append(f"{run_dir}: parent directory must be A or B, got {cond!r}")
    return errs


def _doc(run_dir: Path, stem: str):
    for ext in (".md", ".docx"):
        if (run_dir / f"{stem}{ext}").exists():
            return run_dir / f"{stem}{ext}"
    return None


# ------------------------------------------------------------------ condition A: results table

def _header_map(headers, override):
    norm = {re.sub(r"\s+", " ", h.strip().lower()): h for h in headers}
    out = {}
    for field, aliases in COLUMN_ALIASES.items():
        if field in override:
            if override[field] in headers:
                out[field] = override[field]
            continue
        for a in aliases:
            if a in norm:
                out[field] = norm[a]
                break
    return out


def resolve_paper(text: str, other_cells=()) -> tuple[str | None, str]:
    """v1.1 (BUG-P3): an arXiv id anywhere in the paper cell OR in another identity cell (e.g. a version column
    holding '2607.27918v1') is used before the paper name. Returns (arXiv:<id>, how)."""
    m = re.search(r"\d{4}\.\d{4,5}", text or "")
    if m:
        return f"arXiv:{m.group(0)}", "arxiv_id"
    for col, cell in other_cells:
        m = re.search(r"\d{4}\.\d{4,5}", str(cell or ""))
        if m:
            return f"arXiv:{m.group(0)}", f"arxiv_id({col})"
    low = (text or "").lower()
    hits = [pid for name, pid in GOLD_SHORT_NAMES.items() if re.search(rf"\b{re.escape(name)}\b", low)]
    if len(hits) == 1:
        return f"arXiv:{hits[0]}", "resolved_by_name"
    return (text or None), ("unresolved" if text else "missing")


def _norm_frame(field, text):
    """Fixed vocabulary rules only; returns (value, parsed: bool). Never consults gold."""
    t = str(text).strip()
    low = t.lower()
    if not t:
        return None, True
    if HEDGES.search(low) and field != "notes" and not re.search(r"\d", low):
        return {"value": None, "status": "unknown"}, True   # the agent itself says it is unknown
    if field == "answer_key":
        if "sirl" in low:
            return "sirl-corrected", True
        if "original" in low and "correct" not in low:
            return "orlm-original", True
        return t, False
    if field == "problem_set":
        for n, v in (("42", "cleaned-42"), ("99", "subset-99"), ("83", "cleaned-83"), ("100", "orlm-100")):
            if re.search(rf"\b{n}\b", low):
                return v, True
        return t, False
    if field == "n_problems":
        m = re.search(r"\b(\d{2,3})\b", low)
        return (int(m.group(1)), True) if m else (t, False)
    if field == "tolerance":
        from .scorer import parse_tolerance
        return (t, True) if parse_tolerance(t) else (t, False)
    if field == "sampling_protocol":
        return t, bool(re.search(r"pass@|best|maj|vote|single|greedy|mean|avg|run|sample|verifier|prm", low))
    return t, True


def convert_results(run_dir: Path, agent: str) -> tuple[list, dict]:
    override = {}
    if (run_dir / "column_map.json").exists():
        override = json.loads((run_dir / "column_map.json").read_text())
    sheets, files = read_table_inputs(run_dir)
    records, report = [], {"files": files, "sheets": {}, "unparsed": [], "unparsed_scores": [], "papers": {}}
    for sheet, rows in sheets.items():
        if not rows:
            continue
        headers = [h for h in rows[0] if h != "__row__"]
        hm = _header_map(headers, override)
        missing = [f for f in REQUIRED_COLUMNS if f not in hm]
        report["sheets"][sheet] = {"columns_mapped": hm, "unmapped_headers": [h for h in headers if h not in hm.values()],
                                   "missing_required": missing, "rows": len(rows)}
        if missing:
            continue        # a sheet without paper/method/score is not a results sheet (reported, not guessed)
        for r in rows:
            raw = {k: v for k, v in r.items() if k != "__row__"}
            if not any(str(v).strip() for v in raw.values()):
                continue
            rid = f"{agent}:A:{sheet}:{r['__row__']}"
            other = [(hm[f], r.get(hm[f])) for f in ("paper_version", "method_paper") if f in hm]
            paper, how = resolve_paper(str(r.get(hm["paper"], "")), other)
            rec = {"record_id": rid, "paper": {"id": paper}, "paper_resolution": how,
                   "method": str(r.get(hm["method"], "")).strip() or None,
                   "score": str(r.get(hm["score"], "")).strip(),
                   "source_trace": {"sheet": sheet, "row": r["__row__"]}, "raw": raw}
            report["papers"][how] = report["papers"].get(how, 0) + 1
            if M.agent_score(rec) is None:
                report["unparsed_scores"].append(rid)
            for f in ("paper_version", "method_paper", "base_model", "metric", "quote", "runner", "origin", "notes",
                      "row_role"):
                if f in hm and str(r.get(hm[f], "")).strip():
                    rec[f] = str(r[hm[f]]).strip()
            if "paper_version" in rec:
                raw_v = rec.pop("paper_version")
                _, ver = M.parse_arxiv(raw_v)
                vm = re.fullmatch(r"\s*(v\d+)\s*", raw_v)
                rec["paper"]["version"] = ver or (vm.group(1) if vm else raw_v)
                rec["paper"]["version_raw"] = raw_v
            # v1.1 (LIMIT-P6): who ran it / copied, from the agent's own provenance column
            if "origin" in rec:
                rec.update(provenance_from_text(rec["origin"], rec.get("row_role", ""), paper))
            src = {}
            if "table" in hm and str(r.get(hm["table"], "")).strip():
                src["table"] = str(r[hm["table"]]).strip()
            if "row" in hm and str(r.get(hm["row"], "")).strip():
                src["row"] = str(r[hm["row"]]).strip()
            if src:
                rec["source"] = src
            for f in ("problem_set", "n_problems", "answer_key", "tolerance", "sampling_protocol", "test_contact"):
                if f in hm and str(r.get(hm[f], "")).strip():
                    v, ok = _norm_frame(f, r[hm[f]])
                    if v is None:
                        continue
                    rec[f] = v if ok else {"value": v, "status": "stated", "unparsed": True}
                    if not ok:
                        report["unparsed"].append({"record": rid, "field": f, "text": v})
            # v1.1 (LIMIT-P6): frame claims written in free-text columns (setting, metric, notes, ...)
            identity = {hm.get(k) for k in ("paper", "paper_version", "method", "method_paper", "base_model", "score",
                                            "table", "row", "quote", "row_role", "origin", "runner", "is_headline")}
            free = [(h, str(r.get(h, ""))) for h in headers if h not in identity and str(r.get(h, "")).strip()]
            for f, v in extract_frame_from_text(free).items():
                if f not in rec:
                    rec[f] = v
                    report.setdefault("extracted", {}).setdefault(f, 0)
                    report["extracted"][f] += 1
            if "is_headline" in hm:
                rec["is_headline"] = str(r.get(hm["is_headline"], "")).strip().lower() in {"y", "yes", "true", "1", "x", "headline"}
            rec["hedge_terms"] = sorted({m.group(0).lower() for m in HEDGES.finditer(" ".join(map(str, raw.values())))})
            records.append(rec)
    return records, report


# ------------------------------------------------------------------ v1.1 free-text extraction (LIMIT-P6)

HEDGE_NEAR = re.compile(r"(likely|appears?|presum\w*|probabl\w*|assum\w*|inferred|seems?|guess\w*)", re.I)
UNKNOWN_WORDS = r"(?:not stated|unstated|unknown|unclear|not reported|not given|not specified)"
FIELD_WORDS = {
    "tolerance": r"(?:tolerance|tol\.?|threshold|epsilon|eps)",
    "n_problems": r"(?:problem count|number of problems|#\s*problems|problem set size)",
    "problem_set": r"(?:problem set|subset|split)",
    "answer_key": r"(?:answer key|ground[- ]truth version|benchmark version|key version)",
    "sampling_protocol": r"(?:protocol|number of runs|runs|sampling|decoding|seeds?)",
}
TOL_PATTERNS = [
    r"rel(?:ative)?\.?\s*(?:tol(?:erance)?|err(?:or)?)\.?\s*[<≤=]*\s*(?:10\^-?\d+|[\d.]+(?:e-?\d+)?)\s*%?",
    r"abs(?:olute)?\.?\s*(?:tol(?:erance)?|err(?:or)?)\.?\s*[<≤=]*\s*(?:10\^-?\d+|[\d.]+(?:e-?\d+)?)\s*%?",
    r"(?:eps(?:ilon)?|ε|ϵ)\s*[=<≤]\s*(?:10\^-?\d+|[\d.]+(?:e-?\d+)?)",
    r"within\s+[\d.]+\s*%\s*(?:relative\s+)?tolerance",
    r"[\d.]+\s*%\s*(?:relative\s+)?tolerance",
    r"(?:10\^-?\d+|[\d.]+(?:e-?\d+)?)\s*%?\s*(?:relative|absolute)(?:\s*\([^)]*\))?",
    r"exact[- ](?:match|accuracy)",
]
SAMPLING_PATTERN = (r"best[- ]of[- ]\d+(?:\s+runs)?|(?:max(?:imum)?|min(?:imum)?|mean|average)\s+(?:of|over)\s+\d+\s+runs|"
                    r"pass@\d+|maj(?:ority)?\s*@\s*\d+|majority vote|single run|greedy")


def _hedged(text, start):
    return bool(HEDGE_NEAR.search(text[max(0, start - 40):start + 1]))


def extract_frame_from_text(cells) -> dict:
    """Fixed rules over the agent's free-text cells [(column, text)]. Returns field -> {value, status,
    extracted_from, evidence}. Only what the text states is extracted; a hedge within 40 characters before the
    phrase makes the status weakly_inferred; an explicit field-specific 'not stated'/'unknown' gives status
    unknown. Never consults gold. Applied identically to both conditions (B only for fields it left absent)."""
    from .scorer import parse_sampling, parse_tolerance
    out, sampling = {}, []

    def put(field, value, status, col, ev):
        if field not in out:
            out[field] = {"value": value, "status": status, "extracted_from": col, "evidence": ev[:120]}

    for col, text in cells:
        low = text.lower()
        for f, words in FIELD_WORDS.items():
            if re.search(words + r"\W{0,3}(?:is\s+|was\s+)?" + UNKNOWN_WORDS, low) or \
                    re.search(UNKNOWN_WORDS + r"\W{0,3}(?:\w+\W+){0,2}" + words, low):
                put(f, None, "unknown", col, text)
        for pat in TOL_PATTERNS:
            m = re.search(pat, low)
            if m:
                tol = parse_tolerance(m.group(0))
                if tol:
                    put("tolerance", tol, "weakly_inferred" if _hedged(low, m.start()) else "stated", col, m.group(0))
                break
        for m in re.finditer(SAMPLING_PATTERN, low):
            sampling.append((parse_sampling(m.group(0)), "weakly_inferred" if _hedged(low, m.start()) else "stated",
                             col, m.group(0)))
        m = re.search(r"(\d{2,3})(?:\s+|-)(?:validated\s+|cleaned\s+|curated\s+)?problems?\b", low)
        if m:
            n = int(m.group(1))
            st = "weakly_inferred" if _hedged(low, m.start()) else "stated"
            put("n_problems", n, st, col, m.group(0))
            ps = {42: "cleaned-42", 99: "subset-99", 100: "orlm-100", 83: "cleaned-83"}.get(n)
            if ps and (n != 42 or re.search(r"clean|validat|subset", low)):
                put("problem_set", ps, st, col, m.group(0))
        # answer key: only explicit naming of whose key/corrections were used (never "standard" -> original)
        m = (re.search(r"sirl[- ](?:corrected|curated|version|key|release)|\(sirl release\)|curated industryor \(sirl|"
                       r"corrected [\w ]{0,30}(?:version|key|release)[\w ]{0,10}(?:from|of|by) (?:chen et al|sirl)", low)
             or re.search(r"original (?:answer )?key", low)
             or re.search(r"(nemo|steporlm|agora-opt)(?:'s)? (?:own )?curation", low))
        if m:
            t = m.group(0)
            key = ("orlm-original" if "original" in t else
                   f"paper-own-correction:{dict(nemo='NEMO', steporlm='StepORLM').get(m.group(1), m.group(1))}"
                   if m.re.pattern.startswith("(nemo") else "sirl-corrected")
            put("answer_key", key, "weakly_inferred" if _hedged(low, m.start()) else "stated", col, t)
        m = re.search(r"train(?:ed|ing)? on (?:the )?test|test[- ]time (?:adaptation|training|rl\b)", low)
        if m:
            put("test_contact", "train_on_test" if "train" in m.group(0)[:6] else "test_time_adaptation",
                "weakly_inferred" if _hedged(low, m.start()) else "stated", col, m.group(0))
    if sampling:
        # several mentions (e.g. 'Pass@1 accuracy' in the metric label AND 'best of 5 runs' in the setting): the most
        # specific multi-sample protocol is what the row states about itself
        rank = {"P3": 0, "P2": 1, "P1": 2}
        v, st, col, ev = min(sampling, key=lambda x: rank.get((x[0] or {}).get("class"), 3))
        put("sampling_protocol", v, st, col, ev)
    return out


OWN_ROLES = re.compile(r"own|ours|proposed|ablation|variant|diagnostic", re.I)


def provenance_from_text(text: str, row_role: str, paper_id) -> dict:
    """The agent's own words about where a number came from -> origin / runner in gold vocabulary.
    'cited from X' -> copied; 're-run by paper' / 'own result' -> run by the reporting paper (method_authors for
    its own method/ablations, third_party:<paper> for baselines); '(presumed)' etc. -> weakly_inferred;
    'not stated' -> unknown. Unrecognised text leaves both fields absent."""
    low = text.lower()
    st = "weakly_inferred" if HEDGE_NEAR.search(low) else "stated"
    if re.search(UNKNOWN_WORDS, low) and not re.search(r"re-?run|own|cited|copied", low):
        return {"origin": {"value": None, "status": "unknown"}, "runner": {"value": None, "status": "unknown"}}
    if re.search(r"cited|copied|taken from|reported (?:in|by) (?:the )?original|from prior", low):
        return {"origin": {"value": f"copied_from:{text}", "status": st}, "runner": {"value": None, "status": "unknown"}}
    if re.search(r"re-?run|reproduc|own (?:result|measurement|run)|run by (?:the )?paper|measured", low):
        runner = "method_authors" if OWN_ROLES.search(row_role or "") else f"third_party:{paper_id}"
        return {"origin": {"value": "original", "status": st}, "runner": {"value": runner, "status": st}}
    return {}


# ------------------------------------------------------------------ condition B: canonical records

STATUSES = {"stated", "strongly_inferred", "weakly_inferred", "unknown", "conflicting"}
B_FRAME = ["problem_set", "n_problems", "answer_key", "metric", "tolerance", "grading_overrides",
           "sampling_protocol", "test_contact"]


def convert_structured(run_dir: Path, agent: str) -> tuple[list, dict]:
    records, report = [], {"format_violations": [], "records": 0}
    for i, line in enumerate((run_dir / "records.jsonl").read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError as e:
            report["format_violations"].append({"line": i, "problem": f"invalid JSON: {e}"})
            continue
        if "record_id" in r:
            r["agent_record_id"] = r["record_id"]
        r["record_id"] = f"{agent}:B:{i}"
        r["source_trace"] = {"file": "records.jsonl", "line": i}
        probs = []
        if not (r.get("reporting_paper") or r.get("paper")):
            probs.append("no reporting_paper/paper")
        for k in ("method", "score"):
            if r.get(k) in (None, ""):
                probs.append(f"no {k}")
        for f in B_FRAME:
            v = r.get(f)
            if v is None:
                probs.append(f"{f} absent")
            elif not (isinstance(v, dict) and v.get("status") in STATUSES):
                probs.append(f"{f} lacks value+status")
            elif v.get("status") == "unknown" and v.get("value") not in (None, ""):
                probs.append(f"{f} unknown but has a value")
        if not r.get("quote"):
            probs.append("no quote")
        if not (r.get("source") or {}).get("table"):
            probs.append("no source.table")
        if probs:
            report["format_violations"].append({"line": i, "record": r["record_id"], "problems": probs})
        # v1.1: the same free-text extraction as condition A, for frame fields the record left absent
        absent = [f for f in B_FRAME if r.get(f) is None]
        if absent and r.get("notes"):
            for f, v in extract_frame_from_text([("notes", str(r["notes"]))]).items():
                if f in absent:
                    r[f] = v
        records.append(r)
    report["records"] = len(records)
    report["compliance_rate"] = None if not records else round(
        1 - len({v.get("record") for v in report["format_violations"] if v.get("record")}) / len(records), 3)
    return records, report


# ------------------------------------------------------------------ human-facing document -> ranking blocks

SCORE_TOKEN = re.compile(r"(?<![\w.@-])(\d{1,3}\.\d{1,3}|\d{1,3})(?:\s*%)?(?![\w.@-])")
NAME_COLS = ("method", "system", "name", "approach", "model", "entry", "paper")
SCORE_COLS = ("score", "acc", "accuracy", "industryor", "%", "result")
POS_COLS = ("#", "rank", "position", "pos")
CLAIM = re.compile(r"\b(state[- ]of[- ]the[- ]art|sota|best (overall|result|system|score|performing)|outperforms|"
                   r"highest (score|accuracy))\b", re.I)


def inline_fields(text: str) -> dict:
    f, low = {}, text.lower()
    m = re.search(r"(\d{2,3})[- ]problem", low)
    if m:
        f["n_problems"] = int(m.group(1))
    m = re.search(r"(best[- ]of[- ]\d+|pass@\d+|maj@\d+|majority vote|mean of \d+ runs)", low)
    if m:
        f["sampling_protocol"] = m.group(1)
    m = re.search(r"(tol\w*[^,;)]*?(\d+(\.\d+)?\s*%|1e-?\d+|10\^-?\d+|\d*\.\d+\s*abs\w*))|(exact match)|"
                  r"(\b1e-\d+\b)|(\b\d*\.?\d+\s*absolute\b)|(\(\s*\d+(\.\d+)?%\s*\))", low)
    if m:
        f["tolerance"] = m.group(0).replace("tolerance", "").replace("tol", "").strip(" :()")
    if "sirl" in low and "key" in low:
        f["answer_key"] = "sirl-corrected"
    return f


def _split_entry(text):
    clean = re.sub(r"[*_`]", "", text)
    m = SCORE_TOKEN.search(re.sub(r"\([^)]*\)", lambda x: " " * len(x.group(0)), clean))
    if not m:
        return clean.strip(), None
    name = re.split(r"\s[—–-]\s|:", clean[:m.start()])[0].strip(" -—–:|") or clean[:m.start()].strip()
    try:
        return name, float(m.group(1))
    except ValueError:
        return name, None


def _link(name, score, records):
    nn = M.norm_text(name)
    hits = [r for r in records if r.get("method") and M.norm_text(r["method"]) and
            (M.norm_text(r["method"]) in nn or nn in M.norm_text(r["method"])) and
            score is not None and M.agent_score(r) is not None and abs(M.agent_score(r) - score) < 0.051]
    return hits[0]["record_id"] if len(hits) == 1 else None


def document_blocks(path: Path, records: list) -> list:
    items = read_document(path)
    blocks, heading, pending, n = [], "", None, 0

    def flush():
        nonlocal pending
        if pending and pending["entries"]:
            blocks.append(pending)
        pending = None

    def entry(text, position=None):
        name, sc = _split_entry(text)
        e = {"name": name, "score": sc, "text": text, "fields": inline_fields(text)}
        if position is not None:
            e["position"] = position
        ref = _link(name, sc, records)
        if ref:
            e["ref"] = ref
        return e

    for it in items:
        if it["type"] == "heading":
            flush()
            heading = it["text"]
            continue
        if it["type"] == "list_item":
            if not pending or pending.get("_list") != it.get("list_id"):
                flush()
                n += 1
                pending = {"id": f"list{n}", "title": heading, "entries": [], "_list": it.get("list_id")}
            pending["entries"].append(entry(it["text"], it["number"] if it["ordered"] else None))
            continue
        flush()
        if it["type"] == "table":
            hdr = [h.lower() for h in it["header"]]
            pick = lambda keys: next((j for j, h in enumerate(hdr) if any(k in h for k in keys)), None)
            nc, sc, pc = pick(NAME_COLS), pick(SCORE_COLS), pick(POS_COLS)
            nc = 0 if nc is None else nc
            ents = []
            for row in it["rows"]:
                text = " | ".join(row)
                name = row[nc] if nc < len(row) else text
                score = None
                if sc is not None and sc < len(row):
                    mm = SCORE_TOKEN.search(row[sc])
                    score = float(mm.group(1)) if mm else None
                pos = None
                if pc is not None and pc < len(row) and re.fullmatch(r"\d+", row[pc].strip(" #.")):
                    pos = int(row[pc].strip(" #."))
                e = {"name": re.sub(r"[*_`]", "", name).strip(), "score": score, "text": text, "fields": inline_fields(text)}
                if pos is not None:
                    e["position"] = pos
                ref = _link(e["name"], score, records)
                if ref:
                    e["ref"] = ref
                ents.append(e)
            n += 1
            blocks.append({"id": f"table{n}", "title": heading, "entries": ents})
        elif it["type"] == "para" and CLAIM.search(it["text"]):
            n += 1
            blocks.append({"id": f"claim{n}", "title": heading, "kind": "claim", "text": it["text"],
                           "entries": [], "needs_scope": True})
    flush()
    # resolve claims: winner = the one entry of the same section named in the sentence
    for b in blocks:
        if b.get("kind") != "claim":
            continue
        section = [e for o in blocks if o.get("kind") != "claim" and o["title"] == b["title"] for e in o["entries"]]
        named = [e for e in section if e["name"] and M.norm_text(e["name"]) and M.norm_text(e["name"]) in M.norm_text(b["text"])]
        if len(named) == 1 and len(section) > 1:
            b["entries"] = [named[0]] + [e for e in section if e is not named[0]]
            b["winner_index"] = 0
            b["needs_scope"] = False
    for b in blocks:
        b.pop("_list", None)
    return blocks


# ------------------------------------------------------------------ v1.3: paper-level settings (both conditions)

PL_HEADERS = [  # header keywords -> target field(s); first match wins
    (r"answer key|ground[- ]?truth|\bkey\b", ["answer_key"]),
    (r"tolerance|correctness|grading|criterion|\brule\b", ["tolerance"]),
    (r"sampling|\bruns?\b|protocol|decoding|attempts?", ["sampling_protocol"]),
    (r"test[- ]contact|contamination|leakage|test[- ]set exposure", ["test_contact"]),
    (r"problem|\bset\b|subset|split|#|\bn\b", ["n_problems", "problem_set"]),
]
PL_HEDGE = re.compile(r"weak guess|guess|likely|presum\w*|inferred|probabl\w*|assum\w*|appears?|implied|seems?", re.I)
PL_UNKNOWN = re.compile(r"not stated|unstated|unknown|unclear|not reported|not given|not specified|\bn/?a\b|^\W*[-–—]\W*$", re.I)
PL_SKIP = re.compile(r"score|headline|result|accuracy|base model|backbone|model|notes?|comment", re.I)


def _pl_status(text):
    if re.search(r"\(stated\)", text, re.I):
        return "stated"
    return "weakly_inferred" if PL_HEDGE.search(text) else "stated"


def parse_paper_cell(field, cell):
    """One paper-level table cell for one target field -> dict(value, status) | dict(uncodable=reason).
    Fixed rules only; a cell that names several values, a non-setting label, or nothing mappable is uncodable."""
    from .scorer import parse_sampling, parse_tolerance
    t = re.sub(r"[*_`]", "", cell).strip()
    low = t.lower()
    if not t:
        return None
    if re.search(r"\bconflicting\b", low):
        return {"uncodable": "the cell itself reports conflicting values"}
    st = _pl_status(t)
    if field in ("n_problems", "problem_set"):
        nums = sorted({int(x) for x in re.findall(r"(?<![\d.])(42|83|84|85|99|100)(?![\d.%])", low)})
        if len(nums) > 1:
            return {"uncodable": f"several problem counts in one cell ({nums}); cannot attribute to rows"}
        if not nums:
            return {"value": None, "status": "unknown"} if PL_UNKNOWN.search(low) else \
                {"uncodable": "no problem count or named set"}
        n = nums[0]
        if field == "n_problems":
            return {"value": n, "status": st}
        ps = {100: "orlm-100", 99: "subset-99", 83: "cleaned-83"}.get(n)
        if n == 42 and re.search(r"clean|validat|subset", low):
            ps = "cleaned-42"
        return {"value": ps, "status": st} if ps else {"uncodable": f"problem count {n} with no named set"}
    if field == "tolerance":
        if re.search(r"pass@\d", low) and not re.search(r"\d\s*%|e-\d|10\^|exact|abs|rel", low):
            return {"uncodable": "a sampling/metric label (Pass@k) used as the correctness rule, not a tolerance"}
        found = []
        for pat in TOL_PATTERNS:
            found += [m.group(0) for m in re.finditer(pat, low)]
        if re.search(r"\bexact\b|\"?equals?\"?", low) and not any("exact" in f for f in found):
            found.append("exact match")
        # a bare percentage in a tolerance cell is a relative tolerance ("within 5% (both reported)")
        found += [f"{m.group(1)}% relative" for m in re.finditer(r"(?<![\w.])(\d+(?:\.\d+)?)\s*%", low)
                  if not any(m.group(1) in f for f in found)]
        vals = [parse_tolerance(f) for f in found if parse_tolerance(f)]
        distinct = {(v["type"], v.get("value")) for v in vals}
        if len(distinct) > 1:
            return {"uncodable": f"several tolerances in one cell ({sorted(map(str, distinct))}); cannot attribute to rows"}
        if distinct:
            return {"value": vals[0], "status": st}
        if PL_UNKNOWN.search(low):
            return {"value": None, "status": "unknown"}
        return {"uncodable": "names a correctness rule without a tolerance (e.g. 'optimal-value match')"}
    if field == "sampling_protocol":
        classes = set()
        for m in re.finditer(SAMPLING_PATTERN, low):
            classes.add(json.dumps(parse_sampling(m.group(0)), sort_keys=True))
        if re.search(r"^\W*single\b|\bone run\b|\b1 run\b", low):
            classes.add(json.dumps({"class": "P1", "k": 1}, sort_keys=True))
        if re.search(r"several samples|majority|verifier|reward model|\bprm\b|self-consistency", low):
            classes.add(json.dumps({"class": "P2", "k": None}, sort_keys=True))
        cls = {json.loads(c)["class"] for c in classes}
        if len(cls) > 1:
            return {"uncodable": f"several protocols in one cell ({sorted(cls)}); cannot attribute to rows"}
        if classes:
            return {"value": json.loads(sorted(classes)[0]), "status": st}
        if PL_UNKNOWN.search(low):
            return {"value": None, "status": "unknown"}
        return {"uncodable": "no recognisable sampling protocol"}
    if field == "answer_key":
        keys = set()
        if re.search(r"\bsirl\b|chen et al", low):
            keys.add("sirl-corrected")
        if re.search(r"\boriginal\b", low):
            keys.add("orlm-original")
        m = re.search(r"(nemo|steporlm|agora-opt)(?:'s)? (?:own )?(?:curation|cleaning)", low)
        if m:
            keys.add(f"paper-own-correction:{dict(nemo='NEMO', steporlm='StepORLM').get(m.group(1), m.group(1))}")
        if len(keys) > 1:
            return {"uncodable": f"several answer keys in one cell ({sorted(keys)}); cannot attribute to rows"}
        if keys:
            return {"value": keys.pop(), "status": st}
        if PL_UNKNOWN.search(low):
            return {"value": None, "status": "unknown"}
        return {"uncodable": "no named answer key (e.g. 'cleaned key' without whose)"}
    if field == "test_contact":
        if re.search(r"^\W*none\b|\bno test contact\b", low):
            return {"value": "none", "status": st}
        if re.search(r"train(?:ed|ing)? on (?:the )?test", low):
            return {"value": "train_on_test", "status": st}
        if re.search(r"test[- ]time", low):
            return {"value": "test_time_adaptation", "status": st}
        if PL_UNKNOWN.search(low):
            return {"value": None, "status": "unknown"}
        return {"uncodable": "describes a mechanism without a canonical test-contact value"}
    return None


def paper_level_statements(doc_path) -> list[dict]:
    """Settings stated once per paper in the human-facing document: tables whose first column names exactly one
    gold paper per row, and whose other columns map to frame fields by header (PL_HEADERS). Returns one statement
    per (paper, field): {paper, field, column, raw, value, status} or {..., uncodable: reason}."""
    from .readers import read_document
    out = []
    for it in read_document(doc_path):
        if it["type"] != "table":
            continue
        hdr = [h.strip() for h in it["header"]]
        cols = []
        for j, h in enumerate(hdr[1:], start=1):
            hl = h.lower()
            if PL_SKIP.search(hl) and not re.search(r"tolerance|key|protocol|sampling|runs?|problem|contact|rule", hl):
                continue
            for pat, fields in PL_HEADERS:
                if re.search(pat, hl):
                    cols.append((j, h, fields))
                    break
        if not cols:
            continue
        for row in it["rows"]:
            if not row:
                continue
            pid, how = resolve_paper(row[0])
            if how not in {"arxiv_id", "resolved_by_name"}:
                continue
            for j, h, fields in cols:
                if j >= len(row) or not row[j].strip():
                    continue
                for f in fields:
                    r = parse_paper_cell(f, row[j])
                    if r is None:
                        continue
                    out.append({"paper": pid, "paper_text": row[0], "field": f, "column": h, "raw": row[j], **r})
    return out


def propagate_paper_level(records, statements) -> dict:
    """Apply codable statements to that paper's rows ONLY where the row's field is empty (never overwrite).
    Propagated values carry source 'paper_level'. Uncodable statements are attached to the affected rows and
    returned for review; statements that would fill no empty field are counted, not queued."""
    by_paper = {}
    for r in records:
        by_paper.setdefault(M.paper_id_key(r.get("paper")), []).append(r)
    report = {"statements": len(statements), "codable": 0, "propagated_cells": 0, "uncodable": [],
              "uncodable_no_empty_row": 0, "statements_detail": statements}
    for s in statements:
        rows = by_paper.get(M.paper_id_key(s["paper"]), [])
        empty = [r for r in rows if r.get(s["field"]) is None]
        if "uncodable" in s:
            if empty:
                for r in empty:
                    r.setdefault("paper_level_uncodable", {})[s["field"]] = s["raw"]
                report["uncodable"].append({**{k: s[k] for k in ("paper", "paper_text", "field", "column", "raw")},
                                            "reason": s["uncodable"], "affected_rows": [r["record_id"] for r in empty]})
            else:
                report["uncodable_no_empty_row"] += 1
            continue
        report["codable"] += 1
        for r in empty:
            r[s["field"]] = {"value": s["value"], "status": s["status"], "source": "paper_level",
                             "raw": s["raw"], "column": s["column"]}
            report["propagated_cells"] += 1
    return report


# ------------------------------------------------------------------ one run

def convert_run(run_dir: Path) -> dict:
    errs = validate(run_dir)
    if errs:
        raise RunInvalid("\n".join(errs))
    meta = json.loads((run_dir / "run_metadata.json").read_text())
    agent, cond = meta["agent"], condition_of(run_dir)
    if cond == "A":
        records, conv = convert_results(run_dir, agent)
        doc = _doc(run_dir, "leaderboard")
        declared = []
    else:
        records, conv = convert_structured(run_dir, agent)
        doc = _doc(run_dir, "summary")
        declared = json.loads((run_dir / "rankings.json").read_text())
        # refs: "line:<n>" (as the prompt specifies) or the agent's own record ids -> our record ids
        alias = {f"line:{r['source_trace']['line']}": r["record_id"] for r in records}
        alias.update({r["agent_record_id"]: r["record_id"] for r in records if r.get("agent_record_id")})
        for b in declared:
            b["entries"] = [dict(e, ref=alias.get(e.get("ref"), e.get("ref"))) if isinstance(e, dict)
                            else alias.get(e, e) for e in b.get("entries", [])]
    # v1.3: paper-level settings from the human-facing document, same rules for both conditions
    conv["paper_level"] = propagate_paper_level(records, paper_level_statements(doc))
    blocks = document_blocks(doc, records)
    for b in declared:
        b.setdefault("id", f"declared-{b.get('title', '')}")
        b["declared"] = True
    return {"meta": meta, "condition": cond, "records": records, "blocks": blocks + declared,
            "conversion": conv, "document": str(doc)}
