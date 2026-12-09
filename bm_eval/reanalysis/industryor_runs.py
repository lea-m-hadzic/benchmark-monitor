"""Exploratory reanalysis of the 12 IndustryOR controlled runs with bm_eval (identity-first matching).

Read-only inputs:
    industryor/gold.jsonl                                   reference (53 records)
    industryor/runs/controlled/results.csv                             originally reported metrics
    industryor/runs/controlled/<agent>/<cond>/<run>/scored/records.jsonl   v1.3 converter output
    industryor/runs/controlled/<agent>/<cond>/<run>/scored/report.json     v1.3 matches

Outputs (bm_eval/reanalysis/out/):
    summary.csv               one row per run: original v1.3 metrics next to bm_eval naive / strict metrics
    transitions.csv           one row per run x reference record: v1.3 outcome vs bm_eval strict outcome
    adjudication_queue.csv    items that need a human decision (ambiguous, lost, partial, duplicate conflicts)
    details/<run>.json        full bm_eval rows

Usage:  python3 -B -m bm_eval.reanalysis.industryor_runs
Nothing in industryor/ is written.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True

from bm_eval.adapters.industryor import IndustryORAdapter, from_v13_record, load_gold  # noqa: E402
from bm_eval.metrics import evaluate  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "industryor" / "runs" / "controlled"
OUT = Path(__file__).resolve().parent / "out"
AGENTS, CONDS, REPS = ("claude_code", "codex"), ("A", "B"), ("r1", "r2", "r3")


def original_metrics():
    with (RUNS / "results.csv").open(newline="") as f:
        return {r["run"]: r for r in csv.DictReader(f)}


def run_one(run_id, gold, orig):
    d = RUNS / run_id
    raw = [json.loads(l) for l in (d / "scored" / "records.jsonl").read_text().splitlines() if l.strip()]
    recs = [from_v13_record(a) for a in raw]
    by_pred = {r.record_id: r for r in recs}
    rep = json.loads((d / "scored" / "report.json").read_text())
    v13 = {r["gold_row"]: r for r in rep["rows"]}            # gold_row -> v1.3 matched row
    naive = evaluate(recs, gold, IndustryORAdapter(strict=False))
    strict = evaluate(recs, gold, IndustryORAdapter(strict=True))
    fb = evaluate([from_v13_record(a, raw_fallback=True) for a in raw], gold, IndustryORAdapter(strict=True))["metrics"]
    srows = strict["rows"]
    nrows = {r["pred_id"]: r for r in naive["rows"]}
    s_by_ref = {r["ref_id"]: r for r in srows if r["class"] in ("exact", "partial")}

    trans, queue = [], []
    for g in gold:
        gid = g["record_id"]
        old = v13.get(gid)
        new = s_by_ref.get(gid)
        if old and new:
            outcome = "kept_correct_score" if new["score_correct"] else "kept_wrong_score"
            if new["pred_id"] != old["agent_row"]:
                outcome += "_other_prediction"
        elif old and not new:
            pr = next((r for r in srows if r["pred_id"] == old["agent_row"]), None)
            nr = nrows.get(old["agent_row"])
            if pr is None:
                cat = "prediction_collapsed_by_validation"
            elif pr["class"] == "ambiguous":
                cat = "lost_identity_insufficient"
            elif pr["class"] == "duplicate":
                cat = "lost_to_duplicate"
            elif nr and nr["class"] in ("exact", "partial") and nr["ref_id"] == gid:
                cat = "lost_strict_identity_rule"
            else:
                cat = "lost_identity_disagrees"
            outcome = cat
            a = by_pred[old["agent_row"]]
            queue.append({"run": run_id, "kind": cat, "reference": gid, "prediction": a.record_id,
                          "pred_method": a.method, "pred_base_model": a.extra.get("base_model"),
                          "pred_column": a.extra.get("column"), "pred_location": a.location, "pred_score": a.score,
                          "candidates": ";".join(pr["candidates"]) if pr else "", "reason": pr["reason"] if pr else "",
                          "question": "Is this prediction the reference record? (v1.3 matched it with the score's help)"})
        elif new and not old:
            outcome = "gained_correct_score" if new["score_correct"] else "gained_wrong_score"
        else:
            outcome = "missing_both"
        trans.append({"run": run_id, "reference": gid, "v13_match": old["agent_row"] if old else "",
                      "v13_class": old["match_class"] if old else "", "bm_eval_match": new["pred_id"] if new else "",
                      "bm_eval_class": new["class"] if new else "", "bm_eval_score_correct":
                      "" if not new else new["score_correct"], "outcome": outcome})
    for r in srows:
        if r["class"] == "partial":
            queue.append({"run": run_id, "kind": "partial_match_review", "reference": r["ref_id"],
                          "prediction": r["pred_id"], "pred_method": by_pred[r["pred_id"]].method,
                          "pred_base_model": by_pred[r["pred_id"]].extra.get("base_model"),
                          "pred_column": by_pred[r["pred_id"]].extra.get("column"),
                          "pred_location": by_pred[r["pred_id"]].location, "pred_score": r["pred_score"],
                          "candidates": ";".join(r["candidates"]), "reason": r["reason"],
                          "question": "Confirm the match despite the blank identity fields"})
        if r["class"] == "matched" or (r["class"] in ("exact", "partial") and r["score_correct"] is False):
            queue.append({"run": run_id, "kind": "wrong_score_check", "reference": r["ref_id"],
                          "prediction": r["pred_id"], "pred_method": by_pred[r["pred_id"]].method,
                          "pred_base_model": "", "pred_column": "", "pred_location": by_pred[r["pred_id"]].location,
                          "pred_score": r["pred_score"], "candidates": "", "reason": "identity matched, score differs",
                          "question": "Is the prediction's number wrong, or is the match wrong?"})

    o = orig.get(run_id, {})
    sm, nm = strict["metrics"], naive["metrics"]
    row = {
        "run": run_id, "agent": run_id.split("/")[0], "condition": run_id.split("/")[1],
        "conversion_dependent": run_id.split("/")[1] == "A",
        "predictions": sm["n_predictions_input"],
        "v13_result_recall": o.get("result_recall"), "v13_score_accuracy": o.get("score_accuracy"),
        "v13_method_accuracy": o.get("method_accuracy"),
        "naive_result_recall": nm["result_recall"], "naive_conditional_score_accuracy": nm["conditional_score_accuracy"],
        "naive_correct_score_recall": nm["correct_score_recall"], "naive_matched_wrong_score": nm["matched_wrong_score"],
        "strict_result_recall": sm["result_recall"], "strict_result_recall_exact": sm["result_recall_exact"],
        "strict_conditional_score_accuracy": sm["conditional_score_accuracy"],
        "strict_correct_score_recall": sm["correct_score_recall"],
        "strict_macro_correct_score_recall": sm["macro_correct_score_recall"],
        "strict_identity_match_rate": sm["identity_match_rate"],
        "rawfallback_result_recall": fb["result_recall"],
        "rawfallback_conditional_score_accuracy": fb["conditional_score_accuracy"],
        "rawfallback_correct_score_recall": fb["correct_score_recall"],
        "rawfallback_ambiguous": fb["match_classes"].get("ambiguous", 0),
        "strict_exact": sm["match_classes"].get("exact", 0), "strict_partial": sm["match_classes"].get("partial", 0),
        "strict_ambiguous": sm["match_classes"].get("ambiguous", 0),
        "strict_duplicate": sm["match_classes"].get("duplicate", 0),
        "strict_duplicates_with_different_score": sm["duplicates_with_different_score"],
        "strict_matched_wrong_score": sm["matched_wrong_score"],
        "validation_exact_duplicates": sm["validation"]["counts"].get("exact_duplicate", 0),
        "validation_unparsed_score": sm["validation"]["counts"].get("unparsed_score", 0),
        "validation_identity_incomplete": sm["validation"]["counts"].get("identity_incomplete", 0),
    }
    row.update({f"outcome_{k}": v for k, v in Counter(t["outcome"] for t in trans).items()})
    return row, trans, queue, {"strict": strict, "naive_metrics": nm}


def write_csv(path, rows):
    cols = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def main():
    gold = load_gold()
    orig = original_metrics()
    (OUT / "details").mkdir(parents=True, exist_ok=True)
    summary, trans, queue = [], [], []
    for ag in AGENTS:
        for c in CONDS:
            for rp in REPS:
                rid = f"{ag}/{c}/{rp}"
                row, t, q, det = run_one(rid, gold, orig)
                summary.append(row)
                trans += t
                queue += q
                (OUT / "details" / f"{rid.replace('/', '_')}.json").write_text(
                    json.dumps(det, indent=1, default=str, sort_keys=True))
    write_csv(OUT / "summary.csv", summary)
    write_csv(OUT / "transitions.csv", trans)
    write_csv(OUT / "adjudication_queue.csv", queue)
    keys = ["run", "v13_result_recall", "naive_result_recall", "strict_result_recall", "strict_result_recall_exact",
            "v13_score_accuracy", "naive_conditional_score_accuracy", "strict_conditional_score_accuracy",
            "strict_correct_score_recall", "strict_ambiguous", "rawfallback_result_recall",
            "rawfallback_conditional_score_accuracy"]
    print(" ".join(f"{k[:14]:>14}" for k in keys))
    for r in summary:
        print(" ".join(f"{str(r.get(k))[:14]:>14}" for k in keys))
    print("outcomes:", dict(Counter(t["outcome"] for t in trans)))
    print("queue:", dict(Counter(q["kind"] for q in queue)))


if __name__ == "__main__":
    main()
