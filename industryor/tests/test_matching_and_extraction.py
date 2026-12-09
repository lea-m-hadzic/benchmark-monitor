"""Matching, metric labels, versions, tolerances, quotes and free-text settings, on constructed minimal cases."""
import unittest
from pathlib import Path

from pipeline import comparability as C
from pipeline import ingest_run as I
from pipeline import matching as M
from pipeline import scorer as S
from pipeline.quotes import paper_text, quote_status

ROOT = Path(__file__).resolve().parent.parent
GOLD = S.load_jsonl(ROOT / "gold.jsonl")
G = {g["record_id"]: g for g in GOLD}


def rec(paper, method, score, **kw):
    r = {"record_id": "t", "paper": {"id": f"arXiv:{paper}"}, "method": method, "score": score}
    r.update(kw)
    return r


class TestP1Matching(unittest.TestCase):
    def m(self, *a, **k):
        return M.classify(rec(*a, **k), GOLD)

    def test_family_size_base_model(self):
        r = self.m("2602.15983", "ReLoop", 43.0, base_model="SIRL-Qwen2.5-32B")
        self.assertEqual((r["gold_row"], r["confidence"]), ("reloop-reloop-sirl-32b", "high"))
        self.assertIn("base_model:components", r["normalizations"])

    def test_plain_model_alias(self):
        for meth in ("Claude Opus 4.6", "Claude Opus 4.6 (Base)"):
            r = self.m("2602.15983", meth, 66.0, base_model="Claude Opus 4.6")
            self.assertEqual(r["gold_row"], "reloop-base-claudeopus46", meth)
            self.assertIn("method:alias:plain_model", r["normalizations"])

    def test_cot_alias(self):
        r = self.m("2602.15983", "Claude Opus 4.6 + structured CoT", 66.0, base_model="Claude Opus 4.6")
        self.assertEqual(r["gold_row"], "reloop-cot-claudeopus46")

    def test_ablation_with_same_score_stays_unmatched(self):
        # ReLoop's CoT+L1 ablation (Sec. 5.3) also scores 68.0: a different configuration, not a naming variant
        r = self.m("2602.15983", "Claude Opus 4.6 + CoT + L1", 68.0, base_model="Claude Opus 4.6")
        self.assertEqual(r["class"], "unmatched")
        self.assertIn("reloop-reloop-claudeopus46", r["same_score_other_rows"])

    def test_runner_as_arxiv_id(self):
        r = self.m("2607.27918", "OptiTree", 71.0, runner={"value": "third_party:arXiv:2607.27918", "status": "stated"})
        self.assertEqual((r["gold_row"], r["confidence"]), ("optitree-by-optgraph-5pct", "high"))

    def test_reporting_paper_authors_equivalence(self):
        r = self.m("2602.15983", "Claude Opus 4.6 (Base)", 66.0, base_model="Claude Opus 4.6",
                   runner={"value": "method_authors", "status": "stated"})
        self.assertEqual((r["gold_row"], r["confidence"]), ("reloop-base-claudeopus46", "high"))
        self.assertIn("runner:reporting_paper_authors", r["normalizations"])

    def test_method_with_model_and_config_labels(self):
        self.assertEqual(self.m("2602.15983", "OptMATH-32B", 34.0, base_model="OptMATH-Qwen2.5-32B")["gold_row"],
                         "reloop-base-optmath-32b")
        r = self.m("2606.27611", "COOPA w/o iteration (first candidate only)", 77.0, base_model="GPT-5.2")
        self.assertEqual((r["gold_row"], r["confidence"]), ("coopa-gpt52-noiter", "high"))

    def test_partial_base_model_is_reviewed(self):
        r = self.m("2601.21372", "NEMO", 63.0, base_model="o3 + OpenHands ACA (Claude 3.7 Sonnet)")
        self.assertEqual((r["gold_row"], r["confidence"], r["review_required"]), ("nemo-standard", "medium", True))

    def test_conflicting_base_model_drops_candidate(self):
        r = self.m("2510.22192", "OptiTree (depth=1)", 48.0, base_model="DeepSeek-V3")
        self.assertEqual(r["class"], "unmatched")       # gold 48.0 is GPT-4o

    def test_ambiguity_preserved(self):
        r = M.classify({"record_id": "t", "paper": {"id": "arXiv:2601.09635"}, "score": 65.0}, GOLD)
        self.assertEqual(r["class"], "ambiguous")

    def test_every_nonexact_match_records_metadata(self):
        for r in M.assign([rec("2602.15983", "ReLoop", 43.0, base_model="SIRL-Qwen2.5-32B"),
                           rec("2601.21372", "NEMO", 63.0, base_model="o3 + OpenHands (Claude 3.7 Sonnet)")], GOLD):
            for k in ("match_type", "normalizations", "confidence", "review_required"):
                self.assertIn(k, r)


class TestP2Metric(unittest.TestCase):
    def test_equivalents(self):
        for t in ("accuracy", "exact accuracy", "exact accuracy (%)", "accuracy (%)", "solving accuracy (%)",
                  "Pass@1 accuracy (%, rel. tol. 5%)", "accuracy within 5% tolerance (%)",
                  "modeling accuracy (%)"):   # LEAN-LLM-OPT's own name for solving accuracy
            self.assertEqual(S.canon_metric(t), "accuracy_optimal_value", t)

    def test_not_collapsed(self):
        for t in ("code pass rate (%)", "extraction consistency (mean pairwise similarity)", "formulation Pass@1 (%)",
                  "average time (s)", "error rate (%)", "execution rate"):
            self.assertNotEqual(S.canon_metric(t), "accuracy_optimal_value", t)

    def test_non_accuracy_labels_compared_by_words(self):
        self.assertTrue(S.values_equal("metric", "extraction_consistency",
                                       "extraction consistency (mean pairwise similarity)"))
        self.assertFalse(S.values_equal("metric", "extraction_consistency", "code pass rate (%)"))


