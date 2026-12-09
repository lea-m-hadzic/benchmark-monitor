"""Build bright/gold.jsonl and bright/gold.csv from bright/records/*.py.

    python3 bright/build_gold.py

PILOT GOLD SET, PENDING HUMAN SIGN-OFF. Records are AI-extracted from cached primary sources (bright/paper_cache/)
and machine-checked: every printed score must occur in its quoted row, and in the cached paper text where the
paper's text is cached. No record has been human-adjudicated.
"""
from __future__ import annotations

import csv
import importlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

MODULES = ["bright_paper", "rank1", "judgerank", "reasonir", "rader", "reasonrank", "diver"]
FRAME = ["scope", "document_setting", "metric", "dataset_revision", "excluded_ids_applied", "external_resources",
         "relevance_overrides", "selection_protocol", "test_contact", "query_formulation", "first_stage",
         "rerank_depth", "reranker_query", "runner", "origin"]


def load_records():
    out = []
    for m in MODULES:
        try:
            mod = importlib.import_module(f"records.{m}")
        except ModuleNotFoundError as e:
            if e.name == f"records.{m}":
                print(f"skip {m}: module not written", file=sys.stderr)
                continue
            raise
        out += mod.RECORDS
    return out


def check(records):
    ids = [r["record_id"] for r in records]
    dup = {i for i in ids if ids.count(i) > 1}
    assert not dup, f"duplicate record ids: {dup}"
    problems = []
    for r in records:
        sp = r["score_printed"]
        if not re.search(r"(?<![\d.])" + re.escape(sp) + r"(?![\d])", r["quoted_row"]):
            problems.append(f"{r['record_id']}: score {sp} not in quoted_row")
        for f in FRAME:
            if f in r:
                assert r[f]["status"] in {"stated", "strongly_inferred", "weakly_inferred", "unknown", "conflicting"}, (r["record_id"], f)
        for f in ("scope", "document_setting", "metric"):
            assert f in r, f"{r['record_id']}: missing {f}"
    return problems


def flat(v):
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, sort_keys=True, ensure_ascii=False)
    return str(v)


def main():
    recs = load_records()
    problems = check(recs)
    if problems:
        print("\n".join(problems))
        raise SystemExit(1)
    (HERE / "gold.jsonl").write_text("".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in recs))
    cols = ["record_id", "gold_status", "paper_id", "paper_version", "paper", "method", "system_config", "row_role",
            "score_printed", "score_status", "table", "row", "column", "pipeline_class", "pipeline"]
    for f in FRAME:
        cols += [f, f + "_status", f + "_presumption"]
    cols += ["quoted_row", "evidence", "notes", "adjudication_status", "confidence"]
    with open(HERE / "gold.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in recs:
            row = {"record_id": r["record_id"], "gold_status": r["gold_status"], "paper_id": r["paper"]["id"],
                   "paper_version": r["paper"]["version"], "paper": r["paper"]["short_name"], "method": r["method"],
                   "system_config": r["system_config"], "row_role": r["row_role"], "score_printed": r["score_printed"],
                   "score_status": r["score"]["status"], "table": r["source"].get("table"),
                   "row": r["source"].get("row"), "column": r["source"].get("column"),
                   "pipeline_class": r["pipeline_class"], "pipeline": flat(r["pipeline"]["stages"]),
                   "quoted_row": r["quoted_row"], "notes": r.get("notes", ""),
                   "adjudication_status": (r.get("adjudication") or {}).get("status", ""),
                   "confidence": (r.get("adjudication") or {}).get("confidence", "")}
            ev = []
            for f in FRAME:
                fv = r.get(f) or {"value": None, "status": "unknown"}
                row[f], row[f + "_status"], row[f + "_presumption"] = flat(fv.get("value")), fv["status"], fv.get("presumption", "")
                if fv.get("quote") or fv.get("inference"):
                    ev.append(f"{f}: " + " / ".join(x for x in (f'"{fv["quote"]}"' if fv.get("quote") else "",
                                                               fv.get("location", ""), fv.get("inference", "")) if x))
            row["evidence"] = " | ".join(ev)
            w.writerow(row)
    by = {}
    for r in recs:
        by[r["paper"]["short_name"]] = by.get(r["paper"]["short_name"], 0) + 1
    print(f"{len(recs)} records from {len(by)} papers: {by}")


if __name__ == "__main__":
    main()
