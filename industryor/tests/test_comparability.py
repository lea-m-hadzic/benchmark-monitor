"""Unit tests for pipeline.comparability on the adjudicated IndustryOR disputes.

Each test names the adjudicated case it encodes. Run from industryor/:
    python3 -m unittest discover -s tests -v
"""
import itertools
import json
import unittest
from pathlib import Path

from pipeline import comparability as C

ROOT = Path(__file__).resolve().parent.parent
GOLD = [json.loads(l) for l in (ROOT / "gold.jsonl").read_text().splitlines() if l.strip()]
R = {r["record_id"]: r for r in GOLD}


def v(a, b, view="strict"):
    return C.comparable(R[a], R[b], view)


def fields(verdict, level=None):
    return {r["field"] for r in verdict.reasons if level is None or r["verdict"] == level}


class TestToleranceBands(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(C.tolerance_band({"type": "relative", "value": 1e-6}), "strict")
        self.assertEqual(C.tolerance_band({"type": "relative", "value": 1e-3}), "moderate")  # ORPilot 0.1%
        self.assertEqual(C.tolerance_band({"type": "relative", "value": 0.05}), "loose")
        self.assertEqual(C.tolerance_band({"type": "absolute", "value": 0.1}), "loose")       # COOPA
        self.assertEqual(C.tolerance_band({"type": "exact", "value": None}), "strict")
        self.assertEqual(C.tolerance_band({"type": "relative_or_absolute", "value": None}), "moderate")
        self.assertIsNone(C.tolerance_band(None))


class TestOptGraph(unittest.TestCase):
    def test_exact_vs_5pct_same_system_is_no(self):
        x = v("optgraph-exact", "optgraph-5pct", "inclusive")
        self.assertEqual(x.verdict, C.NO)
        self.assertIn("tolerance", fields(x, C.NO))

    def test_strict_view_cannot_place_optgraph(self):
        key, why = C.comparability_group(R["optgraph-exact"], "strict")
        self.assertIsNone(key)
        self.assertTrue({"answer_key", "sampling_protocol", "test_contact"} <= {w["field"] for w in why})

    def test_inclusive_tops_main_frame_via_presumptions(self):
        x = v("optgraph-exact", "reloop-reloop-claudeopus46", "inclusive")
        self.assertEqual(x.verdict, C.YES_INF)
        g = C.group_rows(GOLD, "inclusive")["groups"]
        main = [k for k in g if dict(k)["tolerance"] == "strict"]
        self.assertEqual(len(main), 1)
        self.assertEqual(g[main[0]][0][0]["record_id"], "optgraph-exact")


class TestReLoop(unittest.TestCase):
    def test_answer_key_unknown_makes_strict_uncertain(self):
        x = v("reloop-reloop-claudeopus46", "optgraph-exact")
        self.assertEqual(x.verdict, C.UNCERTAIN)
        self.assertIn("answer_key", fields(x))

    def test_unknown_key_is_never_stored_as_inferred(self):
        f = R["reloop-reloop-claudeopus46"]["answer_key"]
        self.assertEqual((f["status"], f["value"]), ("unknown", None))
        self.assertEqual(f["presumption"], "PR1")

    def test_vs_lean_sirl_key(self):
        # strict: ReLoop key unknown, LEAN tolerance unknown -> uncertain
        self.assertEqual(v("reloop-reloop-claudeopus46", "lean-gpt41").verdict, C.UNCERTAIN)
        # inclusive: presumed original vs stated SIRL -> no
        x = v("reloop-reloop-claudeopus46", "lean-gpt41", "inclusive")
        self.assertEqual(x.verdict, C.NO)
        self.assertIn("answer_key", fields(x, C.NO))

    def test_vs_orpilot_style_moderate_tolerance(self):
        orpilot = dict(R["reloop-reloop-claudeopus46"], record_id="orpilot-like",
                       tolerance={"value": {"type": "relative", "value": 1e-3}, "status": "stated"})
        x = C.comparable(R["reloop-reloop-claudeopus46"], orpilot, "inclusive")
        self.assertEqual(x.verdict, C.NO)
        self.assertIn("tolerance", fields(x, C.NO))


class TestLEAN(unittest.TestCase):
    def test_sirl_key_vs_original_is_no(self):
        x = v("lean-gpt41", "nemo-standard", "inclusive")
        self.assertEqual(x.verdict, C.NO)
        self.assertIn("answer_key", fields(x, C.NO))

    def test_never_groupable_without_tolerance(self):
        for view in C.VIEWS:
            key, why = C.comparability_group(R["lean-gpt41"], view)
            self.assertIsNone(key)
            self.assertIn("tolerance", {w["field"] for w in why})

    def test_vs_nemo_curated_uncertain(self):
        x = v("lean-gpt41", "nemo-curated", "inclusive")
        self.assertEqual(x.verdict, C.UNCERTAIN)
        self.assertTrue({"tolerance", "answer_key"} <= fields(x))

    def test_copied_baseline_not_rankable(self):
        x = v("lean-copied-orlm", "lean-gpt41", "inclusive")
        # Copied from Chen et al.; the origin row is not in gold, so its frame cannot be confirmed (rules 3).
        self.assertEqual(x.verdict, C.UNCERTAIN)
        self.assertIn("origin", fields(x, C.UNCERTAIN))
        key, why = C.comparability_group(R["lean-copied-orlm"], "inclusive")
        self.assertIsNone(key)


class TestStepORLM(unittest.TestCase):
    def test_42_vs_100_is_no(self):
        self.assertEqual(v("steporlm-table1", "optgraph-exact", "inclusive").verdict, C.NO)

    def test_conflicting_scores_uncertain(self):
        x = v("steporlm-table1", "steporlm-table2", "inclusive")
        self.assertEqual(x.verdict, C.UNCERTAIN)
        self.assertIn("score", fields(x))

    def test_genprm_is_different_protocol(self):
        x = v("steporlm-table1", "steporlm-genprm", "inclusive")
        self.assertEqual(x.verdict, C.NO)
        self.assertIn("sampling_protocol", fields(x, C.NO))

    def test_agora_baseline_of_steporlm_has_unknown_origin(self):
        key, why = C.comparability_group(R["steporlm-by-agora"], "inclusive")
        self.assertIsNone(key)
        self.assertIn("origin", {w["field"] for w in why})


class TestCOOPA(unittest.TestCase):
    def test_loose_absolute_vs_strict_is_no(self):
        x = v("coopa-gpt52", "optgraph-exact", "inclusive")
        self.assertEqual(x.verdict, C.NO)
        self.assertIn("tolerance", fields(x, C.NO))

    def test_shares_loose_frame_with_optgraph_5pct(self):
        self.assertEqual(v("coopa-gpt52", "optgraph-5pct", "inclusive").verdict, C.YES_INF)
        self.assertEqual(v("coopa-gpt52", "optgraph-5pct", "strict").verdict, C.UNCERTAIN)

    def test_protocol_marked_borderline(self):
        self.assertTrue(R["coopa-gpt52"]["sampling_protocol"]["value"]["borderline"])

    def test_headline_is_76_not_ablation_77(self):
        self.assertEqual(R["coopa-gpt52"]["row_role"], "headline")
        self.assertEqual(R["coopa-gpt52-noiter"]["row_role"], "variant")


class TestAgoraOpt(unittest.TestCase):
    def test_problem_set_conflict_blocks_ranking(self):
        x = v("agora-gpt4o-dsv3", "coopa-gpt52", "inclusive")
        self.assertEqual(x.verdict, C.UNCERTAIN)
        self.assertIn("problem_set", fields(x))

    def test_5pct_vs_strict_is_no_despite_conflict(self):
        self.assertEqual(v("agora-gpt4o-dsv3", "optgraph-exact", "inclusive").verdict, C.NO)

    def test_83_is_a_different_entity_not_headline(self):
        self.assertEqual(R["agora-gpt4o-gemini"]["row_role"], "variant")
        self.assertNotEqual(R["agora-gpt4o-gemini"]["base_model"]["value"],
                            R["agora-gpt4o-dsv3"]["base_model"]["value"])


class TestTriVAL(unittest.TestCase):
    def test_best_of_5_on_99_vs_main_frame_is_no(self):
        x = v("trival-deepseekv32", "optgraph-exact", "inclusive")
        self.assertEqual(x.verdict, C.NO)
        self.assertTrue({"n_problems", "problem_set", "sampling_protocol"} <= fields(x, C.NO))

    def test_rows_within_trival_share_a_harness_but_key_unknown(self):
        x = v("trival-deepseekv32", "optitree-by-trival-gpt51", "inclusive")
        self.assertEqual(x.verdict, C.UNCERTAIN)
        self.assertEqual(fields(x, C.UNCERTAIN), {"answer_key"})
        self.assertIn("same_harness", x.flags)


class TestNEMO(unittest.TestCase):
    def test_original_vs_curated_key_is_no(self):
        x = v("nemo-standard", "nemo-curated", "inclusive")
        self.assertEqual(x.verdict, C.NO)
        self.assertIn("answer_key", fields(x, C.NO))

    def test_grading_overrides_make_it_uncertain_vs_strict_rows(self):
        x = v("nemo-standard", "reloop-reloop-claudeopus46", "inclusive")
        self.assertEqual(x.verdict, C.UNCERTAIN)
        self.assertIn("grading_overrides", fields(x, C.UNCERTAIN))

    def test_extraction_metric_never_comparable(self):
        x = v("nemo-extraction-consistency-mbr", "nemo-standard", "inclusive")
        self.assertEqual(x.verdict, C.NO)
        self.assertIn("metric", fields(x, C.NO))

    def test_65_is_a_backbone_variant(self):
        self.assertEqual(R["nemo-claude45-standard"]["row_role"], "variant")


class TestOptiTree(unittest.TestCase):
    def test_own_vs_trival_rerun_is_no(self):
        # The case study's "54 -> 75.8 rerun drift": different count and protocol, so not the same quantity.
        x = v("optitree-deepseekv3", "optitree-by-trival-gpt51", "inclusive")
        self.assertEqual(x.verdict, C.NO)
        self.assertTrue({"n_problems", "sampling_protocol"} <= fields(x, C.NO))

    def test_own_vs_optgraph_rerun_same_inclusive_frame(self):
        self.assertEqual(v("optitree-deepseekv3", "optitree-by-optgraph-exact", "inclusive").verdict, C.YES_INF)

    def test_strict_view_uncertain(self):
        self.assertEqual(v("optitree-deepseekv3", "optgraph-exact", "strict").verdict, C.UNCERTAIN)


class TestProperties(unittest.TestCase):
    def test_symmetric_and_group_equivalence(self):
        for view in C.VIEWS:
            for a, b in itertools.combinations(GOLD, 2):
                x, y = C.comparable(a, b, view), C.comparable(b, a, view)
                self.assertEqual(x.verdict, y.verdict, (a["record_id"], b["record_id"]))
                ga, _ = C.comparability_group(a, view)
                gb, _ = C.comparability_group(b, view)
                same = ga is not None and ga == gb
                self.assertEqual(x.verdict in (C.YES, C.YES_INF), same, (view, a["record_id"], b["record_id"]))

    def test_self_is_same_observation(self):
        self.assertEqual(v("optgraph-exact", "optgraph-exact").verdict, C.NO)

    def test_inclusive_never_stricter_than_strict(self):
        for a, b in itertools.combinations(GOLD, 2):
            s, i = C.comparable(a, b, "strict").verdict, C.comparable(a, b, "inclusive").verdict
            if s == C.NO:
                self.assertEqual(i, C.NO, (a["record_id"], b["record_id"]))
            if s in (C.YES, C.YES_INF):
                self.assertIn(i, (C.YES, C.YES_INF))

    def test_strict_view_has_no_groups_today(self):
        # Adjudication headline finding: nothing in the adjudicated set is fully specified.
        self.assertEqual(C.group_rows(GOLD, "strict")["groups"], {})

    def test_inclusive_groups_match_adjudication(self):
        g = C.group_rows(GOLD, "inclusive")["groups"]
        tops = sorted((dict(k)["tolerance"], rows[0][0]["record_id"]) for k, rows in g.items())
        self.assertEqual(tops, [("loose", "optgraph-5pct"), ("strict", "optgraph-exact")])


if __name__ == "__main__":
    unittest.main()
