"""ReasonIR (Shao et al.), arXiv:2504.20595 v1. Raw draft: raw_extracts/reasonir.json."""
from records.common import F, stage
from records.from_extract import GPT4REL, ORIGINAL, carry, convert, raw_records
from records.shared import NOT_RERANKED, CLOSED_STATED, first_stage

P = {"id": "arXiv:2504.20595", "version": "v1", "short_name": "ReasonIR", "date": "2025-04-29"}
R = raw_records("reasonir")

QF = F(GPT4REL, "weakly_inferred",
       inference="'GPT4 REASON-QUERY' produced with BRIGHT's prompts (App. A.4: 'developed by BRIGHT ... we reuse them'); "
                 "whether the released gpt4_reason file or a fresh GPT-4 generation was used is not stated.")
TC = lambda r: carry(r, "training_data_contact", "synthetic_from_bright_corpus", "stated",
                     quote="The documents collected by Su et al. (2024) ... we use these documents as the initial knowledge "
                           "pool ... and use the filtered documents as seed documents for hard query generation.",
                     location="Sec. 4.3")
ME = F("method_authors", "stated")
RIR = lambda qf_gen=None: ([stage("rewriter", qf_gen)] if qf_gen else []) + [stage("retriever", "ReasonIR-8B")]


def rir(i, rid, role, stages, qf, **kw):
    d = dict(query_formulation=qf, external_resources=CLOSED_STATED, test_contact=TC(R[i]), runner=ME,
             origin=F("original", "stated"), method_paper={"id": "arXiv:2504.20595", "name": "ReasonIR"})
    d.update(NOT_RERANKED)
    d.update(kw)
    return convert(R[i], rid, P, role, stages, **d)


RECORDS = [
    rir(0, "reasonir-t1-8b-gpt4q-avg", "headline", RIR("GPT-4 (BRIGHT prompt)"), QF),
    rir(1, "reasonir-t1-8b-gpt4q-biology", "headline", RIR("GPT-4 (BRIGHT prompt)"), QF),
    rir(2, "reasonir-t1-8b-gpt4q-leetcode", "headline", RIR("GPT-4 (BRIGHT prompt)"), QF),
    rir(3, "reasonir-t1-8b-original-avg", "headline", RIR(), F(ORIGINAL, "stated", location="Table 1 block 'Evaluate with original query'")),
    rir(4, "reasonir-t1-8b-llama8bq-avg", "variant", RIR("Llama3.1-8B-Instruct"),
        F({"type": "own_rewrite", "generator": "Llama3.1-8B-Instruct", "prompt": "bright_default"}, "stated",
          location="Table 1 block 'Evaluate with Llama3.1-8B-Instruct REASON-query'")),
    rir(5, "reasonir-t1-8b-bm25-hybrid-gpt4q-avg", "variant",
        [stage("rewriter", "GPT-4 (BRIGHT prompt)"), stage("retriever", "ReasonIR-8B"), stage("retriever", "BM25"),
         stage("fusion", "0.5 interpolation")], QF),
    rir(6, "reasonir-t1-8b-qwenrerank-avg", "headline",
        [stage("rewriter", "GPT-4 (BRIGHT prompt)"), stage("retriever", "ReasonIR-8B"),
         stage("reranker", "Qwen2.5-32B-Instruct (QwenRerank)", depth=100, query_input="original"),
         stage("fusion", "0.5*S_reranker + 0.5*S_retriever")], QF,
        first_stage=first_stage("ReasonIR-8B", GPT4REL, "weakly_inferred", inference=QF["inference"]),
        rerank_depth=F(100, "stated", location="Table 1 row label 'top-100'"),
        reranker_query=carry(R[6], "reranker_query", "original", "strongly_inferred"),
        test_contact=carry(R[6], "training_data_contact", "synthetic_from_bright_corpus", "stated",
                           inference="ReasonIR-8B training seeded with BRIGHT documents (Sec. 4.3). Tie-breaking and "
                                     "reranker were also chosen on BRIGHT test (Tables 7-8).")),
    convert(R[7], "reasonir-t1-bm25-original-avg", P, "baseline", [stage("retriever", "BM25")],
            query_formulation=F(ORIGINAL, "stated"), external_resources=CLOSED_STATED, test_contact=F("none", "stated"),
            runner=F(None, "unknown"),
            origin=F("copied_untraced", "strongly_inferred",
                     inference="No attribution; all cells equal BRIGHT v2 Table 2 (14.8)."), **NOT_RERANKED),
    convert(R[8], "reasonir-t1-bm25-gpt4q-avg", P, "baseline", [stage("rewriter", "gpt-4-0125-preview"), stage("retriever", "BM25")],
            query_formulation=F(GPT4REL, "strongly_inferred", inference="Equals BRIGHT v2 Table 38's released-query row."),
            external_resources=CLOSED_STATED, test_contact=F("none", "stated"), runner=F(None, "unknown"),
            origin=F("copied_untraced", "strongly_inferred",
                     inference="Equals BRIGHT v2 Table 38 / Rank1 Table 1 (26.5) except TheoQ/TheoT cells swapped (20.2/18.9)."),
            **NOT_RERANKED),
    convert(R[9], "reasonir-t1-rank1-32b-avg", P, "baseline",
            [stage("rewriter", "gpt-4-0125-preview"), stage("retriever", "BM25"),
             stage("reranker", "Rank1-32B", depth=100, query_input="original")],
            query_formulation=F(GPT4REL, "strongly_inferred"),
            first_stage=first_stage("BM25", GPT4REL, "stated",
                                    quote="rerank the top-100 documents retrieved by BM25 using GPT-4 REASON-QUERY"),
            rerank_depth=F(100, "stated"), reranker_query=carry(R[9], "reranker_query", "original", "strongly_inferred"),
            external_resources=CLOSED_STATED,
            test_contact=F("tuned_on_test", "strongly_inferred", inference="Rank1 checkpoints early-stopped on BRIGHT biology (Rank1 App. A)."),
            runner=F("method_authors", "strongly_inferred", inference="Rank1 authors' run, reprinted."),
            origin=F("copied_from:arXiv:2502.18418 Table 1", "strongly_inferred",
                     inference="'reported scores' (Fig. 1); row identical to Rank1 Table 1."),
            method_paper={"id": "arXiv:2502.18418", "name": "Rank1"}),
    rir(10, "reasonir-t1-gritlm-gpt4q-avg", "baseline", [stage("rewriter", "GPT-4 (BRIGHT prompt)"), stage("retriever", "GritLM-7B")], QF,
        test_contact=F(None, "weakly_inferred", presumption="PB4", inference="Off-the-shelf GritLM-7B."),
        runner=F("third_party:ReasonIR", "strongly_inferred"),
        origin=F("original", "weakly_inferred", inference="No attribution; 23.4 matches no BRIGHT version (v2 24.0, v4 24.5).")),
]
