"""Rankability of the two reference sets under their own comparability procedures. Read-only: imports the
IndustryOR pipeline and the BRIGHT prototype, writes nothing outside cross_benchmark/.

    python3 cross_benchmark/compute_rankability.py   # writes cross_benchmark/rankability.json
"""
import collections
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "industryor"))
sys.path.insert(0, str(ROOT / "bright"))
from pipeline import comparability as ic  # noqa: E402  (read-only use)
import comparability_bright as bc  # noqa: E402


def summarize(recs, group, compare, view):
    groups, anyb, sole = collections.defaultdict(list), collections.Counter(), collections.Counter()
    for r in recs:
        k, info = group(r, view)
        if k:
            groups[k].append(r)
        else:
            fs = {i["field"] for i in info}
            anyb.update(fs)
            if len(fs) == 1:
                sole.update(fs)
    pairs = collections.Counter(compare(a, b, view) for a, b in itertools.combinations(recs, 2))
    n_pairs = sum(pairs.values())
    in_ranked = [r for v in groups.values() if len(v) >= 2 for r in v]
    return {
        "records": len(recs), "papers": len({r["paper"]["id"] for r in recs}),
        "groupable_records": sum(len(v) for v in groups.values()),
        "records_in_rankable_groups": len(in_ranked),
        "papers_in_rankable_groups": len({r["paper"]["id"] for r in in_ranked}),
        "group_sizes": sorted((len(v) for v in groups.values()), reverse=True),
        "pairs": n_pairs, "pair_verdicts": dict(pairs),
        "rankable_pair_share": round((pairs.get("yes", 0) + pairs.get("yes_with_inferred", 0)) / n_pairs, 4),
        "blockers_any": dict(anyb.most_common()), "blockers_sole": dict(sole.most_common()),
    }


def main():
    ior = [json.loads(l) for l in (ROOT / "industryor" / "gold.jsonl").read_text().splitlines() if l.strip()]
    br = bc.load(ROOT / "bright" / "gold.jsonl")
    out = {"IndustryOR (system)": {v: summarize(ior, ic.comparability_group, lambda a, b, v: ic.comparable(a, b, v).verdict, v)
                                   for v in ("strict", "inclusive")}}
    for claim in ("system", "retriever", "reranker"):
        recs = br if claim == "system" else [r for r in br if not bc._claim_blocks(r, claim)]
        out[f"BRIGHT ({claim}; claim-eligible rows)"] = {
            v: summarize(recs, lambda r, v, c=claim: bc.group_key(r, c, v),
                         lambda a, b, v, c=claim: bc.comparable(a, b, c, v).verdict, v) for v in ("strict", "inclusive")}
    # Sensitivity: presume the BRIGHT exclusion rule (PB1) wherever it is unstated.
    import copy
    br2 = copy.deepcopy(br)
    for r in br2:
        if r["excluded_ids_applied"]["status"] in {"unknown", "weakly_inferred"}:
            r["excluded_ids_applied"] = {"value": None, "status": "unknown", "presumption": "PB1"}
    out["BRIGHT (system), PB1 presumed everywhere"] = {
        "inclusive": summarize(br2, lambda r, v: bc.group_key(r, "system", v),
                               lambda a, b, v: bc.comparable(a, b, "system", v).verdict, "inclusive")}
    (Path(__file__).parent / "rankability.json").write_text(json.dumps(out, indent=1))
    for k, v in out.items():
        for view, s in v.items():
            print(f"{k:45s} {view:9s} rec={s['records']:3d} groupable={s['groupable_records']:3d} "
                  f"in_rankable={s['records_in_rankable_groups']:3d} papers={s['papers_in_rankable_groups']}/{s['papers']} "
                  f"pairs_rankable={100*s['rankable_pair_share']:.1f}% sole={s['blockers_sole']}")


if __name__ == "__main__":
    main()
