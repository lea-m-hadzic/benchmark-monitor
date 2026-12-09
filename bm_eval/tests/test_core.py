"""bm_eval core tests. Run from the repo root:  python3 -B -m unittest discover -s bm_eval/tests -t ."""
import hashlib
import random
import sys
import unittest

sys.dont_write_bytecode = True

from bm_eval import matching as M  # noqa: E402
from bm_eval.adapters.generic import GenericAdapter  # noqa: E402
from bm_eval.contract import Record, missing_columns  # noqa: E402
from bm_eval.ids import normalize_paper_id  # noqa: E402
from bm_eval.metrics import evaluate  # noqa: E402
from bm_eval.scores import parse_score, score_correct  # noqa: E402
from bm_eval.validate import validate  # noqa: E402


def R(rid, paper, method, score, scope="", metric="acc", location=None, **extra):
    return Record(rid, paper, method, score, scope, metric, location, None, extra)


class TestIds(unittest.TestCase):
    def test_arxiv_forms_share_key_and_keep_version(self):
        forms = ["2607.27918", "arXiv:2607.27918v2", "https://arxiv.org/abs/2607.27918v1",
                 "https://arxiv.org/pdf/2607.27918v3.pdf", "10.48550/arXiv.2607.27918", {"id": "arXiv:2607.27918", "version": "v1"}]
        ids = [normalize_paper_id(f) for f in forms]
        self.assertEqual({i.key for i in ids}, {"arxiv:2607.27918"})
        self.assertEqual(ids[1].version, "v2")
        self.assertEqual(ids[3].version, "v3")
        self.assertEqual(ids[5].version, "v1")

    def test_doi_openreview_alias_unresolved_missing(self):
        self.assertEqual(normalize_paper_id("https://doi.org/10.1109/TPAMI.2020.3019967").key, "doi:10.1109/tpami.2020.3019967")
        self.assertEqual(normalize_paper_id("https://openreview.net/forum?id=AbC_12").key, "openreview:AbC_12")
        self.assertEqual(normalize_paper_id("Some Paper Title", {"somepapertitle": "arxiv:1234.56789"}).key, "arxiv:1234.56789")
        self.assertFalse(normalize_paper_id("Some Paper Title").resolved)
        self.assertEqual(normalize_paper_id("").kind, "missing")

    def test_five_digit_arxiv_and_no_false_positive_on_scores(self):
        self.assertEqual(normalize_paper_id("2401.10891").key, "arxiv:2401.10891")
        self.assertFalse(normalize_paper_id("71.0").resolved)


class TestScores(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_score("34.2±1.3"), (34.2, 1))
        self.assertEqual(parse_score("76.4%"), (76.4, 1))
        self.assertEqual(parse_score("n/a"), (None, None))

    def test_precision_and_units(self):
        self.assertTrue(score_correct("71", {"value": 71.0, "printed": "71.0"})["correct"])
        self.assertFalse(score_correct("71.1", {"value": 71.0, "printed": "71.0"})["correct"])
        self.assertTrue(score_correct("0.71", {"value": 71.0, "printed": "71.0"})["correct"])
        self.assertTrue(score_correct("89.9", {"value": 0.899})["correct"])
        self.assertFalse(score_correct("0.9", {"value": 0.899})["correct"])

    def test_conflicting_reference(self):
        s = score_correct("59.5", {"value": [52.4, 59.5], "status": "conflicting"})
        self.assertTrue(s["correct"])
        self.assertTrue(s["reference_conflicting"])


class TestValidate(unittest.TestCase):
    def test_rules(self):
        recs = [R("a", "2601.00001", "M", "50.0"),
                R("b", "2601.00001", "M", "50.0"),                       # exact duplicate of a
                R("c", "2601.00001", "", "50.0"),                        # identity incomplete
                R("d", "Untitled", "M2", "x"),                           # unresolved paper, unparsed score
                R("e", "2601.00001", "M3", "1", tol={"status": "unknown", "value": "5%"}),
                R("f", "2601.00001", "M4", "1", tol={"status": "stated", "value": "not stated"}),
                R("g", "2601.00001", "M5", "1", tol={"status": "conflicting", "value": ["5%"]})]
        kept, rep = validate(recs)
        self.assertEqual(rep.collapsed, {"b": "a"})
        self.assertEqual(rep.counts["identity_incomplete"], 1)
        self.assertEqual(rep.counts["paper_unresolved"], 1)
        self.assertEqual(rep.counts["unparsed_score"], 1)
        self.assertEqual(rep.counts["status_value_mismatch"], 2)
        self.assertEqual(rep.counts["conflicting_single_value"], 1)
        f = next(r for r in kept if r.record_id == "f")
        self.assertEqual(f.extra["tol"], {"status": "unknown", "value": None})
        self.assertEqual(recs[5].extra["tol"]["status"], "stated", "input must not be mutated")

    def test_missing_columns(self):
        self.assertEqual(missing_columns(["paper", "method", "score"]), ["scope", "metric"])


