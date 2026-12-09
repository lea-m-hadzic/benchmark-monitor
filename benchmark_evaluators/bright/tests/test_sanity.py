"""Sanity tests for the BRIGHT checker. Run from the bright/ folder:  python3 -m unittest"""
import io
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import score  # noqa: E402
from evaluator import comparability as C  # noqa: E402

EXAMPLE = HERE / "example_output.csv"
LABELS = {r["record_id"]: r for r in C.load(HERE / "gold.jsonl")}


class Sanity(unittest.TestCase):
    def test_labeled_data_loads(self):
        self.assertEqual(len(LABELS), 79)
        self.assertEqual(len({r["paper"]["id"] for r in LABELS.values()}), 7)
        self.assertTrue(all(r["label_status"] == "pilot_pending_human_signoff" for r in LABELS.values()))

    def test_example_output_parses(self):
        recs, rankings, warnings = score.read_output(EXAMPLE, LABELS)
        self.assertEqual(len(recs), 5)
        self.assertEqual(warnings, [])
        self.assertEqual(rankings, {"Best on BRIGHT": ["1", "2", "3", "4", "5"]})

    def test_checker_runs_end_to_end(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(score.main([str(EXAMPLE)]), 0)
            self.assertEqual(score.main(["--labels"]), 0)
        self.assertIn("Invalid ranked pairs:", buf.getvalue())

    def test_linked_scores_match_labels(self):
        recs, rankings, _ = score.read_output(EXAMPLE, LABELS)
        res = score.check(recs, rankings, LABELS, "system", "inclusive")
        self.assertEqual((res["linked"], res["linked_score_ok"]), (4, 4))
        self.assertEqual(Counter(p["verdict"] for p in res["pairs"]), Counter({"no": 7, "uncertain": 2, "yes_with_inferred": 1}))

    def test_claim_type_changes_the_verdict(self):
        # BM25 with original vs GPT-4-rewritten queries: comparable as systems, not as retrievers.
        a, b = LABELS["bright-v4-t2-bm25-avg"], LABELS["bright-v4-t38-bm25-gpt4reason-avg"]
        self.assertEqual(C.comparable(a, b, "system", "inclusive").verdict, C.YES_INF)
        self.assertEqual(C.comparable(a, b, "retriever", "inclusive").verdict, C.NO)

    def test_known_incompatible_pair(self):
        # passage corpus + nDCG@10 over 12 datasets vs whole pages + recall@1 over 8
        v = C.comparable(LABELS["bright-v4-t2-qwen-avg"], LABELS["bright-v4-t6-qwen-long"], "system", "inclusive")
        self.assertEqual(v.verdict, C.NO)
        self.assertTrue({"scope", "document_setting", "metric"} <= {r["field"] for r in v.reasons})

    def test_bad_input_is_rejected(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write("paper,method,score,scope\n2407.12883,BM25,14.5,avg13\n")
        with self.assertRaises(score.InputError):
            score.read_output(Path(f.name), LABELS)


if __name__ == "__main__":
    unittest.main()
