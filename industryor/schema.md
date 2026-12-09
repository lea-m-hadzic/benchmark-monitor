# Canonical result schema for IndustryOR

**Purpose.** One record per *reported number*, with enough structure that a deterministic procedure (`comparability_rules.md`) can decide whether two numbers may be ranked against each other. The schema is derived from the failure taxonomy in the IndustryOR case study (codes A1–E2); each field below names the failure it exists to prevent.

**Design principle.** The audit showed that the numbers themselves are almost always copied correctly; what goes wrong is the *frame* the number is put in. So the schema separates three things that existing outputs (site rows, agent CSVs) blur together:

1. **Frame fields** — decide comparability. A difference in any of these makes two numbers unrankable.
2. **Identity fields** — say *what* the number is a score of (method, base model, who ran it). They do not block comparison, but a leaderboard that drops them misattributes results (D1, D2).
3. **Provenance and metadata** — let a human or agent verify the record. Never used to rank.

Every frame field carries a **status**, because the case study's most damaging errors were settings asserted with more confidence than the paper supports (C1 LEAN-LLM-OPT, C5 ReLoop).

---

## 1. Field status (applies to every frame field)

| Status | Meaning | Evidence required |
| :-- | :-- | :-- |
| `explicit` | The paper states the value in words or a table header. | Quote + location (section / table / footnote) |
| `inferred_strong` | Not stated, but only one value is consistent with the paper's own numbers or text, and the competing values are ruled out. | The inference and the cell(s) that rule out alternatives |
| `inferred_weak` | A plausible value, but alternatives are not ruled out (e.g. "the paper cites SIRL, so probably SIRL's key"). | The reason for the guess |
| `unknown` | Not stated and not deducible. | Where it was looked for |
| `conflicting` | The paper states two incompatible values (e.g. StepORLM v2, 52.4 vs 59.5 for "StepORLM"). | Both quotes |

**Machine format.** `gold.jsonl` uses the names `stated`, `strongly_inferred`, `weakly_inferred`, `unknown`, `conflicting` for the five statuses above (explicit → stated). An `unknown` field always has `value: null`; a presumption (PR1–PR5) is stored as a separate `presumption` key and never replaces the status.

Rule of thumb: `inferred_weak` is treated as `unknown` by the comparability procedure. It is recorded only so a reviewer can see what was guessed and why.

**Example of the distinction.** A score of 59.5 is 25/42 and is not a multiple of 1/100, so it rules out a 100-problem denominator: `inferred_strong` for the 42-problem set *if no other set with a compatible denominator is in use* (84 problems would also fit, so the reviewer must check the known variants). A score of 50.0 fits 42 (21/42), 46 (23/46) and 100 — on its own it supports nothing. (Rounding matters: papers printing one decimal can make a 1/83 or 1/99 value look like several denominators; the check must allow for the printed precision.)

---

## 2. Frame fields (essential for comparability)

These are the minimum set. If two rows agree on all of them, and none is unknown, they may be ranked.

