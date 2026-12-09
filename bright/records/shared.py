"""Shared field values for the follow-up papers."""
from records.common import F, stage
from records.from_extract import GPT4REL, carry

NOT_RERANKED = dict(first_stage=F(None, "stated"), rerank_depth=F(None, "stated"), reranker_query=F(None, "stated"))
CLOSED_STATED = F("none", "strongly_inferred", inference="Retrieval/reranking over the BRIGHT corpus only; no tool, web or external corpus stage described.")
CLOSED_PRESUMED = F(None, "unknown", presumption="PB3", inference="No external stage described, but the pipeline is not fully specified.")

BENCH_AUTHORS = F("third_party:BRIGHT", "stated", inference="Benchmark authors' run, reprinted.")


def qf_gpt4(raw, status="strongly_inferred", inference=None, key="query_formulation"):
    return carry(raw, key, GPT4REL, status, inference=inference)


def first_stage(model, qf, status, inference=None, quote=None, location=None):
    return F({"model": model, "query_formulation": qf}, status, quote, location, inference)


def bm25_gpt4_stages(reranker, depth=100, query_input="original", fusion=False):
    s = [stage("rewriter", "gpt-4-0125-preview", notes="BRIGHT released gpt4_reason queries"),
         stage("retriever", "BM25"),
         stage("reranker", reranker, depth=depth, query_input=query_input)]
    if fusion:
        s.append(stage("fusion", "reranker score + BM25 score", notes="S = 100*Sprob + SBM25"))
    return s


def copied(src, status="stated", inference=None, quote=None, location=None):
    return F(f"copied_from:{src}", status, quote, location, inference)
