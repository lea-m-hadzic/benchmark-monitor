# BenchmarkMonitor
**Zoe Brickley**\*, **Lea M. Hadzic**\* <br>
_Department of Computer Science_, Stanford University <br>
<sub>*Equal contribution.</sub>

## Overview

BenchmarkMonitor is a framework for extracting, comparing, and maintaining benchmark results from scientific literature. Rather than ranking reported scores directly, it preserves evaluation context, evidence, and result lineage to determine whether results support meaningful comparisons.

The repository includes structured reference datasets, benchmark-specific comparability rules, evaluators for agent-extracted results, controlled experiments with coding agents, and an interactive system for evidence-backed corrections and leaderboard maintenance.

![BenchmarkMonitor overview](BM_fig.png)

## Installation

Python 3.9 or newer. No external Python dependencies are required.

```bash
git clone https://github.com/lea-m-hadzic/benchmark-monitor.git
cd benchmark-monitor
python3 scripts/paper_cache.py fetch
```
The final command retrieves source papers required for evidence verification that cannot be redistributed with the repository.

## Interactive Demo

Launch the monitoring application:
```bash
python3 -B -m monitor.server --demo-seed
```
Open http://127.0.0.1:8766 in your browser.

The demo illustrates how correcting an evaluation setting affects benchmark comparability and ranking. It starts with a deliberately introduced error in an IndustryOR record.

1. Inspect the benchmark records and their evaluation settings.
2. Locate the seeded annotation error.
3. Propose an evidence-backed correction to the evaluation tolerance.
4. Review and accept the correction.
5. Inspect the updated comparability groups, leaderboard placements, and revision history.

Under assumption-inclusive comparability, correcting the seeded tolerance error moves the OptiTree result from rank 2 of 18 to rank 4 of 4 in a different evaluation group, resulting in 21 leaderboard placement changes.

## Evaluation

Run the IndustryOR evaluator on the included example:

```bash
python3 benchmark_evaluators/industryor/score.py benchmark_evaluators/industryor/example_output.csv
```

The evaluator assesses extracted results against the reference collection, including extraction accuracy, coverage, provenance, and ranking validity.

## Repository structure

```text
benchmark-monitor/
├── industryor/             # Reference data and controlled experiments
├── bright/                 # Reference data and comparability rules
├── benchmark_evaluators/   # Benchmark-specific evaluators
├── bm_eval/                # Result matching and extraction metrics
├── cross_benchmark/        # Comparability and rankability analysis
└── monitor/                # Interactive monitoring system
```

## Testing

Run the test suites:
```bash
python3 scripts/run_tests.py
```

---
Third-party materials are documented in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
