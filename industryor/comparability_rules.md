# Comparability rules for IndustryOR results

**Goal.** Replace "these look similar enough" with a procedure that two reviewers (or a reviewer and an agent) would apply identically.

```
comparable(a, b) -> (verdict ∈ {yes, yes_with_inferred, uncertain, no}, reasons[])
```

- `yes` — every frame field is known for both rows and matches. May be ranked in the **strict** view.
- `yes_with_inferred` — matches, but at least one matching field is `inferred_strong`. May be ranked in the **inclusive** view; the inferred field is shown beside the number.
- `uncertain` — no field is known to differ, but at least one is `unknown`, `inferred_weak` or `conflicting`. **Never ranked.** Shown in the same group as a "could not place" row.
- `no` — at least one frame field is known to differ, or a hard exclusion applies. Never ranked against each other.

`reasons[]` lists every field that produced a non-`yes` result, so the verdict can be explained and disputed field by field.

Field definitions are in `schema.md`. **Implemented in `pipeline/comparability.py`** (tests in `tests/test_comparability.py`); where this document and the code disagree, the tests decide and this document should be fixed.

---

## 1. Procedure

```
def comparable(a, b):
    a, b = resolve_origin(a), resolve_origin(b)              # §3
    if a is None or b is None:   return uncertain, ["copied number not traceable to origin"]
    if a.id == b.id:             return no, ["same underlying observation (copy)"]

    # Hard exclusions — known-different settings that no view may rank together
    for r in (a, b):
        if r.metric != accuracy_optimal_value:   return no, ["metric"]
        if r.test_contact.value not in {none}:
            if r.test_contact.status == unknown: pass        # handled below as uncertain
            else:                                return no, ["test contact: " + r.test_contact.value]

    worst = yes; reasons = []
    for f in [problem_set, n_problems, answer_key, tolerance_band, grading_overrides,
              protocol_class_k, test_contact]:
        v = field_verdict(a[f], b[f], f)                      # §2
        if v == no:   return no, reasons + [f]
        if v != yes:  reasons.append(f)
        worst = min(worst, v)   # ordering: yes > yes_with_inferred > uncertain
    return worst, reasons

def field_verdict(x, y, f):
    if x.status in {unknown, inferred_weak, conflicting} or y.status in {...}:
        # A known difference still wins: if both have *some* value and those differ
        # in a way no resolution of the unknown could fix, return no.
        if both_have_values(x, y) and incompatible(x, y, f): return no
        return uncertain
    if not equal(x.value, y.value, f): return no
    if inferred_strong in {x.status, y.status}: return yes_with_inferred
    return yes
```

`equal(...)` is plain equality for every field except `tolerance_band` (compare bands, §2.3) and `protocol_class_k` (§2.4).

---

## 2. Field-by-field rules

### 2.1 Problem set and problem count

| Situation | Verdict | Rationale |
| :-- | :-- | :-- |
| Same named set, same `n_problems` | `yes` | |
| Same named set, different `n_problems` (e.g. 100 vs 99, 100 vs 88) | `no` | A dropped item is a different test. TriVAL's 99 is not the 100-problem frame, however close. |
| 42-problem cleaned subset vs 100 | `no` | Different problems and different key. |
| `n_problems` unknown, set named | `uncertain` | "We evaluate on IndustryOR" does not identify a version (about 18 papers). |
| Set inferred from score granularity | `inferred_strong` only if at least one reported cell is inconsistent with every other in-use denominator at the printed precision; otherwise `inferred_weak` | PEARL: other cells fit 42 but the headline does not, so the inference fails → `conflicting`. |
| Translated input (MiniZinc), preprocessed input (OptiMUS-0.3), random sample (10%) | `no` vs the standard set | Different task. |

**Re-scoring escape hatch.** If either row has released per-problem outputs, a reviewer may re-score it onto another set (e.g. restrict 100 → the 42) and add a *new* row with `runner: third_party:<us>`. The original row's verdict does not change.

### 2.2 Answer key

