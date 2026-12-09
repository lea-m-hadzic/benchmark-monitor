"""Sanity tests for the IndustryOR evaluator. Run from the industryor/ folder:  python3 -m unittest"""
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import score  # noqa: E402
from evaluator import comparability as C  # noqa: E402
from evaluator import scorer as S  # noqa: E402

EXAMPLE = HERE / "example_output.csv"


class Sanity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary, cls.rep, cls.by_id, cls.warnings = score.run(EXAMPLE)

    def test_labeled_data_loads(self):
        gold = S.load_jsonl(HERE / "gold.jsonl")
        self.assertEqual(len(gold), 53)
        self.assertEqual(len({g["paper"]["id"] for g in gold}), 9)

    def test_example_output_parses(self):
        records, blocks, warnings = score.read_output(EXAMPLE)
        self.assertEqual(len(records), 5)
        self.assertEqual(warnings, [])
        self.assertEqual(blocks, [{"id": "Best IndustryOR results", "title": "Best IndustryOR results",
                                   "entries": ["1", "3", "4"]}])

    def test_scorer_runs_end_to_end(self):
        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as d, redirect_stdout(buf):
            self.assertEqual(score.main([str(EXAMPLE), "--out", d]), 0)
            self.assertTrue((Path(d) / "report.json").exists())
        out = buf.getvalue()
        self.assertIn("Matched results:", out)
        self.assertIn("Invalid ranked pairs:", out)

    def test_example_summary(self):
        s = self.summary
        self.assertEqual((s["results_matched"], s["score_correct"], s["method_correct"]), (5, 5, 5))
        self.assertEqual((s["settings_correct"], s["settings_checked"]), (14, 15))   # LEAN-LLM-OPT answer key is wrong
        self.assertEqual((s["pairs_valid"], s["pairs_invalid"], s["pairs_uncertain"]), (0, 3, 0))

    def test_known_correct_record(self):
        row = next(r for r in self.rep["rows"] if r["agent_row"] == "3")
        self.assertEqual(row["gold_row"], "reloop-reloop-claudeopus46")
        self.assertTrue(row["extraction"]["score"] and row["extraction"]["method"])
        self.assertTrue(row["provenance"]["complete"])
        self.assertNotIn("incorrect", {v["result"] for v in row["frame_values"].values()})

    def test_known_incompatible_pair(self):
        # OptGraph at 5% tolerance vs ReLoop at 1e-6: never comparable.
        pair = next(p for b in self.rep["presentation"]["blocks"] for p in b["pairs"] if {p["a"], p["b"]} == {"1", "3"})
        self.assertEqual(pair["category"], "invalid_comparison")
        self.assertEqual(pair["fields"], ["tolerance"])
        gold = {g["record_id"]: g for g in S.load_jsonl(HERE / "gold.jsonl")}
        self.assertEqual(C.comparable(gold["optgraph-exact"], gold["optgraph-5pct"], "inclusive").verdict, C.NO)

    def test_bad_input_is_rejected(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write("paper,method\n2601.21372,NEMO\n")
        with self.assertRaises(score.InputError):
            score.read_output(Path(f.name))


if __name__ == "__main__":
    unittest.main()