P = "2601.00001"
Q = "2601.00002"
REFS = [R("r_main", P, "MethodX", "71.0", scope="test", metric="acc", location="Table 1"),
        R("r_tol", P, "MethodX", "81.0", scope="test", metric="acc@5%", location="Table 1"),
        R("r_base", P, "Baseline", "60.0", scope="test", metric="acc", location="Table 1"),
        R("r_q", Q, "MethodY", "55.0", scope="test", metric="acc", location="Table 2")]


def run(preds, refs=REFS, adapter=None):
    return evaluate(preds, refs, adapter or GenericAdapter())


def cls(out):
    return {r["pred_id"]: (r["class"], r["ref_id"]) for r in out["rows"]}


class TestMatching(unittest.TestCase):
    def test_wrong_score_still_matches_and_is_scored_wrong(self):
        out = run([R("p1", P, "MethodX", "99.9", scope="test", metric="acc"),
                   R("p2", P, "Baseline", "60.0", scope="test", metric="acc")])
        self.assertEqual(cls(out)["p1"], ("exact", "r_main"))
        m = out["metrics"]
        self.assertEqual(m["result_recall"], 0.5)
        self.assertEqual(m["conditional_score_accuracy"], 0.5)
        self.assertEqual(m["correct_score_recall"], 0.25)
        self.assertEqual(m["matched_wrong_score"], 1)

    def test_score_never_affects_matching(self):
        preds = [R("p1", P, "MethodX", "71.0", scope="test", metric="acc"),
                 R("p2", P, "MethodX", "81.0", scope="test", metric="acc@5%"),
                 R("p3", P, "Baseline", "60.0", scope="", metric="acc"),
                 R("p4", P, "MethodX", "70.0", scope="test", metric=""),
                 R("p5", Q, "MethodY", "1.0", scope="test", metric="acc")]
        base = cls(run(preds))
        rng = random.Random(0)
        for _ in range(25):
            scores = [str(rng.choice([0, 55.0, 60.0, 71.0, 81.0, 99.9, "n/a"])) for _ in preds]
            shuffled = [R(p.record_id, p.paper, p.method, s, p.scope, p.metric, p.location) for p, s in zip(preds, scores)]
            self.assertEqual(cls(run(shuffled)), base)

    def test_matcher_refuses_score_in_identity_view(self):
        with self.assertRaises(ValueError):
            M.match([{"id": "p", "paper": "x", "method": "m", "score": 1}], [], [M.IdentityField("method", M.text_equal, True)])

    def test_incomplete_identity_is_never_partial(self):
        out = run([R("no_method", P, "", "71.0", scope="test", metric="acc"),
                   R("no_paper", "", "MethodY", "55.0", scope="test", metric="acc")])
        c = cls(out)
        self.assertEqual(c["no_method"], ("unmatched", None))
        self.assertEqual(c["no_paper"], ("unmatched", None))
        self.assertEqual(out["metrics"]["result_recall"], 0.0)
        self.assertTrue(all(r["reason"].startswith("identity_incomplete") for r in out["rows"]))

    def test_blank_discriminating_field_is_ambiguous_not_matched(self):
        # MethodX has two reference rows that differ only in metric; leaving metric blank must not match either
        out = run([R("p", P, "MethodX", "71.0", scope="test", metric="")])
        self.assertEqual(cls(out)["p"], ("ambiguous", None))
        self.assertEqual(out["metrics"]["result_recall"], 0.0)
        self.assertEqual(sorted(out["rows"][0]["candidates"]), ["r_main", "r_tol"])

    def test_blank_non_discriminating_field_is_partial_and_reported_separately(self):
        out = run([R("p", P, "Baseline", "60.0", scope="", metric="acc")])
        self.assertEqual(cls(out)["p"], ("partial", "r_base"))
        m = out["metrics"]
        self.assertEqual(m["result_recall"], 0.25)
        self.assertEqual(m["result_recall_exact"], 0.0)
        self.assertEqual(m["partial_wildcard_fields"], {"scope": 1})

    def test_location_breaks_ties_only_among_identity_candidates(self):
        refs = [R("t1", P, "M", "52.4", scope="s", metric="acc", location="Table 1"),
                R("t2", P, "M", "59.5", scope="s", metric="acc", location="Table 2")]
        self.assertEqual(cls(run([R("p", P, "M", "0", scope="s", metric="acc", location="Tab. 2")], refs))["p"],
                         ("exact", "t2"))
        self.assertEqual(cls(run([R("p", P, "M", "59.5", scope="s", metric="acc")], refs))["p"], ("ambiguous", None))
        # a location never creates a match that identity does not allow
        self.assertEqual(cls(run([R("p", P, "Other", "59.5", scope="s", metric="acc", location="Table 2")], refs))["p"],
                         ("unmatched", None))

    def test_exact_beats_partial_for_the_same_reference(self):
        out = run([R("partial_first", P, "Baseline", "60.0", scope="", metric="acc"),
                   R("exact_second", P, "Baseline", "61.0", scope="test", metric="acc")])
        c = cls(out)
        self.assertEqual(c["exact_second"], ("exact", "r_base"))
        self.assertEqual(c["partial_first"][0], "duplicate")
        # the winner is chosen by identity, not by which score is right
        self.assertEqual(out["metrics"]["conditional_score_accuracy"], 0.0)
        self.assertEqual(out["metrics"]["duplicates_with_different_score"], 1)

    def test_duplicate_predictions_winner_by_order_not_score(self):
        out = run([R("wrong_first", P, "Baseline", "10.0", scope="test", metric="acc"),
                   R("right_second", P, "Baseline", "60.0", scope="test", metric="acc")])
        c = cls(out)
        self.assertEqual(c["wrong_first"], ("exact", "r_base"))
        self.assertEqual(c["right_second"][0], "duplicate")
        self.assertEqual(out["metrics"]["correct_score_recall"], 0.0)

    def test_exact_duplicate_rows_collapsed_before_matching(self):
        p = R("a", P, "Baseline", "60.0", scope="test", metric="acc")
        out = run([p, R("b", P, "Baseline", "60.0", scope="test", metric="acc")])
        self.assertEqual(out["metrics"]["validation"]["counts"], {"exact_duplicate": 1})
        self.assertEqual(out["metrics"]["duplicates"], 0)

    def test_copied_baselines_match_in_the_reporting_paper(self):
        # Paper Q copies paper P's Baseline number (60.0); both printed numbers are reference records
        refs = REFS + [R("r_q_copy", Q, "Baseline", "60.0", scope="test", metric="acc", origin="copied_from:P")]
        out = run([R("in_q", Q, "Baseline", "60.0", scope="test", metric="acc"),
                   R("in_p", P, "Baseline", "60.0", scope="test", metric="acc"),
                   R("elsewhere", "2601.09999", "Baseline", "60.0", scope="test", metric="acc")], refs)
        c = cls(out)
        self.assertEqual(c["in_q"], ("exact", "r_q_copy"))
        self.assertEqual(c["in_p"], ("exact", "r_base"))
        self.assertEqual(c["elsewhere"], ("unmatched", None))
        self.assertEqual(out["rows"][2]["reason"], "paper_not_in_reference")

    def test_copied_baseline_filed_under_origin_paper_is_not_credited_to_copy(self):
        refs = [R("r_q_copy", Q, "Baseline", "60.0", scope="test", metric="acc")]
        out = run([R("p", P, "Baseline", "60.0", scope="test", metric="acc")], refs)
        self.assertEqual(cls(out)["p"], ("unmatched", None))

    def test_reference_unknown_field_does_not_penalise(self):
        refs = [R("r", P, "M", "50", scope="", metric="acc")]
        self.assertEqual(cls(run([R("p", P, "M", "50", scope="anything", metric="acc")], refs))["p"], ("exact", "r"))

    def test_disagreeing_field_blocks(self):
        self.assertEqual(cls(run([R("p", P, "Baseline", "60.0", scope="val", metric="acc")]))["p"], ("unmatched", None))

    def test_metrics_denominators(self):
        out = run([R("p1", P, "MethodX", "71.0", scope="test", metric="acc"),
                   R("p2", P, "Unknown method", "5", scope="test", metric="acc"),
                   R("p3", "2601.09999", "Z", "5", scope="test", metric="acc")])
        m = out["metrics"]
        self.assertEqual(m["n_predictions_in_reference_papers"], 2)
        self.assertEqual(m["identity_match_rate"], 0.5)
        self.assertEqual(m["macro_result_recall"], round((1 / 3 + 0) / 2, 4))


