"""Benchmark adapters: each declares its identity fields and how to read its reference records.

Adapter interface (duck-typed):
    name: str
    fields: list[matching.IdentityField]   identity fields beyond `paper` (method is required)
    extension_fields: tuple[str]           contract extension columns used for duplicate detection
    aliases: dict | None                   title fingerprint -> paper key (fixed with the reference)
    loc_equal(ref_location, pred_location) -> bool
    pred_identity(Record) -> dict          id, paper, location, identity fields. NO score.
    ref_identity(ref) -> dict              same, for a reference record. NO score.
    ref_id(ref) -> str ; ref_score(ref) -> score spec for bm_eval.scores ; in_scope(ref) -> bool
"""
