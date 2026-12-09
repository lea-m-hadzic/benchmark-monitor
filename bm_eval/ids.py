"""Paper identifier normalisation.

normalize_paper_id("https://arxiv.org/abs/2607.27918v2") -> PaperId(kind="arxiv", key="arxiv:2607.27918", version="v2")

The version is returned separately and is never part of the key: two predictions citing v1 and v2 of the
same paper refer to the same paper. Titles are matched only through an explicit alias map supplied by the
caller (built during annotation), never by fuzzy similarity.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_ARXIV_NEW = re.compile(r"(?<![\d.])(\d{4}\.\d{4,5})(v\d+)?(?![\d])")
_ARXIV_OLD = re.compile(r"\b([a-z\-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?\b", re.I)
_DOI = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>]+)", re.I)
_OPENREVIEW = re.compile(r"openreview\.net/(?:forum|pdf)\?id=([A-Za-z0-9_\-]+)", re.I)


@dataclass(frozen=True)
class PaperId:
    kind: str            # arxiv | doi | openreview | alias | unresolved | missing
    key: str | None      # canonical key, comparable across predictions and references
    version: str | None = None
    raw: str | None = None

    @property
    def resolved(self) -> bool:
        return self.kind not in {"unresolved", "missing"}


def title_fingerprint(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(title).lower())


def normalize_paper_id(value, aliases: dict | None = None) -> PaperId:
    """value: str, or dict with 'id' (and optional 'version' / 'short_name'). aliases: fingerprint -> key."""
    version = None
    if isinstance(value, dict):
        version = value.get("version")
        value = value.get("id") or value.get("short_name") or value.get("name")
    if value is None or str(value).strip() == "":
        return PaperId("missing", None, None, None)
    raw = str(value).strip()
    s = raw.replace("arXiv:", "").replace("arxiv:", "")
    m = _OPENREVIEW.search(raw)
    if m:
        return PaperId("openreview", f"openreview:{m.group(1)}", version, raw)
    m = _ARXIV_NEW.search(s)
    if m and not _DOI.search(raw):
        return PaperId("arxiv", f"arxiv:{m.group(1)}", m.group(2) or version, raw)
    m = _DOI.search(raw)
    if m:
        doi = m.group(1).rstrip(".,;)").lower()
        am = re.match(r"10\.48550/arxiv\.(\d{4}\.\d{4,5})", doi)
        if am:   # arXiv DOIs resolve to the arXiv key
            return PaperId("arxiv", f"arxiv:{am.group(1)}", version, raw)
        return PaperId("doi", f"doi:{doi}", version, raw)
    m = _ARXIV_OLD.search(s)
    if m and "/" in m.group(1) and not s.startswith("http"):
        return PaperId("arxiv", f"arxiv:{m.group(1).lower()}", m.group(2) or version, raw)
    fp = title_fingerprint(raw)
    if aliases and fp in aliases:
        return PaperId("alias", aliases[fp], version, raw)
    return PaperId("unresolved", None, version, raw)
