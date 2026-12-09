"""Regression tests for the BRIGHT comparability prototype, on real records from bright/gold.jsonl.

    python3 -m unittest discover -s bright/tests -t bright

Each named case cites the records it uses. The expected verdicts encode schema.md section 3; if a rule changes,
change the expectation here deliberately.
"""
import copy
import itertools
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import comparability_bright as cb  # noqa: E402

RECS = {r["record_id"]: r for r in cb.load(HERE / "gold.jsonl")}


def V(a, b, claim="system", view="strict"):
    return cb.comparable(RECS[a], RECS[b], claim=claim, view=view)


def fields(v):
    return {r["field"] for r in v.reasons}


def blocking(v):
    return {r["field"] for r in v.reasons if r["verdict"] in {cb.UNCERTAIN, cb.NO}}


class Properties(unittest.TestCase):
    def test_gold_loaded(self):
        self.assertEqual(len(RECS), 79)
        self.assertEqual(len({r["paper"]["id"] for r in RECS.values()}), 7)

    def test_symmetric_and_group_invariant(self):
        """comparable is symmetric, and yes/yes_with_inferred iff equal non-null group keys (all claims, views)."""
        recs = list(RECS.values())
        for claim in cb.CLAIMS:
            for view in cb.VIEWS:
                keys = {r["record_id"]: cb.group_key(r, claim, view)[0] for r in recs}
                for a, b in itertools.combinations(recs, 2):
                    v1 = cb.comparable(a, b, claim, view).verdict
                    v2 = cb.comparable(b, a, claim, view).verdict
                    self.assertEqual(v1, v2, (a["record_id"], b["record_id"], claim, view))
                    ka, kb = keys[a["record_id"]], keys[b["record_id"]]
                    same = ka is not None and ka == kb
                    self.assertEqual(v1 in {cb.YES, cb.YES_INF}, same, (a["record_id"], b["record_id"], claim, view, v1))

    def test_monotone_views(self):
        """A presumption only fills silence: a strict 'no' stays 'no', and a strict yes-level verdict is never lost."""
        recs = list(RECS.values())
        for claim in cb.CLAIMS:
            for a, b in itertools.combinations(recs, 2):
                s = cb.comparable(a, b, claim, "strict").verdict
                i = cb.comparable(a, b, claim, "inclusive").verdict
                if s == cb.NO:
                    self.assertEqual(i, cb.NO, (a["record_id"], b["record_id"], claim))
                if s in {cb.YES, cb.YES_INF}:
                    self.assertIn(i, {cb.YES, cb.YES_INF}, (a["record_id"], b["record_id"], claim))

    def test_strict_view_never_yes(self):
        """Finding: no pilot pair is 'yes' in the strict view (selection protocol is never stated)."""
        for a, b in itertools.combinations(RECS.values(), 2):
            self.assertNotEqual(cb.comparable(a, b, "system", "strict").verdict, cb.YES)


class BrightPaperCases(unittest.TestCase):
    def test_same_bm25_two_tables_in_one_version(self):
        # BRIGHT v4 prints BM25 avg as 14.5 (Table 2) and 14.3 (Table 41): same frame, different numbers.
        self.assertEqual(V("bright-v4-t2-bm25-avg", "bright-v4-t41-bm25-avg").verdict, cb.UNCERTAIN)
        v = V("bright-v4-t2-bm25-avg", "bright-v4-t41-bm25-avg", view="inclusive")
        self.assertEqual(v.verdict, cb.YES_INF)
        self.assertEqual(blocking(v), set())
        self.assertEqual(blocking(V("bright-v4-t2-bm25-avg", "bright-v4-t41-bm25-avg")), {"selection_protocol"})

    def test_reasoning_queries_system_vs_retriever_claim(self):
        a, b = "bright-v4-t2-bm25-avg", "bright-v4-t38-bm25-gpt4reason-avg"
        sysv = V(a, b, "system", "inclusive")
        self.assertEqual(sysv.verdict, cb.YES_INF)
        self.assertTrue(any(f.startswith("different_pipelines") for f in sysv.flags))
        ret = V(a, b, "retriever", "inclusive")
        self.assertEqual(ret.verdict, cb.NO)
        self.assertIn("query_formulation", fields(ret))

    def test_two_retrievers_same_queries(self):
        v = V("bright-v4-t2-qwen-avg", "bright-v4-t2-sfr-avg", "retriever", "inclusive")
        self.assertEqual(v.verdict, cb.YES_INF)

    def test_short_vs_long_setting(self):
        v = V("bright-v4-t2-qwen-avg", "bright-v4-t6-qwen-long", view="inclusive")
        self.assertEqual(v.verdict, cb.NO)
        self.assertTrue({"scope", "document_setting", "metric"} <= fields(v))

    def test_dataset_cell_vs_average(self):
        v = V("bright-v4-t2-bm25-biology", "bright-v4-t2-bm25-avg", view="inclusive")
        self.assertEqual(v.verdict, cb.NO)
        self.assertEqual({r["field"] for r in v.reasons if r["verdict"] == cb.NO}, {"scope"})

    def test_conflicting_score_never_ranked(self):
        # Table 6 OpenAI 21.9 vs Table 39 average 21.3.
        v = V("bright-v4-t6-openai-long", "bright-v4-t6-qwen-long", view="inclusive")
        self.assertEqual(v.verdict, cb.UNCERTAIN)
        self.assertIn("score", fields(v))

    def test_paper_versions_same_row(self):
        # Qwen avg 22.1 (v1), 24.3 (v2), 22.5 (v4): same frame under the v0 single-era policy.
        v = V("bright-v1-t2-qwen-avg", "bright-v4-t2-qwen-avg", view="inclusive")
        self.assertEqual(v.verdict, cb.YES_INF)
        self.assertTrue(any(f.startswith("paper_version_drift") for f in v.flags))

    def test_reranker_depth_and_first_stage(self):
        v = V("bright-v4-t3-bm25-gpt4-top100", "bright-v4-t3-google-gpt4-top100", "reranker", "inclusive")
        self.assertEqual(v.verdict, cb.NO)
        self.assertIn("first_stage", fields(v))


