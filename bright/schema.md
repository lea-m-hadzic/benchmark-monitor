# BRIGHT result schema

**Design principle (kept from IndustryOR).** Each record is one reported number. Fields fall into three groups:
- **Frame fields** decide comparability.
- **Identity fields** say what produced the number.
- **Provenance fields** let anyone re-find it.

Every frame field carries an evidence status.

**What changes.** IndustryOR's frame was entirely on the benchmark side: which problems, which answer key, which tolerance. In BRIGHT, a large part of what decides comparability sits in the **retrieval pipeline**. Whether a pipeline difference blocks comparison depends on the **claim**:
- a *system* claim ("best system on BRIGHT");
- a *component* claim ("this retriever beats that retriever").

v0 therefore splits the frame in two:
- **Benchmark frame:** always required.
- **Pipeline frame:** required only for component claims. For system claims it is identity, shown beside the number.

---

## 1. Mapping every IndustryOR field to BRIGHT

**Classes:**
- **R**: directly reusable.
- **RS**: reusable, with renamed semantics.
- **NA**: not applicable.

New BRIGHT-only fields are in §2.

### 1.1 Status vocabulary and presumptions

| IndustryOR field | Class | BRIGHT version |
| :-- | :-- | :-- |
| Field status: `stated`, `strongly_inferred`, `weakly_inferred`, `unknown`, `conflicting`. `weakly_inferred` counts as unknown | **R** | Unchanged. It is used even more here, because BRIGHT papers state settings less often than IndustryOR papers do |
| `presumption` key (PR1–PR5, inclusive view only) | **RS** | The mechanism is unchanged. The list is replaced by PB1–PB5 (§4). PR3 (tolerance) has no counterpart |

### 1.2 Frame fields

| IndustryOR field | Class | BRIGHT version |
| :-- | :-- | :-- |
| `problem_set` | **RS** → `scope` | Which test items: one of the 12 datasets, or an aggregate. Vocabulary: §2.1 |
| `n_problems` | **RS** → `scope.n_datasets`, and `n_queries` when a paper drops queries | Plays the same role as the IndustryOR denominator check. An "average" over 11 or 7 datasets is a different test from the 12-dataset average |
| `answer_key` | **RS** → `dataset_revision` | Gold relevance labels (qrels) and corpus revision. Same queries with different gold gives a different score (the 2026-11-07 label correction). As with the answer key, it is **never inferred from the score**. Only the paper's date can bound it (§3.4) |
| `metric` | **RS** | Vocabulary changes to `ndcg@10`, `recall@1`, `recall@{k}`, `map@{k}`, `mrr`, `p@{k}`. The cutoff is part of the value |
| `tolerance` | **NA** | Retrieval metrics have no answer tolerance. There is no single analogue: grading leniency in BRIGHT comes from `excluded_ids` and relevance overrides, below |
| `tolerance_band` | **NA** | — |
| `grading_overrides` | **RS** → `relevance_overrides` | Any departure from the released gold labels: a paper re-judging "false negatives" with an LLM, adding its own positives, or dropping queries with bad gold. Silence = `none` (PB5, both views, as PR5) |
| `protocol` / `sampling_protocol` | **RS** → `selection_protocol` | P1: one deterministic run, or mean of runs. P2: k samples with a non-oracle selector, e.g. reranker self-consistency or majority vote. P3: best run, seed or configuration chosen by BRIGHT test score. A separate tag marks configurations tuned on BRIGHT (e.g. choosing top-k on the test set) |
| `protocol_class` | **RS** | Same derivation (P1 / P2-k / P3-k) |
| `test_contact` | **RS** | The vocabulary gains BRIGHT-specific values (§2.3). The concept and its hard-exclusion role are unchanged |

### 1.3 Identity fields

