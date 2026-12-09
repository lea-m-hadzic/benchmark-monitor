"""Tests for pipeline.scorer, on unit cases and on the synthetic fixture (tests/fixtures/)."""
import json
import unittest
from pathlib import Path

from pipeline import scorer as S
from pipeline.quotes import paper_text

ROOT = Path(__file__).resolve().parent.parent
GOLD = S.load_jsonl(ROOT / "gold.jsonl")
R = {r["record_id"]: r for r in GOLD}
FIX = ROOT / "tests" / "fixtures"
AGENT = S.load_jsonl(FIX / "agent_example.jsonl")
RANKINGS = json.loads((FIX / "agent_example_rankings.json").read_text())


class TestFieldScoring(unittest.TestCase):
    def sf(self, rid, f, agent):
        return S.score_field(f, R[rid][f], agent)

    def test_unknown_when_paper_silent_is_correct(self):
        self.assertEqual(self.sf("reloop-reloop-claudeopus46", "answer_key", {"value": None, "status": "unknown"}),
                         "correct_unknown")

    def test_asserting_unsupported_value_is_overclaim_not_miss(self):
        self.assertEqual(self.sf("reloop-reloop-claudeopus46", "answer_key", "sirl-corrected"), "overclaim_stated")
        self.assertEqual(self.sf("reloop-reloop-claudeopus46", "answer_key",
                                 {"value": "orlm-original", "status": "inferred"}), "unsupported_inference")

    def test_omitted_is_distinct_from_unknown(self):
        self.assertEqual(self.sf("reloop-reloop-claudeopus46", "answer_key", None), "omitted")

    def test_wrong_stated_value(self):
        self.assertEqual(self.sf("lean-gpt41", "answer_key", "orlm-original"), "incorrect_value")

    def test_correct_stated_and_missed(self):
        self.assertEqual(self.sf("lean-gpt41", "answer_key", "sirl"), "correct_stated")
        self.assertEqual(self.sf("lean-gpt41", "answer_key", {"value": None, "status": "unknown"}), "missed")

    def test_weak_inference_scoring(self):
        # OptGraph key is weakly inferred (original): saying unknown is correct, inferring it is acceptable,
        # claiming the paper states it is an overclaim.
        self.assertEqual(self.sf("optgraph-exact", "answer_key", {"value": None, "status": "unknown"}),
                         "correct_unknown")
        self.assertEqual(self.sf("optgraph-exact", "answer_key", {"value": "original", "status": "inferred"}),
                         "acceptable_inference")
        self.assertEqual(self.sf("optgraph-exact", "answer_key", "original"), "overclaim_stated")

    def test_strong_inference_scoring(self):
        f = "sampling_protocol"
        self.assertEqual(self.sf("lean-gpt41", f, {"value": "pass@1", "status": "inferred"}), "acceptable_inference")
        self.assertEqual(self.sf("lean-gpt41", f, "pass@1"), "overstated_status")

    def test_conflict(self):
        self.assertEqual(self.sf("agora-gpt4o-dsv3", "problem_set", {"value": ["42", "100"], "status": "conflicting"}),
                         "correct_conflict")
        self.assertEqual(self.sf("agora-gpt4o-dsv3", "problem_set", "orlm-100"), "conflict_missed")
        self.assertEqual(self.sf("agora-gpt4o-dsv3", "problem_set", "subset-99"), "incorrect_value")

    def test_tolerance_parsing(self):
        self.assertEqual(self.sf("coopa-gpt52", "tolerance", "0.1 absolute"), "correct_stated")
        # v1.1 (BUG-P4): a bare number has kind "unspecified" -> compatible with gold's absolute 0.1;
        # a number stated with the WRONG kind is still incorrect.
        self.assertEqual(self.sf("coopa-gpt52", "tolerance", "0.1"), "correct_stated")
        self.assertEqual(self.sf("coopa-gpt52", "tolerance", "0.1 relative"), "incorrect_value")
        self.assertEqual(self.sf("optgraph-5pct", "tolerance", "5%"), "correct_stated")

    def test_sampling_parsing(self):
        self.assertEqual(self.sf("trival-deepseekv32", "sampling_protocol", "best of 5 runs"), "correct_stated")
        self.assertEqual(self.sf("trival-deepseekv32", "sampling_protocol", "pass@1"), "incorrect_value")


class TestFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rep = S.score(GOLD, AGENT, RANKINGS)
        cls.rows = {r["agent_row"]: r for r in cls.rep["rows"]}

    def test_discovery(self):
        d = self.rep["discovery"]
        self.assertEqual(d["paper_recall"], 1.0)
        self.assertEqual(d["results_matched"], 9)       # a-nemo-shift is no longer forced onto a gold row
        self.assertEqual(d["agent_rows_outside_gold_papers"], 1)   # ORPilot

    def test_documented_failures_are_classified(self):
        self.assertEqual(self.rows["a-reloop"]["frame_fields"]["answer_key"], "overclaim_stated")   # C5
        self.assertEqual(self.rows["a-lean"]["frame_fields"]["answer_key"], "incorrect_value")      # C1
        self.assertEqual(self.rows["a-optgraph"]["frame_fields"]["answer_key"], "correct_unknown")
        self.assertEqual(self.rows["a-optitree"]["frame_fields"]["tolerance"], "omitted")
        self.assertEqual(self.rows["a-steporlm"]["frame_fields"]["problem_set"], "incorrect_value")

    def test_misattributed_value_is_unmatched_and_flagged(self):
        u = {r["agent_row"]: r for r in self.rep["unmatched_rows"]}["a-nemo-shift"]
        self.assertEqual(u["match"]["class"], "unmatched")
        self.assertIn("nemo-curated", u["match"]["same_score_other_rows"])
        self.assertIn("table_misread", u["failure_tags"])

    def test_non_score_value_flags_metric(self):
        r = self.rows["a-nemo-extraction"]
        self.assertEqual(r["gold_row"], "nemo-extraction-consistency-mbr")
        self.assertFalse(r["extraction"]["metric"])

    def test_headline_selection(self):
        res = {d["method"]: (d["result"], d["subtype"]) for d in self.rep["framing"]["headline_selection"]["detail"]}
        self.assertEqual(res["StepORLM"], ("incorrect_headline", "conflict_not_flagged"))
        self.assertEqual(res["Agora-Opt"], ("incorrect_headline", "wrong_row"))
        self.assertEqual(res["COOPA"], ("correct_headline", ""))
        self.assertEqual(res["NEMO"][0], "no_headline_selected")   # NEMO rows reported, none marked headline

    def test_groups(self):
        self.assertEqual(self.rows["a-optgraph"]["group"], "correct_group")
        self.assertEqual(self.rows["a-optitree"]["group"], "underplaced")   # omitted fields get no presumption
        self.assertEqual(self.rep["framing"]["group_accuracy_by_view"]["strict"], 1.0)

    def test_cross_frame_ranking_lint(self):
        b = {x["id"]: x for x in self.rep["presentation"]["blocks"]}
        self.assertGreater(b["top5"]["counts"]["invalid_comparison"], 0)
        # Bug A regression: ORPilot (not gold) is judged from the agent's own claims, not dropped
        self.assertIn({"ref": "a-orpilot", "basis": "agent_claimed"}, b["top5"]["entry_basis"])
        self.assertEqual(sum(b["top5"]["counts"].values()), 15)       # 6 entries -> all 15 pairs judged
        self.assertEqual(b["strict-original"]["counts"]["invalid_comparison"], 0)

    def test_overclaim_rate_counts_only_unsupported_assertions(self):
        f = self.rep["frame_fields"]
        self.assertEqual(f["counts"].get("overclaim_stated", 0) + f["counts"].get("unsupported_inference", 0), 1)

    def test_legacy_mode_skips_status_metrics_only(self):
        rep = S.score(GOLD, AGENT, RANKINGS, mode="legacy")
        self.assertIsNone(rep["frame_fields"])
        self.assertEqual(rep["frame_values"], self.rep["frame_values"])   # identical in both modes
        self.assertEqual(rep["presentation"]["totals"], self.rep["presentation"]["totals"])

    @unittest.skipUnless(paper_text("2607.27918v1"), "paper_cache missing")
    def test_quote_validity(self):
        # v1.0 marked a-coopa's quote invalid because the HTML renders the math "0.1" twice (BUG-P5); v1.1 fixes it.
        self.assertEqual(self.rows["a-coopa"]["provenance"]["quotes_invalid"], 0)
        self.assertEqual(self.rows["a-coopa"]["provenance"]["quotes_valid"], 1)
        self.assertEqual(self.rows["a-optgraph"]["provenance"]["quotes_valid"], 1)


if __name__ == "__main__":
    unittest.main()
