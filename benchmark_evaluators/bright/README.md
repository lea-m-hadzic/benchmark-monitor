# BRIGHT evaluator (pilot)

[BRIGHT](https://arxiv.org/abs/2407.12883) is a reasoning-intensive retrieval benchmark: 12 datasets, scored with nDCG@10. This folder provides two things:
- **79 labeled BRIGHT results** with their evaluation settings and evidence.
- **A comparability checker.** For any results you rank against each other, it says whether that ranking is legitimate, and if not, which setting differs.

> **Pilot status.** The labels were extracted from the papers and machine-checked against the PDFs, but **they have not completed human sign-off**. Do not treat them as final ground truth.
>
> **No extraction scoring yet.** BRIGHT does not yet have a matcher, so it **does not score extraction accuracy** the way the IndustryOR evaluator does (§5).

```bash
python3 score.py example_output.csv
```

Requires Python 3.9+ and nothing else.

## 1. The labeled data

`gold.jsonl` (full) and `gold.csv` (flat) contain **79 reported results from 7 papers**: the BRIGHT paper (three arXiv versions), JudgeRank, Rank1, ReasonIR, RaDeR, ReasonRank and DIVER.

**What each record gives:**

| Part | Contents |
| :-- | :-- |
| **Result** | Paper and version, method, the score as printed, table / row / column, and the full quoted table row |
| **Evaluation settings** | Each with a status (`stated` / `strongly_inferred` / `weakly_inferred` / `unknown` / `conflicting`) and a quote or the reasoning behind it |
| **Pipeline** | `pipeline.stages`: an ordered list of rewriter / retriever / reranker / fusion stages, with models, plus a short `pipeline_class` |
| **Lineage** | `runner` (who ran it) and `origin` (original, or copied from which paper) |

Every record also has `label_status: pilot_pending_human_signoff`.

## 2. What counts as a comparable result

BRIGHT results are only comparable when these match:

| Setting | Why it matters (examples from the labels) |
| :-- | :-- |
| **Dataset / average** (`scope`) | One dataset vs the 12-dataset average (`avg12`) vs other averages are different tests |
| **Corpus setting** (`document_setting`) | Passages (`short`, the standard) vs whole web pages (`long`). They have different gold labels and usually a different metric (recall@1) |
| **Metric** | nDCG@10 vs recall@1 vs … |
| **Dataset revision** | Relevance labels were corrected on 2026-11-07. Papers before that date use the earlier labels |
| **Excluded-document handling** | BRIGHT's official evaluation removes listed near-duplicate documents for LeetCode, AoPS and TheoremQA. Not doing so changes those scores |
| **External resources** | Ranking only BRIGHT's corpus vs searching the web or running an agent |
| **Benchmark-data contact** | Was the system trained on BRIGHT's own documents (`synthetic_from_bright_corpus`, e.g. ReasonIR, ReasonRank), on BRIGHT's source sites (`same_source_training`), or tuned on BRIGHT test scores (`tuned_on_test`, e.g. Rank1 early-stops on BRIGHT biology)? |
| **Selection protocol** | One run vs best-of / voting |

**Additional settings depend on the claim type** (`--claim`):

| Claim type | What it claims | Additional settings that must match |
| :-- | :-- | :-- |
| `system` (default) | "This pipeline scores higher than that one" | None: pipeline differences are allowed and shown |
| `retriever` | "This retriever beats that one" | Both rows must be retriever-only, with the same **query formulation** (original query vs an LLM rewrite). With BM25, a GPT-4 rewrite moves the score from 14.5 to 27.0 |
| `reranker` | "This reranker beats that one" | Both rows must end in a reranker, with the same **first-stage retriever** and its query formulation, the same **rerank depth** (top-k), and the same **query given to the reranker**. Rank1-32B scores 29.4 over BM25 and 28.34 over ReasonIR |

**Verdicts** are the same as for IndustryOR: `yes`, `yes_with_inferred`, `uncertain` and `no`, with the settings responsible.

**Two views:**
- The default **inclusive** view applies a few named presumptions (e.g. one run when no runs are mentioned).
- `--strict` uses stated evidence only.

A copied number is never compared directly: compare the record it was copied from.

## 3. Input format

One CSV row per result. See `example_output.csv`.

**Required columns:**

| Column | Content |
| :-- | :-- |
| `paper` | arXiv id, e.g. `2504.20595` |
| `method` | Method name |
| `score` | The number as printed |
| `scope` | `avg12`, `avg_stackexchange7`, `avg_long8`, or one dataset: `biology`, `earth_science`, `economics`, `psychology`, `robotics`, `stackoverflow`, `sustainable_living`, `leetcode`, `pony`, `aops`, `theoremqa_questions`, `theoremqa_theorems` |

**Optional columns: identity.**

| Column | Content |
| :-- | :-- |
| `row_id` | Your id for the row |
| `label_id` | The `record_id` of the labeled result this row reports, if you know it. A linked row's score is checked, and its pairs are judged on the **labeled** settings rather than on the row's own |
| `paper_version` | e.g. `v4` |
| `table`, `row` | Where the number is printed |

**Optional columns: settings.** Leave a cell blank if you have nothing to say; write `unknown` if the paper doesn't say.

| Column | Accepted values |
| :-- | :-- |
| `metric` | `ndcg@10`, `recall@1`, … |
| `document_setting` | `short` / `long` |
| `dataset_revision` | `pre_correction`, `post_correction`, or `hf:<commit>` |
| `excluded_ids_applied` | `yes` / `no` |
| `external_resources` | `none`, `web_search`, or a description |
| `test_contact` | `none`, `synthetic_from_bright_corpus`, `same_source_training`, `tuned_on_test`, `train_on_test` |
| `selection_protocol` | `single`, `majority <k>`, `best of <k>` |
| `query_formulation` | `original`, `released:gpt4` (BRIGHT's released GPT-4 rewrites), `own:<llm>`, `iterative:<llm>` |
| `<setting>_status` | Optional: `stated` (default), `inferred`, `strongly_inferred`, `unknown`, `conflicting` |

**Optional columns: pipeline and reranking.**

| Column | Content |
| :-- | :-- |
| `pipeline` | Stages joined by `>`, each `role:model`, e.g. `rewriter:gpt-4 > retriever:BM25 > reranker:Rank1-32B`. Roles: rewriter, retriever, reranker, fusion, agent. Needed for `--claim retriever` / `reranker` |
| `first_stage`, `first_stage_query` | For reranker rows: the retriever that produced the candidates, and its query formulation. **Model names are compared exactly**, so use the same name for the same retriever |
| `rerank_depth` | Integer k |
| `reranker_query` | `original`, or another description |

**Optional columns: rankings.** `ranking` and `rank`, as in the IndustryOR evaluator.

## 4. Quick start

```bash
python3 score.py example_output.csv                    # comparability of your rankings, system claim
python3 score.py example_output.csv --claim retriever  # ...for a retriever claim
python3 score.py example_output.csv --details          # every ranked pair, with reasons
python3 score.py --labels                              # how much of the labeled set is rankable at all
python3 -m unittest                                    # sanity tests (run from this folder)
```

**Example output, abridged:**

```
BRIGHT Evaluation (pilot labels: see README)
  Rows read:                          5
  Rows linked to a labeled result:    4
  Linked rows with correct score:     4 / 4
  Not checked:                        extraction accuracy of unlinked rows (no BRIGHT matcher yet)

  Comparability for claim type 'system' (with standard presumptions):
    Valid ranked pairs:               1
    Invalid ranked pairs:             7
    Uncertain:                        2
Important issues:
  - Ranking 'Best on BRIGHT': [1] ReasonIR-8B 29.9 vs [3] BM25 with GPT-4 reasoning queries 27.0 differ in benchmark-data contact.
  - Ranking 'Best on BRIGHT': [4] BM25 14.5 vs [5] gte-Qwen1.5-7B-instruct (long documents) 27.8 differ in corpus setting, metric, dataset / average.
```

## 5. Reading the report

| Line | Meaning | Reliability |
| :-- | :-- | :-- |
| **Linked rows with correct score** | For rows with a `label_id`: does the score equal the labeled score? | Exact comparison. Only as good as the pilot labels |
| **Valid / invalid / uncertain ranked pairs** | For every pair of rows in one of your rankings: is the comparison legitimate for the chosen claim type? Invalid pairs name the setting that differs | The logic is tested on all labeled pairs. Verdicts for unlinked rows rely on the settings *you* wrote, which are not checked against the paper |
| **`--labels` summary** | For each claim type: how many labeled results can be ranked against at least one other, and what most often blocks it | Pilot labels |

**Not reported, because it is not implemented for BRIGHT:**
- matched results;
- method accuracy;
- settings accuracy;
- provenance completeness;
- unknown handling.

## 6. Limitations

- **The labels are a pilot.** 79 results from 7 hand-picked papers, AI-extracted and machine-checked, **pending human sign-off**. Several calls are open, for example whether papers evaluated through MTEB removed BRIGHT's excluded documents.
- **No matcher.** Rows are linked to labeled results only through `label_id`. Unlinked rows are checked only for whether their own declared settings are mutually comparable.
- **Policy choices:**
  - All dataset uploads before the 2026-11-07 label correction count as one revision.
  - Training on BRIGHT's own documents gives `no` against other systems.
  - Training on BRIGHT's source sites, or tuning on its test scores, gives `uncertain`.
  - A reranker whose score is then fused with the first-stage score does not count as a reranker.
- **Little is rankable even in the labels.** On stated evidence alone, no two labeled results are rankable (`python3 score.py --labels --strict`). Most follow-up papers do not say whether excluded documents were removed.
