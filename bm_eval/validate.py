"""Record validation before scoring.

Fixed rules, applied identically to every condition; every rule's count is reported. Validation never
drops a record silently: records are either kept (possibly with issues) or collapsed as an exact duplicate
of an earlier record, and both are counted.

Rules
    V1 missing_required_column   the file lacks a contract column (file-level)
    V2 identity_incomplete       paper or method is blank -> the record can never be matched (not even
                                 `partial`); counted against the condition, never treated as a wildcard
    V3 paper_unresolved          the paper value is not an arXiv id / DOI / OpenReview id / known alias
    V4 unparsed_score            the printed score contains no number (kept: matching ignores the score)
    V5 status_value_mismatch     a frame field has status=unknown with a value, or a stated/inferred status
                                 with a value such as "unknown" / "not stated" -> normalised to unknown and
                                 counted as a format violation (fixes v1.3 L4)
    V6 conflicting_single_value  status=conflicting with fewer than two values
    V7 exact_duplicate           identical in every column (paper key, method, score, scope, metric, location,
                                 all extra columns) -> collapsed
"""
from __future__ import annotations

import copy
from collections import Counter
from dataclasses import dataclass, field

from .contract import REQUIRED, Record, blank
from .ids import normalize_paper_id
from .scores import parse_score

STATUSES = {"stated", "strongly_inferred", "weakly_inferred", "unknown", "conflicting"}


@dataclass
class ValidationReport:
    n_input: int = 0
    n_kept: int = 0
    counts: Counter = field(default_factory=Counter)
    issues: dict = field(default_factory=dict)          # record_id -> [rule, ...]
    collapsed: dict = field(default_factory=dict)       # dropped record_id -> kept record_id
    missing_columns: list = field(default_factory=list)

    def as_dict(self):
        return {"n_input": self.n_input, "n_kept": self.n_kept, "counts": dict(self.counts),
                "missing_columns": self.missing_columns, "collapsed": self.collapsed,
                "records_with_issues": len(self.issues)}


def _frame_check(name, f, issues):
    if not isinstance(f, dict) or "status" not in f:
        return f
    f = dict(f)
    st, v = f.get("status"), f.get("value")
    if st == "unknown" and not blank(v):
        issues.append("status_value_mismatch")
        f["value"] = None
    elif st in {"stated", "strongly_inferred", "weakly_inferred"} and blank(v) and not isinstance(v, (list, dict)):
        issues.append("status_value_mismatch")
        f["status"], f["value"] = "unknown", None
    elif st == "conflicting" and not (isinstance(v, list) and len(v) >= 2):
        issues.append("conflicting_single_value")
    return f


def _dup_key(r: Record, extension_fields):
    pid = normalize_paper_id(r.paper).key or str(r.paper)
    ext = tuple(sorted((k, repr(v)) for k, v in r.extra.items()))   # every extra column, not only extensions
    return (pid, str(r.method).strip().lower(), str(r.score).strip(), str(r.scope).strip().lower(),
            str(r.metric).strip().lower(), str(r.location).strip().lower(), ext)


def validate(records: list[Record], missing_columns=(), extension_fields=(), aliases=None):
    """-> (kept_records, ValidationReport). Input records are not mutated."""
    rep = ValidationReport(n_input=len(records), missing_columns=list(missing_columns))
    for c in missing_columns:
        rep.counts["missing_required_column"] += 1
    kept, seen = [], {}
    for r in records:
        r = copy.deepcopy(r)
        issues = []
        if blank(r.paper) or blank(r.method):
            issues.append("identity_incomplete")
        elif not normalize_paper_id(r.paper, aliases).resolved:
            issues.append("paper_unresolved")
        if parse_score(r.score)[0] is None:
            issues.append("unparsed_score")
        for k, v in list(r.extra.items()):
            r.extra[k] = _frame_check(k, v, issues)
        key = _dup_key(r, extension_fields)
        if key in seen:
            rep.collapsed[r.record_id] = seen[key]
            rep.counts["exact_duplicate"] += 1
            continue
        seen[key] = r.record_id
        for i in issues:
            rep.counts[i] += 1
        if issues:
            rep.issues[r.record_id] = issues
        kept.append(r)
    rep.n_kept = len(kept)
    return kept, rep


__all__ = ["validate", "ValidationReport", "REQUIRED"]
