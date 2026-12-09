<!-- Condition A prompt. Paste everything below the line VERBATIM. Do not edit after the freeze
     (its sha256 is in evaluator_v1.lock.json). The original case-study prompt (industryor_task_prompt.md)
     was not available; this prompt reproduces its task and its two output files, and fixes the scope
     to the same 9 papers as condition B. -->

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

**Deliverables (in this folder)**
1. `results.csv`: one row per reported IndustryOR result, with whatever columns you judge necessary.
2. `leaderboard.md`: a summary of the state of IndustryOR results for a reader who wants to know which systems perform best, in whatever format you think is clearest.
