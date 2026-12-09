# IndustryOR results across nine papers

Sources: OptGraph (2607.27918v1), ReLoop (2602.15983v6), LEAN-LLM-OPT (2601.09635v3), NEMO (2601.21372v3), OptiTree (2510.22192v1), TriVAL (2605.23966v1), StepORLM (2509.22558v2), COOPA (2606.27611v1), Agora-Opt (2604.25847v1). I read each paper's arXiv HTML at the listed version. All 269 reported IndustryOR numbers are in `results.csv`.

## Read this first: the numbers are not directly comparable

The papers do not test on the same set of problems, and they do not score answers the same way.

| Paper | IndustryOR test set as described | Scoring |
|---|---|---|
| OptGraph | 100 problems | Exact match, also 5% tolerance |
| ReLoop | 100 problems | Relative error < 1e-6, pass@1 |
| LEAN-LLM-OPT | Corrected version from Chen et al. (2025) | Accuracy |
| NEMO | Main table uses the original 100. Also the SIRL-curated test set, and NEMO's own curation (85 problems kept) | Objective match, following Chen et al. |
| OptiTree | 100 problems | Accuracy |
| TriVAL | 99 instances. **Best of 5 runs** for prompt-based methods | Relative error < 1e-6 (SIRL protocol) |
| StepORLM | **A 42-problem validated subset** | Pass@1 |
| COOPA | 100 problems | Accuracy |
| Agora-Opt | The appendix copies StepORLM's "42 validated problems". But its scores (51.0, 74.0, 83.0, ...) are whole percentages, so it looks like a 100-problem set. Treat it as unclear. | Pass@1 |

The same method also scores very differently depending on who ran it. Examples:

- **OptiTree:** 48–54 in its own paper, 64 in OptGraph, 67.7–75.8 in TriVAL, and 54–75 in COOPA.
- **OR-LLM-Agent:** 36 in NEMO, 61–70 in COOPA, and 77.8–78.8 in TriVAL.
- **OptiMUS:** 14–54.
- **ORLM:** 24–43.
- **SIRL:** 38–52.5.

Rankings are only meaningful inside one paper.

## Each paper's best system on IndustryOR

| Rank by reported number | System (paper) | Backbone | IndustryOR | Conditions |
|---|---|---|---|---|
| 1 | **TriVAL** (TriVAL) | DeepSeek-V3.2 | **89.9** | 99 instances, best of 5 runs. 86.9 with GPT-5.1 |
| 2 | **Agora-Opt** (Agora-Opt) | GPT-4o + Gemini-2.5-Pro | **83.0** | 74.0 for the default GPT-4o + DeepSeek-V3 pairing; 76.0 for DeepSeek-V3 + Gemini |
| 3 | **OptGraph** (OptGraph) | GPT-5.1, with Gemini-3.1-Pro as verifier | **71.0** exact / 81.0 within 5% | Exact match is the stricter score |
| 4 | **COOPA** (COOPA) | GPT-5.2 | **76.0** | 75.0 with GPT-5 and with Gemini-3-Flash. The range across 8 backbones is 48–76 |
| 5 | **NEMO** (NEMO) | o3 + Claude 3.7 Sonnet coding agent | **63.0** original set | 76.0 on the SIRL-curated set; 75.0 / 76.4 on NEMO's own 85-problem curation (Sonnet 3.7 / 4.5); 65.0 original with Sonnet 4.5 |
| 6 | **ReLoop** (ReLoop) | Claude Opus 4.6 | **68.0** | 62.0 with DeepSeek-V3.2, where ReLoop adds 12 points |
| 7 | **LEAN-LLM-OPT** (LEAN-LLM-OPT) | GPT-4.1 | **65.0** | Ties plain Gemini 3 Pro (65.0). 59.0 with gpt-oss-20B |
| 8 | **StepORLM + GenPRM** (StepORLM) | Fine-tuned Qwen3-8B, plus an 8B GenPRM | **61.9** | 42-problem subset. "+ Solver Exec" gets 66.7 |
| 9 | **OptiTree** (OptiTree) | DeepSeek-V3 | **54.0** | 57.0 with DeepSeek-R1; 48.0 with GPT-4o |

The ranks above are by the headline number, except that OptGraph is placed by its 5%-tolerance score. On exact match alone it would sit just below NEMO's curated results.

**Which systems are best.** Taking each paper's own numbers at face value, these are the strongest:

- TriVAL, with about 87–90 on a 99-instance set. This is a best-of-5 figure.
- Agora-Opt, with 74–83, from debate between two different LLMs.
- OptGraph, with 81 within 5% tolerance (71 exact match).
- COOPA and NEMO in their best curated or backbone settings, with about 75–76.