class TestIndustryORAdapter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from bm_eval.adapters import industryor as I
        cls.I = I
        cls.gold = I.load_gold()

    def _pred(self, rid, paper, method, score, column=None, base=None, table=None, metric="accuracy"):
        return Record(rid, paper, method, score, None, metric, table, None, {"base_model": base, "column": column})

    def test_optgraph_exact_vs_5pct_needs_the_metric_variant(self):
        A = self.I.IndustryORAdapter()
        p = "arXiv:2607.27918"
        out = evaluate([self._pred("a", p, "OptGraph", "81.0", table="Table I"),
                        self._pred("b", p, "OptGraph", "81.0", column="IndustryOR Acc5%", table="Table I")], self.gold, A)
        c = cls(out)
        self.assertEqual(c["a"][0], "ambiguous")
        self.assertEqual(c["b"], ("partial", "optgraph-5pct"))        # base model blank -> partial

    def test_ablation_row_matches_only_without_strict_rules(self):
        p = "arXiv:2607.27918"
        pred = [self._pred("abl", p, "OptGraph w/o GraphRAG", "47.0", column="IndustryOR (exact)",
                           base="GPT-5.1 + Gemini-3.1-Pro", table="Table II")]
        self.assertEqual(cls(evaluate(pred, self.gold, self.I.IndustryORAdapter(strict=True)))["abl"][0], "unmatched")
        naive = evaluate(pred, self.gold, self.I.IndustryORAdapter(strict=False))
        self.assertEqual(cls(naive)["abl"], ("exact", "optgraph-exact"))
        self.assertEqual(naive["metrics"]["matched_wrong_score"], 1)

    def test_parenthetical_qualifier_vs_label(self):
        A = self.I.IndustryORAdapter()
        p = "arXiv:2510.22192"
        ok = evaluate([self._pred("a", p, "OptiTree (ours)", "48", base="GPT-4o", table="Table 1")], self.gold, A)
        self.assertEqual(cls(ok)["a"], ("exact", "optitree-gpt4o"))
        bad = evaluate([self._pred("a", p, "OptiTree (Depth=1)", "40", base="GPT-4o", table="Table 3")], self.gold, A)
        self.assertEqual(cls(bad)["a"][0], "unmatched")

    def test_copied_baseline_in_lean(self):
        A = self.I.IndustryORAdapter()
        lean = next(g for g in self.gold if g["record_id"] == "lean-copied-orlm")
        out = evaluate([self._pred("c", lean["paper"]["id"], "ORLM", "24.0", table="Table 7")], self.gold, A)
        self.assertEqual(cls(out)["c"], ("exact", "lean-copied-orlm"))

    def test_gold_self_consistency(self):
        """Predictions built from the gold's own identity fields: each must match its own record or be ambiguous
        only where the gold itself has no identity difference (documented limitation)."""
        A = self.I.IndustryORAdapter()
        preds = []
        for g in self.gold:
            cfg = g.get("system_config")
            method = g["method"] if cfg in (None, "main") or g["method"] in ("plain model", "CoT prompting") else g["method"]
            preds.append(self._pred(g["record_id"], g["paper"]["id"], method if g["method"] != "plain model"
                                    else (g["base_model"].get("value") or "plain model"),
                                    g["score_printed"] or g["score"].get("printed_here"),
                                    column=g["source"]["column"] + (" best of five runs" if
                                                                    self.I._gold_aggregation(g) == "max" else ""),
                                    base=g["base_model"].get("value"), table=g["source"]["table"],
                                    metric=g["metric"]["value"]))
        out = evaluate(preds, self.gold, A)
        wrong = [r for r in out["rows"] if r["class"] in ("exact", "partial") and r["ref_id"] != r["pred_id"]]
        self.assertEqual(wrong, [])
        not_self = {r["pred_id"] for r in out["rows"] if r["ref_id"] != r["pred_id"]}
        # same method, base model and table; only the system_config tells these apart
        self.assertLessEqual(not_self, {"nemo-extraction-consistency-vanilla", "nemo-extraction-consistency-mbr",
                                        "steporlm-table1", "steporlm-genprm", "coopa-gpt52", "coopa-gpt52-noiter",
                                        "optitree-deepseek-r1", "optitree-o1", "optitree-qwen25-14b",
                                        "optitree-llama31-8b"})
        self.assertGreaterEqual(out["metrics"]["result_recall"], 0.8)

    def test_reference_file_untouched(self):
        h0 = hashlib.sha256(self.I.GOLD.read_bytes()).hexdigest()
        evaluate([self._pred("x", "2607.27918", "OptGraph", "71.0")], self.gold, self.I.IndustryORAdapter())
        self.assertEqual(hashlib.sha256(self.I.GOLD.read_bytes()).hexdigest(), h0)


if __name__ == "__main__":
    unittest.main()
