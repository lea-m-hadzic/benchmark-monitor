# IndustryOR: reported results across nine papers

Sources: OptGraph (2607.27918v1), ReLoop (2602.15983v6), LEAN-LLM-OPT (2601.09635v3), NEMO (2601.21372v3), OptiTree (2510.22192v1), TriVAL (2605.23966v1), StepORLM (2509.22558v2), COOPA (2606.27611v1), Agora-Opt (2604.25847v1). Every number below comes from the arXiv HTML of these versions. All 279 extracted rows are in `results.csv`.

## The main caveat: these numbers are not on one scale

The papers report "IndustryOR accuracy" under different protocols, so a cross-paper ranking is only a rough guide.

| Paper | Problem set | Correctness criterion | Other protocol notes |
|---|---|---|---|
| OptGraph | 100 | exact match, and separately 5% tolerance | baselines run from released code; backbone not stated |
| ReLoop | 100 | relative error < 1e-6 (strictest) | greedy decoding, pass@1 |
| LEAN-LLM-OPT | 100 | not restated | ORLM/OptiMUS cited from Chen et al. 2025 |
| NEMO | 100 "Standard"; also 85-problem NEMO-curated and SIRL-curated sets | objective match (Chen et al. protocol) | curated sets drop bad ground truths |
| OptiTree | 100 | modeling accuracy | |
| TriVAL | **99** | objective match | prompt methods: **best of 5 runs** |
| StepORLM | **42 validated problems** | Pass@1 | |
| COOPA | 100 | accuracy | all 4 baselines re-run on 8 backbones |
| Agora-Opt | appendix says 42 validated, but the values (51.0, 74.0, 83.0...) only fit 100 problems | 5% relative tolerance, Pass@1 | |

The spread for the same system shows how much protocol matters:
- **OptiTree**: 48.0 (GPT-4o) and 54.0 (DeepSeek-V3) in its own paper; 64.0/71.0 in OptGraph; 75.8 (GPT-5.1) and 67.7 (DeepSeek-V3.2) in TriVAL; 54.0 to 75.0 across COOPA's backbones.
- **ORLM**: 24.0 (LEAN-LLM-OPT, cited), 34.3 (TriVAL), 38.0 (OptiTree, NEMO, Agora-Opt), 42.9 (StepORLM, 42-problem set).
- **SIRL**: 38.0 (Agora-Opt), 40.0 (ReLoop, 1e-6 tolerance), 48.0 (NEMO, SIRL-curated set), 52.5 (TriVAL).
- **GPT-4o, zero-shot**: 27.0 (OptiTree), 38.1 (StepORLM, 42-set), 51.0 (Agora-Opt).

## Best result per paper (each paper's own method)

| Rank (raw number) | System | Backbone | IndustryOR | Protocol caveat |
|---|---|---|---|---|
| 1 | TriVAL | DeepSeek-V3.2 | **89.9** | 99 problems, best of 5 runs (86.9 with GPT-5.1) |
| 2 | Agora-Opt | GPT-4o + Gemini-2.5-Pro debate | **83.0** | 5% tolerance; headline config (GPT-4o + DeepSeek-V3) is 74.0 |
| 3 | OptGraph | GPT-5.1 + Gemini-3.1-Pro verifier | **81.0** (5% tol) / **71.0** (exact) | |
| 4 | COOPA | GPT-5.2 | **76.0** | 75.0 with GPT-5 and Gemini-3-Flash |
| 5 | NEMO | Claude Sonnet 4.5 | **65.0** standard (76.4 on curated 85-problem set) | Claude 3.7 Sonnet: 63.0 standard |
| 5 | ReLoop | Claude Opus 4.6 | **68.0** | strict 1e-6 tolerance; DeepSeek-V3.2 + ReLoop 62.0 |
| 7 | LEAN-LLM-OPT | GPT-4.1 | **65.0** | ties zero-shot Gemini 3 Pro (65.0) in the same table |
| 8 | StepORLM + GenPRM | 8B + 8B | **61.9** | 42-problem set; StepORLM alone 52.4 (Table 1) or 59.5 (Tables 2-3) |
| 9 | OptiTree | DeepSeek-R1 | **57.0** | 54.0 with DeepSeek-V3, 48.0 with GPT-4o |

(Ranks 5 and 6 are listed together because ReLoop's tolerance is much stricter than NEMO's; the raw 68.0 > 65.0 is not a meaningful gap.)