| Field | Values (controlled vocabulary) | Why it is a frame field | Prevents |
| :-- | :-- | :-- | :-- |
| `problem_set` | `orlm-100` (original release), `cleaned-42`, `cleaned-83`, `subset-99`, `subset-88`, `subset-77`, `sample-10pct`, `translated-minizinc`, `jor-bench-en`, `other:<desc>` | Different problems are a different test. 42- and 100-problem scores cannot be compared even if the 42 are a subset. | C2, D2 (Step-Opt 77-problem number placed in 100-problem tables) |
| `n_problems` | integer (the denominator actually scored) | Separately recorded because papers often state the set but drop items (TriVAL 99, falsification pipeline 88). A mismatch between `problem_set` and `n_problems` is itself a flag. | C2 |
| `answer_key` | `orlm-original`, `sirl-corrected` (Chen et al. 2025), `cleaned-42-key`, `cleaned-83-key`, `paper-own-correction:<paper>`, `other` | The same 100 problems scored against a corrected key move results by >10 points (NEMO 63.0 vs 76.0). The answer key is **not** implied by the tolerance or by which paper is cited for the tolerance. | C1, C5 |
| `metric` | `accuracy_optimal_value` (default IndustryOR metric), `execution_rate`, `formulation_match`, `other:<desc>` | Non-accuracy values were stored as scores (NEMO extraction metrics 0.899 / 0.944). | B5 |
| `tolerance` | structured: `{type: relative|absolute|relative_or_absolute|exact_after_rounding|unstated, value: number}` | OptGraph: 71.0 at exact match vs 81.0 at 5%, same system. | C3 |
| `grading_overrides` | `none`, or a list (e.g. `relaxation_mismatch_counted_correct`, `equivalent_formulation_counted_correct`, `verified_infeasible_counted_correct`) | Some papers state a numeric tolerance and then count additional cases as correct by manual judgement (NEMO App. C.2). The tolerance alone then understates how lenient the grading is. Found in this continuation; not in the original taxonomy. | C3 (new sub-case) |
| `tolerance_band` | derived, see `comparability_rules.md` §2: `strict`, `moderate`, `loose`, `unknown` | Lets 1e-6 and 1e-4 rank together while keeping 5% apart. Always derived, never entered by hand. | C3 |
| `protocol` | structured: `{attempts_per_problem: k, aggregation: single|mean_of_runs|majority_vote|verifier_select|oracle_any_of_k|oracle_best_run|unstated, n_runs: int, uses_ground_truth_for_selection: bool}` | best-of-5-runs (TriVAL) and maj@8 (OptiMind) answer a different question from a single attempt. | C4, E1 |
| `protocol_class` | derived: `P1-single` (one answer per problem, no selection; includes mean over independent runs), `P2-selected-k` (non-oracle selection among k: majority vote, verifier, reward model), `P3-oracle` (any-of-k / pass@k / best run chosen by test accuracy), `unknown` | The ranking-relevant summary of `protocol`. | C4 |
| `test_contact` | `none`, `train_on_test` (training data drawn from test items, e.g. MURKA), `test_time_adaptation` (updates on test problems, labelled or not, e.g. StarOR test-time RL), `prompt_tuned_on_test`, `unknown` | A system that has seen the test set is not measuring the same thing. | C7 |

**What is deliberately *not* a frame field:**

- `base_model`. Two systems on different base models are comparable *as systems*; the leaderboard is a ranking of (method, base model) pairs. Base model is an identity field and must be shown, but a difference does not block ranking.
- Number of LLM calls / cost (Text2Model's five calls, COOPA's iterations). Agentic loops that use only solver feedback are still P1: one final answer per problem with no access to the ground truth. Cost is important context and is recorded as metadata (`inference_budget`), but splitting on it would fragment every board.
- Temperature / decoding. Recorded if stated; folded into `protocol` only when it changes `protocol_class`.
- Venue or paper date.

---

## 3. Identity fields (essential for attribution, not for comparability)

| Field | Values | Why | Prevents |
| :-- | :-- | :-- | :-- |
| `method` | canonical method name (with alias list: EVOM = OMSO) | Join reruns and copies of the same method across papers. | B4 |
| `base_model` | canonical model id, or list for multi-model systems (Agora-Opt GPT-4o + DeepSeek-V3) | A method's number is meaningless without the model it ran on. | D1 |
| `system_config` | free text: the configuration this row represents (e.g. "w/o iteration", "+ReLoop") | Distinguishes headline from ablation rows. | B3 |
| `row_role` | `headline`, `variant`, `ablation`, `baseline` | The paper's own designation, not the max cell. | B3, D3 |
| `runner` | `method_authors`, `third_party:<paper>`, `unknown` | The same method re-run by another paper can move tens of points (OptiTree ~54 own vs 75.8 re-run). | D1 |
| `origin` | `original` (this paper ran it), `copied_from:<paper/table>`, `copied_untraced`, `unknown` | A copied number is not an independent observation and inherits the *source* paper's frame, not the citing table's. | C6, D2, D4 |

**v1 identity (added 2026-11-08).** Each record also carries:
- `reporting_paper`: the paper whose table prints the number. It always equals `paper.id`, and matching uses it.
- `method_paper`: `{id, name}` of the paper that introduced the method; `id` is null when it is not a known arXiv paper, or for plain models.
- `source.supporting_tables` / `source.contradicting_tables`: tables that print this value, and tables that print a conflicting value for the same record (used by the multi-table provenance rule).