class CrossPaperCases(unittest.TestCase):
    def test_copied_bm25_from_other_version(self):
        # Rank1 reprints BRIGHT v2's BM25 (14.8); BRIGHT v4 prints 14.5. A copy is never compared directly.
        v = V("rank1-t1-bm25-avg", "bright-v4-t2-bm25-avg", view="inclusive")
        self.assertEqual(v.verdict, cb.UNCERTAIN)
        self.assertIn("origin", fields(v))

    def test_diver_prints_two_versions_of_one_baseline(self):
        v = V("diver-t3-bm25-gpt4q-avg", "diver-t4-bm25-gpt4q-avg", view="inclusive")
        self.assertEqual(v.verdict, cb.UNCERTAIN)
        self.assertIn("origin", fields(v))

    def test_rank1_rerun_on_different_first_stage(self):
        # Rank1-32B: 29.4 on BM25+GPT-4 queries (Rank1) vs 28.34 on ReasonIR-8B (ReasonRank's rerun).
        v = V("rank1-t1-rank1-32b-avg", "reasonrank-t1-rank1-32b-avg", "reranker", "inclusive")
        self.assertEqual(v.verdict, cb.NO)
        self.assertIn("first_stage", fields(v))

    def test_judgerank_is_not_a_pure_reranker(self):
        v = V("rank1-t1-rank1-32b-avg", "judgerank-t1-70b-avg", "reranker", "inclusive")
        self.assertEqual(v.verdict, cb.NO)
        self.assertTrue(any(r["field"] == "pipeline" and r.get("side") == "b" for r in v.reasons))

    def test_judgerank_vs_rank1_system(self):
        # Same first stage and depth, but Rank1 states test-set early stopping; JudgeRank's tuning is only weakly inferred.
        v = V("rank1-t1-rank1-32b-avg", "judgerank-t1-70b-avg", "system", "inclusive")
        self.assertEqual(v.verdict, cb.UNCERTAIN)
        self.assertIn("test_contact", fields(v))

    def test_trained_on_bright_corpus_vs_zero_shot(self):
        v = V("reasonir-t1-8b-gpt4q-avg", "bright-v4-t38-bm25-gpt4reason-avg", "system", "inclusive")
        self.assertEqual(v.verdict, cb.NO)
        self.assertIn("test_contact", fields(v))

    def test_two_bright_corpus_trained_systems(self):
        # ReasonRank 38.03 vs ReasonIR+QwenRerank 36.9: same test-contact class, but exclusion handling is never stated.
        v = V("reasonrank-t1-32b-avg", "reasonir-t1-8b-qwenrerank-avg", "system", "inclusive")
        self.assertEqual(v.verdict, cb.UNCERTAIN)
        self.assertIn("excluded_ids_applied", fields(v))

    def test_same_source_training_is_uncertain_not_no(self):
        v = V("rader-t1-gteqwen2-7b-original-avg", "rader-t14-qwen25-14b-original-avg", "retriever", "inclusive")
        self.assertEqual(v.verdict, cb.UNCERTAIN)
        self.assertIn("test_contact", blocking(v))

    def test_same_harness_flag(self):
        # Two baselines run by BRIGHT in one table: unrankable in the strict view, but marked as sharing a harness.
        v = V("bright-v4-t2-qwen-avg", "bright-v4-t2-sfr-avg", "retriever", "strict")
        self.assertEqual(v.verdict, cb.UNCERTAIN)
        self.assertIn("same_harness", v.flags)

    def test_soft_contact_vs_presumed_none(self):
        # Rank1 (early-stopped on BRIGHT biology) vs RankLLaMA re-run in the same table: uncertain, not 'no'.
        v = V("rank1-t1-rank1-32b-avg", "rank1-t1-rankllama13b-avg", "reranker", "inclusive")
        self.assertEqual(v.verdict, cb.UNCERTAIN)
        self.assertEqual(blocking(v), {"test_contact", "excluded_ids_applied"})

    def test_rerank_depth_within_paper(self):
        v = V("reasonrank-t1-32b-avg", "reasonrank-t9-32b-top20-avg", "reranker", "inclusive")
        self.assertEqual(v.verdict, cb.NO)
        self.assertIn("rerank_depth", fields(v))

    def test_copied_competitor_reranker(self):
        # ReasonIR and RaDeR reprint Rank1 rows; the copies are not separate observations.
        self.assertEqual(V("reasonir-t1-rank1-32b-avg", "rank1-t1-rank1-32b-avg", view="inclusive").verdict, cb.UNCERTAIN)
        self.assertEqual(V("rader-t6-rank1-7b-avg", "rader-t6-rerank-bm25gpt4-k100-avg", "reranker", "inclusive").verdict,
                         cb.UNCERTAIN)

    def test_unknown_origin_baseline(self):
        v = V("judgerank-t1-bm25-gpt4reason-avg", "bright-v4-t38-bm25-gpt4reason-avg", view="inclusive")
        self.assertEqual(v.verdict, cb.UNCERTAIN)
        self.assertIn("origin", fields(v))

    def test_underspecified_headline(self):
        # DIVER(v3) 46.8: query formulation, first-stage query and test contact unstated.
        v = V("diver-t2-v3-avg", "reasonrank-t10-32b-prime-avg", "reranker", "inclusive")
        self.assertEqual(v.verdict, cb.UNCERTAIN)
        self.assertTrue({"query_formulation", "first_stage"} <= fields(v))


