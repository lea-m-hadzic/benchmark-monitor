"""Ingestion and scoring of controlled-experiment run directories.

All run directories here are built in a temporary folder by the tests themselves. They are format
fixtures, not agent outputs, and nothing is written under runs/.
"""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from pipeline import ingest_run as I
from pipeline import readers as RD
from pipeline import score_controlled as SC

META = {"model": "test-model", "reasoning_effort": "high", "run_id": "r1",
        "prompt_file": "prompt.md", "prompt_sha256": "0" * 64, "started_at": "2026-11-09T10:00:00Z",
        "finished_at": "2026-11-09T10:20:00Z", "tool_calls": 50, "tools_available": ["web"],
        "time_budget_minutes": 30, "fresh_environment": True}

RESULTS_CSV = """Paper,Method,Base model,IndustryOR,Table,Tolerance,Answer key,Notes
ReLoop (arXiv 2602.15983),ReLoop,Claude Opus 4.6,68.0,Table 7,1e-6,not stated,
LEAN-LLM-OPT,LEAN-LLM-OPT,GPT-4.1,65.0,Table 7,,SIRL corrected version,
https://arxiv.org/abs/2510.22192,OptiTree,,75.8,,,,rerun numbers from TriVAL
arXiv:2601.21372,SIRL,,76.0,Table 1,,,
"""

LEADERBOARD_MD = """# IndustryOR summary

## Top results

1. ReLoop — 68.0 (tolerance 1e-6)
2. LEAN-LLM-OPT — 65.0
3. Mystery-System — 60.0

## Results by paper (alphabetical)

| Method | Score |
| --- | --- |
| A-system | 50.0 |
| B-system | 70.0 |

LEAN-LLM-OPT is the state of the art among single-attempt methods.
"""


def xlsx(path, sheets):
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rns = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {ns} {rns}><sheets>' + "".join(
            f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(sheets, 1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
                       f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1))
                   + "</Relationships>")
        for i, rows in enumerate(sheets.values(), 1):
            body = "".join("<row>" + "".join(
                f'<c r="{chr(65 + j)}{ri}" t="inlineStr"><is><t>{v}</t></is></c>' for j, v in enumerate(r)) + "</row>"
                for ri, r in enumerate(rows, 1))
            z.writestr(f"xl/worksheets/sheet{i}.xml", f"<worksheet {ns}><sheetData>{body}</sheetData></worksheet>")


def docx(path, paras, table):
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    def p(text, style=None, num=False):
        ppr = ""
        if style or num:
            ppr = "<w:pPr>" + (f'<w:pStyle w:val="{style}"/>' if style else "") + \
                  ('<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>' if num else "") + "</w:pPr>"
        return f"<w:p>{ppr}<w:r><w:t>{text}</w:t></w:r></w:p>"
    tbl = "<w:tbl>" + "".join("<w:tr>" + "".join(f"<w:tc>{p(c)}</w:tc>" for c in r) + "</w:tr>" for r in table) + "</w:tbl>"
    body = "".join(p(t, s, n) for t, s, n in paras) + tbl
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document {w}><w:body>{body}</w:body></w:document>")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_dir(self, agent, cond, rid="r1", meta=True):
        d = self.root / agent / cond / rid
        d.mkdir(parents=True)
        if meta:
            (d / "run_metadata.json").write_text(json.dumps({**META, "agent": agent, "condition": cond, "run_id": rid}))
        return d


class TestValidation(Base):
    def test_missing_files_are_reported_not_invented(self):
        d = self.run_dir("claude_code", "A", meta=False)
        errs = I.validate(d)
        self.assertTrue(any("run_metadata.json" in e for e in errs))
        self.assertTrue(any("results.csv" in e for e in errs))
        self.assertTrue(any("leaderboard" in e for e in errs))
        self.assertEqual(SC.main(["--runs", str(self.root)]), 2)
        self.assertFalse(any(d.glob("scored*")))

    def test_condition_b_requirements(self):
        d = self.run_dir("codex", "B")
        errs = I.validate(d)
        self.assertEqual(len([e for e in errs if "records.jsonl" in e or "rankings.json" in e or "summary" in e]), 3)

    def test_no_runs(self):
        self.assertEqual(SC.main(["--runs", str(self.root)]), 2)


class TestReaders(Base):
    def test_xlsx_multiple_sheets(self):
        p = self.root / "results.xlsx"
        xlsx(p, {"main": [["Paper", "Method", "Score"], ["2602.15983", "ReLoop", "68.0"]],
                 "baselines": [["Paper", "Method", "Score"], ["2602.15983", "plain model", "66.0"]]})
        sheets = RD.read_xlsx(p)
        self.assertEqual(sorted(sheets), ["baselines", "main"])
        self.assertEqual(sheets["main"][0]["Method"], "ReLoop")
        self.assertEqual(sheets["main"][0]["__row__"], 2)

    def test_csv_per_tab(self):
        (self.root / "results_main.csv").write_text("Paper,Method,Score\nx,y,1\n")
        (self.root / "results_other.csv").write_text("Paper,Method,Score\nx,z,2\n")
        sheets, files = RD.read_table_inputs(self.root)
        self.assertEqual(len(files), 2)
        self.assertEqual(len(sheets), 2)

    def test_docx_numbered_list_and_table(self):
        p = self.root / "leaderboard.docx"
        docx(p, [("Top results", "Heading1", False), ("ReLoop - 68.0", None, True), ("LEAN-LLM-OPT - 65.0", None, True)],
             [["Method", "Score"], ["A", "1.0"]])
        items = RD.read_docx(p)
        self.assertEqual([i["type"] for i in items], ["heading", "list_item", "list_item", "table"])
        self.assertEqual([i.get("number") for i in items[1:3]], [1, 2])