| Situation | Verdict |
| :-- | :-- |
| Same key | `yes` |
| `orlm-original` vs `sirl-corrected` | `no` (NEMO: 63.0 vs 76.0 for the same system) |
| Paper takes its **tolerance** from SIRL but does not name the key | key is `unknown`, not `sirl-corrected` (ReLoop; failure C5) |
| Paper says it uses "the latest / corrected version" and names the provider | `explicit` for that provider's key (LEAN-LLM-OPT) |
| Paper says "corrected" but does not say whose correction | `paper-own-correction` with status `inferred_weak` unless the corrections are listed → treat as distinct key → `no` vs other keys, `uncertain` vs unknown |

The answer key is never inferred from the score. A higher score on the same set is consistent with either a better system or a more lenient key.

### 2.3 Tolerance

Tolerances are mapped to bands. The band edges come from what the case study observed moving scores, not from aesthetics; they are a policy choice that should be revisited when more same-system/two-tolerance pairs are found.

| Band | Includes |
| :-- | :-- |
| `strict` | relative ≤ 1e-4; "exact match" after the paper's stated rounding; absolute ≤ 1e-2 |
| `moderate` | relative in (1e-4, 1e-2]; combined "abs 1e-2 / rel 1e-4" (OPT-Kraken) |
| `loose` | relative > 1e-2 (e.g. 5%); absolute ≥ 0.1 |
| `unknown` | unstated |

| Situation | Verdict |
| :-- | :-- |
| Same band, same spec | `yes` |
| Same band, different spec (1e-6 vs 1e-4) | `yes`, with the spec shown beside both numbers |
| Different bands (1e-6 vs 5%; 1e-6 vs 0.1 absolute; 1e-6 vs 0.1%) | `no` — ORPilot (0.1%) vs ReLoop (1e-6) is `no` (failure C3) |
| Either unstated | `uncertain` |

**Note on absolute tolerances.** IndustryOR objectives span orders of magnitude, so a 0.1 absolute tolerance is strict for an objective of 10^5 and loose for an objective of 0.5. Absolute ≥ 0.1 is put in `loose` conservatively; a reviewer who re-scores with the released key may move it.

### 2.4 Protocol (sampling and selection)

| Class | Includes | Notes |
| :-- | :-- | :-- |
| `P1-single` | one final answer per problem; mean (or median) over independent runs; agentic loops that use solver/execution feedback but never the answer key; **method-internal** candidate generation and selection that is part of the named pipeline (COOPA's k=3 formulations with confidence selection, Agora-Opt's two-team debate) | Mean-of-n estimates the same quantity as a single run, with less noise. Record `n_runs` and `inference_budget`. |
| `P2-selected-k` | majority vote / self-consistency (maj@k) or verifier / reward-model / LLM-judge selection among k complete solutions **sampled from the same policy, where k is reported as an evaluation parameter** (OR-PRM best-of-8, SemOPT best-of-N, StepORLM + GenPRM, OptiMind maj@8) | Legitimate test-time compute, but a different budget from the same policy's single attempt. |

**Where P1 ends and P2 begins is a policy choice.** There is no principled difference in kind between COOPA picking one of 3 formulations and OR-PRM picking one of 8 samples; both submit one answer without the key. The line drawn here follows how the paper presents it: if the paper reports the same system at k = 1 and at k > 1 (an inference-scaling axis), the k > 1 numbers are P2; if the selection is simply part of what the method *is*, it is P1 and the budget is shown as metadata. Rows near the line are marked `protocol_borderline` so the choice is visible.
| `P3-oracle` | pass@k / any-of-k correct; best run out of n where "best" is decided by test accuracy (TriVAL best of 5 runs); selecting the configuration with the highest test score after the fact | Uses the answer key for selection; upper bound, not a system score. |

| Situation | Verdict |
| :-- | :-- |
| Both P1 | `yes` |
| P1 vs P2 or P3 | `no` |
| P2 vs P2, same k and same selector type | `yes` |
| P2 vs P2, different k or different selector | `no` in the strict view; a "compute-matched" view may group equal k only |
| P3 vs P3, same k | `yes` (in the oracle board only) |
| Aggregation unstated | `uncertain` — do **not** assume single run. "Best accuracy over runs" is P3 unless the paper says the best was picked on a validation set. |

