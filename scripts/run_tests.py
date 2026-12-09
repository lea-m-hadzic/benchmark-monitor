"""Run every test suite in the repository, plus a quickstart smoke test, from any working directory.

    python3 scripts/run_tests.py              # all suites + smoke test
    python3 scripts/run_tests.py --only monitor bm_eval

Standard library only. Each suite runs in a fresh interpreter with bytecode writing disabled. No suite downloads
data, calls an API or launches a coding agent.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = [sys.executable, "-B"]

# name -> (working directory, unittest arguments)
SUITES = {
    "industryor": ("industryor", ["-m", "unittest", "discover", "-s", "tests", "-t", "."]),
    "benchmark_evaluators/industryor": ("benchmark_evaluators/industryor", ["-m", "unittest"]),
    "benchmark_evaluators/bright": ("benchmark_evaluators/bright", ["-m", "unittest"]),
    "bright": ("bright", ["-m", "unittest", "discover", "-s", "tests", "-t", "."]),
    "bm_eval": (".", ["-m", "unittest", "discover", "-s", "bm_eval/tests", "-t", "."]),
    "monitor": (".", ["-m", "unittest", "discover", "-s", "monitor/tests", "-t", "."]),
}


def run(cmd, cwd, **kw):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(cmd, cwd=ROOT / cwd, env=env, capture_output=True, text=True, **kw)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def smoke() -> tuple[bool, str]:
    """The README quickstart, minus the browser: evaluator example, scenarios, and the monitor's HTTP API."""
    notes = []
    r = run(PY + ["industryor/score.py", "industryor/example_output.csv"], "benchmark_evaluators")
    if r.returncode != 0:
        return False, "example evaluator failed:\n" + r.stdout + r.stderr
    notes.append("example evaluator ran")
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "SCENARIO_RESULTS.md"
        r = run(PY + ["-m", "monitor.scenarios", "--workdir", str(Path(tmp) / "w"), "--report", str(report)], ".")
        if r.returncode != 0:
            return False, "scenarios failed:\n" + r.stdout + r.stderr
        if report.read_text() != (ROOT / "monitor" / "SCENARIO_RESULTS.md").read_text():
            return False, "scenario report differs from monitor/SCENARIO_RESULTS.md"
        notes.append("scenarios S1-S4 reproduce monitor/SCENARIO_RESULTS.md")
        port = free_port()
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        server = subprocess.Popen(PY + ["-m", "monitor.server", "--port", str(port), "--db", str(Path(tmp) / "smoke.db"),
                                        "--demo-seed"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            state = None
            for _ in range(100):
                try:
                    state = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=2).read())
                    break
                except OSError:
                    time.sleep(0.1)
            if state is None:
                return False, "monitor server did not start"
            page = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).read().decode()
            ok = (len(state["records"]) == 53 and len(state["seeded"]) == 1 and "BenchmarkMonitor" in page)
            if not ok:
                return False, "monitor state unexpected"
            notes.append("monitor served 53 records with the labelled seeded error")
        finally:
            server.terminate()
            server.wait(10)
    return True, "; ".join(notes)


def main() -> int:
    ap = argparse.ArgumentParser(description="Run all BenchmarkMonitor test suites.")
    ap.add_argument("--only", nargs="*", choices=[*SUITES, "smoke"], help="run only these suites")
    a = ap.parse_args()
    selected = a.only or [*SUITES, "smoke"]
    failed = []
    for name in selected:
        t0 = time.time()
        if name == "smoke":
            ok, detail = smoke()
        else:
            cwd, args = SUITES[name]
            r = run(PY + args, cwd)
            ok = r.returncode == 0
            lines = [ln for ln in r.stderr.splitlines() if ln.startswith("Ran ")]
            detail = lines[-1] if ok and lines else (r.stdout + r.stderr)[-3000:]
        print(f"{'PASS' if ok else 'FAIL'}  {name:34s} {detail}  ({time.time() - t0:.1f}s)")
        if not ok:
            failed.append(name)
    print("all suites passed" if not failed else f"FAILED: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
