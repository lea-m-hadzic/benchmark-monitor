"""ReasonRank (Liu et al.), arXiv:2508.07050 v3. Raw draft: raw_extracts/reasonrank.json."""
from records.common import F, stage
from records.from_extract import GPT4REL, carry, convert, raw_records
from records.shared import NOT_RERANKED, CLOSED_STATED, first_stage

P = {"id": "arXiv:2508.07050", "version": "v3", "short_name": "ReasonRank", "date": "2026-04-22"}
R = raw_records("reasonrank")

QF = F(GPT4REL, "strongly_inferred", location="Table 10 caption; Sec. 5.1",
       inference="'use GPT4-rewritten queries for retrieval'; that these are BRIGHT's released gpt4_reason queries is inferred.")
FS_RIR = first_stage("ReasonIR-8B", GPT4REL, "stated", quote="Both retrievers ... use GPT4-rewritten queries for retrieval",
                     location="Table 10 caption; Table 1")
FS_RADER = first_stage("RaDeR + BM25 (hybrid), RaDeR-provided", GPT4REL, "stated",
                       quote="Both retrievers “ReasonIR (8B)” and “RaDeR + BM25 (Hybrid)” use GPT4-rewritten queries for retrieval",
                       location="Table 10 caption")
RQ = F("original", "stated", "use the original test query for passage reranking", "Sec. 5.1")
TC = lambda r: carry(r, "training_data_contact", "synthetic_from_bright_corpus", "stated",
                     inference="Positives/negatives mined from BRIGHT's LeetCode corpus and BRIGHT's STEM problem-solution "
                               "corpus; StackExchange training queries from the same six sites; no decontamination reported.")
RANK1_TC = F("tuned_on_test", "strongly_inferred",
             inference="Released Rank1 checkpoints were early-stopped on BRIGHT biology (Rank1 paper, App. A); the contact travels with the model.")
ME = F("method_authors", "stated")
RR = lambda name, depth=100: [stage("rewriter", "gpt-4-0125-preview"), stage("retriever", "ReasonIR-8B"),
                              stage("reranker", name, depth=depth, query_input="original")]
RRADER = lambda name: [stage("rewriter", "gpt-4-0125-preview"), stage("retriever", "RaDeR-gte-Qwen2-7B"),
                       stage("retriever", "BM25"), stage("fusion", "hybrid"),
                       stage("reranker", name, depth=100, query_input="original")]


def rr(i, rid, role, stages, fs, depth, tc, runner, **kw):
    return convert(R[i], rid, P, role, stages, query_formulation=QF, first_stage=fs,
                   rerank_depth=carry(R[i], "rerank_depth", depth, "stated"), reranker_query=RQ,
                   external_resources=CLOSED_STATED, test_contact=tc, runner=runner,
                   origin=kw.pop("origin", F("original", "stated")), **kw)


RECORDS = [
    rr(0, "reasonrank-t1-32b-avg", "headline", RR("ReasonRank-32B"), FS_RIR, 100, TC(R[0]), ME),
    rr(1, "reasonrank-t1-7b-avg", "variant", RR("ReasonRank-7B"), FS_RIR, 100, TC(R[1]), ME),
    rr(2, "reasonrank-t1-32b-biology", "headline", RR("ReasonRank-32B"), FS_RIR, 100, TC(R[2]), ME),
    rr(3, "reasonrank-t1-32b-leetcode", "headline", RR("ReasonRank-32B"), FS_RIR, 100, TC(R[3]), ME),
    convert(R[4], "reasonrank-t1-reasonir-firststage-avg", P, "baseline",
            [stage("rewriter", "gpt-4-0125-preview"), stage("retriever", "ReasonIR-8B")],
            query_formulation=QF, external_resources=CLOSED_STATED,
            test_contact=F("synthetic_from_bright_corpus", "strongly_inferred",
                           inference="ReasonIR-8B's training data is seeded with BRIGHT documents (ReasonIR paper Sec. 4.3)."),
            runner=F(None, "unknown"),
            origin=carry(R[4], "origin", None, "unknown"), **NOT_RERANKED),
    rr(5, "reasonrank-t1-rankk-32b-avg", "baseline", RR("Rank-K-32B"), FS_RIR, 100,
       F(None, "unknown", inference="Rank-K training data not restated."), F("third_party:ReasonRank", "stated")),
    rr(6, "reasonrank-t1-rank1-32b-avg", "baseline", RR("Rank1-32B"), FS_RIR, 100, RANK1_TC,
       F("third_party:ReasonRank", "stated"), method_paper={"id": "arXiv:2502.18418", "name": "Rank1"}),
    rr(7, "reasonrank-t9-32b-top20-avg", "variant", RR("ReasonRank-32B", 20), FS_RIR, 20, TC(R[7]), ME),
    convert(R[8], "reasonrank-t10-rader-bm25-hybrid-avg", P, "baseline",
            [stage("rewriter", "gpt-4-0125-preview"), stage("retriever", "RaDeR-gte-Qwen2-7B"), stage("retriever", "BM25"),
             stage("fusion", "hybrid")],
            query_formulation=QF, external_resources=CLOSED_STATED,
            test_contact=F("same_source_training", "strongly_inferred",
                           inference="RaDeR trains on MATH/ProofWiki, sources of BRIGHT's theorem corpora (RaDeR paper)."),
            runner=F(None, "unknown"), origin=carry(R[8], "origin", "copied_untraced", "strongly_inferred"),
            **NOT_RERANKED),
    rr(9, "reasonrank-t10-32b-on-rader-avg", "variant", RRADER("ReasonRank-32B"), FS_RADER, 100, TC(R[9]), ME),
    rr(10, "reasonrank-t10-32b-prime-avg", "variant", RRADER("ReasonRank-32B (window 10, stride 5)"), FS_RADER, 100,
       TC(R[10]), ME),
]
RECORDS[-1]["notes"] = (RECORDS[-1].get("notes") or "") + (
    " Window/stride and first stage were changed after seeing BRIGHT results (App. C.6; no dev split): also tuned on test."
    " Text and v1/v2 abstracts say 40.6; table prints 40.80; DIVER and the leaderboard print 40.8.")
