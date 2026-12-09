# IndustryOR results: summary of nine papers

Sources are the nine arXiv papers at the stated versions (OptGraph 2607.27918v1, ReLoop 2602.15983v6, LEAN-LLM-OPT 2601.09635v3, NEMO 2601.21372v3, OptiTree 2510.22192v1, TriVAL 2605.23966v1, StepORLM 2509.22558v2, COOPA 2606.27611v1, Agora-Opt 2604.25847v1). Every row is in `results.csv`: 291 rows covering accuracy, ablations, cited numbers, and a few auxiliary metrics such as code pass rate, time and error breakdowns.

## Read this first: scores from different papers are not directly comparable

The papers use different IndustryOR evaluation sets, correctness criteria and backbone LLMs. The same method can score very differently depending on who ran it:

| Paper | Eval set | Correctness criterion |
|---|---|---|
| OptGraph, LEAN-LLM-OPT, OptiTree, COOPA | original 100 problems | exact / 5% tolerance (OptGraph); "modeling/solving accuracy" (LEAN, OptiTree); abs. error <= 0.1 (COOPA) |
| ReLoop | 100 problems | rel. tolerance 1e-6, greedy pass@1 |
| NEMO | Standard 100 **and** Curated 85 (15 invalid-ground-truth items removed) | accuracy |
| TriVAL | 99 instances | rel. error < 1e-6 (SIRL protocol); **best of 5 runs** |
| StepORLM | **42** validated problems (cleaned set of Xiao et al. 2025) | Pass@1 |
| Agora-Opt | Appendix says 42 validated problems, but all values are whole percents, which fits 100 | Pass@1 |

Examples of the same method scoring differently:
- **OptiTree**: 48.0 / 54.0 in its own paper (GPT-4o / DeepSeek-V3); 64.0 in OptGraph; 75.8 / 67.7 in TriVAL (GPT-5.1 / DeepSeek-V3.2); 54.0 to 75.0 in COOPA, depending on backbone.
- **OptiMUS**: 31.0 (cited in LEAN), 34.0 / 36.0 (OptiTree), 54.0 (OptGraph), 30.0 / 44.0 (Agora), 45.2 (StepORLM, 42-problem set), 14.0 to 48.0 (COOPA).
- **ORLM**: 24.0 (cited in LEAN), 34.3 (TriVAL), 38.0 (OptiTree, NEMO-cited, Agora), 42.9 (StepORLM, 42-problem set).
- **LEAN-LLM-OPT**: 65.0 in its own paper (GPT-4.1); 55.0 when OptGraph re-ran it.

## Headline: best IndustryOR score each paper reports for its own method

Sorted by score. Each score is within its own paper's protocol.

| Rank | System (paper) | Backbone | IndustryOR | Best baseline in the same paper | Eval set / notes |
|---:|---|---|---:|---|---|
| 1 | **TriVAL** | DeepSeek-V3.2 | **89.9** | OR-LLM-Agent 77.8 | 99 instances, best of 5 runs; 86.9 with GPT-5.1 |
| 2 | **Agora-Opt** (GPT-4o + Gemini-2.5-Pro) | multi-LLM debate | **83.0** | OpenAI-o3 70.0 | default GPT-4o + DS-V3 config: 74.0 |
| 3 | **NEMO**, Curated | o3 + Claude 4.5 Sonnet | 76.4 | SIRL 48.0 (cited) | 85-problem curated set; Standard set: 63.0 (Sonnet 3.7), 65.0 (Sonnet 4.5) |
| 4 | **COOPA** | GPT-5.2 | 76.0 | OptiTree 74.0 (GPT-5.2) | 75.0 with GPT-5 and Gemini-3-Flash; only 48.0 with Qwen3-30B |
| 5 | **OptGraph** | GPT-5.1 + Gemini-3.1-Pro | 71.0 exact / 81.0 at 5% tol. | OptiTree 64.0 / 71.0 | 100 problems |
| 6 | **ReLoop** | Claude Opus 4.6 | 68.0 | Claude Opus 4.6 base 66.0 | DeepSeek-V3.2: 50.0 to 62.0 |
| 7 | **LEAN-LLM-OPT** | GPT-4.1 | 65.0 | Gemini 3 Pro 65.0 (tie) | gpt-oss-20B: 59.0 |
| 8 | **StepORLM + GenPRM** | Qwen3-8B (fine-tuned) + 8B GenPRM | 61.9 (66.7 with solver-exec scaling) | DeepSeek-V3 66.7 | 42-problem set; StepORLM alone 52.4 (Table 1) or 59.5 (Tables 2/3) |
| 9 | **OptiTree** | DeepSeek-R1 | 57.0 | MCTS 46.0 (DeepSeek-V3) | 54.0 with DeepSeek-V3, 48.0 with GPT-4o |

