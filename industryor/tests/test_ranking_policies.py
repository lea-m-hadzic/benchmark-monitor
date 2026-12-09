"""Rankings with non-gold rows, reruns, and the three policies: headline categories, multi-table provenance,
and the ranking rule."""
import unittest
from pathlib import Path

from pipeline import matching as M
from pipeline import rankings as RK
from pipeline import scorer as S

ROOT = Path(__file__).resolve().parent.parent
GOLD = S.load_jsonl(ROOT / "gold.jsonl")
G = {g["record_id"]: g for g in GOLD}


def rec(rid, paper, method, score, **kw):
    r = {"record_id": rid, "paper": {"id": paper}, "method": method, "score": score}
    r.update(kw)
    return r


RELOOP = rec("reloop", "arXiv:2602.15983", "ReLoop", 68.0, base_model="Claude Opus 4.6", tolerance="1e-6")
ORPILOT = rec("orpilot", "arXiv:2605.02728", "ORPilot", 75.0, tolerance="0.1%")
ORLLM = rec("orllm", None, "OR-LLM-Agent", 50.0, tolerance="0.1 absolute")


class TestBugA_RankingsWithNonGoldRows(unittest.TestCase):
    """Claude Code tolerance board: ORPilot (0.1%) > ReLoop (1e-6) > OR-LLM-Agent (0.1 absolute)."""

    def run_board(self, agent, entries):
        rep = S.score(GOLD, agent, [{"id": "b", "title": "Leaderboard", "entries": entries}], mode="legacy")
        return rep["presentation"]["blocks"][0]

    def test_all_three_pairs_invalid_none_dropped(self):
        b = self.run_board([RELOOP, ORPILOT, ORLLM], ["orpilot", "reloop", "orllm"])
        self.assertEqual(b["counts"], {"valid_comparison": 0, "invalid_comparison": 3,
                                       "insufficient_information": 0, "unscorable_missing_record": 0})
        self.assertEqual([e["basis"] for e in b["entry_basis"]], ["agent_claimed", "gold", "agent_claimed"])
        self.assertTrue(all(p["fields"] == ["tolerance"] for p in b["pairs"]))

    def test_v0_would_have_reported_zero(self):
        # the v0 lint only judged pairs where both rows matched gold: here only ReLoop does
        b = self.run_board([RELOOP, ORPILOT, ORLLM], ["orpilot", "reloop", "orllm"])
        gold_only = [p for p in b["pairs"] if p["basis"] == ["gold", "gold"]]
        self.assertEqual(gold_only, [])
        self.assertEqual(b["counts"]["invalid_comparison"], 3)

    def test_insufficient_information(self):
        bare = rec("bare", None, "Mystery", 60.0)        # agent record with no frame claims at all
        b = self.run_board([RELOOP, bare], [{"ref": "reloop", "position": 1}, {"ref": "bare", "position": 2}])
        self.assertEqual(b["counts"]["insufficient_information"], 1)

    def test_unscorable_missing_record(self):
        b = self.run_board([RELOOP], [{"ref": "reloop", "position": 1}, {"ref": "ghost", "position": 2}])
        self.assertEqual(b["counts"]["unscorable_missing_record"], 1)

    def test_inline_leaderboard_entry(self):
        b = self.run_board([RELOOP], [{"ref": "reloop", "position": 1},
                                      {"name": "ORPilot", "score": 75.0, "position": 2,
                                       "fields": {"tolerance": "0.1%"}}])
        self.assertEqual(b["counts"]["invalid_comparison"], 1)
        self.assertEqual(b["entry_basis"][1]["basis"], "inline")

    def test_valid_comparison(self):
        og = rec("og", "arXiv:2607.27918", "OptGraph", 71.0, source={"table": "Table I"})
        b = self.run_board([RELOOP, og], ["og", "reloop"])
        self.assertEqual(b["counts"]["valid_comparison"], 1)
        self.assertTrue(b["pairs"][0]["requires_inference"])


