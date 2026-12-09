# Monitor

Local web application for maintaining the IndustryOR reference: flag a field, propose a correction with evidence,
review it, and see how comparability groups and rankings change. The reference file is never modified; every
change is an event in an append-only SQLite log, and the current state is a replay of that log.

```bash
python3 -B -m monitor.server --demo-seed     # http://127.0.0.1:8766
python3 -B -m monitor.scenarios              # scripted scenarios S1–S4 -> monitor/SCENARIO_RESULTS.md
```

`--demo-seed` starts with one deliberately introduced error (scenario S1), labelled as such in the interface, so
the correction workflow can be shown end to end. Without it, use `--db PATH` to start from the unmodified reference.
