"""Pilot gold records for the BRIGHT paper itself (arXiv:2407.12883), extracted from the cached PDFs/HTML in
bright/paper_cache/ (v1, v2, v4). Cells were read by word position from the PDF (Table 2) or from the arXiv HTML
(Tables 3, 6, 38, 39, 41)."""
from records.common import F, rec, stage

P4 = {"id": "arXiv:2407.12883", "version": "v4", "short_name": "BRIGHT", "date": "2025-03-26"}
P2 = dict(P4, version="v2", date="2024-10-22")
P1 = dict(P4, version="v1", date="2024-07-16")

T2_HDR = "| Bio. | Earth. | Econ. | Psy. | Rob. | Stack. | Sus. | Leet. | Pony | AoPS | TheoQ. | TheoT. | Avg."
SCOPE12 = F({"kind": "aggregate", "name": "avg12", "n_datasets": 12, "weighting": "macro"}, "stated",
            "Avg. denotes the average score across 12 datasets.", "Table 2 caption")
NDCG = F("ndcg@10", "stated", "We report nDCG@10 for all datasets", "Table 2 caption")
SHORT = F("short", "strongly_inferred", location="Sec. 3, Table 1; Sec. 5.3",
          inference="Main tables use the passage corpus; the unsplit-page setting is reported separately (Table 6).")
REV = lambda p: F("pre_correction", "strongly_inferred",
                  inference=f"Paper version dated {p['date']}, before the 2026-11-07 label correction; which earlier "
                            "HF upload was used is not stated.")
EXCL = F(True, "strongly_inferred", location="App. B; official run.py",
         inference="The benchmark authors define excluded_ids and their released evaluation code asserts the exclusion.")
CLOSED = F("none", "stated", "retrievers are tasked to find relevant documents ... ⊂ D", "Sec. 3.1")
P1SEL = F(None, "unknown", presumption="PB2", inference="No runs or seeds reported; dense/BM25 retrieval is deterministic.")
NOCONTACT = F("none", "stated", inference="Off-the-shelf retrievers evaluated zero-shot; BRIGHT has no train split.",
              location="Sec. 4.1")
ORIG = F({"type": "original"}, "stated", "Table 2 reports retrieval with the original queries (Sec. 4.1-4.2).", "Sec. 4.2")


def base(**kw):
    d = dict(scope=SCOPE12, document_setting=SHORT, metric=NDCG, excluded_ids_applied=EXCL,
             external_resources=CLOSED, selection_protocol=P1SEL, test_contact=NOCONTACT,
             runner=F("method_authors", "stated", inference="Benchmark authors ran every baseline."),
             origin=F("original", "stated"), query_formulation=ORIG,
             rerank_depth=F(None, "stated"), first_stage=F(None, "stated"), reranker_query=F(None, "stated"),
             adjudication={"status": "ai_verified_pending_human", "confidence": "high", "date": "2026-11-16",
                           "verified_by": "AI reader against cached PDF word positions / arXiv HTML"})
    d.update(kw)
    return d


