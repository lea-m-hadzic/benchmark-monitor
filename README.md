# BenchmarkMonitor: Tracking SOTA Across Inconsistent Evaluations
Zoe Brickley & Lea M. Hadzic <br>
_Department of Computer Science_, Stanford University

BenchmarkMonitor is a framework for extracting, comparing, and maintaining benchmark results from scientific literature. It preserves evaluation context, evidence, and result lineage to support comparability-aware ranking and evidence-backed corrections.

![image](BM_fig.png)

## Installation

Python 3.9 or newer.

```bash
git clone https://github.com/lea-m-hadzic/benchmark-monitor.git
cd benchmark-monitor
python3 scripts/paper_cache.py fetch
```

## Usage

```bash
# Evaluate extracted results
python3 benchmark_evaluators/industryor/score.py benchmark_evaluators/industryor/example_output.csv

# Launch interactive monitoring
python3 -B -m monitor.server --demo-seed

# Run tests
python3 scripts/run_tests.py
```

The monitoring interface is available at http://127.0.0.1:8766. The demo illustrates correction propagation using a seeded annotation error.

## Repository structure

| Directory | Description |
| :-- | :-- |
| `industryor/` | Reference data and controlled experiments |
| `bright/` | Reference data and comparability rules |
| `benchmark_evaluators/` | Benchmark-specific evaluators |
| `bm_eval/` | Result matching and extraction metrics |
| `cross_benchmark/` | Comparability and rankability analysis |
| `monitor/` | Interactive monitoring system |

Third-party materials are documented in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