| IndustryOR field | Class | BRIGHT version |
| :-- | :-- | :-- |
| `method` | **R** | Canonical method name plus aliases (e.g. "Rank1" vs "rank1-7b") |
| `base_model` | **RS** → `pipeline.stages[*].model` | One base model per *stage*: rewriter, retriever, reranker. A single `base_model` cannot represent "BM25 + GPT-4 reasoning + Qwen-32B reranker" |
| `system_config` | **R** | The exact row label |
| `row_role` | **R** | `headline` / `variant` / `ablation` / `baseline` |
| `runner` | **R** | Reruns are common, because rerankers are re-run on new first stages |
| `origin` | **R** | Copied baselines are endemic, mostly from BRIGHT's own Table 2 / 3 / 38 |
| `reporting_paper`, `method_paper` | **R** | — |
| `source.supporting_tables` / `contradicting_tables` | **R** | Needed: BRIGHT v4 itself prints BM25 as 14.5 (Table 2) and 14.3 (Table 3 / 41) |

### 1.4 Provenance fields

| IndustryOR field | Class | BRIGHT version |
| :-- | :-- | :-- |
| `paper_id`, `paper_version` | **R** | Versions matter more: BRIGHT v1 / v2 / v4 differ, and DIVER has 5 versions |
| `source_location`, `quoted_cell` | **R** | Plus `quoted_row`, the whole row. Many BRIGHT tables have 13 numeric columns, and a shifted cell is easy to make and hard to see |
| `score` (printed + parsed) | **R** | Scale note: ×100 with one decimal is standard, but a 0–1 scale appears |
| `score_uncertainty` | **R** | Rarely reported |
| `field_evidence` | **R** | — |

### 1.5 Metadata

| IndustryOR field | Class | BRIGHT version |
| :-- | :-- | :-- |
| `inference_budget` | **R** | LLM calls, reasoning tokens, rerank window and stride |
| `code_available` | **R** | — |
| `per_problem_outputs` | **RS** → `run_files_released` | TREC-style run files are the single most useful artefact: they allow re-scoring under corrected qrels (§3.4) |
| `paper_date` | **R**, used by the procedure | Bounds `dataset_revision` (§3.4) |
| `venue`, `found_by`, `adjudication`, `notes`, `contamination_notes` | **R** | — |
| `eval_protocol` (free text) | **R** | — |

**Summary.**

| Class | Count | Fields |
| :-- | --: | :-- |
| R | 24 | status vocabulary; `method`, `system_config`, `row_role`, `runner`, `origin`, `reporting_paper`, `method_paper`, supporting/contradicting tables; `paper_id`, `paper_version`, `source_location`, `quoted_cell`, `score`, `score_uncertainty`, `field_evidence`; `inference_budget`, `code_available`, `paper_date`, `venue`, `found_by`, `adjudication`, `notes` and `contamination_notes` counted as one, `eval_protocol` |
| RS | 11 | `problem_set`, `n_problems`, `answer_key`, `metric`, `grading_overrides`, `sampling_protocol`, `protocol_class`, `test_contact`, `base_model`, `per_problem_outputs`, presumption list |
| NA | 2 | `tolerance`, `tolerance_band` |

---

## 2. BRIGHT-specific fields (new)

### 2.1 Benchmark frame: always required

| Field | Values | Why (failure prevented) |
| :-- | :-- | :-- |
| `scope` | `{kind: dataset, name: <one of 12>}` or `{kind: aggregate, name: avg12 / avg_stackexchange7 / avg_long8 / other:<desc>, members: [...], n_datasets: int, weighting: macro / micro}` | Averages over different subsets are reported under the same "Avg." label (F-A1) |
| `document_setting` | `short` (`documents`, passages) / `long` (`long_documents`, pages) | Different corpus and different gold (`gold_ids` vs `gold_ids_long`) (F-S6) |
| `dataset_revision` | `hf:<sha>`; `pre_correction` (before 2026-11-07, upload unknown); `post_correction` (≥ `c12d445`); `custom:<desc>`; `unknown`. Derived `label_era` ∈ {pre_correction, post_correction} | Labels changed for 42 queries in four datasets. Earlier uploads also changed scores (F-V1, F-V2) |
| `excluded_ids_applied` | `true` / `false` / `unknown` | Not removing the excluded IDs counts near-duplicates as false negatives in leetcode, aops and theoremqa (F-S7) |
| `external_resources` | `none` (closed corpus) / `web_search` / `external_corpus:<desc>` / `unknown` | A system that searches the web or another corpus at query time is not doing BRIGHT's task (F-S8) |

