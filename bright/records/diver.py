"""DIVER (Long et al.), arXiv:2508.07995 v5. Raw draft: raw_extracts/diver.json."""
from records.common import F, stage
from records.from_extract import GPT4REL, ORIGINAL, carry, convert, raw_records
from records.shared import NOT_RERANKED, CLOSED_STATED, first_stage

P = {"id": "arXiv:2508.07995", "version": "v5", "short_name": "DIVER", "date": "2026-04-02"}
R = raw_records("diver")

ME = F("method_authors", "stated")
TC_DIVER = lambda r: carry(r, "training_data_contact", None, "weakly_inferred", presumption=None,
                           inference="DIVER-Retriever is fine-tuned; training data described but decontamination against BRIGHT not stated.")
QEXP = {"type": "iterative", "generator": "QWEN-R1-Distill-14B (DIVER-QExpand)", "prompt": "own"}
EXT_QEXP = F("none", "stated", "DIVER-QExpand performs two rounds of retrieval and expansion, selecting the top-5 documents in each.",
             "Sec. 2.2", "Expansion loop retrieves from the BRIGHT corpus itself; no web search.")
MP = {"id": "arXiv:2508.07995", "name": "DIVER"}


def full(i, rid, role, stages, qf, fs, ext):
    return convert(R[i], rid, P, role, stages, query_formulation=qf, first_stage=fs,
                   rerank_depth=carry(R[i], "rerank_depth", 100, R[i]["rerank_depth"]["status"]),
                   reranker_query=carry(R[i], "reranker_query", None, "unknown"),
                   external_resources=ext, test_contact=TC_DIVER(R[i]) if "v3" not in rid else
                   F(None, "unknown", inference="Headline uses third-party BGE-Reasoner-Embed-0928 + GroupRank; their training data is not described here."),
                   runner=ME, origin=F("original", "stated"), method_paper=MP)


V3 = [stage("retriever", "BGE-Reasoner-Embed-0928"), stage("reranker", "GroupRank (Diver-GroupRank-32B?)", depth=100)]
V12 = lambda rr: [stage("rewriter", "QWEN-R1-Distill-14B (DIVER-QExpand, iterative)"), stage("retriever", "DIVER-Retriever"),
                  stage("retriever", "BM25"), stage("fusion", "hybrid 0.5"), stage("reranker", rr, depth=100)]
FS_V3 = carry(R[0], "first_stage", None, "unknown",
              inference="First stage BGE-Reasoner-Embed-0928 is stated; its query formulation is not, so the first stage is incompletely specified.")
FS_V12 = first_stage("DIVER-Retriever + BM25 hybrid", QEXP, "strongly_inferred")
QF_V3 = carry(R[0], "query_formulation", None, "unknown")
QF_V12 = carry(R[1], "query_formulation", QEXP, "strongly_inferred")

