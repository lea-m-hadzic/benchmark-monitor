# IndustryOR results across the nine specified papers

## How to read these results

`records.jsonl` contains 277 records covering the IndustryOR accuracy results, baseline rows, score-bearing ablations, alternate backbones, and the reported code-pass/formulation-pass metrics in the specified arXiv versions. It includes results copied or cited by the reporting paper as well as results that paper ran. The source table and row are recorded for each value. Missing evaluation details remain marked unknown.

`rankings.json` is empty. The papers use materially different evaluation frames: original versus curated data, strict exact or relative tolerances versus 5% tolerance, pass@1 versus best of five runs, and varied ground-truth treatment. Several papers do not identify the answer key used for the reported IndustryOR score. Under the requested comparability rule, these gaps prevent a defensible ranking across papers.

## Reported headline results

These are each paper’s own headline or main-method result; they are not a cross-paper ranking.

- **OptGraph (arXiv:2607.27918v1):** 71.0% exact accuracy and 81.0% at 5% tolerance in Table I. This paper’s table also reports exact/5%-tolerance pairs for GPT-5.1 (43/51), Gemini-3.1-Pro (42/50), DeepSeek-V3.2 (44/50), Qwen3.6-Plus (42/49), CoE (51/61), OptiMUS (54/60), OptiTree (64/71), and LEAN-LLM-OPT (55/63). The paper reports a separate GraphRAG plug-in evaluation, so those numbers are preserved as separate records.
- **ReLoop (arXiv:2602.15983v6):** 68% for Claude Opus 4.6 + ReLoop, 62% for DeepSeek-V3.2 + ReLoop, 46% for Qwen3-32B + ReLoop, 34% for OptMATH-32B + ReLoop, and 43% for SIRL-32B + ReLoop. These are reported at 1e-6 tolerance and pass@1; the Claude/DeepSeek/Qwen configurations use different base models.
- **LEAN-LLM-OPT (arXiv:2601.09635v3):** 65% with GPT-4.1 and 59% with gpt-oss-20B. The paper reports 65% for Gemini 3 Pro as well. Its baseline values and scores labeled as taken from Chen et al. are retained separately.
- **NEMO (arXiv:2601.21372v3):** 63% on the standard IndustryOR set. Its curated evaluations report 76% on the SIRL-curated set and 75% on the LLMOPT-curated set in the component ablation table; the alternate Sonnet 4.5 run reports 76.4% on curated data. Those are distinct data regimes.
- **OptiTree (arXiv:2510.22192v1):** 48% with GPT-4o and 54% with DeepSeek-V3 in its main table. Other reported configurations include 57% with DeepSeek-R1, 53% with OpenAI-o1, and 54% with DeepSeek-V3 using the 100 OR-Instruct tree source.
- **TriVAL (arXiv:2605.23966v1):** 86.9% with GPT-5.1 and 89.9% with DeepSeek-V3.2 in the main comparison. The paper reports these under its best-of-five-run protocol, with an explicit rule accepting either integral or continuous settings when the variable type is unspecified. The main table lists 99 IndustryOR instances.
- **StepORLM (arXiv:2509.22558v2):** 52.4% for StepORLM and 61.9% for StepORLM+GenPRM in its Pass@1 table. The paper notes use of a cleaned dataset for its evaluation and cautions that original scores cited from prior work may not be directly comparable.
- **COOPA (arXiv:2606.27611v1):** Its main table reports a 76% IndustryOR result with GPT-5.2, 75% with GPT-5, 69% with GPT-4.1, 73% with o3, 72% with o4-mini, 75% with Gemini-3-Flash, 71% with Gemini-2.5-Flash, and 48% with Qwen3-30B. Table 6 shows that iteration changes these results by backbone, including a decline from 77% to 76% for GPT-5.2.
- **Agora-Opt (arXiv:2604.25847v1):** Its main table reports 74% with GPT-4o + DeepSeek-V3. A separate backbone comparison reports 74%, 76%, and 83% for three team combinations. Ablations and debate-selection comparisons are recorded separately.

## Practical takeaway

The papers report high scores for several systems, especially TriVAL’s 89.9% in its best-of-five-run setting, OptGraph’s 71% exact / 81% 5%-tolerance result, and COOPA’s 76% on GPT-5.2. Agora-Opt reports 83% for one alternate backbone pairing under a 5% objective-value tolerance. These figures describe different protocols and answer-key or dataset treatments, so they should be read as paper-specific outcomes rather than a common leaderboard. The record fields preserve the stated settings and explicitly mark silence as unknown.