### 2.2 Pipeline frame: identity for system claims, frame for component claims

| Field | Values | Why |
| :-- | :-- | :-- |
| `pipeline.stages[]` | ordered list of `{role, model, model_version, depth, query_input, notes}`, with `role` ∈ `rewriter` / `retriever` / `reranker` / `fusion` / `agent` | One structure represents everything from "BM25" to "BM25 + GPT-4 reasoning → Qwen reranker top-100 → second reranker" |
| `query_formulation` | `{type: original / released_reasoning / own_rewrite / iterative / mixed, generator: <LLM>, generator_version, prompt: bright_default / own / unknown}` | The largest single effect in BRIGHT: BM25 goes from 14.5 to 27.0 with GPT-4 reasoning (F-S1) |
| `first_stage` | `{model, model_version, query_formulation}` for reranker rows | A reranker's score is bounded by its candidates. Rank1 on BM25 vs on ReasonIR top-100 are not the same experiment (F-S2) |
| `rerank_depth` | int, or null for a pure retriever | k = 10 vs 100 moves scores by up to 6 points in BRIGHT Table 3 (F-S3) |
| `reranker_query` | `original` / `same_as_first_stage` / `own_rewrite:<model>` | BRIGHT's `rerank.py` gives the reranker the *original* query even after a reasoning first stage; papers differ (F-S4) |
| `pipeline_class` (derived) | `R`, `QR+R`, `R+RR`, `QR+R+RR`, `multi`, `agentic` | The short label a presentation layer shows and filters on |

### 2.3 New vocabulary for existing concepts

`test_contact`:

| Value | Meaning |
| :-- | :-- |
| `none` | No contact with BRIGHT's test data |
| `synthetic_from_bright_corpus` | Training data generated from BRIGHT's own documents or queries |
| `same_source_training` | Training on the same StackExchange sites, LeetCode or math sources, with no stated decontamination against BRIGHT |
| `tuned_on_test` | Prompts, instructions, k or truncation selected by BRIGHT test score |
| `train_on_test` | Training on BRIGHT test items themselves |
| `unknown` | Not stated and not deducible |

`same_source_training` is not a hard exclusion. It is shown as a warning, and is `uncertain` in the strict view unless the paper states decontamination. Domain overlap is the point of training a reasoning retriever, but StackExchange answer → link pairs from the same sites can include BRIGHT's own posts.

**How contact classes compare** (implemented in `comparability_bright.py`):
- **Hard contact:** `synthetic_from_bright_corpus` or `train_on_test` against any other value gives `no`.
- **Soft contact:** `same_source_training` or `tuned_on_test` against any other value gives `uncertain`, including two rows that share the same soft value. The effect cannot be recovered from the paper.
- **Same hard class:** two rows in the same hard class are compared within that class, in a separate board, as for IndustryOR's test-adapted rows.

**Metadata:** `preprocessing` (query and document truncation, chunking, instruction text), `run_files_released`, `seed_count`.

---

## 3. Field rules that differ from IndustryOR

### 3.1 Scope

| Situation | Verdict |
| :-- | :-- |
| Same single dataset | `yes` |
| Aggregate vs aggregate with the same members and weighting | `yes` |
| Avg over 12 vs avg over any other set (e.g. 11 without Pony, 7 StackExchange) | `no` |
| "Avg." with members not stated, and the paper reports fewer than 12 columns | `unknown`, unless the average can be recomputed from the printed cells. If it can, `strongly_inferred` from the recomputation |

### 3.2 Query formulation (pipeline frame)

| Situation | Verdict |
| :-- | :-- |
| Same type and same generator | `yes` |
| Released `gpt4_reason` vs the paper's own GPT-4 rewrite | `no` for component claims: different text, a different sample, possibly a different prompt |
| Original vs any rewrite | `no` for component claims; identity for system claims |

### 3.3 Reranking (pipeline frame)

For two reranker rows to support a reranker claim, all four must match: the same first-stage model, the same first-stage query formulation, the same depth k and the same reranker query. Otherwise `no`. Unknown depth gives `uncertain`.