### 2.5 Test contact

| Situation | Verdict |
| :-- | :-- |
| Both `none` (explicit or `inferred_strong` from a stated training-data description that excludes IndustryOR) | `yes` |
| Either trains on test items, adapts on test problems, or tunes prompts on the test set | `no` vs everything else (separate "test-adapted" board, if shown at all) |
| Either `unknown` | `uncertain` in the strict view. **Policy:** most papers do not state that they did not train on IndustryOR; requiring an explicit statement would empty the board. The inclusive view therefore treats `test_contact = unknown` as `none` **only** for prompting-only methods (no training). Methods that fine-tune must state their training data. |

### 2.6 Grading overrides

| Situation | Verdict |
| :-- | :-- |
| Both `none` | `yes` |
| Either counts extra cases as correct beyond the numeric tolerance (NEMO: relaxation mismatches, equivalent formulations) | `uncertain` against rows without overrides — the size of the effect cannot be recovered from the paper |
| Either unstated | treated as `none` in **both** views (PR5); papers almost never say "no manual overrides". This is the only presumption the strict view applies. |

---

## 3. Copies, reruns and who ran it

| Row type | Handling |
| :-- | :-- |
| **Copied baseline** (`origin: copied_from:X`) | Replaced by the origin row in X. Its frame is X's frame, not the citing table's. The citing paper is recorded in `cited_by[]`. If the copied value does not match X's table (MIND's "Autoformulator 48"), the row is a **mis-copy**: keep X's value, log the discrepancy. |
| **Untraceable copy** (`copied_untraced`), or a copy whose origin row is not yet in the gold set | Not ranked (`uncertain`). LLMOPT 57 (site already refuted); LEAN-LLM-OPT's ORLM 24.0\* and OptiMUS 31.0\* until Chen et al.'s rows are adjudicated. |
| **Origin unknown** (not marked as copied or rerun) | Not ranked (`uncertain`): the number may carry another paper's frame. Agora-Opt's StepORLM 40.0. |
| **Mixed-frame table** (C6: AutoOR, Opt-Verifier) | Each row is classified on its own origin. Two rows from the same table are **not** presumed comparable just because they share a table. |
| **Independent rerun** (`runner: third_party:P`) | A separate entity: (method, base model, runner=P). Comparable to other rows in P's frame by the normal rules. It does **not** replace the original authors' number. |
| **Rerun disagreement** | If an original and a rerun of the same (method, base model) sit in the same frame and differ by more than max(5 points, 2×reported SE), both are flagged `reproduction_gap` and shown together. Neither is ranked as "the" score for the method without a human note. |

**Within-paper comparisons.** Rows that a single paper ran itself, in the same table, under the same stated settings, are the most comparable rows in the corpus (shared harness, prompts and key). The rules above give them `yes` when the settings are stated; when settings are unstated they get `uncertain` against other papers but may be marked `same_harness` against each other. That label supports "method X beats baseline Y *in paper P*", which is a weaker claim than a leaderboard ranking and should be presented as such.

---

## 4. Choosing the headline row for a paper

The leaderboard needs one number per (method, base model, runner, frame). Rules, in order:

1. The configuration the paper names as its method's main result (abstract / main table), in each frame where it has one.
2. If the paper's own ablation exceeds its headline in the same frame (COOPA 77.0 w/o iteration vs 76.0), keep the headline as the entry and attach the higher cell as `variant` with a visible note. Do not silently promote it: the paper's authors chose the configuration they claim as the method.
3. If the paper gives conflicting numbers for the same named system (StepORLM v2: 52.4 vs 59.5), the row's `system_config` status is `conflicting` unless the text resolves it; both cells are kept, and the entry is `uncertain` until resolved.
4. Different base models (Agora-Opt GPT-4o + DeepSeek-V3 = 74.0; + Gemini = 83.0) are different entities, not a headline choice. Both are listed.

---

## 5. Worked verdicts