## What the evidence supports

- **Top tier, under the authors' own protocols**: TriVAL (89.9) and Agora-Opt (83.0). Both report very large jumps over strong baselines. TriVAL's number is a best-of-5 on a 99-instance set. Agora-Opt's 83.0 comes from one backbone pairing; its default pairing scores 74.0.
- **Head-to-head comparisons inside one paper** are the most reliable signal:
  - TriVAL beats OR-LLM-Agent and OptiTree on both backbones: 86.9 vs 78.8 / 75.8 (GPT-5.1) and 89.9 vs 77.8 / 67.7 (DeepSeek-V3.2).
  - COOPA has the best or tied-best IndustryOR score on 6 of 8 backbones (tied with CoE on Gemini-3-Flash). It loses to OptiTree on o3 (73 vs 75), and to all baselines except OptiMUS on Qwen3-30B.
  - OptGraph beats OptiTree, LEAN-LLM-OPT, OptiMUS and CoE: 71 vs 64 / 55 / 54 / 51 exact.
  - Agora-Opt (74.0) beats every listed zero-shot, fine-tuned and agentic baseline, the best being o3 at 70.0.
- **Strong plain LLMs are competitive.** Examples: Gemini 3 Pro 65.0 (LEAN), Claude Opus 4.6 66.0 (ReLoop), OpenAI-o3 70.0 (Agora), DeepSeek-V3 66.7 (StepORLM, 42-problem set). Many agentic frameworks do not clearly beat a modern frontier model run directly.
- **Fine-tuned small OR models score low on IndustryOR when other groups re-run them.** Examples: ORLM 24 to 43, LLMOPT 38 to 46, SIRL 38 to 52.5, OptMATH 31 to 34 across papers. StepORLM scores 40.0 when Agora-Opt runs it on its set.
- **Ablations, consistently across papers.** Validation and repair loops help: TriVAL loses 11 to 13 pp without validation, and OptGraph loses 5 pp without validation. Retrieval or memory also helps: OptGraph's GraphRAG adds 19 pp over no-RAG, Agora-Opt's memories add 13 pp, and NEMO's diversity-aware memory adds 11 pp over λ=0. The base model matters a lot: COOPA ranges from 48 to 76 across backbones.

## Internal inconsistencies spotted in the papers

- **StepORLM**: StepORLM alone is 52.4 in Table 1 but 59.5 in Tables 2 and 3.
- **NEMO**: the curated IndustryOR result is 76.0 in Table 1 but 75.0 in Tables 7 and 9 for the same Sonnet 3.7 configuration.
- **Agora-Opt**: Appendix A.5 says 42 validated IndustryOR problems, but the values (e.g. 74.0, 51.0, 38.0) are not multiples of 1/42. This sentence may have been copied from StepORLM. Agora-Opt's StepORLM row (40.0) also differs from StepORLM's own numbers (52.4 / 59.5).
- **COOPA**: for GPT-5.2 and o4-mini, the "w/o iteration" variant scores higher on IndustryOR (77.0, 73.0) than the full system (76.0, 72.0).

## Scope notes

- **Included**: every IndustryOR accuracy number in the tables and text, including baselines, base-model rows, ablations, plug-in variants and cited figures (the `provenance` column marks cited versus own-run). Also included: auxiliary IndustryOR metrics (OptiTree code pass rate, time and failure shares; TriVAL Pass@1 formulation, error counts and error rate; NEMO feedback-loop success).
- **Excluded**: dataset statistics such as sizes, token lengths, similarity and COOPA's agent-call counts. Also excluded: values readable only from figures with no number in the text (e.g. StepORLM Fig. 4 iterations, OptGraph Figs. 5–8 except numbers quoted in the text). Macro-averages over several benchmarks are excluded too.
