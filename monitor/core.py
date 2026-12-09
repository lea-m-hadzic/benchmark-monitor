"""BenchmarkMonitor interactive maintenance core (MVP, IndustryOR only).

Architecture:

    reference dataset   industryor/gold.jsonl. Opened read-only; its SHA-256 is recorded when the
                        operational database is created and checked on every open. Never written.
    operational DB      a separate SQLite file. One append-only table `events` (UPDATE/DELETE are blocked by
                        triggers), hash-chained. Nothing else is stored: the operational records, flags,
                        corrections, history and submission queue are a projection obtained by replaying the
                        events over the reference (`replay`).
    evaluator           comparability groups and rankings are recomputed with the IndustryOR evaluator
                        (industryor/pipeline/comparability.py), imported read-only.

Workflow (spec workflows A, C, D, E; B as a queue only):
    flag -> propose correction (with evidence) -> review: accept | reject | request evidence (-> add evidence)
    -> accepted change applied to the OPERATIONAL record only -> groups/rankings recomputed -> before/after diff
    The reference value and the full revision history are always kept.

Safeguards
    * no silent overwrite: a correction records the value it expects to replace; if the operational value has
      changed since, acceptance is refused (stale correction)
    * evidence required for acceptance: source paper, location and a verbatim quote; the quote is pre-checked
      against the local paper cache (a pre-check only - it does not replace the reviewer's judgement)
    * a proposer cannot accept their own correction
    * actors are free-text labels (no authentication in the MVP); every event records one
    * `seeded_error_injected` exists only for labelled test scenarios and must be enabled explicitly
"""
from __future__ import annotations

import copy
import hashlib
import html
import json
import re
import sqlite3
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[1]
REFERENCE = REPO / "industryor" / "gold.jsonl"
PAPER_CACHE = REPO / "industryor" / "paper_cache"
if str(REPO / "industryor") not in sys.path:
    sys.path.insert(0, str(REPO / "industryor"))
from pipeline import comparability as C  # noqa: E402  (evaluator, read-only)

SCHEMA_VERSION = 1
EDITABLE_FIELDS = set(C.FRAME_FIELDS) | {"metric", "origin", "runner", "base_model", "score"}
STATUSES = {"stated", "strongly_inferred", "weakly_inferred", "unknown", "conflicting"}
EVENT_TYPES = {"db_initialized", "flag_raised", "flag_closed", "correction_proposed", "evidence_requested",
               "evidence_added", "correction_accepted", "correction_rejected", "paper_submitted",
               "submission_triaged", "seeded_error_injected"}


class MonitorError(Exception):
    pass


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_reference(path: Path = REFERENCE) -> list[dict]:
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


# ------------------------------------------------------------------ store

