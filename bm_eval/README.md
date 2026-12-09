# bm_eval

Benchmark-agnostic evaluation of extracted results: a minimal output contract (`paper, method, score, scope,
metric`), paper-identifier normalisation, validation, identity-first matching (the matcher never sees the score),
and extraction metrics. Benchmark-specific identity rules live in `adapters/`.

```bash
python3 -B -m unittest discover -s bm_eval/tests -t .
python3 -B -m bm_eval.reanalysis.industryor_runs     # reanalysis of the controlled runs -> reanalysis/out/
```

The matcher has not been validated against a human-matched sample.
