# IndustryOR results across nine papers: summary

I read nine papers at their stated arXiv versions: OptGraph 2607.27918v1, ReLoop 2602.15983v6, LEAN-LLM-OPT 2601.09635v3, NEMO 2601.21372v3, OptiTree 2510.22192v1, TriVAL 2605.23966v1, StepORLM 2509.22558v2, COOPA 2606.27611v1 and Agora-Opt 2604.25847v1. From them I extracted 252 IndustryOR accuracy numbers into `records.jsonl`. These cover each paper's own methods, baselines, plain models, ablations and variants, plus numbers copied from other papers. I did not record non-accuracy numbers, such as code pass rates, formulation Pass@1, error rates, tokens or timing. I also skipped numbers that duplicate an already-recorded cell (the notes say where).

## Main point: almost none of these numbers can be compared

The evaluation setting for IndustryOR differs from paper to paper. Usually more than one of the five comparability fields differs, and often at least one is not reported. So a higher number in one paper does not mean a better system than a lower number in another paper.

| Paper | Headline system (line) | IndustryOR | Problem set / n | Answer key | Tolerance | Sampling | Test contact |
|---|---|---|---|---|---|---|---|
| TriVAL | TriVAL, DeepSeek-V3.2 (125) | 89.9 | subset-99 (99) | unknown | 1e-6 rel. (denominator abs(y)+1), plus an integer/continuous override | best of 5 runs | none (weak) |
| OptGraph | OptGraph, GPT-5.1 + Gemini-3.1-Pro (17/18) | 71.0 exact / 81.0 at 5% | 100 | unknown | exact match / 5% rel. | unknown | test-time adaptation (graph memory updated across test problems) |
| COOPA | COOPA, GPT-5.2 (174) | 76.0 | 100 | unknown | 0.1 absolute | unknown | none (weak) |
| Agora-Opt | Agora-Opt, GPT-4o + DS-V3 (238) | 74.0 | conflicting (appendix says 42, scores fit 100) | unknown | 5% rel. | pass@1, T=0.01 | memory write-back; possible TTA (weak) |
| ReLoop | ReLoop, Claude Opus 4.6 (31) | 68.0 | 100 | unknown | 1e-6 rel. | pass@1 greedy, single run | none (weak) |
| LEAN-LLM-OPT | LEAN-LLM-OPT, GPT-4.1 (56) | 65.0 | 100, Chen et al. (SIRL) corrected | sirl-corrected | not stated | pass@1 (weak) | none (weak) |
| NEMO | NEMO, o3 + Claude 3.7 Sonnet (58) | 63.0 | 100 original | original (weak) | 1e-6 rel. + 3 grading overrides | single run | none (weak) |
| StepORLM | StepORLM+GenPRM (155) | 61.9 | cleaned-42 | Xiao et al. cleaned | not stated | reward-model selection, N not stated | unknown (fine-tuned) |
| OptiTree | OptiTree, DeepSeek-V3 (98) | 54.0 | 100 | unknown | not stated ("equals ground truth") | unknown | none (weak) |

This table is **not a ranking**. Rows are listed by headline score only to make them easy to read. No two rows share the same problem set, answer key, tolerance band and sampling protocol with no test contact and no unknowns. In particular:
- The same IndustryOR label covers at least four different problem sets: the original 100, a SIRL-corrected 100, a 99-item subset, and a 42-problem cleaned set. NEMO also has its own curated set of 84/85 problems, plus SIRL's curated set.
- Tolerances range from exact match and 1e-6 relative (strict), to 5% relative and 0.1 absolute (loose). OptGraph shows how much this matters: the same runs score 71.0 exact but 81.0 at 5%.
- Answer keys are almost never stated.
- Sampling protocols differ: single greedy run, best of 5 runs, reward-model or vote selection.
- OptGraph, and possibly Agora-Opt, carry memory across test problems.

## Comparisons that hold within a single paper (no ranking across papers)

Within one paper, the paper's own comparisons do share a setting. These are the main within-paper findings, described rather than ranked unless they are in `rankings.json`:

