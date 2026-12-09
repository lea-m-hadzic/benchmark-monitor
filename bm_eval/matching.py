"""Identity-first record matching.

THE SCORE IS NEVER USED TO DECIDE A MATCH. Structurally: the matcher receives only *identity views*
(plain dicts produced by an adapter's `pred_identity` / `ref_identity`), and `match()` refuses any view
that contains a score-like key. bm_eval.scores is not imported here.

Per prediction p and reference r in the same paper, each declared identity field is compared:
    ref_unknown  the reference itself does not know the field     -> compatible, not counted
    wildcard     the prediction leaves the field blank             -> compatible, makes the match `partial`
    agree        both given and equal under the field's rule        -> compatible
    disagree     both given and different                           -> r is not a candidate
Required identity fields (paper, method) can never be wildcards: a prediction without them is
`unmatched` with reason identity_incomplete. This is what keeps `partial` from rewarding missing
identity information:
    * a blank field only helps if the reference paper has exactly one record that fits; if the blank
      field is the one that would tell candidates apart, the prediction is `ambiguous`, which is not a match;
    * exact and partial are always reported separately;
    * when two predictions claim the same reference, the one that gave more identity wins.

Tie-breaks among several candidates (identity only, in order): (1) candidates on which more given fields
positively agree; (2) location (table) agreement. If more than one candidate remains -> `ambiguous`
(sent to review, never forced).

One-to-one assignment: if several predictions claim the same reference, the winner is chosen by
(exact before partial, more agreeing fields, location agreement, input order) and the others become
`duplicate`. Scores play no part; duplicates whose scores differ from the winner are reported separately
by bm_eval.metrics.

Classes: exact | partial | ambiguous | duplicate | unmatched  (+ unmatched_reference on the reference side)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

AGREE, DISAGREE = "agree", "disagree"
FORBIDDEN_KEYS = {"score", "score_value", "printed_score", "score_printed", "value"}
MATCHED = ("exact", "partial")


@dataclass
class IdentityField:
    name: str
    compare: Callable[[object, object], bool]     # (ref_value, pred_value) -> equal?  both non-blank
    required: bool = False


def _blank(v):
    return v is None or (isinstance(v, str) and v.strip() == "") or v == () or v == []


@dataclass
class MatchResult:
    pred_id: str
    cls: str
    ref_id: str | None = None
    candidates: list = field(default_factory=list)
    wildcards: list = field(default_factory=list)       # identity fields the prediction left blank (ref knew)
    agreed: list = field(default_factory=list)
    tie_break: str | None = None
    reason: str = ""
    duplicate_of: str | None = None

    def as_dict(self):
        return {k: v for k, v in self.__dict__.items()}


def _check_views(views, side):
    for v in views:
        bad = FORBIDDEN_KEYS & set(v)
        if bad:
            raise ValueError(f"{side} identity view {v.get('id')} contains score-like keys {sorted(bad)}; "
                             "the matcher must never see scores")


def _compare(fields, rv, pv):
    """-> None if disagree, else (wildcards, agreed)."""
    wild, agreed = [], []
    for f in fields:
        a, b = rv.get(f.name), pv.get(f.name)
        if _blank(a):
            continue
        if _blank(b):
            if f.required:
                return None
            wild.append(f.name)
            continue
        if not f.compare(a, b):
            return None
        agreed.append(f.name)
    return wild, agreed


def classify(pv: dict, refs_by_paper: dict, fields: list[IdentityField], loc_equal=None) -> MatchResult:
    pid = pv["id"]
    missing = [f.name for f in fields if f.required and _blank(pv.get(f.name))]
    if _blank(pv.get("paper")) or missing:
        return MatchResult(pid, "unmatched", reason="identity_incomplete: missing " +
                           ", ".join((["paper"] if _blank(pv.get("paper")) else []) + missing))
    pool = refs_by_paper.get(pv["paper"], [])
    if not pool:
        return MatchResult(pid, "unmatched", reason="paper_not_in_reference")
    cands = []
    for rv in pool:
        c = _compare(fields, rv, pv)
        if c is not None:
            cands.append((rv, c[0], c[1]))
    if not cands:
        return MatchResult(pid, "unmatched", reason="no_reference_record_with_this_identity")
    tie = None
    if len(cands) > 1:
        best = max(len(c[2]) for c in cands)
        narrowed = [c for c in cands if len(c[2]) == best]
        if len(narrowed) < len(cands):
            tie = "identity_strength"
        cands_after = narrowed
        if len(cands_after) > 1 and loc_equal and not _blank(pv.get("location")):
            by_loc = [c for c in cands_after if loc_equal(c[0].get("location"), pv.get("location"))]
            if 0 < len(by_loc) < len(cands_after):
                cands_after, tie = by_loc, (tie + "+location" if tie else "location")
        if len(cands_after) > 1:
            return MatchResult(pid, "ambiguous", candidates=[c[0]["id"] for c in cands_after],
                               reason="several reference records fit the given identity")
        cands_all = [c[0]["id"] for c in cands]
        cands = cands_after
    else:
        cands_all = [cands[0][0]["id"]]
    rv, wild, agreed = cands[0]
    return MatchResult(pid, "partial" if wild else "exact", ref_id=rv["id"], candidates=cands_all,
                       wildcards=wild, agreed=agreed, tie_break=tie,
                       reason=("blank identity fields: " + ", ".join(wild)) if wild else "all known identity fields agree")


def match(pred_views: list[dict], ref_views: list[dict], fields: list[IdentityField], loc_equal=None):
    """pred_views / ref_views: dicts with 'id', 'paper' (normalised key), the identity field names, and
    optional 'location'. Returns (results in input order, unmatched_reference_ids)."""
    _check_views(pred_views, "prediction")
    _check_views(ref_views, "reference")
    by_paper = {}
    for rv in ref_views:
        by_paper.setdefault(rv["paper"], []).append(rv)
    res = [classify(pv, by_paper, fields, loc_equal) for pv in pred_views]
    loc_ok = {}
    ref_by_id = {r["id"]: r for r in ref_views}
    for i, r in enumerate(res):
        if r.cls in MATCHED:
            loc_ok[i] = bool(loc_equal and not _blank(pred_views[i].get("location")) and
                             loc_equal(ref_by_id[r.ref_id].get("location"), pred_views[i].get("location")))
    order = sorted((i for i, r in enumerate(res) if r.cls in MATCHED),
                   key=lambda i: (res[i].cls != "exact", -len(res[i].agreed), not loc_ok[i], i))
    owner = {}
    for i in order:
        r = res[i]
        if r.ref_id in owner:
            r.duplicate_of = res[owner[r.ref_id]].pred_id
            r.reason = f"reference {r.ref_id} already matched by {r.duplicate_of} ({r.cls} match)"
            r.cls = "duplicate"
        else:
            owner[r.ref_id] = i
    unmatched_refs = [rv["id"] for rv in ref_views if rv["id"] not in owner]
    return res, unmatched_refs


def text_equal(a, b) -> bool:
    import re
    n = lambda s: re.sub(r"[^a-z0-9]+", "", str(s).lower())
    return n(a) == n(b)