A rerun is therefore a record whose `reporting_paper` differs from `method_paper.id` and whose `runner` is `third_party:<reporting paper>`.

The leaderboard entity key is **(method, base_model, runner)**. Copied rows are de-duplicated onto their origin row; they never appear as separate entries.

---

## 4. Provenance fields (essential for verification)

| Field | Values | Why |
| :-- | :-- | :-- |
| `paper_id` | arXiv id / DOI / OpenReview id | Primary source, not a survey (D4). |
| `paper_version` | `v6`, `OpenReview camera-ready`, etc. | Versions disagree (OptiMUS o1 vs o3; OptMATH IndustryOR only in OpenReview) (B4). |
| `source_location` | `{table: "Table 7", row: "...", column: "IndustryOR"}` or section for in-text numbers | Lets anyone re-find the cell (E2). |
| `quoted_cell` | the literal cell text, plus row label and column header | Detects shifted-row and wrong-column errors (B1) by direct comparison. |
| `score` | number as printed (string) + parsed float | Keep the printed form; papers mix 52.4 / 0.524 / 52.38. |
| `score_uncertainty` | SE / std / range if reported (ASTOR 77.1 ± 4.6) | Two rows within the reported SE are not meaningfully ranked. |
| `field_evidence` | per frame field: `{status, quote, location, inference}` | §1. |

---

## 5. Useful metadata (not used by the comparability procedure)

| Field | Notes |
| :-- | :-- |
| `inference_budget` | LLM calls, rounds, samples, solver iterations if stated |
| `code_available` | URL; whether eval harness or per-problem outputs are released (the latter enables re-scoring into another frame) |
| `per_problem_outputs` | bool — the single most useful field for future re-framing |
| `paper_date`, `venue` | for recency audits (A1) |
| `found_by` | which sources (site / Claude Code / Codex / human) found the row; used for discovery scoring, never shown as evidence |
| `adjudication` | `{status: unreviewed|machine_checked|human_adjudicated, reviewer, date, confidence: high|medium|low, notes}` |
| `contamination_notes` | free text expanding on `test_contact` |
| `notes` | anything else |

---

## 6. Minimal record example

```yaml
paper_id: arXiv:2601.21372
paper_version: v1
method: NEMO
base_model: <see adjudication>
system_config: main
row_role: headline
runner: method_authors
origin: original
score: {printed: "76.0", value: 76.0}
source_location: {table: "Table 1", row: "NEMO", column: "IndustryOR (corrected)"}
quoted_cell: "76.0"
problem_set:  {value: orlm-100, status: explicit, quote: "...", location: "..."}
n_problems:   {value: 100, status: inferred_strong, inference: "..."}
answer_key:   {value: <see adjudication>, status: ...}
metric:       {value: accuracy_optimal_value, status: explicit}
tolerance:    {value: {type: relative, value: 1e-6}, status: ...}
protocol:     {value: {attempts_per_problem: 1, aggregation: single}, status: ...}
test_contact: {value: none, status: inferred_weak, inference: "no training on IndustryOR described"}
adjudication: {status: human_adjudicated, confidence: medium}
```

(`gold.jsonl` fills these in for the disputed cases.)

---

## 7. Why this is the minimum

Each frame field is there because the case study has a concrete pair of IndustryOR numbers that differ *only* in that field and move by a material amount, or a concrete misclassification that a leaderboard made because the field was missing:

| Field | Evidence it changes the number or the ranking |
| :-- | :-- |
| `answer_key` | NEMO 63.0 (original) vs 76.0 (corrected), same system |
| `problem_set` / `n_problems` | ORLM-LLaMA-3-8B reported from 24.0 to 48.6 across papers using different versions |
| `tolerance` | OptGraph 71.0 vs 81.0, same system |
| `protocol` | TriVAL 89.9 best-of-5-runs would top any single-attempt board |
| `test_contact` | MURKA trains on 20% of the test set; StarOR adapts on test problems |
| `metric` | NEMO 0.899 / 0.944 extraction metrics stored as scores |

Fields that were considered and dropped from the frame: base model (identity, not frame), cost/number of calls (metadata), prompt template (rarely reported; would make almost every row `unknown` and the board empty — recorded in notes when a paper reports it, and its effect shows up empirically as rerun drift, which `runner` captures).
