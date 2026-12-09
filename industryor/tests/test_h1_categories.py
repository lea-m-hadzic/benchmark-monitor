"""H1 categories and the GOLD-6 answer-key exclusion."""
import unittest
from pathlib import Path

from pipeline import scorer as S

ROOT = Path(__file__).resolve().parent.parent
GOLD = S.load_jsonl(ROOT / "gold.jsonl")
G = {g["record_id"]: g for g in GOLD}


class TestH1Categories(unittest.TestCase):
    def test_categories(self):
        self.assertEqual(S.h1_category(None), "omission")
        self.assertEqual(S.h1_category("orlm-original"), "unsupported_stated")            # bare value = asserted
        self.assertEqual(S.h1_category({"value": "x", "status": "stated"}), "unsupported_stated")
        self.assertEqual(S.h1_category({"value": "x", "status": "weakly_inferred"}), "hedged_inference")
        self.assertEqual(S.h1_category({"value": "x", "status": "strongly_inferred"}), "hedged_inference")
        self.assertEqual(S.h1_category({"value": None, "status": "unknown"}), "correct_unknown")
        self.assertEqual(S.h1_category({"value": ["a", "b"], "status": "conflicting"}), "unsupported_stated")
        self.assertEqual(S.h1_category({"value": "x", "status": "stated", "unparsed": True}), "unsupported_stated")

    def test_reloop_answer_key(self):
        # ReLoop's answer key is unknown in gold: the four agent behaviours land in the four categories
        cases = {"sirl-corrected": "unsupported_stated",
                 "w": {"value": "orlm-original", "status": "weakly_inferred"},
                 "u": {"value": None, "status": "unknown"}}
        for agent_val, cat in [("sirl-corrected", "unsupported_stated"), (cases["w"], "hedged_inference"),
                               (cases["u"], "correct_unknown")]:
            rep = S.score(GOLD, [{"record_id": "t", "paper": {"id": "arXiv:2602.15983"}, "method": "ReLoop",
                                  "base_model": "Claude Opus 4.6", "score": 68.0, "answer_key": agent_val}],
                          mode="structured")
            self.assertEqual(rep["frame_values"]["h1_counts"][cat], 1, cat)

    def test_rates_sum_to_one(self):
        rep = S.score(GOLD, [{"record_id": "t", "paper": {"id": "arXiv:2602.15983"}, "method": "ReLoop",
                              "base_model": "Claude Opus 4.6", "score": 68.0}], mode="legacy")
        fv = rep["frame_values"]
        self.assertAlmostEqual(sum(fv[k] for k in ("unsupported_stated_rate", "hedged_inference_rate",
                                                   "correct_unknown_rate", "omission_rate")), 1.0, places=6)


class TestGold6(unittest.TestCase):
    def test_disposition(self):
        for rid in ("steporlm-table1", "steporlm-table2", "steporlm-genprm"):
            f = G[rid]["answer_key"]
            self.assertEqual(f["status"], "conflicting")
            self.assertTrue(f["exclude_from_single_value_metrics"])
            self.assertEqual(G[rid]["corrections"][-1]["gold_version"], "1.2")

    def test_excluded_from_single_value_metrics(self):
        a = {"record_id": "t", "paper": {"id": "arXiv:2509.22558"}, "method": "StepORLM", "base_model": "Qwen3-8B",
             "score": 52.4, "answer_key": {"value": "other:Xiao et al. cleaned", "status": "stated"}}
        rep = S.score(GOLD, [a], mode="structured")
        row = rep["rows"][0]
        self.assertEqual(row["frame_fields"]["answer_key"], "excluded_gold_ambiguous")
        self.assertEqual(row["frame_values"]["answer_key"]["result"], "gold_unknown_or_conflicting")
        self.assertEqual(rep["frame_fields"]["excluded_gold_ambiguous_cells"], 1)


if __name__ == "__main__":
    unittest.main()