| a | b | Verdict | Reasons |
| :-- | :-- | :-- | :-- |
| OptGraph 71.0 (100, exact) | OptGraph 81.0 (100, 5%) | `no` | tolerance band |
| ORPilot 75.0 (0.1%) | ReLoop 68.0 (1e-6) | `no` | tolerance band (moderate vs strict) |
| NEMO 63.0 (original key) | NEMO 76.0 (corrected key) | `no` | answer key |
| LEAN-LLM-OPT 65.0 (SIRL key) | any original-key row | `no` | answer key |
| ReLoop 68.0 (key unstated) | any 100-problem 1e-6 row | `uncertain` | answer key unknown |
| TriVAL 89.9 (99, best of 5 runs) | any single-attempt 100-problem row | `no` | n_problems, protocol |
| OR-PRM 59.5 (42, best-of-8) | OptiSkill 73.8 (42, 5%) | `no` | protocol; tolerance unknown for one side |
| MURKA 38.0 | anything | `no` | test contact |
| Step-Opt 36.4 copied into a 100-problem table | 100-problem rows | `no` | origin frame is 77 problems |

These are illustrative; the adjudicated field values are in `gold.jsonl`, and the verdicts computed from them take precedence.

---

## 6. Strict and inclusive views, and the presumption list

Adjudicating the priority cases showed that under the strict rules **almost no headline IndustryOR result is fully specified**: OptGraph does not state its protocol, ReLoop does not state its answer key, LEAN-LLM-OPT does not state its tolerance, OptiTree states neither. A purely strict board would be nearly empty, and readers would fall back on unstructured tables, which is worse.

So there are two views over the same records:

- **Strict view.** Only `explicit` and `inferred_strong` values. Nothing presumed.
- **Inclusive view.** Additionally applies the presumptions below, each of which converts a specific kind of silence into a value. A presumed value is shown on the row as a chip ("key presumed original") and counts as `yes_with_inferred`, never `yes`.

| # | Presumption (inclusive view only) | Applies when | Does **not** apply when |
| :-- | :-- | :-- | :-- |
| PR1 | Answer key = `orlm-original` | Paper cites ORLM or links the original release, reports 100 problems, and never mentions corrections, cleaning, SIRL's release, or the "latest version" | The paper cites SIRL's corrected release anywhere, or mentions any cleaning |
| PR2 | Protocol = `P1-single` | Paper reports one number per configuration and describes no repeated sampling, voting, multiple runs, or "best of" | Any mention of runs, seeds, best, max, pass@k, or a k parameter |
| PR3 | Tolerance band = `strict` | Correctness is described as equality with the ground-truth value ("equals", "exactly matches") with no threshold | Any numeric threshold is given anywhere |
| PR4 | `test_contact = none` | Prompting-only methods with no training or memory built from IndustryOR | Fine-tuned methods that do not state their training data; memory/retrieval banks of unstated origin |
| PR5 | `grading_overrides = none` (applied in **both** views, §2.6) | Not mentioned | Any manual-correctness rule |

Each presumption is a guess about what authors meant by staying silent. They are listed so their effect can be measured (how many rows each one admits; whether the ranking changes when it is switched off) and so community corrections can target them.

---

## 7. Properties the procedure is meant to have

- **Monotone in evidence.** Adding an explicit statement can only move a verdict from `uncertain` to `yes` or `no`; it can never turn a `no` into `yes`.
- **Symmetric.** `comparable(a, b) == comparable(b, a)`.
- **Not transitive for `uncertain`.** A ~ C uncertain and B ~ C uncertain says nothing about A ~ B. Comparability groups are therefore formed only from `yes` / `yes_with_inferred` edges, which *are* transitive because they reduce to equality of a frame key.
- **Frame key.** For rows where every frame field is known, `comparable == yes` iff `frame_key(a) == frame_key(b)` with
  `frame_key = (problem_set, n_problems, answer_key, tolerance_band, grading_overrides, protocol_class, k, selector_type, test_contact)`.
  This is what a presentation layer groups on.
- **Explicit policy knobs.** Four choices above are judgment calls, named so they can be changed and their effect measured: tolerance band edges (§2.3), the P1/P2 line for method-internal selection (§2.4), the 5-point reproduction-gap threshold (§3), and treating `test_contact = unknown` as `none` for prompting-only methods in the inclusive view (§2.5).
