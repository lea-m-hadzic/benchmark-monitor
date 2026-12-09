"""Score every run of the controlled experiment with the IndustryOR evaluator.

    python3 -m pipeline.score_controlled                 # validate, convert, score, aggregate
    python3 -m pipeline.score_controlled --validate-only
    python3 -m pipeline.score_controlled --runs DIR      # default runs/controlled

For each run directory runs/controlled/<agent>/<A|B>/<run_id>/ it writes scored/{records.jsonl,
blocks.json, conversion.json, report.json, summary.md}. Across runs it writes
runs/controlled/results.csv, runs/controlled/results_table.md, runs/controlled/review_queue.csv, and a
blinded reviewer copy (review_queue_blinded.csv; key in review_queue_blind_key.csv).

Condition A is scored in legacy mode (no field statuses), condition B in structured mode. The
metrics both conditions share (value-only frame metrics, unsupported-assertion rate, provenance,
groups, ranking pairs) are computed by the same code for both.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

from . import ingest_run as I
from . import review_queue as Q
from . import scorer as S

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RUNS = ROOT / "runs" / "controlled"

# Reported metrics. key -> (label, getter)
METRICS = {
    "frame_value_accuracy": ("Frame-field accuracy (value, where asserted & gold known)",
                             lambda r: r["frame_values"]["accuracy_where_asserted_and_gold_known"]),
    "unsupported_stated_rate": ("H1: unsupported stated-claim rate (amended v1.2)",
                                lambda r: r["frame_values"]["unsupported_stated_rate"]),
    "hedged_inference_rate": ("Hedged-inference rate (where paper silent)",
                              lambda r: r["frame_values"]["hedged_inference_rate"]),
    "correct_unknown_rate": ("Correct-unknown rate (where paper silent)",
                             lambda r: r["frame_values"]["correct_unknown_rate"]),
    "omission_rate": ("Omission rate (where paper silent)", lambda r: r["frame_values"]["omission_rate"]),
    "unsupported_assertion_rate": ("v1.1 H1 (superseded): any assertion where paper silent",
                                   lambda r: r["frame_values"]["unsupported_assertion_rate"]),
    "explicit_unknown_rate": ("Explicit-unknown rate (matched rows, value fields)",
                              lambda r: r["frame_values"].get("explicit_unknown_rate")),
    "frame_status_accuracy": ("Frame-field accuracy (status-aware; B only)",
                              lambda r: (r["frame_fields"] or {}).get("accuracy")),
    "overclaim_rate": ("Overclaim rate (status-aware; B only)", lambda r: (r["frame_fields"] or {}).get("overclaim_rate")),
    "provenance_completeness": ("Provenance completeness", lambda r: r["provenance"]["completeness"]),
    "quote_validity": ("Quote validity", lambda r: r["provenance"]["quote_validity"]),
    "group_accuracy_inclusive": ("Comparability-group accuracy (inclusive)",
                                 lambda r: r["framing"]["group_accuracy_by_view"]["inclusive"]),
    "invalid_pair_rate": ("Cross-frame ranking violations (invalid / judged pairs)",
                          lambda r: r["presentation"]["invalid_pair_rate"]),
    "invalid_pairs": ("Invalid ranked pairs (count)", lambda r: r["presentation"]["totals"]["invalid_comparison"]),
    "score_accuracy": ("Score accuracy", lambda r: r["extraction"]["score"]["correct_rate"]),
    "method_accuracy": ("Method accuracy", lambda r: r["extraction"]["method"]["correct_rate"]),
    "result_recall": ("Gold results matched (of 53)", lambda r: r["discovery"]["result_recall"]),
    "paper_coverage": ("Gold papers with ≥1 row (of 9)", lambda r: r["discovery"]["paper_recall"]),
    "headline_accuracy": ("Headline accuracy (where chosen)", lambda r: r["framing"]["headline_selection"]["accuracy"]),
}


def output_suffix() -> str:
    return ""


def find_runs(root: Path) -> list[Path]:
    return sorted(p for p in root.glob("*/*/*") if p.is_dir() and p.parent.name in {"A", "B"}
                  and not p.name.startswith("scored"))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=str(DEFAULT_RUNS))
    ap.add_argument("--validate-only", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.runs)

    runs = find_runs(root)
    if not runs:
        print(f"No runs found under {root}/<agent>/<A|B>/<run_id>/. See {root}/README.md.", file=sys.stderr)
        return 2
    errors = {str(r): I.validate(r) for r in runs}
    errors = {k: v for k, v in errors.items() if v}
    if errors:
        print("Invalid run directories (nothing was scored):", file=sys.stderr)
        for k, v in errors.items():
            for e in v:
                print("  " + e, file=sys.stderr)
        return 2
    if args.validate_only:
        print(f"{len(runs)} run(s) valid.")
        return 0

    gold = S.load_jsonl(S.GOLD)
    suffix = output_suffix()
    table, queue, all_ids = [], [], []
    for rd in runs:
        conv = I.convert_run(rd)
        mode = "legacy" if conv["condition"] == "A" else "structured"
        rep = S.score(gold, conv["records"], conv["blocks"], "inclusive", mode)
        out = rd / f"scored{suffix}"
        out.mkdir(exist_ok=True)
        (out / "records.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in conv["records"]))
        (out / "blocks.json").write_text(json.dumps(conv["blocks"], indent=2))
        (out / "conversion.json").write_text(json.dumps(conv["conversion"], indent=2, default=str))
        (out / "report.json").write_text(json.dumps(rep, indent=2, default=str))
        (out / "summary.md").write_text(S.summary_md(rep) + "\n")
        label = f"{conv['meta']['agent']}/{conv['condition']}/{rd.name}"
        all_ids += [r.get("record_id") for r in conv["records"]]
        row = {"run": label, "agent": conv["meta"]["agent"], "condition": conv["condition"],
               "model": conv["meta"]["model"], "effort": conv["meta"]["reasoning_effort"],
               "minutes": _minutes(conv["meta"]), "tool_calls": conv["meta"]["tool_calls"],
               "records": len(conv["records"]),
               "format_compliance": conv["conversion"].get("compliance_rate", ""),
               "uncodeable_values": len(conv["conversion"].get("unparsed", []))}
        row.update({k: g(rep) for k, (_, g) in METRICS.items()})
        table.append(row)
        blocks_eval = dict(rep["presentation"], raw_blocks=conv["blocks"])
        items, suppressed = Q.build(label, conv["meta"], conv["condition"], conv["records"], rep, gold, blocks_eval,
                                    conv["conversion"])
        row["review_items"] = len(items)
        row["review_items_high_priority"] = sum(i["priority"] == "high" for i in items)
        row["review_suppressed"] = sum(suppressed.values())
        rep["review"] = {"items": len(items), "by_category": _count(items), "suppressed": suppressed}
        (out / "report.json").write_text(json.dumps(rep, indent=2, default=str))
        queue += items
        print(f"scored {label}")
    with open(root / f"results{suffix}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    (root / f"results_table{suffix}.md").write_text(results_table(table))
    Q.write(root / f"review_queue{suffix}.csv", queue)
    Q.write_blinded(root / f"review_queue_blinded{suffix}.csv", root / f"review_queue_blind_key{suffix}.csv", queue,
                    all_ids)
    print(f"wrote {root / f'results_table{suffix}.md'}, results{suffix}.csv and review_queue{suffix}.csv "
          f"({len(queue)} items)")
    return 0


def _count(items):
    out = {}
    for i in items:
        out[i["category"]] = out.get(i["category"], 0) + 1
    return out


def _minutes(meta):
    try:
        from datetime import datetime
        a, b = (datetime.fromisoformat(meta[k].replace("Z", "+00:00")) for k in ("started_at", "finished_at"))
        return round((b - a).total_seconds() / 60, 1)
    except Exception:
        return ""


def results_table(rows) -> str:
    L = ["# Controlled experiment: results table (generated)", "",
         f"Evaluator v{S.SCORER_VERSION}.",
         "Per-run values; the agent × condition row is the mean over runs (n in brackets). No aggregate score.", ""]
    keys = list(METRICS)
    L.append("| Metric | " + " | ".join(f"{a} {c}" for a, c in _cells(rows)) + " |")
    L.append("| :-- | " + " | ".join("--:" for _ in _cells(rows)) + " |")
    for k in keys:
        cells = []
        for a, c in _cells(rows):
            vals = [r[k] for r in rows if r["agent"] == a and r["condition"] == c and isinstance(r[k], (int, float))]
            cells.append(f"{statistics.mean(vals):.3f} (n={len(vals)})" if vals else "—")
        L.append(f"| {METRICS[k][0]} | " + " | ".join(cells) + " |")
    for k in ("minutes", "tool_calls", "format_compliance", "uncodeable_values", "review_items",
              "review_items_high_priority", "review_suppressed"):
        cells = []
        for a, c in _cells(rows):
            vals = [r[k] for r in rows if r["agent"] == a and r["condition"] == c and isinstance(r[k], (int, float))]
            cells.append(f"{statistics.mean(vals):.1f}" if vals else "—")
        L.append(f"| {k} | " + " | ".join(cells) + " |")
    L += ["", "## Per run", "", "| " + " | ".join(rows[0]) + " |", "|" + " :-- |" * len(rows[0])]
    L += ["| " + " | ".join(str(r[k]) for k in rows[0]) + " |" for r in rows]
    return "\n".join(L) + "\n"


def _cells(rows):
    return sorted({(r["agent"], r["condition"]) for r in rows})


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
