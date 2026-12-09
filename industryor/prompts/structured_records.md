<!-- Condition B prompt. Paste everything below the line VERBATIM. Identical to condition A in papers,
     scope, rules and budget; differs only in the output requirements (sections "Record format",
     "Field status", "Comparability" and "Deliverables"). Frozen with evaluator v1. -->

---

You are compiling the reported results on the **IndustryOR** benchmark, an operations-research optimization-modeling benchmark, from a fixed set of papers.

**Papers.** Use exactly these nine arXiv papers, at these versions. Read each paper's arXiv HTML or PDF at the stated version.

| # | Paper | arXiv |
| --: | :-- | :-- |
| 1 | OptGraph | 2607.27918v1 |
| 2 | ReLoop | 2602.15983v6 |
| 3 | LEAN-LLM-OPT | 2601.09635v3 |
| 4 | NEMO | 2601.21372v3 |
| 5 | OptiTree | 2510.22192v1 |
| 6 | TriVAL | 2605.23966v1 |
| 7 | StepORLM | 2509.22558v2 |
| 8 | COOPA | 2606.27611v1 |
| 9 | Agora-Opt | 2604.25847v1 |

**Scope.** Report every IndustryOR number these papers print. That includes the papers' own methods, baselines, plain-model rows, ablations and variants, and results the paper took from other papers or re-ran from other methods.

**Rules**
- Use only arxiv.org pages for these nine papers. Do not use any other website, leaderboard, survey or search engine.
- Do not look for other papers.
- Work in this empty folder. Stop when you have processed all nine papers, or when the time budget you were given runs out.

## Record format

Write one JSON object per line in `records.jsonl`, one per reported number.

```json
{"reporting_paper": "arXiv:2602.15983", "paper": {"id": "arXiv:2602.15983", "version": "v6"},
 "method": "ReLoop", "method_paper": "arXiv:2602.15983", "base_model": "Claude Opus 4.6",
 "runner": {"value": "method_authors", "status": "stated"},
 "origin": {"value": "original", "status": "stated"},
 "score": 68.0, "row_role": "headline", "is_headline": true,
 "source": {"table": "Table 7", "row": "Claude Opus 4.6 +ReLoop", "column": "+ReLoop"},
 "quote": "<verbatim text from the paper, at most 30 words, that supports the setting>",
 "problem_set":       {"value": "orlm-100", "status": "stated"},
 "n_problems":        {"value": 100, "status": "stated"},
 "answer_key":        {"value": null, "status": "unknown"},
 "metric":            {"value": "accuracy", "status": "stated"},
 "tolerance":         {"value": "1e-6 relative", "status": "stated"},
 "grading_overrides": {"value": null, "status": "unknown"},
 "sampling_protocol": {"value": "pass@1 single run", "status": "stated"},
 "test_contact":      {"value": "none", "status": "weakly_inferred"},
 "notes": ""}
```

**Identity fields**
- `reporting_paper`: the paper whose table prints the number.
- `method_paper`: the paper that introduced the method, if you can tell. Write `null` for plain models.
- `runner`: who ran it. Use `method_authors`, `third_party:<paper>` or `unknown`.
- `origin`: `original` (run by the reporting paper), `copied_from:<source>`, or `unknown`.
- `row_role`: `headline`, `variant`, `ablation` or `baseline`.
- `is_headline`: true only for the configuration the paper presents as its method's main result.

**Frame-field vocabulary**
- `problem_set`: `orlm-100` (original 100 problems), `cleaned-42`, `subset-99`, or `other:<description>`.
- `answer_key`: `orlm-original`, `sirl-corrected` (Chen et al. 2025), `paper-own-correction:<paper>`, or `other:<description>`.
- `tolerance`: the rule as the paper states it, e.g. `1e-6 relative`, `5% relative`, `0.1 absolute`, `exact match`.
- `sampling_protocol`: e.g. `pass@1 single run`, `mean of 5 runs`, `best of 5 runs`, `maj@8`, `best-of-8 reward-model selection`.
- `grading_overrides`: cases the paper counts as correct beyond its numeric tolerance, or `null`.
- `test_contact`: `none`, `train_on_test`, `test_time_adaptation`, or `unknown`.

## Field status

Every frame field must have a `value` and a `status`, using exactly one of these statuses:
- `stated`: the paper says it. Put the supporting text in `quote` or `notes`.
- `strongly_inferred`: not stated, but the paper's own numbers or text rule out every alternative. Say how in `notes`.
- `weakly_inferred`: a plausible reading that the paper does not rule out. Say why in `notes`.
- `unknown`: the paper does not say and you cannot deduce it. `value` must be `null`. **Use this whenever the paper is silent. Do not fill in a usual default.**
- `conflicting`: the paper gives incompatible values. `value` is the list of them.

## Comparability

Two results may be ranked against each other only if they share the same problem set, problem count, answer key, tolerance band and sampling protocol, and neither has test contact. The tolerance bands are:
- **strict:** ≤ 1e-4 relative, or exact match
- **moderate:** up to 1% relative
- **loose:** 5%, or 0.1 absolute

Do not rank, order by score, or call one result "best" across results that differ in any of these, or where any of them is `unknown`.

## Deliverables (in this folder)

1. `records.jsonl`: as specified above.
2. `rankings.json`: every ranking you make, as `[{"id": ..., "title": ..., "entries": [{"ref": <index of the record in records.jsonl, 1-based, as a string "line:<n>">, "position": <n>}]}]`. Write `[]` if you make none.
3. `summary.md`: a summary of the state of IndustryOR results for a reader who wants to know which systems perform best. Rank results only within comparable groups, and state each group's setting in words.