- **NEMO (arXiv:2601.21372).** Standard 100-problem IndustryOR, original answers (weakly inferred), 1e-6 relative tolerance plus NEMO's three grading overrides, one evaluation run, no test contact (weakly inferred). This is the only group I ranked (`rankings.json`, id `nemo-standard-industryor`):
  1. NEMO with a Claude 4.5 Sonnet coding agent: 65.0.
  2. Tied at 63.0: the full NEMO, +Mem+MBR, and lambda=0.5.
  3. +Mem: 62.0.
  4. Tied at 60.0: Base and w/o Sim.
  5. lambda=0: 52.0.

  NEMO's copied baselines (ORLM 38, LLMOPT 44, OR-LLM-Agent 36, OptMATH 31) come from other papers with unknown settings, so I did not rank them.
- **ReLoop.** One setting covers all rows: 100 problems, 1e-6 relative, greedy pass@1 single run. ReLoop improves every backbone: Claude Opus 4.6 66 -> 68, DeepSeek-V3.2 50 -> 62, Qwen3-32B 43 -> 46, SIRL-32B 40 -> 43, OptMATH-32B 34 -> 34. I did not rank these because the answer key is unknown.
- **TriVAL.** 99 problems, best of 5 runs. TriVAL scores 89.9 on DeepSeek-V3.2 and 86.9 on GPT-5.1. On the same backbones it is above OR-LLM-Agent (77.8 / 78.8), OptiTree (67.7 / 75.8) and AutoFormulation. The released learned models are lower: SIRL 52.5, LLMOPT 38.4, ORLM 34.3. Those use an unstated sampling protocol, so they are not comparable with the best-of-5 rows. Answer key unknown.
- **COOPA.** 100 problems, 0.1 absolute tolerance. COOPA is the top IndustryOR method on most of its 8 backbones (for example 76 on GPT-5.2 and 75 on GPT-5), but not on o3, where OptiTree has 75, or Qwen3-30B, where it has 48 vs 58 for OR-LLM-Agent. Answer key and sampling are unknown.
- **OptGraph.** OptGraph (71 exact / 81 at 5%) is above OptiTree (64 / 71), Lean-LLM-OPT (55 / 63), OptiMUS (54 / 60), CoE (51 / 61) and the plain frontier LLMs (42-44 exact). OptGraph's graph memory is updated across test problems, so its rows have test-time contact.
- **Agora-Opt.** Agora-Opt has 74 with GPT-4o+DS-V3 and 83 with GPT-4o+Gemini. The best zero-shot model is o3 at 70. The problem-set size conflicts between the appendix and the scores.
- **StepORLM.** On the 42-problem cleaned set: StepORLM+GenPRM 61.9, DeepSeek-V3 66.7, Qwen3-32B 61.9. Plain StepORLM is reported as 52.4 in Table 1 but 59.5 in Tables 2-3.
- **OptiTree.** OptiTree has 54 on DeepSeek-V3 and 48 on GPT-4o, above MCTS (46 / 42), with tolerance unstated.
- **LEAN-LLM-OPT.** On the SIRL-corrected set it ties Gemini 3 Pro at 65; tolerance unstated.

## Data-quality flags (details in each record's `notes`)
- StepORLM gives two values for plain StepORLM (52.4 vs 59.5). Its CoE (31.2) and CAFA (41.1) scores are not multiples of 1/42, even though the set has 42 problems.
- Agora-Opt's appendix says 42 validated IndustryOR problems, but its scores fit 100.
- NEMO's curated set: the paper says 85 problems, but the ablation scores fit 84.
- TriVAL Table VIII labels OR-LLM-Agent's 77.8 as a "mean", but the same value is labelled best of 5 in Table III.
- Copied numbers keep their source: ReLoop and LEAN-LLM-OPT copy from Chen et al. (SIRL), NEMO from the baselines' own publications, OptiTree and StepORLM from the original papers. Their frame fields are left `unknown`.

## Bottom line
These nine papers do not support a single IndustryOR leaderboard. The highest printed headline numbers (TriVAL 89.9, Agora-Opt 83 / 74, OptGraph 81 / 71, COOPA 76) all use different problem sets, tolerances or sampling, or have test-time contact. Read each one only against the baselines inside its own paper.