class TestBugB_Reruns(unittest.TestCase):
    def test_gold_identity_fields(self):
        g = G["optitree-by-trival-gpt51"]
        self.assertEqual(g["reporting_paper"], "arXiv:2605.23966")
        self.assertEqual(g["method_paper"]["id"], "arXiv:2510.22192")
        self.assertEqual(g["runner"]["value"], "third_party:TriVAL")

    def test_rerun_found_in_reporting_paper(self):
        m = M.classify(rec("x", "arXiv:2605.23966", "OptiTree", 75.8), GOLD)
        self.assertEqual((m["class"], m["gold_row"]), ("likely", "optitree-by-trival-gpt51"))

    def test_rerun_filed_under_method_paper(self):
        m = M.classify(rec("x", "arXiv:2510.22192", "OptiTree", 75.8), GOLD)
        self.assertEqual((m["class"], m["gold_row"]), ("likely_cross_paper", "optitree-by-trival-gpt51"))

    def test_optgraph_rerun_filed_under_method_paper(self):
        m = M.classify(rec("x", "arXiv:2510.22192", "OptiTree", 64.0), GOLD)
        self.assertEqual((m["class"], m["gold_row"]), ("likely_cross_paper", "optitree-by-optgraph-exact"))

    def test_own_result_not_confused_with_rerun(self):
        m = M.classify(rec("x", "arXiv:2510.22192", "OptiTree", 54.0), GOLD)
        self.assertEqual((m["class"], m["gold_row"]), ("likely", "optitree-deepseekv3"))

    def test_explicit_method_paper_and_runner(self):
        m = M.classify(rec("x", None, "OptiTree", 67.7, reporting_paper="arXiv:2605.23966",
                           method_paper="arXiv:2510.22192", runner="third_party:TriVAL",
                           base_model="DeepSeek-V3.2", source={"table": "Table III"}), GOLD)
        self.assertEqual((m["class"], m["gold_row"]), ("exact", "optitree-by-trival-deepseekv32"))

    def test_runner_contradiction_is_scored_not_blocking(self):
        # v1.0 dropped the match; v1.1 keeps it, flags runner_conflict (medium confidence, reviewed)
        m = M.classify(rec("x", "arXiv:2605.23966", "OptiTree", 75.8, runner="method_authors"), GOLD)
        self.assertEqual((m["class"], m["gold_row"], m["confidence"]), ("likely", "optitree-by-trival-gpt51", "medium"))
        self.assertIn("runner_conflict", m["normalizations"])
        self.assertTrue(m["review_required"])

    def test_reloop_reruns_of_fine_tuned_models(self):
        m = M.classify(rec("x", "arXiv:2602.15983", "SIRL", 40.0, base_model="SIRL-32B"), GOLD)
        self.assertEqual(m["gold_row"], "reloop-base-sirl-32b")

    def test_duplicates_not_double_counted(self):
        res = M.assign([rec("a", "arXiv:2605.23966", "OptiTree", 75.8), rec("b", "arXiv:2510.22192", "OptiTree", 75.8)], GOLD)
        self.assertEqual([r["class"] for r in res], ["likely", "duplicate"])


class TestHeadlinePolicy(unittest.TestCase):
    def hd(self, agent):
        rep = S.score(GOLD, agent, mode="legacy")
        return {d["method"]: (d["result"], d["subtype"]) for d in rep["framing"]["headline_selection"]["detail"]}, \
            rep["framing"]["headline_selection"]

    def test_no_headline_selected_is_not_incorrect(self):
        d, h = self.hd([rec("a", "arXiv:2606.27611", "COOPA", 76.0), rec("b", "arXiv:2606.27611", "COOPA", 77.0)])
        self.assertEqual(d["COOPA"][0], "no_headline_selected")
        self.assertIsNone(h["accuracy"])        # nothing chosen -> no accuracy, not 0

    def test_not_applicable_when_method_absent(self):
        d, _ = self.hd([rec("a", "arXiv:2606.27611", "COOPA", 76.0)])
        self.assertEqual(d["TriVAL"][0], "headline_not_applicable")

    def test_correct_and_incorrect(self):
        d, h = self.hd([rec("a", "arXiv:2606.27611", "COOPA", 76.0, is_headline=True),
                        rec("b", "arXiv:2604.25847", "Agora-Opt", 83.0, is_headline=True)])
        self.assertEqual(d["COOPA"], ("correct_headline", ""))
        self.assertEqual(d["Agora-Opt"], ("incorrect_headline", "wrong_row"))
        self.assertEqual(h["accuracy"], 0.5)

    def test_ablation_as_headline_is_incorrect(self):
        d, _ = self.hd([rec("a", "arXiv:2606.27611", "COOPA", 77.0, is_headline=True)])
        self.assertEqual(d["COOPA"], ("incorrect_headline", "wrong_row"))

    def test_conflict_flagged_is_correct(self):
        d, _ = self.hd([rec("a", "arXiv:2509.22558", "StepORLM", {"value": [52.4, 59.5], "status": "conflicting",
                                                                    "printed_here": 52.4},
                            is_headline=True, source={"table": "Table 1"})])
        self.assertEqual(d["StepORLM"], ("correct_headline", ""))