class TestP3Version(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(M.parse_arxiv("2607.27918v1"), ("2607.27918", "v1"))
        self.assertEqual(S.paper_version({"paper": {"version": "2607.27918v1"}}), "v1")
        self.assertEqual(I.resolve_paper("OptGraph", [("arxiv_version", "2607.27918v1")]),
                         ("arXiv:2607.27918", "arxiv_id(arxiv_version)"))


class TestP4Tolerance(unittest.TestCase):
    def test_compound(self):
        t = S.parse_tolerance("5% relative (1e-3 absolute when ground truth is zero)")
        self.assertEqual((t["type"], t["value"], t["zero_fallback_absolute"]), ("relative", 0.05, 0.001))
        self.assertIn("raw", t)
        self.assertTrue(S.values_equal("tolerance", G["agora-gpt4o-dsv3"]["tolerance"]["value"], t))

    def test_kinds(self):
        self.assertEqual(S.parse_tolerance("abs. error <=0.1")["type"], "absolute")
        self.assertEqual(S.parse_tolerance("rel. err <1e-6")["type"], "relative")
        self.assertEqual(S.parse_tolerance("eps=1e-6")["type"], "unspecified")
        self.assertEqual(S.parse_tolerance("abs 1e-2 / rel 1e-4")["type"], "relative_or_absolute")
        self.assertEqual(S.parse_tolerance("10^-6 relative")["value"], 1e-6)

    def test_unspecified_band(self):
        self.assertEqual(C.tolerance_band({"type": "unspecified", "value": 1e-6}), "strict")
        self.assertIsNone(C.tolerance_band({"type": "unspecified", "value": 0.01}))


@unittest.skipUnless(paper_text("2602.15983v6"), "paper_cache missing")
class TestP5Quotes(unittest.TestCase):
    def test_math_quotes(self):
        self.assertIn(quote_status("Table 7: Cross-benchmark generalization (Acc%, ϵ=10−6, pass@1).", "2602.15983v6"),
                      {"valid_exact", "valid_normalized"})
        self.assertIn(quote_status("We report accuracy, defined as the fraction of problems whose reported objective "
                                   "value is within 0.1 absolute error of the ground-truth optimum.", "2606.27611v1"),
                      {"valid_exact", "valid_normalized"})

    def test_invalid_still_invalid(self):
        self.assertEqual(quote_status("this sentence does not occur in the ReLoop paper anywhere", "2602.15983v6"),
                         "invalid")


class TestP6FreeText(unittest.TestCase):
    def test_extraction(self):
        x = I.extract_frame_from_text([("metric", "Pass@1 accuracy (%, rel. tol. 5%)"), ("setting", "best of 5 runs"),
                                       ("notes", "cleaned IndustryOR subset: 42 validated problems")])
        self.assertEqual(x["tolerance"]["value"]["type"], "relative")
        self.assertEqual(x["sampling_protocol"]["value"]["class"], "P3")
        self.assertEqual((x["n_problems"]["value"], x["problem_set"]["value"]), (42, "cleaned-42"))

    def test_uncertainty_preserved(self):
        x = I.extract_frame_from_text([("notes", "tolerance not stated")])
        self.assertEqual(x["tolerance"], {"value": None, "status": "unknown", "extracted_from": "notes",
                                          "evidence": "tolerance not stated"})
        y = I.extract_frame_from_text([("notes", "likely 1e-6 relative tolerance")])
        self.assertEqual(y["tolerance"]["status"], "weakly_inferred")

    def test_explicit_answer_key_phrasings(self):
        for text, key in [("uses the corrected IndustryOR version from Chen et al. (2025)", "sirl-corrected"),
                          ("Curated IndustryOR (SIRL release)", "sirl-corrected"),
                          ("Curated IndustryOR (NEMO's own curation, 85)", "paper-own-correction:NEMO")]:
            self.assertEqual(I.extract_frame_from_text([("setting", text)])["answer_key"]["value"], key, text)
        self.assertNotIn("answer_key", I.extract_frame_from_text([("setting", "Standard IndustryOR")]))

    def test_no_inference_from_silence(self):
        self.assertEqual(I.extract_frame_from_text([("setting", "Standard IndustryOR"), ("metric", "accuracy (%)")]), {})

    def test_provenance(self):
        self.assertEqual(I.provenance_from_text("re-run by paper", "method baseline", "arXiv:2605.23966")["runner"]["value"],
                         "third_party:arXiv:2605.23966")
        self.assertEqual(I.provenance_from_text("re-run by paper (presumed)", "method baseline", "x")["runner"]["status"],
                         "weakly_inferred")
        self.assertTrue(I.provenance_from_text("cited from SIRL paper (not re-run)", "baseline", "x")["origin"]["value"]
                        .startswith("copied_from"))
        self.assertEqual(I.provenance_from_text("not stated (baseline)", "baseline", "x")["origin"]["status"], "unknown")


class TestGoldV11(unittest.TestCase):
    def test_trival_correction(self):
        for rid in ("trival-deepseekv32", "trival-gpt51", "optitree-by-trival-gpt51", "optitree-by-trival-deepseekv32"):
            g = G[rid]
            self.assertEqual(g["grading_overrides"]["status"], "stated")
            self.assertEqual(g["corrections"][0]["old"], {"value": None, "status": "unknown"})
            self.assertEqual(g["corrections"][0]["gold_version"], "1.1")

if __name__ == "__main__":
    unittest.main()