RECORDS = [
    rec("bright-v4-t2-bm25-avg", P4, "BM25", "BM25", "baseline", "14.5",
        {"table": "Table 2", "row": "BM25", "column": "Avg.",
         "contradicting_tables": ["Table 3 (BM25 / None: 14.3)", "Table 41 (None: 14.3)"]},
        T2_HDR + "\nBM25 | 18.9 | 27.2 | 14.9 | 12.5 | 13.6 | 18.4 | 15.0 | 24.4 | 7.9 | 6.2 | 10.4 | 4.9 | 14.5",
        pipeline=[stage("retriever", "BM25", "gensim LuceneBM25Model k1=0.9 b=0.4 (Table 7, retrievers.py)")],
        dataset_revision=REV(P4),
        notes="Same configuration printed as 14.3 in Table 3 and Table 41 of the same version (v1-era cells).",
        **base()),
    rec("bright-v4-t41-bm25-avg", P4, "BM25", "BM25 (reranking table, reranker=None)", "baseline", "14.3",
        {"table": "Table 41", "row": "None", "column": "Avg.", "supporting_tables": ["Table 3"],
         "contradicting_tables": ["Table 2 (14.5)"]},
        "Reranker | top-k " + T2_HDR + "\nNone | - | 19.2 | 27.1 | 14.9 | 12.5 | 13.5 | 16.5 | 15.2 | 24.4 | 7.9 | 6.2 | 9.8 | 4.8 | 14.3",
        pipeline=[stage("retriever", "BM25", "gensim LuceneBM25Model k1=0.9 b=0.4")],
        dataset_revision=REV(P4),
        notes="Cells identical to v1 Table 2's BM25 row; v4 Table 2 prints 14.5. Stale-table inconsistency inside one version.",
        **base()),
    rec("bright-v4-t2-qwen-avg", P4, "gte-Qwen1.5-7B-instruct", "Qwen", "baseline", "22.5",
        {"table": "Table 2", "row": "Qwen", "column": "Avg.", "contradicting_tables": ["Table 2 caption / Sec. 4.2 text: 24.3 (v2 value)"]},
        T2_HDR + "\nQwen | 30.6 | 36.4 | 17.8 | 24.6 | 13.2 | 22.2 | 14.8 | 25.5 | 9.9 | 14.4 | 27.8 | 32.9 | 22.5",
        pipeline=[stage("retriever", "gte-Qwen1.5-7B-instruct", "gte-Qwen1.5-7B-instruct, max 8192/8192 (Table 7)")],
        dataset_revision=REV(P4),
        notes="Caption and Sec. 4.2 say the best model achieves 24.3; the v4 table's best average is 22.5.",
        **base()),
    rec("bright-v4-t2-qwen-leetcode", P4, "gte-Qwen1.5-7B-instruct", "Qwen", "baseline", "25.5",
        {"table": "Table 2", "row": "Qwen", "column": "Leet."},
        T2_HDR + "\nQwen | 30.6 | 36.4 | 17.8 | 24.6 | 13.2 | 22.2 | 14.8 | 25.5 | 9.9 | 14.4 | 27.8 | 32.9 | 22.5",
        pipeline=[stage("retriever", "gte-Qwen1.5-7B-instruct", "gte-Qwen1.5-7B-instruct")],
        dataset_revision=REV(P4),
        **base(scope=F({"kind": "dataset", "name": "leetcode"}, "stated", location="Table 2 column Leet."))),
    rec("bright-v4-t2-bm25-biology", P4, "BM25", "BM25", "baseline", "18.9",
        {"table": "Table 2", "row": "BM25", "column": "Bio.", "contradicting_tables": ["Table 41 (19.2)"]},
        T2_HDR + "\nBM25 | 18.9 | 27.2 | 14.9 | 12.5 | 13.6 | 18.4 | 15.0 | 24.4 | 7.9 | 6.2 | 10.4 | 4.9 | 14.5",
        pipeline=[stage("retriever", "BM25", "gensim LuceneBM25Model k1=0.9 b=0.4")],
        dataset_revision=REV(P4),
        **base(scope=F({"kind": "dataset", "name": "biology"}, "stated", location="Table 2 column Bio."))),
    rec("bright-v4-t2-sfr-avg", P4, "SFR-Embedding-Mistral", "SFR", "baseline", "18.3",
        {"table": "Table 2", "row": "SFR", "column": "Avg."},
        T2_HDR + "\nSFR | 19.1 | 26.7 | 17.8 | 19.0 | 16.3 | 14.4 | 19.2 | 27.4 | 2.0 | 7.4 | 24.3 | 26.0 | 18.3",
        pipeline=[stage("retriever", "SFR-Embedding-Mistral", "SFR-Embedding-Mistral, max 4096/4096")],
        dataset_revision=REV(P4), **base()),
    rec("bright-v4-t38-bm25-gpt4reason-avg", P4, "BM25", "BM25 with GPT-4 reasoning queries", "variant", "27.0",
        {"table": "Table 38", "row": "BM25", "column": "Avg."},
        T2_HDR + "\nBM25 | 53.6 | 54.1 | 24.3 | 38.7 | 18.9 | 27.7 | 26.3 | 19.3 | 17.6 | 3.9 | 19.2 | 20.8 | 27.0",
        pipeline=[stage("rewriter", "gpt-4-0125-preview", "footnote 7"), stage("retriever", "BM25", "gensim")],
        dataset_revision=REV(P4),
        **base(query_formulation=F({"type": "released_reasoning", "generator": "gpt-4-0125-preview", "prompt": "bright_default"},
                                   "stated", "using reasoning steps generated by GPT-4 as queries", "Table 38 caption; footnote 7"))),
    rec("bright-v4-t38-qwen-gpt4reason-avg", P4, "gte-Qwen1.5-7B-instruct", "Qwen with GPT-4 reasoning queries", "variant", "24.8",
        {"table": "Table 38", "row": "Qwen", "column": "Avg."},
        T2_HDR + "\nQwen | 35.5 | 43.1 | 24.3 | 34.3 | 15.4 | 22.9 | 23.9 | 25.4 | 5.2 | 4.6 | 28.7 | 34.6 | 24.8",
        pipeline=[stage("rewriter", "gpt-4-0125-preview"), stage("retriever", "gte-Qwen1.5-7B-instruct")],
        dataset_revision=REV(P4),
        **base(query_formulation=F({"type": "released_reasoning", "generator": "gpt-4-0125-preview", "prompt": "bright_default"},
                                   "stated", "using reasoning steps generated by GPT-4 as queries", "Table 38 caption"))),
    rec("bright-v4-t3-bm25-gpt4-top100", P4, "GPT-4 listwise reranking", "BM25 → GPT-4, k=100", "variant", "17.0",
        {"table": "Table 3", "row": "BM25 / GPT-4 / 100", "column": "nDCG@10", "supporting_tables": ["Table 41"]},
        "Retriever | Reranker | k | nDCG@10\nBM25 | GPT-4 | 100 | 17.0",
        pipeline=[stage("retriever", "BM25", "gensim"), stage("reranker", "GPT-4", "version not restated for reranking", depth=100,
                                                              query_input="original")],
        dataset_revision=REV(P4),
        notes="Reranking baseline (None) in the same table is 14.3, not Table 2's 14.5.",
        **base(scope=F({"kind": "aggregate", "name": "avg12", "n_datasets": 12, "weighting": "macro"}, "strongly_inferred",
                       inference="Table 41 lists all 12 datasets and an Avg. column that this cell equals."),
               first_stage=F({"model": "BM25", "query_formulation": {"type": "original"}}, "strongly_inferred",
                             inference="Table 3 rows start from Table 2-style retrieval; reasoning-query runs are reported separately."),
               rerank_depth=F(100, "stated", location="Table 3 column k"),
               reranker_query=F("original", "strongly_inferred", location="official rerank.py",
                                inference="rerank.py passes examples[qid]['query'] (original query) to the reranker."))),
    rec("bright-v4-t3-google-gpt4-top100", P4, "GPT-4 listwise reranking", "Google → GPT-4, k=100", "variant", "22.6",
        {"table": "Table 3", "row": "Google / GPT-4 / 100", "column": "nDCG@10", "supporting_tables": ["Table 42"]},
        "Retriever | Reranker | k | nDCG@10\nGoogle | GPT-4 | 100 | 22.6",
        pipeline=[stage("retriever", "Google text-embedding-preview-0409"), stage("reranker", "GPT-4", depth=100, query_input="original")],
        dataset_revision=REV(P4),
        **base(scope=F({"kind": "aggregate", "name": "avg12", "n_datasets": 12, "weighting": "macro"}, "strongly_inferred",
                       inference="Table 42 has the 12 datasets and an Avg. column."),
               first_stage=F({"model": "Google text-embedding-preview-0409", "query_formulation": {"type": "original"}}, "strongly_inferred",
                             inference="As above."),
               rerank_depth=F(100, "stated", location="Table 3 column k"),
               reranker_query=F("original", "strongly_inferred", location="official rerank.py"))),
    rec("bright-v4-t6-qwen-long", P4, "gte-Qwen1.5-7B-instruct", "Qwen (long documents)", "baseline", "27.8",
        {"table": "Table 6", "row": "Qwen", "column": "(avg recall@1)", "supporting_tables": ["Table 39"]},
        "BM25 | BGE | Inst-L | SBERT | E5 | SFR | Inst-XL | GritLM | Qwen | Cohere | OpenAI | Voyage | Google\n"
        "11.4 | 14.8 | 18.2 | 17.4 | 25.5 | 26.0 | 17.8 | 26.0 | 27.8 | 18.4 | 21.9 | 24.6 | 22.4",
        pipeline=[stage("retriever", "gte-Qwen1.5-7B-instruct")],
        dataset_revision=REV(P4),
        **base(scope=F({"kind": "aggregate", "name": "avg_long8", "n_datasets": 8, "weighting": "macro"}, "stated",
                       "average recall@1 score of StackExchange and Pony datasets", "Table 6 caption; Sec. 5.3 'average scores for 8 datasets'"),
               document_setting=F("long", "stated", "retrievers retrieve from unsplit web pages", "Table 6 caption"),
               metric=F("recall@1", "stated", "reported as the average recall@1", "Table 6 caption"))),
    rec("bright-v4-t6-openai-long", P4, "text-embedding-3-large", "OpenAI (long documents)", "baseline", "21.9",
        {"table": "Table 6", "row": "OpenAI", "column": "(avg recall@1)", "contradicting_tables": ["Table 39 Avg. (21.3)"]},
        "... | Cohere | OpenAI | Voyage | ...\n... | 18.4 | 21.9 | 24.6 | ...  ||  Table 39: OpenAI | 32.1 | 31.4 | 23.8 | 34.2 | 11.9 | 10.7 | 26.3 | 0.0 | 21.3",
        pipeline=[stage("retriever", "text-embedding-3-large")],
        dataset_revision=REV(P4),
        notes="Table 6 21.9 vs Table 39 average 21.3 (Table 39's cells average to 21.3). Inst-L (18.2 vs 18.1) and Voyage (24.6 vs 24.5) also differ.",
        score=F([21.9, 21.3], "conflicting", location="Table 6 vs Table 39"),
        **base(scope=F({"kind": "aggregate", "name": "avg_long8", "n_datasets": 8, "weighting": "macro"}, "stated", location="Table 6 caption"),
               document_setting=F("long", "stated", location="Table 6 caption"),
               metric=F("recall@1", "stated", location="Table 6 caption"))),
    rec("bright-v1-t2-qwen-avg", P1, "gte-Qwen1.5-7B-instruct", "Qwen", "baseline", "22.1",
        {"table": "Table 2", "row": "Qwen [31]", "column": "Avg."},
        T2_HDR + "\nQwen [31] | 30.9 | 36.2 | 17.7 | 24.6 | 13.5 | 19.9 | 14.9 | 25.5 | 9.8 | 14.4 | 27.0 | 30.8 | 22.1",
        pipeline=[stage("retriever", "gte-Qwen1.5-7B-instruct")],
        dataset_revision=REV(P1),
        notes="v1 value; v2 prints 24.3 and v4 22.5 for the same row. The HF dataset card still quotes 22.1.",
        **base()),
    rec("bright-v2-t2-qwen-avg", P2, "gte-Qwen1.5-7B-instruct", "Qwen", "baseline", "24.3",
        {"table": "Table 2", "row": "Qwen", "column": "Avg."},
        "(v2 PDF word extraction; row partly misaligned) Qwen | 30.9 | 36.2 | 17.7 | 24.6 | 13.5 | 19.9 | 14.9 | 25.5 | 14.4 | 27.8 | 32.9 | 32.9 | 24.3",
        pipeline=[stage("retriever", "gte-Qwen1.5-7B-instruct")],
        dataset_revision=REV(P2),
        notes="Avg. cell 24.3 read from the v2 PDF. The per-dataset cells in this row could not be aligned reliably "
              "(one value appears missing); only the Avg. cell is used.",
        **base()),
]
