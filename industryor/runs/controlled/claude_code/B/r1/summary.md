# IndustryOR results across nine papers: summary

I read all nine papers at the stated versions (arXiv HTML) and extracted 277 IndustryOR numbers into `records.jsonl`. That covers headlines, variants, ablations, baselines and copied numbers. Process metrics are left out: code pass rate, formulation pass@1, error-type counts, timing, and gains reported only as deltas.

## Main point: no single leaderboard can be built

The nine papers do not evaluate IndustryOR the same way. They differ on each of the comparability axes:

| Paper | Problem set | Tolerance (band) | Sampling | Test contact |
|---|---|---|---|---|
| OptGraph (2607.27918v1) | 100, original HF release (answer key weakly inferred) | exact match (strict) **and** 5% relative (loose) | not stated | GraphRAG is updated from traces of the benchmark problems themselves (test-time adaptation) |
| ReLoop (2602.15983v6) | 100 (answer key not stated) | 1e-6 relative (strict) | pass@1, greedy | none (weakly) |
| LEAN-LLM-OPT (2601.09635v3) | 100 (answer key not stated) | "matches", rule not stated | not stated | none (weakly) |
| NEMO (2601.21372v3) | standard 100; own curated subset (~85); SIRL-curated set | 1e-6 relative (strict) **plus extra grading overrides** | single run, internal MBR | none (weakly) |
| OptiTree (2510.22192v1) | 100 (answer key not stated) | "equals" (exact match, weakly) | not stated | unclear |
| TriVAL (2605.23966v1) | **99** problems | 1e-6 with (abs(y)+1) denominator (strict) + integral/continuous override | **best of 5 runs** | none (weakly) |
| StepORLM (2509.22558v2) | **42 cleaned** problems | not stated | pass@1; GenPRM rows use reward-model selection | unknown (trained model) |
| COOPA (2606.27611v1) | 100 | **0.1 absolute** (loose) | not stated (COOPA picks the best of k=3 candidates by confidence) | none (weakly) |
| Agora-Opt (2604.25847v1) | **conflicting**: the appendix says 42 validated problems, but every score is a multiple of 1/100 | 5% relative (loose) | pass@1, temperature 0.01 | read-write memory over the tasks it solves (weakly: test-time adaptation) |

Across papers, at least one of problem set, answer key, tolerance or sampling is unknown or different in every pair. So **no cross-paper ranking is valid.** For example, these cannot be ordered against each other:

- OptGraph's 71/81
- TriVAL's 89.9 (best of 5 runs, 99 problems)
- Agora-Opt's 74–83 (5% tolerance, problem set unclear)
- StepORLM+GenPRM's 61.9 (42 problems)
- NEMO's 63 (strict, with overrides)
- COOPA's 76 (0.1 absolute)
- ReLoop's 68 (strict)
- LEAN-LLM-OPT's 65

The same named system also scores very differently depending on who runs it and how:

- **OptiTree:** 48–54 in its own paper; 75.8 and 67.7 in TriVAL; 54–75 in COOPA; 64/71 in OptGraph.
- **SIRL:** 40 in ReLoop, 48 (curated) in NEMO, 52.5 in TriVAL, 38 in Agora-Opt.
- **StepORLM:** 52.4 or 59.5 in its own paper; 40.0 in Agora-Opt.
- **GPT-4o:** 27 in OptiTree, 38.1 in StepORLM, 51 in Agora-Opt.

## Rankings I did make (within comparable groups only, in `rankings.json`)

Only groups where every comparability field is known, the fields agree, and there is no test contact were ranked. All of them are internal to one paper.

1. **NEMO, standard IndustryOR.** Setting: all 100 original problems, uncurated answers, relative error under 1e-6 plus NEMO's three stated exception rules, single run.
   - NEMO with the Claude 4.5 Sonnet coding agent (65.0) ranks above the default NEMO (o3 + Claude 3.7 Sonnet, 63.0).
   - Ablations score 60–62, and retrieval without the diversity term (λ=0) scores 52.
