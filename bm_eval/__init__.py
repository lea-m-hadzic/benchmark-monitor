"""bm_eval: benchmark-agnostic evaluator core (exploratory, v0.1).

A separate package from the IndustryOR evaluator (industryor/pipeline) and from benchmark_evaluators/:

    contract     common minimum output contract (paper, method, score, scope, metric [, location, notes])
    ids          paper identifier normalisation
    validate     record validation before scoring (spec 1.6)
    matching     identity-first matching; the score is never seen by the matcher (spec 1.3)
    metrics      result recall, identity-match rate, conditional score accuracy, correct-score recall (E1, E3a, E3b)

Benchmark-specific identity rules live in adapters (bm_eval/adapters/). Status: exploratory; the matcher has
not been validated against a human-matched sample.
"""
import sys

sys.dont_write_bytecode = True   # never write __pycache__ into the evaluator tree we import from

__version__ = "0.1.0-exploratory"
