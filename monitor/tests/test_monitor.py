"""Monitor MVP tests. Run from the repo root:  python3 -B -m unittest discover -s monitor/tests -t ."""
import json
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True

from monitor import core, scenarios  # noqa: E402
from monitor.core import Monitor, MonitorError, replay, sha256_file  # noqa: E402

REF_HASH = sha256_file(core.REFERENCE)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.assertEqual(sha256_file(core.REFERENCE), REF_HASH, "reference dataset must stay byte-identical")


class TestScenarios(Base):
    def test_all_scenarios(self):
        res = scenarios.run_all(self.tmp)
        self.assertEqual(res["reference_sha256_before"], res["reference_sha256_after"])
        s1 = res["S1"]
        seeded = s1["placement_after_seed"]["inclusive"]
        fixed = s1["placement_after_correction"]["inclusive"]
        self.assertIn("strict tolerance", seeded["setting"])
        self.assertEqual((seeded["rank"], seeded["group_size"]), (2, 18))
        self.assertIn("loose tolerance", fixed["setting"])
        self.assertEqual((fixed["rank"], fixed["group_size"]), (4, 4))
        self.assertTrue(s1["operational_equals_reference"])
        self.assertIn("no complete evidence", s1["accept_without_location_refused"])
        self.assertEqual([h["kind"] for h in s1["history"]], ["seeded", "correction"])
        self.assertEqual(s1["diff"]["quote_precheck"]["result"], "quote_found")
        moved = [c for c in s1["diff"]["rankings"]["inclusive"]["changed"] if c["moved_group"]]
        self.assertEqual([c["id"] for c in moved], [scenarios.TARGET])
        self.assertEqual(s1["chain_problems"], [])
        self.assertEqual(res["S2"]["status"], "rejected")
        self.assertTrue(res["S2"]["record_unchanged"])
        self.assertEqual(res["S2"]["quote_precheck"]["result"], "quote_not_found")
        self.assertIn("stale correction", res["S3"]["second_refused"])
        self.assertEqual(res["S4"]["statuses"], ["already_in_reference", "queued", "duplicate_submission"])
        self.assertEqual(res["S4"]["results_status"], "unreviewed")


class TestEventLog(Base):
    def _busy(self):
        m = Monitor(self.tmp / "m.db", allow_seeding=True)
        m.seed_error("t", "x", scenarios.TARGET, "tolerance", scenarios.SEEDED_TOLERANCE, "seed")
        fid = m.flag("a", scenarios.TARGET, "wrong tolerance", "tolerance")
        cid = m.propose("a", scenarios.TARGET, "tolerance", scenarios.CORRECT_TOLERANCE,
                        {"paper": scenarios.PAPER, "location": "Eq. 16", "quote": "adopted from OptiTree"}, "fix", fid)
        m.accept("b", cid, "ok")
        m.submit_paper("a", "2612.00001", "x", "y")
        return m

    def test_replay_is_deterministic_and_survives_reopen(self):
        m = self._busy()
        st1 = m.state
        st2 = replay(m.store.events(), core.load_reference())
        self.assertEqual(json.dumps(st1.records, sort_keys=True), json.dumps(st2.records, sort_keys=True))
        self.assertEqual(st1.history, st2.history)
        self.assertEqual(st1.corrections, st2.corrections)
        m.close()
        m2 = Monitor(self.tmp / "m.db")
        self.assertEqual(json.dumps(m2.state.records, sort_keys=True), json.dumps(st1.records, sort_keys=True))
        # rankings computed from the replayed state equal those of the live state
        self.assertEqual(core.rankings(m2.state.records, "inclusive"), core.rankings(st1.records, "inclusive"))
        m2.close()

    def test_prefix_replay_reconstructs_every_intermediate_state(self):
        m = self._busy()
        evs = m.store.events()
        ref = core.load_reference()
        tol = [replay(evs[:k], ref).records[scenarios.TARGET]["tolerance"]["value"]["type"] for k in range(1, len(evs) + 1)]
        self.assertEqual(tol[0], "relative")        # reference
        self.assertEqual(tol[1], "exact")           # after seeding
        self.assertEqual(tol[-1], "relative")       # after correction
        m.close()

    def test_original_record_preserved(self):
        m = self._busy()
        st = m.state
        self.assertEqual(st.reference[scenarios.TARGET], {r["record_id"]: r for r in core.load_reference()}[scenarios.TARGET])
        for h in st.history[scenarios.TARGET]:
            self.assertEqual(h["reference_value"], core._get_field(st.reference[scenarios.TARGET], "tolerance"))
        m.close()

    def test_append_only_enforced(self):
        m = self._busy()
        con = sqlite3.connect(str(self.tmp / "m.db"))
        with self.assertRaises(sqlite3.DatabaseError):
            con.execute("UPDATE events SET actor='x' WHERE seq=2")
        with self.assertRaises(sqlite3.DatabaseError):
            con.execute("DELETE FROM events WHERE seq=2")
        con.close()
        m.close()

    def test_tampering_detected_by_hash_chain(self):
        m = self._busy()
        m.close()
        con = sqlite3.connect(str(self.tmp / "m.db"))
        con.execute("DROP TRIGGER events_no_update")
        con.execute("UPDATE events SET payload = replace(payload, 'ok', 'tampered') WHERE type='correction_accepted'")
        con.commit()
        con.close()
        m2 = Monitor(self.tmp / "m.db")
        self.assertTrue(m2.store.verify_chain())
        m2.close()

    def test_refuses_changed_reference(self):
        ref = self.tmp / "ref.jsonl"
        shutil.copy(core.REFERENCE, ref)
        Monitor(self.tmp / "r.db", reference_path=ref).close()
        ref.write_text(ref.read_text() + "\n")
        with self.assertRaises(MonitorError):
            Monitor(self.tmp / "r.db", reference_path=ref)

    def test_db_cannot_be_the_reference(self):
        with self.assertRaises(MonitorError):
            core.EventStore(core.REFERENCE)


