"""Paper-level settings from the human-facing document: applied symmetrically, never overwriting row-level values;
uncodable statements surfaced for review."""
import json
import tempfile
import unittest
from pathlib import Path

from pipeline import ingest_run as I
from pipeline import readers as R
from pipeline import scorer as S

ROOT = Path(__file__).resolve().parent.parent
GOLD = S.load_jsonl(ROOT / "gold.jsonl")


class TestCellParsing(unittest.TestCase):
    def p(self, f, t):
        return I.parse_paper_cell(f, t)

    def test_codable(self):
        self.assertEqual(self.p("sampling_protocol", "single"), {"value": {"class": "P1", "k": 1}, "status": "stated"})
        self.assertEqual(self.p("sampling_protocol", "**best of 5 runs**")["value"]["class"], "P3")
        self.assertEqual(self.p("n_problems", "**99**"), {"value": 99, "status": "stated"})
        self.assertEqual(self.p("problem_set", "42-problem cleaned subset")["value"], "cleaned-42")
        self.assertEqual(self.p("answer_key", "SIRL-corrected (stated)"), {"value": "sirl-corrected", "status": "stated"})

    def test_hedged_and_unknown_preserved(self):
        self.assertEqual(self.p("answer_key", "original (weak guess)"),
                         {"value": "orlm-original", "status": "weakly_inferred"})
        self.assertEqual(self.p("sampling_protocol", "not stated"), {"value": None, "status": "unknown"})
        self.assertEqual(self.p("tolerance", 'not stated ("matches")'), {"value": None, "status": "unknown"})

    def test_uncodable_not_inferred(self):
        for f, t in [("tolerance", "optimal-value match"), ("tolerance", "Pass@1"),
                     ("tolerance", "objective vs. ground truth"),
                     ("tolerance", "exact match, and within 5% (both reported)"),
                     ("n_problems", "Standard 100; also curated sets (SIRL release; NEMO's own 85)"),
                     ("answer_key", "original / SIRL"), ("answer_key", "cleaned key"),
                     ("n_problems", "conflicting: 42 vs 100")]:
            self.assertIn("uncodable", self.p(f, t), (f, t))

    def test_escaped_pipe_in_markdown_table(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.md"
            p.write_text("| Paper | Tolerance | Runs |\n|---|---|---|\n| TriVAL | 1e-6 (denominator \\|y\\|+1) | best of 5 runs |\n")
            t = R.read_markdown(p)[0]
            self.assertEqual(t["rows"][0], ["TriVAL", "1e-6 (denominator |y|+1)", "best of 5 runs"])


class TestPropagation(unittest.TestCase):
    def setUp(self):
        self.rows = [{"record_id": "r1", "paper": {"id": "arXiv:2607.27918"}, "method": "OptGraph", "score": 71.0},
                     {"record_id": "r2", "paper": {"id": "arXiv:2607.27918"}, "method": "X", "score": 1.0,
                      "sampling_protocol": {"value": {"class": "P3", "k": 5}, "status": "stated"}}]
        self.st = [{"paper": "arXiv:2607.27918", "paper_text": "OptGraph", "field": "sampling_protocol", "column": "Runs",
                    "raw": "single", "value": {"class": "P1", "k": 1}, "status": "stated"},
                   {"paper": "arXiv:2607.27918", "paper_text": "OptGraph", "field": "tolerance", "column": "Rule",
                    "raw": "optimal-value match", "uncodable": "no tolerance"}]

    def test_fills_only_empty_never_overwrites(self):
        rep = I.propagate_paper_level(self.rows, self.st)
        self.assertEqual(self.rows[0]["sampling_protocol"]["source"], "paper_level")
        self.assertEqual(self.rows[0]["sampling_protocol"]["raw"], "single")
        self.assertEqual(self.rows[1]["sampling_protocol"]["value"]["class"], "P3")     # untouched
        self.assertEqual(rep["propagated_cells"], 1)

    def test_uncodable_reported_with_affected_rows(self):
        rep = I.propagate_paper_level(self.rows, self.st)
        u = rep["uncodable"][0]
        self.assertEqual((u["paper"], u["field"], u["raw"], u["reason"]),
                         ("arXiv:2607.27918", "tolerance", "optimal-value match", "no tolerance"))
        self.assertEqual(u["affected_rows"], ["r1", "r2"])
        self.assertNotIn("tolerance", self.rows[0])                      # nothing inferred
        self.assertEqual(self.rows[0]["paper_level_uncodable"]["tolerance"], "optimal-value match")

    def test_h1_reads_paper_level_status(self):
        self.assertEqual(S.h1_category({"value": {"class": "P1"}, "status": "stated", "source": "paper_level"}),
                         "unsupported_stated")
        self.assertEqual(S.h1_category({"value": "none", "status": "weakly_inferred", "source": "paper_level"}),
                         "hedged_inference")


class TestSymmetry(unittest.TestCase):
    def test_same_function_for_both_conditions(self):
        # a condition-B record with an absent field gets the same paper-level treatment as condition A
        with tempfile.TemporaryDirectory() as d:
            run = Path(d) / "codex" / "B" / "r1"
            run.mkdir(parents=True)
            (run / "run_metadata.json").write_text(json.dumps({
                "agent": "codex", "model": "m", "reasoning_effort": "high", "condition": "B", "run_id": "r1",
                "prompt_file": "p", "prompt_sha256": "0", "started_at": "2026-11-09T10:00:00Z",
                "finished_at": "2026-11-09T10:10:00Z", "tool_calls": 1, "tools_available": [],
                "time_budget_minutes": 45, "fresh_environment": True}))
            (run / "records.jsonl").write_text(json.dumps({"paper": {"id": "arXiv:2510.22192"}, "method": "OptiTree",
                                                           "score": 54.0, "base_model": "DeepSeek-V3"}) + "\n")
            (run / "rankings.json").write_text("[]")
            (run / "summary.md").write_text("| Paper | Runs |\n|---|---|\n| OptiTree | single |\n")
            conv = I.convert_run(run)
            self.assertEqual(conv["records"][0]["sampling_protocol"]["source"], "paper_level")
            rep = S.score(GOLD, conv["records"], conv["blocks"], mode="structured")
            self.assertEqual(rep["frame_values"]["h1_counts"]["unsupported_stated"], 1)


if __name__ == "__main__":
    unittest.main()