class EventStore:
    """Append-only, hash-chained event log in its own SQLite file."""

    def __init__(self, db_path: Path, reference_path: Path = REFERENCE, create: bool = True):
        self.db_path = Path(db_path)
        self.reference_path = Path(reference_path)
        if self.db_path.resolve() == self.reference_path.resolve():
            raise MonitorError("the operational database must not be the reference file")
        new = not self.db_path.exists()
        if new and not create:
            raise MonitorError(f"no database at {self.db_path}")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.con.execute("PRAGMA journal_mode=DELETE")
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                ts TEXT NOT NULL,
                actor TEXT NOT NULL,
                type TEXT NOT NULL,
                payload TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                hash TEXT NOT NULL UNIQUE);
            CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
                BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
            CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
                BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
        """)
        self.con.commit()
        if new or not self.events():
            self.append("system", "db_initialized", {
                "schema_version": SCHEMA_VERSION,
                "reference_path": str(self.reference_path.relative_to(REPO)) if self.reference_path.is_relative_to(REPO)
                else str(self.reference_path),
                "reference_sha256": sha256_file(self.reference_path)})
        try:
            self.check_reference()
        except MonitorError:
            self.con.close()
            raise

    def close(self):
        self.con.close()

    def check_reference(self):
        init = self.events()[0]
        if init["type"] != "db_initialized":
            raise MonitorError("first event is not db_initialized")
        h = sha256_file(self.reference_path)
        if h != init["payload"]["reference_sha256"]:
            raise MonitorError("reference dataset changed since this database was created "
                               f"({init['payload']['reference_sha256'][:12]} -> {h[:12]}); refusing to replay")

    def append(self, actor: str, etype: str, payload: dict, ts: str | None = None) -> dict:
        if etype not in EVENT_TYPES:
            raise MonitorError(f"unknown event type {etype}")
        if not actor or not str(actor).strip():
            raise MonitorError("every event needs an actor")
        row = self.con.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        prev = row[0] if row else "0" * 64
        ev = {"event_id": uuid.uuid4().hex, "ts": ts or datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "actor": str(actor).strip(), "type": etype, "payload": payload}
        h = hashlib.sha256((prev + _canon(ev)).encode()).hexdigest()
        cur = self.con.execute("INSERT INTO events(event_id, ts, actor, type, payload, prev_hash, hash) "
                               "VALUES (?,?,?,?,?,?,?)",
                               (ev["event_id"], ev["ts"], ev["actor"], etype, _canon(payload), prev, h))
        self.con.commit()
        ev.update(seq=cur.lastrowid, prev_hash=prev, hash=h)
        return ev

    def events(self) -> list[dict]:
        out = []
        for seq, eid, ts, actor, typ, payload, prev, h in self.con.execute(
                "SELECT seq, event_id, ts, actor, type, payload, prev_hash, hash FROM events ORDER BY seq"):
            out.append({"seq": seq, "event_id": eid, "ts": ts, "actor": actor, "type": typ,
                        "payload": json.loads(payload), "prev_hash": prev, "hash": h})
        return out

    def verify_chain(self) -> list[str]:
        problems, prev = [], "0" * 64
        for ev in self.events():
            body = {k: ev[k] for k in ("event_id", "ts", "actor", "type", "payload")}
            if ev["prev_hash"] != prev:
                problems.append(f"seq {ev['seq']}: prev_hash mismatch")
            if hashlib.sha256((prev + _canon(body)).encode()).hexdigest() != ev["hash"]:
                problems.append(f"seq {ev['seq']}: hash mismatch")
            prev = ev["hash"]
        return problems


# ------------------------------------------------------------------ projection

@dataclass
class State:
    reference: dict                      # record_id -> reference record (never modified)
    records: dict                        # record_id -> operational record
    history: dict = field(default_factory=dict)       # record_id -> [revision]
    flags: dict = field(default_factory=dict)
    corrections: dict = field(default_factory=dict)
    submissions: dict = field(default_factory=dict)
    seeded: list = field(default_factory=list)
    last_seq: int = 0


def _get_field(rec, fname):
    if fname == "score":
        return {"value": rec["score"].get("value"), "status": rec["score"].get("status"),
                "printed": rec.get("score_printed")}
    return copy.deepcopy(rec.get(fname))


def _set_field(rec, fname, new):
    if fname == "score":
        rec["score"] = {k: v for k, v in new.items() if k != "printed"}
        if new.get("printed") is not None:
            rec["score_printed"] = new["printed"]
    else:
        rec[fname] = copy.deepcopy(new)


def _apply_change(st: State, rid, fname, new, ev, kind, ref_id):
    rec = st.records[rid]
    old = _get_field(rec, fname)
    _set_field(rec, fname, new)
    rec.setdefault("adjudication", {})
    rec["adjudication"] = dict(rec["adjudication"], operational_status=("seeded_test_error" if kind == "seeded"
                                                                       else "corrected_in_operational_db"))
    st.history.setdefault(rid, []).append({
        "rev": len(st.history.get(rid, [])) + 1, "seq": ev["seq"], "ts": ev["ts"], "actor": ev["actor"],
        "kind": kind, "ref": ref_id, "field": fname, "old": old, "new": copy.deepcopy(new),
        "reference_value": _get_field(st.reference[rid], fname)})


def replay(events: list[dict], reference: list[dict]) -> State:
    ref = {r["record_id"]: r for r in reference}
    st = State(reference=copy.deepcopy(ref), records=copy.deepcopy(ref))
    for ev in events:
        p, t = ev["payload"], ev["type"]
        st.last_seq = ev["seq"]
        if t == "flag_raised":
            st.flags[p["flag_id"]] = dict(p, status="open", raised_by=ev["actor"], seq=ev["seq"], ts=ev["ts"],
                                          corrections=[])
        elif t == "flag_closed":
            st.flags[p["flag_id"]].update(status=p["resolution"], closed_by=ev["actor"], close_note=p.get("note"))
        elif t == "correction_proposed":
            c = dict(p, status="pending", proposed_by=ev["actor"], seq=ev["seq"], ts=ev["ts"],
                     evidence=[p["evidence"]] if p.get("evidence") else [], reviews=[])
            st.corrections[p["correction_id"]] = c
            if p.get("flag_id") in st.flags:
                st.flags[p["flag_id"]]["corrections"].append(p["correction_id"])
        elif t == "evidence_requested":
            c = st.corrections[p["correction_id"]]
            c["status"] = "needs_evidence"
            c["reviews"].append({"decision": "request_evidence", "by": ev["actor"], "note": p.get("note"), "seq": ev["seq"]})
        elif t == "evidence_added":
            c = st.corrections[p["correction_id"]]
            c["evidence"].append(p["evidence"])
            c["status"] = "pending"
        elif t == "correction_accepted":
            c = st.corrections[p["correction_id"]]
            c["status"] = "accepted"
            c["reviews"].append({"decision": "accept", "by": ev["actor"], "note": p.get("rationale"), "seq": ev["seq"],
                                 "quote_precheck": p.get("quote_precheck")})
            _apply_change(st, c["record_id"], c["field"], c["new_value"], ev, "correction", c["correction_id"])
            if c.get("flag_id") in st.flags and st.flags[c["flag_id"]]["status"] == "open":
                st.flags[c["flag_id"]].update(status="resolved_by_correction", closed_by=ev["actor"])
        elif t == "correction_rejected":
            c = st.corrections[p["correction_id"]]
            c["status"] = "rejected"
            c["reviews"].append({"decision": "reject", "by": ev["actor"], "note": p.get("rationale"), "seq": ev["seq"]})
        elif t == "paper_submitted":
            st.submissions[p["submission_id"]] = dict(p, status=p.get("initial_status", "queued"),
                                                      submitted_by=ev["actor"], seq=ev["seq"], ts=ev["ts"])
        elif t == "submission_triaged":
            st.submissions[p["submission_id"]].update(status=p["decision"], triaged_by=ev["actor"],
                                                      triage_note=p.get("note"))
        elif t == "seeded_error_injected":
            st.seeded.append(dict(p, seq=ev["seq"]))
            _apply_change(st, p["record_id"], p["field"], p["new_value"], ev, "seeded", p["scenario"])
    return st


# ------------------------------------------------------------------ evidence pre-check

_cache_text = {}


def cached_paper_text(paper_id: str) -> str | None:
    pid = re.sub(r"^arxiv:", "", str(paper_id), flags=re.I)
    base = re.sub(r"v\d+$", "", pid)
    files = sorted(PAPER_CACHE.glob(f"{base}*.html")) if PAPER_CACHE.exists() else []
    if not files:
        return None
    f = files[-1]
    if f not in _cache_text:
        t = f.read_text(encoding="utf-8", errors="ignore")
        _cache_text[f] = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).lower()
    return _cache_text[f]


def quote_precheck(evidence: dict) -> dict:
    """Automated pre-check: is the quote verbatim in the locally cached paper? Never a substitute for review."""
    q = (evidence or {}).get("quote")
    text = cached_paper_text((evidence or {}).get("paper", ""))
    if not q:
        return {"result": "no_quote"}
    if text is None:
        return {"result": "paper_not_cached"}
    found = re.sub(r"\s+", " ", q.strip().lower()) in text
    return {"result": "quote_found" if found else "quote_not_found"}


def evidence_complete(ev: dict) -> list[str]:
    return [k for k in ("paper", "location", "quote") if not (ev or {}).get(k)]


# ------------------------------------------------------------------ rankings and diffs (evaluator)

def rankings(records: dict, view: str) -> dict:
    g = C.group_rows(list(records.values()), view)
    groups = []
    for key, rows in sorted(g["groups"].items(), key=lambda kv: (-len(kv[1]), C.describe_key(kv[0]))):
        groups.append({"key": _canon([list(x) if isinstance(x, tuple) else x for x in key]),
                       "setting": C.describe_key(key),
                       "rows": [{"id": r["record_id"], "rank": i + 1, "score": r.get("score_printed"),
                                 "inferred": list(inf)} for i, (r, inf) in enumerate(rows)]})
    unplaced = [{"id": r["record_id"], "reasons": sorted({C.describe_reason(x) for x in reasons})}
                for r, reasons in g["ungrouped"]]
    return {"view": view, "groups": groups, "unplaced": unplaced}


def placement(rk: dict) -> dict:
    out = {u["id"]: {"group": None, "setting": None, "rank": None, "group_size": None} for u in rk["unplaced"]}
    for g in rk["groups"]:
        for row in g["rows"]:
            out[row["id"]] = {"group": g["key"], "setting": g["setting"], "rank": row["rank"],
                              "group_size": len(g["rows"])}
    return out


def ranking_diff(before: dict, after: dict, focus: str | None = None) -> dict:
    """Records whose group, rank or group size changed, plus pairwise verdict changes for the focus record."""
    pb, pa = placement(before), placement(after)
    changed = []
    for rid in sorted(set(pb) | set(pa)):
        b, a = pb.get(rid), pa.get(rid)
        if b != a:
            changed.append({"id": rid, "before": b, "after": a,
                            "moved_group": (b or {}).get("group") != (a or {}).get("group")})
    return {"view": after["view"], "changed": changed, "focus": focus}


def pair_changes(before_recs: dict, after_recs: dict, rid: str, view: str) -> list[dict]:
    out = []
    for other in sorted(after_recs):
        if other == rid:
            continue
        vb = C.comparable(before_recs[rid], before_recs[other], view).verdict
        va = C.comparable(after_recs[rid], after_recs[other], view).verdict
        if vb != va:
            out.append({"other": other, "before": vb, "after": va})
    return out


# ------------------------------------------------------------------ service (commands)

def _new_id(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


class Monitor:
    def __init__(self, db_path: Path, reference_path: Path = REFERENCE, allow_seeding: bool = False):
        self.store = EventStore(db_path, reference_path)
        self.reference = load_reference(reference_path)
        self.allow_seeding = allow_seeding
        self._state = None

    def close(self):
        self.store.close()

    @property
    def state(self) -> State:
        evs = self.store.events()
        if self._state is None or self._state.last_seq != evs[-1]["seq"]:
            self._state = replay(evs, self.reference)
        return self._state

    def _rec(self, rid):
        if rid not in self.state.records:
            raise MonitorError(f"unknown record {rid}")
        return self.state.records[rid]

    # A. flag ----------------------------------------------------------------
    def flag(self, actor, record_id, reason, field=None):
        self._rec(record_id)
        if field is not None and field not in EDITABLE_FIELDS:
            raise MonitorError(f"field {field} cannot be flagged")
        if not reason or not reason.strip():
            raise MonitorError("a flag needs a reason")
        fid = _new_id("flag")
        self.store.append(actor, "flag_raised", {"flag_id": fid, "record_id": record_id, "field": field,
                                                 "reason": reason.strip()})
        return fid

    def close_flag(self, actor, flag_id, resolution, note=None):
        f = self.state.flags.get(flag_id)
        if not f or f["status"] != "open":
            raise MonitorError("flag is not open")
        if resolution not in {"dismissed", "resolved_without_change"}:
            raise MonitorError("resolution must be dismissed or resolved_without_change")
        self.store.append(actor, "flag_closed", {"flag_id": flag_id, "resolution": resolution, "note": note})

    # C. corrections ---------------------------------------------------------
    def propose(self, actor, record_id, field, new_value, evidence, rationale, flag_id=None):
        rec = self._rec(record_id)
        if field not in EDITABLE_FIELDS:
            raise MonitorError(f"field {field} is not editable")
        if not isinstance(new_value, dict):
            raise MonitorError("new_value must be a field object")
        if field != "score" and new_value.get("status") not in STATUSES:
            raise MonitorError(f"new_value.status must be one of {sorted(STATUSES)}")
        if new_value.get("status") == "unknown" and new_value.get("value") is not None:
            raise MonitorError("status unknown requires value null")
        if flag_id and flag_id not in self.state.flags:
            raise MonitorError("unknown flag")
        cid = _new_id("corr")
        self.store.append(actor, "correction_proposed", {
            "correction_id": cid, "record_id": record_id, "field": field, "flag_id": flag_id,
            "expected_current": _get_field(rec, field), "new_value": new_value,
            "evidence": evidence or None, "rationale": rationale})
        return cid

    def _pending(self, cid, allowed=("pending",)):
        c = self.state.corrections.get(cid)
        if not c:
            raise MonitorError("unknown correction")
        if c["status"] not in allowed:
            raise MonitorError(f"correction is {c['status']}")
        return c

    def request_evidence(self, reviewer, cid, note):
        c = self._pending(cid)
        if reviewer == c["proposed_by"]:
            raise MonitorError("the proposer cannot review their own correction")
        self.store.append(reviewer, "evidence_requested", {"correction_id": cid, "note": note})

    def add_evidence(self, actor, cid, evidence):
        self._pending(cid, ("needs_evidence", "pending"))
        if evidence_complete(evidence):
            raise MonitorError("evidence needs paper, location and quote: missing " + ", ".join(evidence_complete(evidence)))
        self.store.append(actor, "evidence_added", {"correction_id": cid, "evidence": evidence,
                                                    "quote_precheck": quote_precheck(evidence)})

    def reject(self, reviewer, cid, rationale):
        c = self._pending(cid, ("pending", "needs_evidence"))
        if reviewer == c["proposed_by"]:
            raise MonitorError("the proposer cannot review their own correction")
        if not rationale:
            raise MonitorError("a rejection needs a rationale")
        self.store.append(reviewer, "correction_rejected", {"correction_id": cid, "rationale": rationale})

    def accept(self, reviewer, cid, rationale, views=("strict", "inclusive")):
        """Applies the change to the operational record, recomputes rankings and returns the before/after diff."""
        c = self._pending(cid)
        if reviewer == c["proposed_by"]:
            raise MonitorError("the proposer cannot review their own correction")
        ev = next((e for e in reversed(c["evidence"]) if not evidence_complete(e)), None)
        if ev is None:
            raise MonitorError("no complete evidence (paper, location, quote); request evidence first")
        current = _get_field(self.state.records[c["record_id"]], c["field"])
        if _canon(current) != _canon(c["expected_current"]):
            raise MonitorError("stale correction: the operational value changed after this correction was "
                               "proposed; propose again against the current value")
        before_recs = copy.deepcopy(self.state.records)
        before = {v: rankings(before_recs, v) for v in views}
        pre = quote_precheck(ev)
        self.store.append(reviewer, "correction_accepted", {"correction_id": cid, "rationale": rationale,
                                                            "quote_precheck": pre})
        after_recs = self.state.records
        return {"correction_id": cid, "record_id": c["record_id"], "field": c["field"], "quote_precheck": pre,
                "old": current, "new": c["new_value"],
                "rankings": {v: ranking_diff(before[v], rankings(after_recs, v), c["record_id"]) for v in views},
                "pairs": {v: pair_changes(before_recs, after_recs, c["record_id"], v) for v in views}}

    # B. missing papers (queue only) -----------------------------------------
    def submit_paper(self, actor, paper_id, title, reason, url=None):
        m = re.search(r"(\d{4}\.\d{4,5})", str(paper_id or "") + " " + str(url or ""))
        key = f"arXiv:{m.group(1)}" if m else None
        if not key and not title:
            raise MonitorError("a submission needs an arXiv id or a title")
        in_ref = key and any(r["paper"]["id"] == key for r in self.reference)
        dup = key and next((s for s in self.state.submissions.values() if s.get("paper_key") == key), None)
        sid = _new_id("sub")
        status = "already_in_reference" if in_ref else ("duplicate_submission" if dup else "queued")
        self.store.append(actor, "paper_submitted", {
            "submission_id": sid, "paper_key": key, "title": title, "url": url, "reason": reason,
            "initial_status": status, "duplicate_of": dup["submission_id"] if dup else None,
            "results_status": "unreviewed"})
        return sid, status

    def triage(self, reviewer, sid, decision, note=None):
        s = self.state.submissions.get(sid)
        if not s or s["status"] != "queued":
            raise MonitorError("submission is not queued")
        if decision not in {"accepted_for_annotation", "out_of_scope", "rejected"}:
            raise MonitorError("decision must be accepted_for_annotation, out_of_scope or rejected")
        self.store.append(reviewer, "submission_triaged", {"submission_id": sid, "decision": decision, "note": note})

    # test scenarios only ----------------------------------------------------
    def seed_error(self, actor, scenario, record_id, field, new_value, description):
        if not self.allow_seeding:
            raise MonitorError("seeding is disabled (test scenarios only)")
        rec = self._rec(record_id)
        self.store.append(actor, "seeded_error_injected", {
            "scenario": scenario, "record_id": record_id, "field": field, "new_value": new_value,
            "original": _get_field(rec, field), "description": description,
            "label": "SEEDED TEST ERROR - not a research finding"})
