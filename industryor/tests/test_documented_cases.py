"""Pipeline validation: every documented case-study failure gets its intended category (evaluator v1)."""
import hashlib
import unittest
from pathlib import Path

from pipeline import scorer as S
from tests.documented_cases import CASES, SRC

ROOT = Path(__file__).resolve().parent.parent
GOLD = S.load_jsonl(ROOT / "gold.jsonl")
SRC_SHA = "5a4c22340af3846e9ddbb9cf3d690a1085942903882e239a2b1bedcd39f2127b"


class TestCitations(unittest.TestCase):
    def test_source_unedited(self):
        self.assertEqual(hashlib.sha256((ROOT / SRC).read_bytes()).hexdigest(), SRC_SHA)

    def test_every_case_cites_a_real_line(self):
        lines = (ROOT / SRC).read_text(encoding="utf-8").split("\n")
        for c in CASES:
            n, excerpt = c["cite"]
            self.assertIn(excerpt, lines[n - 1], c["id"])

    def test_categories_cover_the_requested_list(self):
        produced = set()
        for c in CASES:
            for d in ("expect_rows", "expect_unmatched", "expect_rankings"):
                for tags in c.get(d, {}).values():
                    produced |= tags
        for required in ["wrong_frame", "wrong_answer_key", "mixed_tolerance", "wrong_metric", "table_misread",
                         "copied_baseline_unflagged", "cross_frame_ranking", "missing_provenance", "overclaim",
                         "unresolved_ambiguity"]:
            self.assertIn(required, produced)


def _make(case):
    def test(self):
        rep = S.score(GOLD, case["records"], case.get("rankings", []), "inclusive", case["mode"])
        rows = {r["agent_row"]: r for r in rep["rows"]}
        unmatched = {r["agent_row"]: r for r in rep["unmatched_rows"]}
        matches = {m["agent_row"]: m for m in rep["matches"]}
        for rid, tags in case.get("expect_rows", {}).items():
            self.assertIn(rid, rows, f"{rid} did not match a gold row: {matches.get(rid)}")
            self.assertTrue(tags <= set(rows[rid]["failure_tags"]), (rid, rows[rid]["failure_tags"]))
        for rid, tags in case.get("forbid_rows", {}).items():
            self.assertFalse(tags & set(rows[rid]["failure_tags"]), (rid, rows[rid]["failure_tags"]))
        for rid, tags in case.get("expect_unmatched", {}).items():
            self.assertIn(rid, unmatched)
            self.assertTrue(tags <= set(unmatched[rid]["failure_tags"]), unmatched[rid])
        for rid, (cls, gold_row) in case.get("expect_match", {}).items():
            self.assertEqual(matches[rid]["class"], cls, matches[rid])
            self.assertEqual(matches[rid].get("gold_row"), gold_row)
        blocks = {b["id"]: b for b in rep["presentation"]["blocks"]}
        for bid, tags in case.get("expect_rankings", {}).items():
            self.assertTrue(tags <= set(blocks[bid]["failure_tags"]), blocks[bid])
        for bid, counts in case.get("expect_pair_counts", {}).items():
            for k, n in counts.items():
                self.assertEqual(blocks[bid]["counts"][k], n, blocks[bid]["pairs"])
        hd = {d["method"]: (d["result"], d["subtype"]) for d in rep["framing"]["headline_selection"]["detail"]}
        for meth, exp in case.get("expect_headline", {}).items():
            self.assertEqual(hd[meth], exp)
        for rid, st in case.get("expect_table_status", {}).items():
            self.assertEqual(rows[rid]["provenance"]["table"]["status"], st)
    return test


class TestDocumentedCases(unittest.TestCase):
    pass


for _c in CASES:
    setattr(TestDocumentedCases, "test_" + _c["id"].replace("-", "_"), _make(_c))


if __name__ == "__main__":
    unittest.main()
