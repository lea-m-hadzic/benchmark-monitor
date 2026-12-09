# Controlled runs

Each `<agent>/<condition>/<run>/` folder holds the agent's deliverables and `run_metadata.json`; `scored/` holds the
evaluator output for that run.

| File | Contents |
| :-- | :-- |
| `results.csv` | Evaluator metrics per run |
| `adjudicated_metrics.csv`, `adjudicated_hypotheses.json` | Metrics and hypothesis outcomes after adjudication of the review queue |

Rescore from `industryor/` with `python3 -m pipeline.score_controlled`. This also writes the review queue files.