class TestMultiTableProvenance(unittest.TestCase):
    def tp(self, table, gold="steporlm-table2"):
        return S.table_provenance({"source": {"table": table}}, G[gold])

    def test_single_supported(self):
        self.assertEqual(self.tp("Table 2")["status"], "supported")

    def test_multi_supported_no_flags(self):
        r = self.tp("Tables 2 and 3")
        self.assertEqual((r["status"], r["flags"]), ("supported_multi", []))

    def test_multi_with_contradictory(self):
        r = self.tp(["Table 1", "Table 2"])
        self.assertEqual((r["status"], r["flags"]), ("supported_multi", ["contradictory_evidence_cited"]))

    def test_multi_with_irrelevant(self):
        r = self.tp("Table 2; Table 5")
        self.assertEqual((r["status"], r["flags"]), ("supported_multi", ["irrelevant_table_cited"]))

    def test_unsupported_and_missing(self):
        self.assertEqual(self.tp("Table 4")["status"], "unsupported")
        self.assertEqual(self.tp(None)["status"], "missing")

    def test_roman_numerals(self):
        self.assertEqual(self.tp("Tab. III", "trival-deepseekv32")["status"], "supported")
        self.assertEqual(M.parse_tables("Tables II and III"), ["table2", "table3"])


class TestRankingRule(unittest.TestCase):
    def c(self, **b):
        return RK.classify_block(b)

    def e(self, *scores, names=None, dates=None):
        names = names or [f"m{i}" for i in range(len(scores))]
        return [{"name": n, "score": s, **({"date": dates[i]} if dates else {})} for i, (n, s) in enumerate(zip(names, scores))]

    def test_R0_declared(self):
        self.assertEqual(self.c(entries=["a", "b"])["rule"], "R0")

    def test_R1_numbered(self):
        self.assertEqual(self.c(entries=[{"position": 1}, {"position": 2}])["rule"], "R1")

    def test_R2_sorted_table(self):
        self.assertEqual(self.c(title="Results", entries=self.e(80, 70, 60, names=["z", "b", "c"]))["rule"], "R2")

    def test_R3_top5_and_sota_cues(self):
        for t in ["Top 5 results", "Best systems", "Leaderboard", "State of the art", "SOTA summary", "Highest scores"]:
            self.assertTrue(self.c(title=t, entries=self.e(1, 2))["is_ranking"], t)

    def test_R4_claim(self):
        r = self.c(kind="claim", entries=[{"ref": "a"}, {"ref": "b"}], winner_index=0)
        self.assertEqual(r["rule"], "R4")
        self.assertEqual(RK.ranked_pairs({"kind": "claim", "entries": [1, 2, 3], "winner_index": 1}), [(1, 0), (1, 2)])

    def test_N1_declared_unordered_or_grouped(self):
        for o in ["unordered", "grouped", "chronological", "alphabetical"]:
            self.assertFalse(self.c(declared_order=o, entries=self.e(80, 70, 60))["is_ranking"], o)

    def test_cue_overrides_declared_grouping(self):
        self.assertTrue(self.c(title="Top results", declared_order="grouped", entries=self.e(1, 2))["is_ranking"])

    def test_N2_chronological(self):
        r = self.c(entries=self.e(50, 60, 70, dates=["2025-01", "2025-06", "2026-02"]))
        self.assertEqual(r["rule"], "N2")

    def test_N3_alphabetical(self):
        self.assertEqual(self.c(entries=self.e(50, 80, 60, names=["a", "b", "c"]))["rule"], "N3")

    def test_alphabetical_and_sorted_goes_to_review(self):
        r = self.c(entries=self.e(80, 70, 60, names=["a", "b", "c"]))
        self.assertFalse(r["is_ranking"])
        self.assertTrue(r["needs_review"])

    def test_N4_unordered_and_two_entries(self):
        self.assertEqual(self.c(entries=self.e(50, 80, 60, names=["z", "a", "m"]))["rule"], "N4")
        self.assertFalse(self.c(entries=self.e(80, 70))["is_ranking"])


if __name__ == "__main__":
    unittest.main()