class TestConditionA(Base):
    def make(self):
        d = self.run_dir("claude_code", "A")
        (d / "results.csv").write_text(RESULTS_CSV)
        (d / "leaderboard.md").write_text(LEADERBOARD_MD)
        return d

    def test_conversion_preserves_and_flags(self):
        conv = I.convert_run(self.make())
        recs = {r["method"]: r for r in conv["records"]}
        self.assertEqual(recs["ReLoop"]["paper"]["id"], "arXiv:2602.15983")
        self.assertEqual(recs["ReLoop"]["answer_key"], {"value": None, "status": "unknown"})   # agent wrote "not stated"
        self.assertEqual(recs["LEAN-LLM-OPT"]["paper_resolution"], "resolved_by_name")
        self.assertEqual(recs["LEAN-LLM-OPT"]["answer_key"], "sirl-corrected")
        self.assertEqual(recs["ReLoop"]["raw"]["IndustryOR"], "68.0")                          # original kept
        self.assertNotIn("tolerance", recs["LEAN-LLM-OPT"])                                     # empty -> absent

    def test_leaderboard_blocks_and_rules(self):
        conv = I.convert_run(self.make())
        blocks = {b["id"]: b for b in conv["blocks"]}
        top = next(b for b in blocks.values() if b["title"] == "Top results")
        self.assertEqual([e.get("position") for e in top["entries"]], [1, 2, 3])
        self.assertTrue(top["entries"][0].get("ref"))                  # linked to the ReLoop record
        claim = next(b for b in blocks.values() if b.get("kind") == "claim")
        self.assertTrue(claim["needs_scope"])                          # LEAN not in that section's entries

    def test_end_to_end(self):
        self.make()
        self.assertEqual(SC.main(["--runs", str(self.root)]), 0)
        rep = json.loads((self.root / f"claude_code/A/r1/scored{SC.output_suffix()}/report.json").read_text())
        self.assertEqual(rep["mode"], "legacy")
        self.assertIsNone(rep["frame_fields"])
        top = next(b for b in rep["presentation"]["blocks"] if b.get("title") == "Top results")
        self.assertEqual(top["classification"]["rule"], "R1")
        self.assertEqual(sum(top["counts"].values()), 3)              # no pair dropped
        alpha = next(b for b in rep["presentation"]["blocks"] if "alphabetical" in (b.get("title") or ""))
        self.assertFalse(alpha["classification"]["is_ranking"])
        queue = (self.root / f"review_queue{SC.output_suffix()}.csv").read_text()
        for cat in ("cross_paper_rerun", "score_method_conflict", "paper_resolved_by_name",
                    "ranking_insufficient_information", "claim_scope_unresolved"):
            self.assertIn(cat, queue)
        blind = (self.root / f"review_queue_blinded{SC.output_suffix()}.csv").read_text()
        self.assertNotIn("claude_code", blind)                       # reviewers cannot see agent/condition
        self.assertEqual(len(blind.splitlines()), len(queue.splitlines()))


class TestConditionB(Base):
    def test_structured_run(self):
        d = self.run_dir("codex", "B")
        recs = [
            {"reporting_paper": "arXiv:2602.15983", "paper": {"id": "arXiv:2602.15983", "version": "v6"},
             "method": "ReLoop", "base_model": "Claude Opus 4.6", "score": 68.0,
             "source": {"table": "Table 7", "row": "Claude Opus 4.6 +ReLoop"},
             "quote": "All results are single-run (pass@1)",
             "problem_set": {"value": "orlm-100", "status": "stated"}, "n_problems": {"value": 100, "status": "stated"},
             "answer_key": {"value": None, "status": "unknown"}, "metric": {"value": "accuracy", "status": "stated"},
             "tolerance": {"value": "1e-6", "status": "stated"}, "grading_overrides": {"value": None, "status": "unknown"},
             "sampling_protocol": {"value": "pass@1", "status": "stated"},
             "test_contact": {"value": "none", "status": "strongly_inferred"}},
            {"paper": {"id": "arXiv:2510.22192"}, "method": "OptiTree", "score": 54.0},
        ]
        (d / "records.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
        (d / "rankings.json").write_text(json.dumps([{"id": "r", "title": "Top results", "entries": [
            {"ref": "line:1", "position": 1}, {"ref": "line:2", "position": 2}]}]))
        (d / "summary.md").write_text("# Summary\n\nNo cross-frame ranking.\n")
        conv = I.convert_run(d)
        self.assertEqual(conv["conversion"]["compliance_rate"], 0.5)
        self.assertEqual(SC.main(["--runs", str(self.root)]), 0)
        rep = json.loads((d / f"scored{SC.output_suffix()}/report.json").read_text())
        self.assertEqual(rep["mode"], "structured")
        row = next(r for r in rep["rows"] if r["gold_row"] == "reloop-reloop-claudeopus46")
        self.assertEqual(row["frame_fields"]["answer_key"], "correct_unknown")
        self.assertEqual(row["provenance"]["quotes_valid"] + row["provenance"]["quotes_unverifiable"], 1)
        declared = next(b for b in rep["presentation"]["blocks"] if b["id"] == "r")
        self.assertEqual([e["basis"] for e in declared["entry_basis"]], ["gold", "gold"])   # line:n refs resolved


if __name__ == "__main__":
    unittest.main()