class SyntheticCases(unittest.TestCase):
    """Not real records: perturbations of real ones, to exercise rules no pilot pair reaches yet."""

    def test_label_correction_era(self):
        a = RECS["bright-v4-t2-bm25-avg"]
        b = copy.deepcopy(a)
        b["record_id"] = "synthetic-bm25-rerun-post-correction"
        b["dataset_revision"] = {"value": "hf:c12d4458a136", "status": "stated"}
        v = cb.comparable(a, b, view="inclusive")
        self.assertEqual(v.verdict, cb.NO)
        self.assertIn("dataset_revision", fields(v))

    def test_partial_average(self):
        a = RECS["bright-v4-t2-qwen-avg"]
        b = copy.deepcopy(a)
        b["record_id"] = "synthetic-avg11-no-pony"
        b["scope"] = {"value": {"kind": "aggregate", "name": "other:avg11_no_pony",
                                "members": [d for d in cb.ALL12 if d != "pony"], "weighting": "macro"}, "status": "stated"}
        self.assertEqual(cb.comparable(a, b, view="inclusive").verdict, cb.NO)

    def test_web_search_system(self):
        a = RECS["bright-v4-t38-bm25-gpt4reason-avg"]
        b = copy.deepcopy(a)
        b["record_id"] = "synthetic-web-agent"
        b["external_resources"] = {"value": "web_search", "status": "stated"}
        self.assertEqual(cb.comparable(a, b, view="inclusive").verdict, cb.NO)

    def test_stated_single_run_gives_strict_yes(self):
        a, b = copy.deepcopy(RECS["bright-v4-t2-qwen-avg"]), copy.deepcopy(RECS["bright-v4-t2-sfr-avg"])
        for r in (a, b):
            r["selection_protocol"] = {"value": {"class": "P1"}, "status": "stated"}
            for f in ("dataset_revision", "excluded_ids_applied", "document_setting"):
                r[f] = dict(r[f], status="stated")
        self.assertEqual(cb.comparable(a, b, "retriever", "strict").verdict, cb.YES)


if __name__ == "__main__":
    unittest.main()
