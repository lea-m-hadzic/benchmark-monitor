# IndustryOR results across nine papers: summary

There are 245 records in `records.jsonl`, all taken from the stated arXiv versions of the nine papers. The records cover only accuracy-type scores. Code-pass rates, error counts, token costs, formulation Pass@1 and score deltas are left out, and so are rows that repeat a number already recorded.

## Bottom line: no ranking is allowed

`rankings.json` is `[]`. The rules allow a ranking only when the problem set, problem count, answer key, tolerance band and sampling protocol are all known and match, and neither result has test contact. No group of IndustryOR results meets all of these conditions:

- **Answer key.** Most papers never say which answer key they used. This affects OptGraph, ReLoop, OptiTree, TriVAL, COOPA and Agora-Opt, and NEMO's "Standard" set, where the original key is only weakly inferred.
- **Tolerance.** The papers that do name a corrected key leave out the tolerance. LEAN-LLM-OPT uses the corrected set from Chen et al. 2025 but states no numeric tolerance. StepORLM uses its own cleaned 42-problem set and also states no tolerance.
- **Problem count.** NEMO's SIRL-curated comparison does not give the size of that set.
- **Test contact.** OptGraph keeps updating its knowledge graph on each evaluated problem, which counts as test-time adaptation. For OptiTree and Agora-Opt it is unclear whether test problems feed the tree or the memory.

Below, the settings are grouped and the numbers reported side by side. Within a group they are not ordered, and none is called best.

## Groups by setting

**A. Original 100 problems, tolerance 1e-6 relative, single run (pass@1, greedy).**
- **ReLoop.** ReLoop scores 68.0 on Claude Opus 4.6, 62.0 on DeepSeek-V3.2, 46.0 on Qwen3-32B and 43.0 on SIRL-32B. Its own reruns of plain models and fine-tuned models range from 34.0 to 66.0.
- **Answer key unknown.** For context, the paper also quotes GPT-4, DeepSeek-R1 and o3 numbers from Chen et al.; these are copied, not rerun.

**B. Original 100 problems, tolerance 1e-6 relative, single run, with three extra grading rules.**
- **NEMO.** The paper also counts relaxation mismatches, verified infeasibility and unit-equivalent answers as correct. NEMO scores 63.0 with Claude 3.7 Sonnet and 65.0 with Claude 4.5 Sonnet.
- **Baselines.** Its baselines (ORLM 38.0, LLMOPT 44.0, OR-LLM-Agent 36.0, OptMATH 31.0) are copied from other papers and were graded under unknown protocols.
- **Curated sets.** On the SIRL-curated set, NEMO reports 76.0 against 48.0 for SIRL, with the set size unstated. On NEMO's own curated set (85 problems stated, though the percentages fit 84), it reports 75.0 to 76.4.

**C. 99 problems, tolerance 1e-6 relative on |y|+1, best of 5 runs, with either-integrality grading.**
- **TriVAL.** TriVAL scores 89.9 on DeepSeek-V3.2 and 86.9 on GPT-5.1. On the same backbones, OR-LLM-Agent scores 77.8 and 78.8 and OptiTree 67.7 and 75.8.
- **Learning-based models.** SIRL 52.5, LLMOPT 38.4 and ORLM 34.3 were run under an unstated protocol.

**D. Original 100 problems, 0.1 absolute tolerance, runs unstated.**
- **COOPA.** COOPA ranges from 48.0 (Qwen3-30B) to 76.0 (GPT-5.2) across eight backbones.
- **Baselines on the same backbones.** CoE ranges from 32.0 to 75.0, OptiTree from 54.0 to 75.0, OR-LLM-Agent from 58.0 to 70.0 and OptiMUS from 14.0 to 48.0.

**E. Exact match and 5% tolerance, original 100 problems, test-time graph updates.**
- **OptGraph.** OptGraph scores 71.0 exact and 81.0 at 5%. Re-runs of other methods range from 51.0 to 64.0 exact (OptiTree 64.0 and Lean-LLM-OPT 55.0 among them), and plain frontier LLMs score 42.0 to 44.0.

**F. 5% relative tolerance, Pass@1, problem set conflicting.**
- **Agora-Opt.** The paper says it used 42 validated problems, but its percentages imply 100. Agora-Opt scores 74.0 (GPT-4o + DeepSeek-V3) and up to 83.0 (GPT-4o + Gemini-2.5-Pro). OpenAI-o3 scores 70.0 and StepORLM 40.0.
- **Test contact unclear.** The memory write-back means test contact cannot be ruled out.

**G. Cleaned 42 problems, Pass@1, tolerance unstated.**
- **StepORLM.** StepORLM+GenPRM scores 61.9. StepORLM alone is reported as both 52.4 (Table 1) and 59.5 (Tables 2 and 3), which conflict. DeepSeek-V3 scores 66.7 and Qwen3-32B 61.9.

**H. Corrected set from Chen et al. (2025), "optimal value matches", tolerance unstated.**
- **LEAN-LLM-OPT.** LEAN-LLM-OPT scores 65.0 on GPT-4.1 and 59.0 on gpt-oss-20B, and Gemini 3 Pro also scores 65.0. ORLM (24.0) and OptiMUS (31.0) are copied from Chen et al.

**I. Original 100 problems, "equals ground truth", tolerance and runs unstated.**
- **OptiTree.** OptiTree scores 54.0 on DeepSeek-V3, 48.0 on GPT-4o and 57.0 on DeepSeek-R1. The baselines range from 24.0 to 46.0.
- **Test contact unclear.** It is ambiguous whether the tree is updated on test problems.

## Cautions for readers

- **The same system scores very differently across papers.** OptiTree scores 48 to 54 in its own paper, 64.0 to 71.0 in OptGraph, 67.7 to 75.8 in TriVAL and 54.0 to 75.0 in COOPA. StepORLM scores 59.5 in its own paper and 40.0 in Agora-Opt.
- **Tolerance alone moves scores a lot.** OptGraph's exact and 5% columns differ by about 10 points on the same runs.
- **Big jumps under one name often mean a different setup.** Score gaps of 20 to 40 points between papers usually come from a different problem set, answer key, tolerance or protocol, not from a better method.
