"""Generic adapter: references and predictions are both in contract form (bm_eval.contract.Record).

Identity = paper + method (required) + scope + metric + any declared extension fields, each compared by
punctuation- and case-insensitive text equality. Intended for new benchmarks before a dedicated alias
table / canonicaliser exists, and for tests.
"""
from __future__ import annotations

import re

from ..contract import Record, blank
from ..ids import normalize_paper_id
from ..matching import IdentityField, text_equal


def norm_location(s):
    if blank(s):
        return None
    m = re.search(r"(?:table|tab\.?)\s*([0-9]+|[ivxl]+)\b", str(s).lower())
    return f"table{m.group(1)}" if m else re.sub(r"[^a-z0-9]+", "", str(s).lower())


class GenericAdapter:
    name = "generic"

    def __init__(self, extension_fields=(), aliases=None, method_aliases=None):
        self.extension_fields = tuple(extension_fields)
        self.aliases = aliases
        self.method_aliases = {re.sub(r"[^a-z0-9]+", "", k.lower()): v for k, v in (method_aliases or {}).items()}
        self.fields = [IdentityField("method", self._method_eq, required=True),
                       IdentityField("scope", text_equal), IdentityField("metric", text_equal)] + \
                      [IdentityField(f, text_equal) for f in self.extension_fields]

    def _canon_method(self, m):
        k = re.sub(r"[^a-z0-9]+", "", str(m).lower())
        return self.method_aliases.get(k, k)

    def _method_eq(self, a, b):
        return self._canon_method(a) == self._canon_method(b)

    @staticmethod
    def loc_equal(a, b):
        return norm_location(a) is not None and norm_location(a) == norm_location(b)

    def _view(self, r: Record):
        v = {"id": r.record_id, "paper": normalize_paper_id(r.paper, self.aliases).key,
             "location": r.location, "method": None if blank(r.method) else r.method,
             "scope": None if blank(r.scope) else r.scope, "metric": None if blank(r.metric) else r.metric}
        for f in self.extension_fields:
            x = r.extra.get(f)
            v[f] = None if blank(x) else x
        return v

    pred_identity = _view
    ref_identity = _view

    @staticmethod
    def ref_id(r):
        return r.record_id

    @staticmethod
    def ref_score(r):
        return r.score

    @staticmethod
    def in_scope(r):
        return r.extra.get("in_scope", True) not in (False, "false", "no", "0")
