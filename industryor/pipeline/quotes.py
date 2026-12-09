"""Paper-text cache and quote validation.

The cache holds arXiv HTML for the adjudicated papers (``paper_cache/<id>v<n>.html``).
It is not committed (see .gitignore); rebuild it with ``python -m pipeline.quotes fetch``.

Quote validity is a *machine* check: a quote is valid if, after normalisation, it is a
substring of the paper's text. Normalisation lowercases, unifies unicode punctuation and
collapses whitespace, and drops "..." so an elided quote is checked piece by piece.
"""
from __future__ import annotations

import html
import re
import sys
import time
import unicodedata
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "paper_cache"

PAPERS = [
    "2607.27918v1",  # OptGraph
    "2602.15983v6",  # ReLoop
    "2601.09635v3",  # LEAN-LLM-OPT
    "2601.21372v3",  # NEMO
    "2510.22192v1",  # OptiTree
    "2605.23966v1",  # TriVAL
    "2509.22558v2",  # StepORLM
    "2606.27611v1",  # COOPA
    "2604.25847v1",  # Agora-Opt
]


class _Text(HTMLParser):
    """mode: "both" (v1.0: LaTeX alttext AND rendered MathML text, so math appears twice),
    "rendered" (rendered MathML only), "latex" (alttext only)."""
    SKIP = {"script", "style", "annotation", "annotation-xml"}

    def __init__(self, mode="both"):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0
        self._math = 0
        self.mode = mode

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in {"p", "div", "td", "th", "tr", "li", "h1", "h2", "h3", "h4", "br", "caption", "figcaption"}:
            self.parts.append(" ")
        if tag == "math":
            self._math += 1
            alt = dict(attrs).get("alttext")
            if alt and self.mode in {"both", "latex"}:
                self.parts.append(f" {alt} ")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        elif tag == "math" and self._math:
            self._math -= 1
        elif tag in {"td", "th"}:
            self.parts.append(" ")

    def handle_data(self, data):
        if self._skip or (self._math and self.mode == "latex"):
            return
        self.parts.append(data)


def html_to_text(raw: str, mode: str = "both") -> str:
    p = _Text(mode)
    p.feed(raw)
    return html.unescape("".join(p.parts))


_PUNCT = {
    "‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
    "−": "-", " ": " ", " ": " ", " ": " ", "ϵ": "e", "ε": "e",
}


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    for k, v in _PUNCT.items():
        s = s.replace(k, v)
    s = s.lower()
    s = re.sub(r"\s+", " ", s)
    return s.strip()


_text_cache: dict[tuple, str | None] = {}


def paper_text(paper_id_with_version: str, mode: str = "both") -> str | None:
    key = (paper_id_with_version, mode)
    if key not in _text_cache:
        f = CACHE / f"{paper_id_with_version}.html"
        _text_cache[key] = (
            normalize(html_to_text(f.read_text(encoding="utf-8", errors="replace"), mode)) if f.exists() else None
        )
    return _text_cache[key]


_MATHMAP = {"ϵ": "e", "ε": "e", "−": "-", "×": "x", "≤": "<=", "≥": ">=", "⁻": "-", "¹": "1", "²": "2", "³": "3",
            "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9", "⁰": "0"}
MATHY = re.compile(r"[ϵε≤≥×⁻¹²³⁴⁵⁶⁷⁸⁹⁰^_=]|\\[a-z]+|10\s*[−-]\s*\d")


def _aggressive(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    for k, v in _MATHMAP.items():
        s = s.replace(k, v)
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def quote_status(quote: str | None, paper_id_with_version: str) -> str:
    """v1.1 (BUG-P5). Returns one of:
        valid_exact           every piece occurs in the normalised text (in any MathML rendering)
        valid_normalized      occurs after removing all punctuation/whitespace and mapping unicode math
        unverifiable_markup   the quote contains math; every non-math stretch of it occurs, but the math itself
                              cannot be matched through the HTML rendering
        invalid               the text is not in the paper
        missing | unverifiable (no cached text)
    v1.0 returned only valid / invalid and marked math-containing quotes invalid."""
    if not quote:
        return "missing"
    if paper_text(paper_id_with_version) is None:
        return "unverifiable"
    pieces = [normalize(p) for p in re.split(r"\.\.\.|…", quote)]
    pieces = [p.strip(" \"'") for p in pieces if len(p.strip(" \"'")) >= 4]
    if not pieces:
        return "missing"
    texts = [paper_text(paper_id_with_version, m) for m in ("both", "rendered", "latex")]
    if all(any(p in t for t in texts) for p in pieces):
        return "valid_exact"
    agg = [_aggressive(t) for t in texts]
    if all(any(_aggressive(p) in t for t in agg) for p in pieces):
        return "valid_normalized"
    if MATHY.search(quote):
        plain = [x for x in re.split(r"\S*[ϵε≤≥×⁻^_=\\]\S*|\S*\d\S*", quote) if len(_aggressive(x)) >= 12]
        if plain and all(any(_aggressive(x) in t for t in agg) for x in plain):
            return "unverifiable_markup"
    return "invalid"


VALID = {"valid_exact", "valid_normalized"}


def is_valid(status: str) -> bool:
    return status in VALID


def fetch(papers=PAPERS) -> None:
    CACHE.mkdir(exist_ok=True)
    for pid in papers:
        out = CACHE / f"{pid}.html"
        if out.exists():
            continue
        req = urllib.request.Request(f"https://arxiv.org/html/{pid}", headers={"User-Agent": "benchmark-monitor-audit/0.1"})
        out.write_bytes(urllib.request.urlopen(req, timeout=60).read())
        time.sleep(1)


if __name__ == "__main__":
    if sys.argv[1:] == ["fetch"]:
        fetch()
    elif sys.argv[1:2] == ["grep"]:
        pid, pat = sys.argv[2], sys.argv[3]
        t = paper_text(pid) or ""
        for m in re.finditer(re.escape(normalize(pat)), t):
            print("...", t[max(0, m.start() - 150): m.end() + 150], "...\n")
    else:
        print("usage: python -m pipeline.quotes fetch | grep <paper> <text>")
