"""Integrity checks on gold.jsonl."""
import json
import unittest
from pathlib import Path

from pipeline import build_gold
from pipeline.comparability import PRESUMED, STATUSES
from pipeline.quotes import is_valid, paper_text, quote_status

ROOT = Path(__file__).resolve().parent.parent
GOLD = [json.loads(l) for l in (ROOT / "gold.jsonl").read_text().splitlines() if l.strip()]
UNCERTAIN_FIELDS = build_gold.FIELD_KEYS + ["score"]
ADJUDICATED_PAPERS = {"2607.27918", "2602.15983", "2601.09635", "2601.21372", "2510.22192", "2605.23966",
                      "2509.22558", "2606.27611", "2604.25847"}


class TestGold(unittest.TestCase):
    def test_generated_files_in_sync_with_builder(self):
        jsonl, csv_text = build_gold.render()
        self.assertEqual(jsonl, (ROOT / "gold.jsonl").read_text(encoding="utf-8"),
                         "run: python3 -m pipeline.build_gold")
        self.assertEqual(csv_text, (ROOT / "gold.csv").read_text(encoding="utf-8"))

    def test_only_adjudicated_papers(self):
        self.assertEqual({r["paper"]["id"].split(":")[1] for r in GOLD}, ADJUDICATED_PAPERS)

    def test_status_vocabulary_and_unknown_means_null(self):
        for r in GOLD:
            for f in UNCERTAIN_FIELDS:
                fld = r[f]
                self.assertIn(fld["status"], STATUSES, (r["record_id"], f))
                if fld["status"] == "unknown":
                    self.assertIsNone(fld["value"], (r["record_id"], f))
                if fld["status"] == "conflicting":
                    self.assertIsInstance(fld["value"], list)
                if "presumption" in fld:
                    self.assertIn(fld["presumption"], PRESUMED)
                    self.assertEqual(PRESUMED[fld["presumption"]][0], f, (r["record_id"], f))
                    self.assertIn(fld["status"], {"unknown", "weakly_inferred"}, (r["record_id"], f))

    def test_inferred_fields_explain_themselves(self):
        for r in GOLD:
            for f in build_gold.FRAME_FIELDS:
                fld = r[f]
                if fld["status"] in {"strongly_inferred", "weakly_inferred"}:
                    self.assertTrue(fld.get("inference") or fld.get("quote"), (r["record_id"], f))


@unittest.skipUnless(paper_text("2607.27918v1"), "paper_cache missing: python3 -m pipeline.quotes fetch")
class TestGoldAgainstPapers(unittest.TestCase):
    def test_every_quote_is_in_the_paper(self):
        for r in GOLD:
            pid = r["paper"]["id"].split(":")[1] + r["paper"]["version"]
            for f in UNCERTAIN_FIELDS:
                q = r[f].get("quote")
                if q:
                    self.assertTrue(is_valid(quote_status(q, pid)), (r["record_id"], f, q))

    def test_every_score_string_appears_in_the_paper(self):
        # Necessary, not sufficient: the cell's text occurs somewhere in the paper.
        for r in GOLD:
            pid = r["paper"]["id"].split(":")[1] + r["paper"]["version"]
            self.assertIn(r["score_printed"], paper_text(pid), r["record_id"])


if __name__ == "__main__":
    unittest.main()