class TestRules(Base):
    def setUp(self):
        super().setUp()
        self.m = Monitor(self.tmp / "m.db")
        self.ev = {"paper": "arXiv:2607.27918", "location": "Eq. 16", "quote": "adopted from OptiTree"}

    def tearDown(self):
        self.m.close()
        super().tearDown()

    def test_self_review_refused(self):
        cid = self.m.propose("a", "optgraph-5pct", "tolerance", scenarios.CORRECT_TOLERANCE, self.ev, "r")
        with self.assertRaises(MonitorError):
            self.m.accept("a", cid, "self")
        with self.assertRaises(MonitorError):
            self.m.reject("a", cid, "self")

    def test_reject_needs_rationale_and_closed_corrections_are_final(self):
        cid = self.m.propose("a", "optgraph-5pct", "tolerance", scenarios.CORRECT_TOLERANCE, self.ev, "r")
        with self.assertRaises(MonitorError):
            self.m.reject("b", cid, "")
        self.m.reject("b", cid, "no")
        with self.assertRaises(MonitorError):
            self.m.accept("c", cid, "late")

    def test_input_validation(self):
        with self.assertRaises(MonitorError):
            self.m.propose("a", "optgraph-5pct", "tolerance", {"value": "x", "status": "unknown"}, self.ev, "r")
        with self.assertRaises(MonitorError):
            self.m.propose("a", "optgraph-5pct", "record_id", {"value": "x", "status": "stated"}, self.ev, "r")
        with self.assertRaises(MonitorError):
            self.m.propose("a", "no-such-record", "tolerance", {"value": None, "status": "unknown"}, self.ev, "r")
        with self.assertRaises(MonitorError):
            self.m.flag("", "optgraph-5pct", "reason")
        with self.assertRaises(MonitorError):
            self.m.add_evidence("a", "corr-missing", self.ev)

    def test_seeding_disabled_by_default(self):
        with self.assertRaises(MonitorError):
            self.m.seed_error("t", "x", "optgraph-5pct", "tolerance", scenarios.SEEDED_TOLERANCE, "seed")

    def test_score_correction_changes_rank(self):
        cid = self.m.propose("a", "optgraph-5pct", "score", {"value": 70.0, "status": "stated", "printed": "70.0"},
                             {"paper": "arXiv:2607.27918", "location": "Table I", "quote": "illustrative test only"}, "test")
        d = self.m.accept("b", cid, "test")
        ch = {c["id"]: c for c in d["rankings"]["inclusive"]["changed"]}
        self.assertEqual(ch["optgraph-5pct"]["after"]["rank"], 4)
        self.assertEqual(d["quote_precheck"]["result"], "quote_not_found")   # recorded, reviewer's responsibility
        self.assertEqual(self.m.state.reference["optgraph-5pct"]["score_printed"], "81.0")


class TestHTTP(Base):
    def test_api_round_trip(self):
        from http.server import ThreadingHTTPServer

        from monitor import server
        m = Monitor(self.tmp / "h.db")
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(server.App(m)))
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}"

        def post(path, body):
            req = urllib.request.Request(base + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
            try:
                return json.loads(urllib.request.urlopen(req).read()), 200
            except urllib.error.HTTPError as e:
                return json.loads(e.read()), e.code
        try:
            st = json.loads(urllib.request.urlopen(base + "/api/state").read())
            self.assertEqual(len(st["records"]), 53)
            self.assertEqual(len(st["views"]["inclusive"]["groups"]), 2)
            r, code = post("/api/flag", {"actor": "a", "record_id": "optgraph-5pct", "reason": "check"})
            self.assertEqual(code, 200)
            r, code = post("/api/accept", {"actor": "a", "correction_id": "nope"})
            self.assertEqual(code, 400)
            self.assertIn(b"BenchmarkMonitor", urllib.request.urlopen(base + "/").read())
            self.assertEqual(urllib.request.urlopen(base + "/api/events").status, 200)
        finally:
            httpd.shutdown()
            httpd.server_close()
            m.close()


if __name__ == "__main__":
    unittest.main()
