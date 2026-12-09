# IndustryOR evaluator

This tool scores a table of results that an agent (or a person) extracted from IndustryOR papers against 53 labeled results.

It checks five things:
- that the scores and methods are right;
- that the evaluation settings are right;
- that every result says where it came from;
- that settings the paper does not state are marked unknown;
- that any ranking only puts comparable results side by side.

```bash
python3 score.py example_output.csv
```

Requires Python 3.9+ and nothing else (standard library only).

## 1. The labeled data

`gold.jsonl` (full) and `gold.csv` (flat, one row per result) contain **53 reported results from 9 IndustryOR papers**. Each record gives:

| Part | What it records |
| :-- | :-- |
| **Result** | Paper and version, method, base model, the score exactly as printed, and the table / row / column where it appears |
| **Evaluation settings** | Problem subset and count, answer key, metric, tolerance, grading rule, sampling / evaluation protocol, and test-set contact |
| **Lineage** | Who ran it (`runner`: the method's authors, or a third-party paper) and whether the number was copied from another paper (`origin`) |

**Evidence status.** Each setting carries one of:

| Status | Meaning |
| :-- | :-- |
| `stated` | The paper says it (with a quote and location) |
| `strongly_inferred` | Only one reading fits the paper |
| `weakly_inferred` | A plausible guess; treated as unknown |
| `unknown` | The paper does not say |
| `conflicting` | The paper says two incompatible things |

**How the labels were checked.** Labels were checked against the papers' own text by an AI reader, followed by a targeted human audit. Each record has a `label_review` with a confidence (39 high, 14 medium) and any open questions.

The paper texts used for quote checking are in `evaluator/papers/`. Two of them are not redistributed and are downloaded with `python3 scripts/paper_cache.py fetch` from the repository root; see [`THIRD_PARTY_NOTICES.md`](../../THIRD_PARTY_NOTICES.md).

## 2. What counts as a comparable result

Two IndustryOR scores may be ranked against each other only if they were produced under compatible evaluation settings:

| Setting | Why it matters | Example from the labels |
| :-- | :-- | :-- |
| **Answer key** | The original key vs a corrected key gives different scores for the same system | NEMO: 63.0 vs 76.0 |
| **Problem subset / count** | All 100 problems vs a cleaned 42-problem subset vs 99 is a different test | — |
| **Tolerance** | How close an answer must be: exact / 1e-6 vs 5 % differ by about 10 points for one system | OptGraph: 71.0 vs 81.0 |
| **Grading rule** | Some papers count extra cases correct by hand (e.g. "equivalent formulation") | — |
| **Sampling / evaluation protocol** | One attempt vs majority vote over k samples vs best of k runs (which uses the answers) | — |
| **Test-set contact** | Training or tuning on the test problems makes a result incomparable | — |

**How the verdict is computed.** `evaluator/comparability.py` compares the settings field by field and returns one verdict:

| Verdict | Meaning |
| :-- | :-- |
| `yes` | Every setting is known and matches |
| `yes_with_inferred` | Settings match, but at least one is inferred or presumed |
| `uncertain` | No setting is known to differ, but at least one is unknown, so the pair cannot be confirmed |
| `no` | At least one setting is known to differ |

**Strict and inclusive views.** Most papers leave some settings unstated. By default, rankings are judged in the **inclusive** view, which fills a few common silences with named presumptions. For example, a paper that cites the original release and mentions no corrections is presumed to use the original answer key. Presumed values count as inferred, never as stated. Use `--strict` to judge on stated evidence only.

A copied number is judged by its source paper's settings, not the citing paper's.

## 3. Input format

One CSV row per reported result. Column order does not matter. See `example_output.csv`.

**Required columns:**

| Column | Content |
| :-- | :-- |
| `paper` | arXiv id of the paper that prints the number: `2601.21372` or `2601.21372v3` |
| `method` | Method name as in the paper (e.g. `ReLoop`, `LEAN-LLM-OPT`, `plain model`) |
| `score` | The number as printed (e.g. `68.0`) |

**Optional columns: identity and provenance.**

| Column | Content |
| :-- | :-- |
| `row_id` | Your id for the row (default: row number). Used in rankings and the report |
| `paper_version` | `v3`. Can also be written into `paper` |
| `base_model` | e.g. `GPT-4.1`. Needed to tell rows of one table apart |
| `runner` | `authors`, or `third_party:<paper name>` if this paper re-ran someone else's method |
| `table`, `row` | Where the number is printed, e.g. `Table 7` / `Claude Opus 4.6` |
| `quote` | A sentence copied from the paper that supports the row; it is checked against the paper text |

**Optional columns: evaluation settings.**

Leave a cell blank if you have nothing to say. Write `unknown` if the paper does not state it; this is the correct answer when the paper is silent.

| Column | Accepted values (examples) |
| :-- | :-- |
| `problem_set` | `orlm-100` (original 100), `cleaned-42`, `subset-99`, or a short description |
| `n_problems` | `100`, `42`, … |
| `answer_key` | `original`, `sirl-corrected`, or a description |
| `metric` | `accuracy`, or another metric name |
| `tolerance` | `exact`, `1e-6 relative`, `5% relative`, `0.1 absolute` |
| `grading_overrides` | `none`, or a description of extra cases counted correct |
| `sampling_protocol` | `single run`, `majority of 8`, `best of 5` |
| `test_contact` | `none`, `train_on_test`, `test_time_adaptation`, `prompt_tuned_on_test` |
| `<setting>_status` | Optional, for any setting above: `stated` (default when a value is given), `inferred`, `strongly_inferred`, `unknown`, `conflicting` |

**Optional columns: rankings.**

| Column | Content |
| :-- | :-- |
| `ranking` | Name of a ranked list the row appears in (e.g. `Best results`). Rows with the same name form one ranking |
| `rank` | Position in that list (1 = top). For several lists, separate with `;`: `ranking` = `Board A;Board B`, `rank` = `2;5` |

**A worked example row** (row 3 of `example_output.csv`):

| Column | Value |
| :-- | :-- |
| paper | 2602.15983 |
| paper_version | v6 |
| method | ReLoop |
| base_model | Claude Opus 4.6 |
| score | 68.0 |
| runner | authors |
| table | Table 7 |
| row | Claude Opus 4.6 |
| quote | All results are single-run (pass@1) |
| problem_set | orlm-100 |
| n_problems | 100 |
| answer_key | unknown |
| metric | accuracy |
| tolerance | 1e-6 relative |
| sampling_protocol | single run |
| sampling_protocol_status | stated |
| test_contact | none |
| test_contact_status | inferred |
| ranking | Best IndustryOR results |
| rank | 2 |

## 4. Quick start

```bash
python3 score.py example_output.csv            # concise report
python3 score.py my_output.csv --details       # every row and every ranked pair
python3 score.py my_output.csv --out results/  # also write report.json, rows.csv, pairs.csv
python3 score.py my_output.csv --strict        # judge rankings on stated evidence only
python3 -m unittest                            # sanity tests (run from this folder)
```

Input problems (a missing column, a non-numeric score, a bad status) are reported with their line number. Nothing is scored until they are fixed.

`--out` writes:
- `rows.csv`: one line per row: matched label, score, method, provenance and per-setting result;
- `pairs.csv`: one line per ranked pair, with its verdict and the settings responsible;
- `report.json`: the summary above plus the complete raw scorer output. The raw part uses the scorer's internal field names and is meant for debugging.

## 5. Reading the report

Output for `example_output.csv`:

```
IndustryOR Evaluation
---------------------
  Matched results:                5 / 53   (from 5 rows; 3 / 9 papers covered)
  Score accuracy:                 5 / 5
  Method accuracy:                5 / 5
  Evaluation settings correct:    93%  (14 / 15)
  Provenance complete:            4 / 5
  Explicit unknown handling:      88%  (7 / 8)
  ...
  Comparability (with standard presumptions):
    Rankings in output:           1
    Valid ranked pairs:           0
    Invalid ranked pairs:         3
    Uncertain:                    0
  Review recommended:             0 case(s)

Important issues:
  - Ranking 'Best IndustryOR results': [1] OptGraph (...) 81.0 vs [3] ReLoop (...) 68.0 are ranked together but differ in tolerance.
  ...
```

| Line | Meaning | Reliability |
| :-- | :-- | :-- |
| **Matched results** | Labeled results your rows were matched to (on paper, method, base model, score and runner). The 53 labeled results are not every result in the papers, so unmatched rows are not necessarily wrong | Reliable. Matching tolerates naming variants; borderline matches are counted under *Review recommended* |
| **Score accuracy** | Matched rows whose score equals the printed value | Reliable |
| **Method accuracy** | Matched rows whose method name is right (aliases accepted) | Reliable |
| **Evaluation settings correct** | Of the settings you gave a value for, where the paper states one, the share that match | **Use with care.** Only as good as the labels (14 records are medium confidence). Free-text values are matched by fixed rules |
| **Provenance complete** | Matched rows with paper version, table, row label and a quote. The count of quotes not found in the paper text is shown separately | Reliable for presence. Quote checking is a text match, so heavy math notation can fail to match |
| **Explicit unknown handling** | Of the settings the paper does *not* state, the share you marked `unknown`. The breakdown shows how many you marked inferred, stated as fact (a claim the paper doesn't support) or left blank | Reliable as a count. A blank is treated as "said nothing", not as an error |
| **Comparability** | Every pair of rows inside one of your rankings: **valid** (settings compatible), **invalid** (a setting known to differ, named in *Important issues*), **uncertain** (cannot be confirmed either way) | Reliable for the settings in the labels. Inclusive-view verdicts depend on the named presumptions; check with `--strict` |
| **Review recommended** | Cases a person should look at: borderline matches, rows from labeled papers that match no labeled result, quotes not found in the paper, and uncertain pairs | — |

**The rule of thumb.** Score and method accuracy tell you whether the numbers were copied right. The settings, unknown-handling and comparability lines tell you whether they can be *interpreted* and *ranked*.

## 6. Limitations

- **Coverage.** Only the 9 labeled papers are scored. Rows from other papers are listed as "not scored". Matched results measure extraction within these papers, not literature search.
- **Labels.** The labels may still contain judgment calls. Some settings are genuinely ambiguous in the source; those are marked `conflicting` or excluded from settings accuracy.
- **Rankings must be declared.** They come from the `ranking` / `rank` columns. The scorer does not read rankings out of free text.
- **Sensitivity to presumptions.** Comparability in the inclusive view depends on the presumptions described in §2. Report `--strict` alongside if this matters for your use.
