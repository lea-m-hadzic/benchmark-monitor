"""Standard-library readers for agent output files: CSV, XLSX (all sheets), DOCX and Markdown.

Tables come back as {sheet_name: [row_dict, ...]} with the original header strings and a
``__row__`` key (1-based spreadsheet row number, header = row 1) so every converted record can be
traced to a cell. Documents come back as a flat list of items:
    {"type": "heading", "level": n, "text": ...}
    {"type": "para", "text": ...}
    {"type": "list_item", "ordered": bool, "number": int|None, "text": ...}
    {"type": "table", "header": [...], "rows": [[...], ...]}
"""
from __future__ import annotations

import csv
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
      "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


# ------------------------------------------------------------------ tables

def _rows_from_matrix(matrix):
    matrix = [r for r in matrix if any(str(c).strip() for c in r)]
    if not matrix:
        return []
    header = [str(h).strip() for h in matrix[0]]
    out = []
    for i, r in enumerate(matrix[1:], start=2):
        d = {header[j] if j < len(header) and header[j] else f"col{j + 1}": (r[j] if j < len(r) else "")
             for j in range(max(len(header), len(r)))}
        d["__row__"] = i
        out.append(d)
    return out


def read_csv(path: Path) -> dict:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return {path.stem: _rows_from_matrix(list(csv.reader(f)))}


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(path: Path) -> dict:
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        targets = {r.get("Id"): r.get("Target") for r in rels.findall("pr:Relationship", NS)}
        out = {}
        for sh in wb.find("m:sheets", NS).findall("m:sheet", NS):
            rid = sh.get(f"{{{NS['r']}}}id")
            target = targets[rid].lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            root = ET.fromstring(z.read(target))
            matrix = []
            for row in root.iter(f"{{{NS['m']}}}row"):
                cells = {}
                for c in row.findall("m:c", NS):
                    t, v = c.get("t"), c.find("m:v", NS)
                    if t == "s" and v is not None:
                        val = shared[int(v.text)]
                    elif t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter(f"{{{NS['m']}}}t"))
                    else:
                        val = v.text if v is not None else ""
                    cells[_col_index(c.get("r"))] = val
                matrix.append([cells.get(j, "") for j in range(max(cells) + 1)] if cells else [])
            out[sh.get("name")] = _rows_from_matrix(matrix)
        return out


REPO = Path(__file__).resolve().parents[2]


def _rel(path: Path) -> str:
    """Path relative to the repository root when inside it, so saved outputs do not depend on the checkout location."""
    try:
        return str(path.resolve().relative_to(REPO))
    except ValueError:
        return str(path)


def read_table_inputs(raw_dir: Path, stem="results") -> tuple[dict, list[str]]:
    """results.xlsx | results.csv | results_<tab>.csv | results/<tab>.csv  ->  ({sheet: rows}, files)."""
    files = []
    for p in [raw_dir / f"{stem}.xlsx", raw_dir / f"{stem}.csv"]:
        if p.exists():
            files.append(p)
    files += sorted(raw_dir.glob(f"{stem}_*.csv"))
    if (raw_dir / stem).is_dir():
        files += sorted((raw_dir / stem).glob("*.csv"))
    sheets = {}
    for f in files:
        part = read_xlsx(f) if f.suffix == ".xlsx" else read_csv(f)
        for k, v in part.items():
            sheets[f"{f.name}:{k}"] = v
    return sheets, [_rel(f) for f in files]


# ------------------------------------------------------------------ documents

def read_docx(path: Path) -> list:
    w = f"{{{NS['w']}}}"
    with zipfile.ZipFile(path) as z:
        body = ET.fromstring(z.read("word/document.xml")).find(f"{w}body")
    items, counters = [], {}
    for el in body:
        if el.tag == f"{w}p":
            text = "".join(t.text or "" for t in el.iter(f"{w}t")).strip()
            if not text:
                continue
            ppr = el.find(f"{w}pPr")
            style = ppr.find(f"{w}pStyle").get(f"{w}val") if ppr is not None and ppr.find(f"{w}pStyle") is not None else ""
            num = ppr.find(f"{w}numPr") if ppr is not None else None
            m = re.match(r"heading\s*(\d)", style, re.I)
            if m or style.lower() == "title":
                items.append({"type": "heading", "level": int(m.group(1)) if m else 0, "text": text})
            elif num is not None or style.lower().startswith("list"):
                nid = num.find(f"{w}numId").get(f"{w}val") if num is not None and num.find(f"{w}numId") is not None else style
                counters[nid] = counters.get(nid, 0) + 1
                items.append({"type": "list_item", "ordered": "bullet" not in style.lower(), "number": counters[nid],
                              "text": text, "list_id": nid})
            else:
                lead = re.match(r"^\s*(\d+)[.)]\s+(.*)", text)
                if lead:
                    items.append({"type": "list_item", "ordered": True, "number": int(lead.group(1)),
                                  "text": lead.group(2), "list_id": "inline"})
                else:
                    items.append({"type": "para", "text": text})
        elif el.tag == f"{w}tbl":
            rows = [["".join(t.text or "" for t in tc.iter(f"{w}t")).strip() for tc in tr.findall(f"{w}tc")]
                    for tr in el.findall(f"{w}tr")]
            if rows:
                items.append({"type": "table", "header": rows[0], "rows": rows[1:]})
    return items


def read_markdown(path: Path) -> list:
    items, lines, i = [], path.read_text(encoding="utf-8").split("\n"), 0
    while i < len(lines):
        ln = lines[i]
        if re.match(r"^\s*\|", ln):
            block = []
            while i < len(lines) and re.match(r"^\s*\|", lines[i]):
                block.append(lines[i])
                i += 1
            # v1.3: split on UNESCAPED pipes only ("\|y\|+1" stays inside its cell)
            rows = [[c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", re.sub(r"^\s*\||(?<!\\)\|\s*$", "", r.strip()))]
                    for r in block]
            rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c) or not c for c in r)]
            if rows:
                items.append({"type": "table", "header": rows[0], "rows": rows[1:]})
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", ln)
        if m:
            items.append({"type": "heading", "level": len(m.group(1)), "text": m.group(2).strip()})
        elif re.match(r"^\s*(\d+)[.)]\s+", ln):
            n, t = re.match(r"^\s*(\d+)[.)]\s+(.*)", ln).groups()
            items.append({"type": "list_item", "ordered": True, "number": int(n), "text": t, "list_id": "md"})
        elif re.match(r"^\s*[-*+]\s+", ln):
            items.append({"type": "list_item", "ordered": False, "number": None,
                          "text": re.sub(r"^\s*[-*+]\s+", "", ln), "list_id": "md-bullet"})
        elif ln.strip():
            items.append({"type": "para", "text": ln.strip()})
        i += 1
    return items


def read_document(path: Path) -> list:
    return read_docx(path) if path.suffix.lower() == ".docx" else read_markdown(path)