**Which rows count as a reranker.**
- **Counts.** The pipeline must *end* in a single reranker. A hybrid or fused first stage *before* the reranker is part of the first stage and is allowed (e.g. ReasonRank over RaDeR + BM25).
- **Does not count, under a reranker claim (`no`):**
  - a reranker whose score is then fused with the first-stage score, as in JudgeRank's 100·S_prob + S_BM25 (F-S5);
  - a cascade of rerankers;
  - an agentic stage.

### 3.3a Document setting

`long_documents` exists only for the 7 StackExchange datasets and Pony. So a 12-dataset average, or a cell from leetcode, aops or either TheoremQA set, is `strongly_inferred` to be `short` even when the paper is silent.

### 3.4 Dataset revision

- **Before the correction.** A paper whose latest version predates 2026-11-07 is `strongly_inferred` to be `pre_correction`. The correction did not exist yet, so post-correction labels are impossible.
- **Which upload.** Which pre-correction upload was used stays `unknown`. v0 treats all pre-correction revisions as **one label era** for comparability. This is a stated policy knob: BRIGHT's own BM25 varies 14.3–14.8 across its versions, so differences under 0.5 points are not resolvable without pinned revisions.
- **Era mismatch.** `pre_correction` vs `post_correction` gives `no`.
- **Re-scoring escape hatch** (as IndustryOR §2.1). A row with released run files may be re-scored under the corrected labels as a new record with `runner: third_party:<us>`.

### 3.5 Selection protocol

As in IndustryOR §2.4, with two additions:
- **Reasoning-LLM rerankers that sample.** Recorded as P1 when one sample is used per query, and P2-k for self-consistency over k samples.
- **Configuration selected on BRIGHT.** Choosing k, the prompt or the fusion weight by BRIGHT test score is `tuned_on_test` under `test_contact`. It is not a protocol class. It is `uncertain` against untuned rows, because its effect cannot be recovered.

---

## 4. Presumptions (inclusive view only, except PB5)

| # | Presumption | Applies when | Does not apply when |
| :-- | :-- | :-- | :-- |
| PB1 | `excluded_ids_applied = true` | The paper uses the official BRIGHT code or harness (MTEB, the BRIGHT repo), or copies BRIGHT's own baselines | The paper uses its own evaluation code and does not mention exclusions |
| PB2 | `selection_protocol = P1` | One number per configuration; no seeds, runs or "best" mentioned | Any mention of runs, seeds, best-of or sampling k |
| PB3 | `external_resources = none` | Retrieval and reranking over the BRIGHT corpus only | Any agent, tool, web or "search" stage |
| PB4 | `test_contact = none` | Zero-shot methods: no training, no prompt or k search reported on BRIGHT | Trained methods that do not state their training data and decontamination |
| PB5 | `relevance_overrides = none` (**both views**, as PR5) | Not mentioned | Any re-judging or added positives |

---

## 5. Minimal record example

This is record `bright-v4-t2-bm25-avg` in `gold.jsonl`, abridged.

```yaml
record_id: bright-v4-t2-bm25-avg
paper: {id: arXiv:2407.12883, version: v4, short_name: BRIGHT}
method: BM25
row_role: baseline
runner: {value: method_authors, status: stated}   # benchmark authors
origin: {value: original, status: stated}
score_printed: "14.5"
source: {table: "Table 2", row: "BM25", column: "Avg.", contradicting_tables: ["Table 3 (14.3)", "Table 41 (14.3)"]}
scope: {value: {kind: aggregate, name: avg12, n_datasets: 12, weighting: macro}, status: stated}
document_setting: {value: short, status: stated}
metric: {value: ndcg@10, status: stated}
dataset_revision: {value: pre_correction, status: strongly_inferred, inference: "v4 dated 2025-03-26 < correction 2026-11-07"}
excluded_ids_applied: {value: true, status: strongly_inferred, inference: "official code asserts exclusion"}
external_resources: {value: none, status: stated}
selection_protocol: {value: {class: P1}, status: weakly_inferred, presumption: PB2}
test_contact: {value: none, status: stated}
pipeline: {stages: [{role: retriever, model: BM25 (gensim LuceneBM25Model k1=0.9 b=0.4)}]}
query_formulation: {value: {type: original}, status: stated}
```
