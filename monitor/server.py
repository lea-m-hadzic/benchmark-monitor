"""Local single-machine HTTP server for the monitor MVP (stdlib only, no authentication).

    python3 -B -m monitor.server [--db monitor/var/monitor.db] [--port 8766] [--demo-seed]

--demo-seed  creates a fresh database containing only the labelled S1 seeded error (for a live demo of the
             correction workflow). Without it the database starts from the reference with no changes.

Serves monitor/ui/ and a JSON API. Every write goes through monitor.core.Monitor (event log); the reference
file is only read. Record formatting for display lives in monitor/display.py.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.dont_write_bytecode = True

from monitor import core  # noqa: E402
from monitor import display as DEMO  # noqa: E402  (record formatting for the UI)
from monitor.core import C, Monitor, MonitorError  # noqa: E402

HERE = Path(__file__).resolve().parent
UI = HERE / "ui"

VIEWS = ("strict", "inclusive")


def record_view(st, rid):
    rec = st.records[rid]
    e = DEMO.record_entry(rec)
    ref = DEMO.record_entry(st.reference[rid])
    e["operational_status"] = rec.get("adjudication", {}).get("operational_status")
    e["differs_from_reference"] = [s["field"] for s, r in zip(e["settings"], ref["settings"]) if s != r]
    if e["score"] != ref["score"]:
        e["differs_from_reference"].append("score")
    e["reference_settings"] = ref["settings"]
    e["reference_score"] = ref["score"]
    e["open_flags"] = [f for f in st.flags.values() if f["record_id"] == rid and f["status"] == "open"]
    e["corrections"] = [c for c in st.corrections.values() if c["record_id"] == rid]
    e["history"] = st.history.get(rid, [])
    e["raw"] = {f: rec.get(f) for f in sorted(core.EDITABLE_FIELDS)}
    e["raw"]["score"] = core._get_field(rec, "score")
    return e


def _shown(field, v):
    """Human-readable form of a field value for display; falls back to JSON."""
    if isinstance(v, dict) and "value" in v and field != "score":
        v = v["value"]
    try:
        return DEMO.fmt_value(field, v)
    except Exception:
        return json.dumps(v)


def correction_view(c):
    e = dict(c)
    e["current_text"] = _shown(c["field"], c.get("expected_current"))
    e["proposed_text"] = _shown(c["field"], c.get("new_value"))
    return e


class App:
    def __init__(self, monitor: Monitor):
        self.m = monitor
        self.lock = threading.Lock()
        self.last_diff = None

    def snapshot(self):
        st = self.m.state
        recs = sorted((record_view(st, rid) for rid in st.records), key=lambda e: -e["score_num"])
        return {"benchmark": "IndustryOR", "records": recs,
                "views": {v: core.rankings(st.records, v) for v in VIEWS},
                "flags": list(st.flags.values()), "corrections": [correction_view(c) for c in st.corrections.values()],
                "submissions": list(st.submissions.values()), "seeded": st.seeded,
                "editable_fields": sorted(core.EDITABLE_FIELDS), "last_diff": self.last_diff,
                "reference": self.m.store.events()[0]["payload"], "n_events": len(self.m.store.events())}

    def compare(self, a, b, view):
        st = self.m.state
        v = C.comparable(st.records[a], st.records[b], view)
        return {"verdict": v.verdict, "reasons": [{"field": x["field"], "verdict": x["verdict"],
                                                   "text": C.describe_reason(x)} for x in v.reasons]}

    def post(self, path, body):
        a = body.get("actor") or ""
        m = self.m
        if path == "/api/flag":
            return {"flag_id": m.flag(a, body["record_id"], body.get("reason", ""), body.get("field") or None)}
        if path == "/api/close_flag":
            m.close_flag(a, body["flag_id"], body["resolution"], body.get("note"))
            return {}
        if path == "/api/propose":
            return {"correction_id": m.propose(a, body["record_id"], body["field"], body["new_value"],
                                               body.get("evidence"), body.get("rationale"), body.get("flag_id") or None)}
        if path == "/api/request_evidence":
            m.request_evidence(a, body["correction_id"], body.get("note"))
            return {}
        if path == "/api/add_evidence":
            m.add_evidence(a, body["correction_id"], body["evidence"])
            return {}
        if path == "/api/accept":
            self.last_diff = m.accept(a, body["correction_id"], body.get("rationale"))
            return self.last_diff
        if path == "/api/reject":
            m.reject(a, body["correction_id"], body.get("rationale"))
            return {}
        if path == "/api/submit_paper":
            sid, status = m.submit_paper(a, body.get("paper_id"), body.get("title"), body.get("reason"), body.get("url"))
            return {"submission_id": sid, "status": status}
        if path == "/api/triage":
            m.triage(a, body["submission_id"], body["decision"], body.get("note"))
            return {}
        raise KeyError(path)


def make_handler(app: App):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, obj=None, ctype="application/json", raw=None):
            data = raw if raw is not None else json.dumps(obj, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                with app.lock:
                    if u.path == "/api/state":
                        return self._send(200, app.snapshot())
                    if u.path == "/api/compare":
                        return self._send(200, app.compare(q["a"], q["b"], q.get("view", "inclusive")))
                    if u.path == "/api/events":
                        return self._send(200, {"events": app.m.store.events(), "chain_problems": app.m.store.verify_chain()})
            except (KeyError, MonitorError) as e:
                return self._send(400, {"error": str(e)})
            name = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
            f = (UI / name).resolve()
            ui_root = UI.resolve()
            if (f != ui_root and ui_root not in f.parents) or not f.is_file():
                return self._send(404, {"error": "not found"})
            ctype = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}.get(f.suffix, "text/plain")
            self._send(200, raw=f.read_bytes(), ctype=ctype + "; charset=utf-8")

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
                with app.lock:
                    out = app.post(urlparse(self.path).path, body)
                self._send(200, out)
            except KeyError as e:
                self._send(400, {"error": f"missing or unknown: {e}"})
            except (MonitorError, ValueError) as e:
                self._send(400, {"error": str(e)})
    return H


def serve(db, port, demo_seed=False):
    db = Path(db)
    if demo_seed:
        if db.exists():
            db.unlink()
        m = Monitor(db, allow_seeding=True)
        from monitor.scenarios import SEEDED_TOLERANCE, TARGET
        m.seed_error("test-harness", "S1-live", TARGET, "tolerance", SEEDED_TOLERANCE,
                     "Acc5% value recorded with the exact-match tolerance of the neighbouring column")
        m.allow_seeding = False
    else:
        m = Monitor(db)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(App(m)))
    print(f"BenchmarkMonitor prototype on http://127.0.0.1:{port}  (db: {db})")
    if demo_seed:
        print("Seeded-error demonstration: one labelled, deliberately injected error. Not a research finding.")
    httpd.serve_forever()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Local BenchmarkMonitor prototype for IndustryOR (single user, no authentication).")
    ap.add_argument("--db", default=str(HERE / "var" / "monitor.db"), help="operational event-log database (created if missing)")
    ap.add_argument("--port", type=int, default=8766, help="port on 127.0.0.1 (default 8766)")
    ap.add_argument("--demo-seed", action="store_true",
                    help="start from a FRESH database (deletes --db) containing only the labelled S1 seeded error")
    a = ap.parse_args()
    serve(a.db, a.port, a.demo_seed)
