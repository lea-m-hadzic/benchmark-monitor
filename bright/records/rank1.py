"""Rank1 (Weller et al.), arXiv:2502.18418 v2. Raw draft: raw_extracts/rank1.json."""
from records.common import F, stage
from records.from_extract import GPT4REL, ORIGINAL, carry, convert, raw_records
from records.shared import NOT_RERANKED, CLOSED_STATED, bm25_gpt4_stages, copied, first_stage

P = {"id": "arXiv:2502.18418", "version": "v2", "short_name": "Rank1", "date": "2025-08-08"}
R = raw_records("rank1")

FS = first_stage("BM25", GPT4REL, "strongly_inferred",
                 quote="All models rerank from the BM25 on GPT-4o CoT top 100 documents, but are not given the GPT-4o CoT.",
                 location="Table 1 caption",
                 inference="The paper labels the queries 'GPT-4o CoT', but its first-stage row (26.5) equals BRIGHT v1/v2's "
                           "BM25 + gpt-4-0125-preview reasoning row cell for cell; v4 prints 27.0.")
DEPTH = F(100, "stated", "rerank from the BM25 on GPT-4o CoT top 100 documents", "Table 1 caption")
RQ = F("original", "stated", "at inference time, the rerankers are not given the CoT", "Sec. 3.2")
TUNED = F("tuned_on_test", "stated", "We use early stopping based on the Bright Biology and NevIR scores.", "Appendix A",
          inference="Checkpoint selection used BRIGHT biology test scores; training data itself is MS MARCO.")
BASELINE_TC = F(None, "weakly_inferred", presumption="PB4",
                inference="MS MARCO-trained rerankers re-run by Rank1; training data not restated in this paper.")
EXCL = lambda r: carry(r, "excluded_ids_applied", None, "unknown", inference="Runs used mteb; whether mteb's BRIGHT tasks drop excluded_ids is not stated.")


def rk(i, rid, role, reranker, tc, runner, **kw):
    return convert(R[i], rid, P, role, bm25_gpt4_stages(reranker),
                   query_formulation=F(GPT4REL, "strongly_inferred", inference=FS["inference"]),
                   first_stage=FS, rerank_depth=DEPTH, reranker_query=RQ, external_resources=CLOSED_STATED,
                   excluded_ids_applied=EXCL(R[i]), test_contact=tc, runner=runner,
                   origin=F("original", "stated"), method_paper={"id": "arXiv:2502.18418", "name": "Rank1"}, **kw)


ME = F("method_authors", "stated")
RECORDS = [
    rk(0, "rank1-t1-rank1-32b-avg", "headline", "Rank1-32B", TUNED, ME),
    rk(1, "rank1-t1-rank1-7b-avg", "variant", "Rank1-7B", TUNED, ME),
    rk(2, "rank1-t1-rank1-14b-avg", "variant", "Rank1-14B", TUNED, ME),
    rk(3, "rank1-t1-rank1-32b-biology", "headline", "Rank1-32B", TUNED, ME),
    rk(4, "rank1-t1-rank1-32b-leetcode", "headline", "Rank1-32B", TUNED, ME),
    convert(R[5], "rank1-t1-bm25-avg", P, "baseline", [stage("retriever", "BM25")],
            query_formulation=F(ORIGINAL, "strongly_inferred", inference="Same row as BRIGHT Table 2 (original queries)."),
            external_resources=CLOSED_STATED, test_contact=F("none", "stated", location="BRIGHT Table 2"),
            excluded_ids_applied=F(True, "strongly_inferred", inference="Copied from BRIGHT's own run, which applies exclusions."),
            runner=F("third_party:BRIGHT", "stated", "BM25 scores are taken from the official BRIGHT paper.", "Table 1 caption"),
            origin=copied("arXiv:2407.12883v2 Table 2", "strongly_inferred",
                          inference="Caption says 'taken from the official BRIGHT paper'; all 13 cells equal BRIGHT v2 "
                                    "Table 2 (14.8), not v1 (14.3) or v4 (14.5), including v2's suspect AoPS/TheoQ/TheoT "
                                    "cells (6.0/13.0/6.9) that equal the BGE row."),
            **NOT_RERANKED),
    convert(R[6], "rank1-t1-bm25-gpt4cot-avg", P, "baseline",
            [stage("rewriter", "gpt-4-0125-preview"), stage("retriever", "BM25")],
            query_formulation=F(GPT4REL, "strongly_inferred", inference=FS["inference"]),
            external_resources=CLOSED_STATED, test_contact=F("none", "stated", location="BRIGHT Table 37/38"),
            excluded_ids_applied=F(True, "strongly_inferred", inference="Copied from BRIGHT's run."),
            runner=F("third_party:BRIGHT", "stated", "BM25 scores are taken from the official BRIGHT paper.", "Table 1 caption"),
            origin=copied("arXiv:2407.12883v2 Table 38 (= v1 Table 37)", "strongly_inferred",
                          inference="Cells equal BRIGHT v1/v2 GPT-4 reasoning BM25 row (26.5); v4 prints 27.0."),
            **NOT_RERANKED),
    rk(7, "rank1-t1-rankllama13b-avg", "baseline", "RankLLaMA-13B", BASELINE_TC, F("third_party:Rank1", "strongly_inferred")),
    rk(8, "rank1-t1-monot5-3b-avg", "baseline", "MonoT5-3B", BASELINE_TC, F("third_party:Rank1", "strongly_inferred")),
]
