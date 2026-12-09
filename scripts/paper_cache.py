"""Retrieve and verify the third-party papers used for quote checks.

Third-party papers are included in this repository only where their license allows redistribution
(CC BY 4.0 or CC BY-NC-SA 4.0; see THIRD_PARTY_NOTICES.md). The rest are downloaded from arXiv with this
script. scripts/paper_cache_manifest.tsv lists every file with its SHA-256 and source, so a download is
accepted only if it is byte-identical to the copy the evidence quotes were checked against.

    python3 scripts/paper_cache.py fetch           # the papers the IndustryOR tests and the monitor need (4 files)
    python3 scripts/paper_cache.py fetch --all     # also the BRIGHT primary sources (only to rebuild BRIGHT pilot labels)
    python3 scripts/paper_cache.py verify          # offline: are the required files present and unchanged?
    python3 scripts/paper_cache.py fetch --dry-run # list what would be downloaded, from where

Requests are spaced 3 s apart. A download whose SHA-256 differs from the manifest is kept as
<name>.fetched and reported, never put in place. Entries with source "manual" (project web pages, a
code snapshot, a PDF text extraction) cannot be re-retrieved identically; their source is recorded in
THIRD_PARTY_NOTICES.md for reference only.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path(__file__).with_name("paper_cache_manifest.tsv")
CACHES = ("industryor/paper_cache", "benchmark_evaluators/industryor/evaluator/papers", "bright/paper_cache")
REQUIRED = CACHES[:2]  # the BRIGHT sources are needed only to rebuild the BRIGHT pilot labels
ARXIV = re.compile(r"^(?:bright_)?(\d{4}\.\d{5})(v\d+)?(\.abs)?\.(pdf|html)$")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def source_for(rel: str) -> str:
    name = rel.rsplit("/", 1)[-1]
    m = ARXIV.match(name)
    if not m:
        return "manual"
    aid, ver, abs_, ext = m.groups()
    if abs_:
        return f"https://arxiv.org/abs/{aid}"
    ver = ver or "v1"
    return f"https://arxiv.org/{'pdf' if ext == 'pdf' else 'html'}/{aid}{ver}"


def read_manifest():
    rows = []
    for line in MANIFEST.read_text().splitlines():
        if line and not line.startswith("#"):
            rel, digest, src = line.split("\t")
            rows.append((rel, digest, src))
    return rows


def write_manifest(files):
    lines = ["# path\tsha256\tsource (manual = not re-retrievable identically; see scripts/paper_cache.py)"]
    for rel in files:
        lines.append(f"{rel}\t{sha256(ROOT / rel)}\t{source_for(rel)}")
    MANIFEST.write_text("\n".join(lines) + "\n")
    print(f"wrote {MANIFEST.relative_to(ROOT)} ({len(files)} files)")


def verify(rows) -> int:
    missing = [r for r, _, _ in rows if not (ROOT / r).is_file()]
    changed = [r for r, d, _ in rows if (ROOT / r).is_file() and sha256(ROOT / r) != d]
    for r in missing:
        print(f"MISSING  {r}")
    for r in changed:
        print(f"CHANGED  {r}")
    print(f"paper cache: {len(rows) - len(missing) - len(changed)}/{len(rows)} files verified")
    return 1 if missing or changed else 0


def fetch(rows, dry_run: bool) -> int:
    todo = [(r, d, s) for r, d, s in rows if not (ROOT / r).is_file()]
    manual = [r for r, _, s in todo if s == "manual"]
    bad = 0
    got = {}  # SHA-256 -> bytes already downloaded (identical copies are fetched once)
    for rel, digest, src in (t for t in todo if t[2] != "manual"):
        print(f"{'would fetch' if dry_run else 'fetching'} {src} -> {rel}")
        if dry_run:
            continue
        data, last = got.get(digest), None
        for attempt, wait in enumerate((0, 10, 30, 60)):
            if data is not None:
                break
            time.sleep(wait or (3 if got or attempt else 0))
            req = urllib.request.Request(src, headers={"User-Agent": "paper-cache-fetch/0.1 (research reproduction)"})
            try:
                body = urllib.request.urlopen(req, timeout=60).read()
            except urllib.error.URLError as e:
                hint = (" (python.org builds on macOS: run 'Install Certificates.command' from the Python folder)"
                        if "CERTIFICATE_VERIFY_FAILED" in str(e) else "")
                print(f"  attempt {attempt + 1}: download failed: {e.reason}{hint}")
                continue
            if hashlib.sha256(body).hexdigest() == digest:
                data = got[digest] = body
            else:
                title = re.search(rb"<title>(.*?)</title>", body, re.S)
                desc = title.group(1).decode(errors="replace").strip()[:80] if title else "no title"
                print(f"  attempt {attempt + 1}: SHA-256 differs from the manifest ({len(body)} bytes, title: {desc!r})")
                last = body
        dest = ROOT / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if data is not None:
            dest.write_bytes(data)
        else:
            if last is not None:
                dest.with_name(dest.name + ".fetched").write_bytes(last)
                print(f"  kept the last response as {rel}.fetched; not put in place")
            bad += 1
    for rel in manual:
        print(f"manual   {rel}: not re-retrievable identically (source in THIRD_PARTY_NOTICES.md)")
    if not todo:
        print("nothing to fetch: every file is present")
    elif not dry_run:
        print("failed: see above" if bad else "done: every downloaded file matches the manifest")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["verify", "fetch", "write-manifest"])
    ap.add_argument("--dry-run", action="store_true", help="with fetch: list what would be downloaded")
    ap.add_argument("--all", action="store_true", help="include the BRIGHT primary sources")
    a = ap.parse_args()
    if a.command == "write-manifest":
        files = sorted(str(p.relative_to(ROOT)) for c in CACHES for p in (ROOT / c).rglob("*")
                       if p.is_file() and p.name != ".DS_Store" and not p.name.endswith(".fetched"))
        write_manifest(files)
        return 0
    rows = [r for r in read_manifest() if a.all or r[0].startswith(REQUIRED)]
    return verify(rows) if a.command == "verify" else fetch(rows, a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
