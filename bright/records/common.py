"""Helpers for writing pilot gold records in schema v0 form."""


def F(value, status, quote=None, location=None, inference=None, presumption=None):
    d = {"value": value, "status": status}
    if quote:
        d["quote"] = quote
    if location:
        d["location"] = location
    if inference:
        d["inference"] = inference
    if presumption:
        d["presumption"] = presumption
    assert status in {"stated", "strongly_inferred", "weakly_inferred", "unknown", "conflicting"}, status
    if status == "unknown":
        assert value is None, (value, status)
    return d


def stage(role, model, model_version=None, depth=None, query_input=None, notes=None):
    assert role in {"rewriter", "retriever", "reranker", "fusion", "agent"}
    s = {"role": role, "model": model}
    for k, v in (("model_version", model_version), ("depth", depth), ("query_input", query_input), ("notes", notes)):
        if v is not None:
            s[k] = v
    return s


def pipeline_class(stages):
    r = [s["role"] for s in stages]
    if "agent" in r:
        return "agentic"
    if "fusion" in r or r.count("reranker") > 1 or r.count("retriever") > 1:
        return "multi"
    pre = "QR+" if "rewriter" in r else ""
    return pre + ("R+RR" if "reranker" in r else "R")


def rec(record_id, paper, method, system_config, row_role, score_printed, source, quoted_row, pipeline,
        notes=None, score=None, base_model=None, **fields):
    out = {
        "record_id": record_id,
        "gold_status": "pilot_pending_human_signoff",
        "paper": paper,
        "reporting_paper": paper["id"],
        "method": method,
        "system_config": system_config,
        "row_role": row_role,
        "score_printed": score_printed,
        "score": score or {"value": float(score_printed), "status": "stated"},
        "source": source,
        "quoted_row": quoted_row,
        "pipeline": {"stages": pipeline},
        "pipeline_class": pipeline_class(pipeline),
    }
    if base_model:
        out["base_model"] = base_model
    for k in ("scope", "document_setting", "metric", "dataset_revision", "excluded_ids_applied", "external_resources",
              "relevance_overrides", "selection_protocol", "test_contact", "query_formulation", "first_stage",
              "rerank_depth", "reranker_query", "runner", "origin", "method_paper", "preprocessing",
              "run_files_released", "adjudication"):
        if k in fields:
            out[k] = fields.pop(k)
    if "relevance_overrides" not in out:
        out["relevance_overrides"] = F(None, "unknown", presumption="PB5")
    out.update(fields)
    if notes:
        out["notes"] = notes
    return out