RECORDS = [
    full(0, "diver-t2-v3-avg", "headline", V3, QF_V3, FS_V3, carry(R[0], "external_tools", None, "unknown")),
    full(1, "diver-t2-v2-avg", "variant", V12("DIVER-Rerank (pointwise + listwise)"), QF_V12, FS_V12, EXT_QEXP),
    full(2, "diver-t2-v1-avg", "variant", V12("Qwen-2.5-32B-Instruct pointwise (DIVER-Rerank)"), QF_V12, FS_V12, EXT_QEXP),
    full(3, "diver-t2-v3-biology", "headline", V3, QF_V3, FS_V3, carry(R[3], "external_tools", None, "unknown")),
    full(4, "diver-t2-v3-pony", "headline", V3, QF_V3, FS_V3, carry(R[4], "external_tools", None, "unknown")),
    convert(R[5], "diver-t2-reasonrank-avg", P, "baseline",
            [stage("rewriter", "gpt-4-0125-preview"), stage("retriever", "RaDeR-gte-Qwen2-7B"), stage("retriever", "BM25"),
             stage("fusion", "hybrid"), stage("reranker", "ReasonRank-32B (window 10, stride 5)", depth=100, query_input="original")],
            query_formulation=F(GPT4REL, "strongly_inferred", inference="Matches ReasonRank Table 10 row (2) after rounding."),
            first_stage=first_stage("RaDeR + BM25 (hybrid), RaDeR-provided", GPT4REL, "strongly_inferred"),
            rerank_depth=F(100, "strongly_inferred"), reranker_query=F("original", "strongly_inferred"),
            external_resources=CLOSED_STATED,
            test_contact=F("synthetic_from_bright_corpus", "strongly_inferred", inference="ReasonRank training mines BRIGHT corpora."),
            runner=F("method_authors", "strongly_inferred", inference="ReasonRank authors' leaderboard submission."),
            origin=F("copied_from:BRIGHT leaderboard (= arXiv:2508.07050 Table 10 row 2)", "strongly_inferred",
                     inference="Table 2 is presented as the leaderboard; no per-row source given."),
            method_paper={"id": "arXiv:2508.07050", "name": "ReasonRank"}),
    convert(R[6], "diver-t2-bge-reasoner-avg", P, "baseline",
            [stage("rewriter", "multiple LLM rewrites"), stage("retriever", "BGE-Reasoner-Embed"),
             stage("reranker", "BGE-Reasoner rerankers (ensemble)", depth=100)],
            query_formulation=carry(R[6], "query_formulation", None, "unknown"),
            first_stage=F(None, "unknown"), rerank_depth=carry(R[6], "rerank_depth", None, "unknown"),
            reranker_query=F(None, "unknown"), external_resources=F(None, "unknown"),
            test_contact=F(None, "unknown"), runner=F(None, "unknown"),
            origin=F("copied_untraced", "strongly_inferred", inference="Leaderboard entry; no paper cited for the number.")),
    convert(R[7], "diver-t3-bm25-original-avg", P, "baseline", [stage("retriever", "BM25")],
            query_formulation=F(ORIGINAL, "stated", location="Table 3 block 'original query'"),
            external_resources=CLOSED_STATED, test_contact=F("none", "stated"), runner=F("third_party:BRIGHT", "strongly_inferred"),
            origin=F("copied_untraced", "strongly_inferred", inference="No source marker; cells equal BRIGHT v4 Table 2 (14.5)."),
            excluded_ids_applied=F(True, "strongly_inferred", inference="BRIGHT's own run."), **NOT_RERANKED),
    convert(R[8], "diver-t3-bm25-gpt4q-avg", P, "baseline", [stage("rewriter", "gpt-4-0125-preview"), stage("retriever", "BM25")],
            query_formulation=F(GPT4REL, "stated", location="Table 3 block 'GPT-4 REASON-query'"),
            external_resources=CLOSED_STATED, test_contact=F("none", "stated"), runner=F("third_party:BRIGHT", "strongly_inferred"),
            origin=F("copied_untraced", "strongly_inferred", inference="No source marker; cells equal BRIGHT v4 Table 38 (27.0)."),
            excluded_ids_applied=F(True, "strongly_inferred", inference="BRIGHT's own run."), **NOT_RERANKED),
    convert(R[9], "diver-t4-bm25-gpt4q-avg", P, "baseline", [stage("rewriter", "gpt-4-0125-preview"), stage("retriever", "BM25")],
            query_formulation=F(GPT4REL, "stated", location="Table 4 row 'GPT-4 Reason-query'"),
            external_resources=CLOSED_STATED, test_contact=F("none", "stated"), runner=F(None, "unknown"),
            origin=F("copied_untraced", "strongly_inferred",
                     inference="Cells equal BRIGHT v1/v2 (26.5), while Table 3 of the same paper prints v4's 27.0 for the same setting."),
            excluded_ids_applied=F(True, "weakly_inferred"), **NOT_RERANKED),
    convert(R[10], "diver-t3-retriever-v2-original-avg", P, "variant", [stage("retriever", "DIVER-Retriever (v2)")],
            query_formulation=F(ORIGINAL, "stated"), external_resources=CLOSED_STATED, test_contact=TC_DIVER(R[10]),
            runner=ME, origin=F("original", "stated"), method_paper=MP, **NOT_RERANKED),
    convert(R[11], "diver-t3-retriever-v1-original-avg", P, "variant", [stage("retriever", "DIVER-Retriever (v1)")],
            query_formulation=F(ORIGINAL, "stated"), external_resources=CLOSED_STATED, test_contact=TC_DIVER(R[11]),
            runner=ME, origin=F("original", "stated"), method_paper=MP, **NOT_RERANKED),
    convert(R[12], "diver-t3-retriever-v1-gpt4q-avg", P, "variant",
            [stage("rewriter", "gpt-4-0125-preview"), stage("retriever", "DIVER-Retriever (v1)")],
            query_formulation=F(GPT4REL, "stated"), external_resources=CLOSED_STATED, test_contact=TC_DIVER(R[12]),
            runner=ME, origin=F("original", "stated"), method_paper=MP, **NOT_RERANKED),
    convert(R[13], "diver-t3-retriever-v1-bm25-hybrid-qexpand-avg", P, "variant",
            [stage("rewriter", "QWEN-R1-Distill-14B (DIVER-QExpand, iterative)"), stage("retriever", "DIVER-Retriever (v1)"),
             stage("retriever", "BM25"), stage("fusion", "hybrid 0.5")],
            query_formulation=F(QEXP, "stated"), external_resources=EXT_QEXP, test_contact=TC_DIVER(R[13]),
            runner=ME, origin=F("original", "stated"), method_paper=MP, **NOT_RERANKED),
]