2. **NEMO, its own curated IndustryOR.** Setting: about 85 problems after removing items with invalid ground truth, same grading. The count is only weakly inferred: some scores fit 84, not 85.
   - Sonnet 4.5 (76.4) ranks above the full system (75.0), which ranks above the simpler variants (71.4–73.8).
3. **COOPA across backbones.** Setting: 100 problems, correct if within 0.1 absolute of the original answer, COOPA's k=3 confidence-based selection.
   - GPT-5.2 scores 76; GPT-5 and Gemini-3-Flash 75; o3 73; o4-mini 72; Gemini-2.5-Flash 71; GPT-4.1 69; Qwen3-30B 48.
   - COOPA's baselines (CoE, OptiMUS, OptiTree, OR-LLM-Agent) are not ranked against these numbers, because the paper does not state their sampling protocol.
4. **COOPA's first candidate only (k=1) across backbones**, same grading. GPT-5.2 77; Gemini-3-Flash 75; GPT-5 74; o3 and o4-mini 73; GPT-4.1 67; Gemini-2.5-Flash 66; Qwen3-30B 42.

## Within-paper comparisons the papers report (not ranked by me, because a frame field is unknown)

Each paper reports its own method as best within its own table:

- **OptGraph:** 71 exact / 81 at 5%, above OptiTree's 64 / 71.
- **ReLoop:** improves Claude Opus 4.6 from 66 to 68 and DeepSeek-V3.2 from 50 to 62.
- **LEAN-LLM-OPT:** GPT-4.1 version scores 65, tied with Gemini 3 Pro.
- **OptiTree:** 48 on GPT-4o and 54 on DeepSeek-V3, against an MCTS baseline at 42 and 46.
- **TriVAL:** 89.9 on DeepSeek-V3.2 and 86.9 on GPT-5.1, against OR-LLM-Agent at about 78.
- **StepORLM:** StepORLM+GenPRM scores 61.9 on the 42-problem set. Solver-execution selection reaches 66.7 in Table 2.
- **Agora-Opt:** 74 with GPT-4o + DeepSeek-V3 and 83 with GPT-4o + Gemini-2.5-Pro.

These within-paper comparisons only hold under each paper's own setting.

## Data-quality flags

- **StepORLM** reports base StepORLM at 52.4 in Table 1 but 59.5 in Tables 2 and 3. Several baseline scores (31.2, 41.1, 58.5) cannot be produced from 42 problems.
- **Agora-Opt** says it uses 42 validated IndustryOR problems, but its scores imply 100. For many baselines, the non-IndustryOR columns exactly match StepORLM's tables, while the IndustryOR column differs.
- **NEMO's** curated scores (71.4, 73.8, 75.0) do not fit its stated 85-problem curated set.
- **TriVAL** labels OR-LLM-Agent's 77.8 as best of 5 runs in Table III but as a mean in Table VIII.
- **Copied numbers:**
  - ReLoop copies GPT-4, DeepSeek-R1 and o3 from Chen et al. (SIRL).
  - LEAN-LLM-OPT copies ORLM and OptiMUS from Chen et al. (SIRL).
  - NEMO copies its baselines from their publications or repositories.
  - OptiTree copies Evo-Step and OptMATH from their original papers.
  - StepORLM copies LLMOPT's original-paper score.

  None of these copies states the setting of the source run. They are recorded as `copied_from` with unknown frame fields.
- **OptGraph** describes its 5% tolerance as "adopted from OptiTree", but OptiTree itself states no tolerance.

## Bottom line

Systems that publish high IndustryOR numbers include TriVAL, Agora-Opt (GPT-4o + Gemini), OptGraph (at 5% tolerance), NEMO (curated), COOPA (GPT-5.2) and ReLoop (Claude Opus 4.6). They are measured on different problem sets (42, 85, 99 or 100 problems), at different tolerances (from 1e-6 relative to 5% relative or 0.1 absolute), with different sampling (pass@1 versus best of 5 runs), and some adapt to the test problems. Their order cannot be determined from these papers. A fair comparison would need re-evaluation under one shared setting.