## Takeaways

1. **Agentic, verification-heavy pipelines on frontier backbones lead.** Every top result comes from a multi-stage workflow with validation or repair (TriVAL, Agora-Opt, OptGraph, COOPA) running on a strong closed model. Under each paper's own protocol, the best results fall between about 70 and 90.
2. **On a like-for-like basis, the best comparisons are inside each paper.**
   - TriVAL beats OR-LLM-Agent (78.8 / 77.8) and OptiTree (75.8 / 67.7) on the same backbones.
   - OptGraph (71.0 exact) beats OptiTree (64.0), LEAN-LLM-OPT (55.0), OptiMUS (54.0) and CoE (51.0).
   - On IndustryOR, COOPA beats all four baselines on 5 of 8 backbones and ties CoE on Gemini-3-Flash (75.0). It loses to OptiTree with o3 (75.0 vs 73.0) and to every baseline except OptiMUS with Qwen3-30B (48.0). Its "6 of 8" claim is about the macro-average.
   - Agora-Opt (74.0) beats o3 (70.0) and every trained OR model (40.0 or lower) in its table.
3. **Fine-tuned small OR models (ORLM, LLMOPT, SIRL, OptMATH, StepORLM) score 30 to 53** when other papers evaluate them on the full set. Frontier zero-shot models are often as good or better: Gemini 3 Pro 65.0, o3 70.0, DeepSeek-R1 67.0 in Agora-Opt.
4. **Components that matter, from the ablations:**
   - Validation and repair: TriVAL loses 11 to 13 points without validation. OptGraph's validation adds 5 points (66 to 71 exact).
   - Retrieval or memory: OptGraph's GraphRAG adds 19 points over no retrieval (52 to 71 exact), while naive RAG hurts (52 to 50). Agora-Opt's debug memory is worth 8 points.
   - Debate: Agora-Opt's decentralized debate beats picking a candidate with DeepSeek-V3 (65.0) or GenPRM (70.0).
   - NEMO's simulator adds nothing on IndustryOR (60.0 with or without it).
5. **Plug-in gains:**
   - OptGraph's GraphRAG lifts CoE, OptiMUS and LEAN-LLM-OPT by 7 to 9 points.
   - TriVAL's validators lift OR-LLM-Agent from 77.8 to 83.2.
   - Agora-Opt's debate lifts 8B models to 53.0 (from StepORLM's 40.0).
   - StepORLM's GenPRM lifts ORLM from 42.9 to 57.1 (42-problem set).

## Data-quality flags found while extracting

- **StepORLM**: the standalone StepORLM score is 52.4 in Table 1 but 59.5 in Tables 2 and 3. The text's "+9.5" gain uses 52.4.
- **Agora-Opt**: Appendix A.5 says 42 validated problems, but the reported percentages only fit a 100-problem denominator. Zero-shot Gemini-2.5-Pro's average is 74.3 in Table 1 and 74.2 in Table 2.
- **NEMO**:
  - On the curated set, the NEMO score differs by table: 76.0 in Table 1 (SIRL curation) and 75.0 in Tables 7 and 9 (NEMO curation, Claude 3.7).
  - The "28 points over SIRL" claim refers to the curated split (76.0 vs 48.0).
- **TriVAL** uses 99 IndustryOR instances. Its Table V ablations are reported as ranges across runs.

## What `results.csv` contains

- **Scope**: one row per printed IndustryOR number. This covers own methods, ablations, backbone swaps, re-run baselines, plain-model rows, and values cited from other papers.
- **Secondary metrics** are included with an explicit `metric` value:
  - OptiTree code pass rate
  - TriVAL formulation Pass@1 and error rate
  - NEMO multi-attempt success rate
  - OptGraph's +5.0 validation-round gain
- **Deliberately excluded**:
  - runtime, token and cost tables
  - failure-mode percentages
  - dataset statistics such as instance counts, lengths and similarity
  - numbers shown only in figures without printed values
- **Columns**:
  - `paper`, `arxiv_id`, `location`: where the number appears
  - `system`, `backbone`, `variant`: what was evaluated
  - `row_role`: one of own_method, own_ablation, own_method_applied_to_baseline, baseline, plain_model
  - `metric`, `value`: the number and how it was scored
  - `split`: which problem set
  - `provenance`: whether the paper ran it or cited it
  - `notes`