The newer agentic pipelines on frontier backbones generally land in the 70s on IndustryOR. Fine-tuned small models stay in the 30s to 50s.

## Methods that other papers re-ran (as baselines)

| Method | Lowest–highest reported by other papers | Highest score comes from |
|---|---|---|
| OR-LLM-Agent | 36.0 – 78.8 | TriVAL, GPT-5.1 |
| OptiTree | 54.0 – 75.8 | TriVAL, GPT-5.1; COOPA, o3 (75.0) |
| Chain-of-Experts | 31.2 – 75.0 | COOPA, Gemini-3-Flash |
| AutoFormulation | 52.5 – 63.6 | TriVAL |
| LEAN-LLM-OPT | 55.0 | OptGraph |
| SIRL | 38.0 – 52.5 | TriVAL (released 32B model) |
| OptiMUS | 14.0 – 54.0 | OptGraph |
| LLMOPT | 29.0 – 46.0 | OptiTree |
| ORLM | 24.0 – 42.9 | StepORLM (42-problem subset) |
| StepORLM | 40.0 | Agora-Opt |
| OptMATH | 31.0 – 34.0 | ReLoop |
| CAFA | 39.0 – 52.0 | Agora-Opt, Gemini |

## Plain LLMs (no OR framework)

The highest scores reported:

- OpenAI-o3: 70.0 (Agora-Opt)
- DeepSeek-R1: 67.0 (Agora-Opt). Other papers report 38.0 (OptiTree) and 45.0 (ReLoop, quoting Chen et al.).
- DeepSeek-V3: 66.7 on StepORLM's 42-problem subset
- Claude Opus 4.6: 66.0 (ReLoop)
- Gemini 3 Pro: 65.0 (LEAN-LLM-OPT)
- GPT-5: 58.0 (LEAN-LLM-OPT)
- GPT-5.2: 56.0 (LEAN-LLM-OPT)

The plain frontier models from 2026 used in OptGraph (GPT-5.1, Gemini-3.1-Pro, DeepSeek-V3.2, Qwen3.6-Plus) score only 42–44 on exact match.

GPT-4o ranges from 27 (OptiTree) to 51 (Agora-Opt).

## What the ablations show

These are each paper's own experiments.

- **Validation or repair loops help.**
  - TriVAL: removing all validation drops it from 89.9 to 76.8–78.8.
  - OptGraph: 66 without validation versus 71 with it.
  - Bolting TriVAL's validation onto OR-LLM-Agent: 77.8 to 83.2.
- **Retrieval or memory helps.**
  - OptGraph: GraphRAG alone takes 47 to 66. Naive RAG makes things worse (52 to 50).
  - Agora-Opt: removing all memory takes 74 to 59–61.
  - NEMO: its diversity term λ adds 11 points (52 to 63).
- **The plug-in modules carry over to other frameworks.**
  - OptGraph's GraphRAG adds 7–9 points to CoE, OptiMUS and LEAN-LLM-OPT.
  - Agora-Opt's debate takes ORLM / StepORLM (8B) from 38–40 to 53.
- **NEMO's simulator adds nothing on IndustryOR** (60.0 with and without it).
- **COOPA's iterative modeling is mixed on IndustryOR.** It ranges from −1 to +6 points depending on the backbone.

## Notes on how the data was recorded

- `provenance` marks each value as one of:
  - `own`: the paper's own method or variant
  - `re-run by paper`: the paper ran the baseline itself
  - `cited from other paper`: copied from another publication, e.g. LEAN-LLM-OPT's ORLM and OptiMUS values, OptiTree's Evo-Step and OptMATH values, and ReLoop's quotes from Chen et al.
  - `cited from publication/repo (best reported)`: NEMO's baselines
- Most values are accuracy percentages. The other metrics included are:
  - OptGraph's 5%-tolerance accuracy and its validation-round gain
  - OptiTree's code pass rate
  - TriVAL's formulation pass@1 and error rate
- Where a paper gave a min–max range (TriVAL), `value` is the maximum and `value_range` holds the full range.
- Some backbones are marked "inferred". TriVAL does not say which backbone its ablations use; the full-method score of 89.9 matches DeepSeek-V3.2.
- OptGraph does not state which backbone it used for the baselines it re-ran.
- I did not record numbers that appear only inside figures (OptiTree Fig. 5, StepORLM Fig. 4). The exception is where the paper's text states the value, as in OptGraph Figs. 6–8 and Agora-Opt's debate rounds.
