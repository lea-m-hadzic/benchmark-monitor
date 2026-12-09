# IndustryOR results across the nine specified papers

The reported numbers do not form one comparable leaderboard. The papers use different benchmark snapshots and counts (including the 100-problem set, 99 evaluable problems, a cleaned subset, and 85 NEMO-evaluable items), and they use different correctness rules. Several papers leave answer-key identity or sampling details unstated. Under the requested comparability rule, I make no cross-paper ranking (`rankings.json` is empty).

## Reported headline results, kept in their paper settings

- **OptGraph (2607.27918v1): 71% exact and 81% within 5%** on its IndustryOR table. Its headline is the highest reported value within that table; these figures should not be ranked against other papers because the paper's answer key and sampling protocol are not identified in the extracted benchmark setup.
- **ReLoop (2602.15983v6): Claude Opus 4.6 + ReLoop, 68%** on Table 7, which specifies 100 IndustryOR problems, accuracy at 1e-6, and pass@1. The same table reports 62% for DeepSeek-V3.2 + ReLoop and 46% for Qwen3-32B + ReLoop, alongside Base and CoT variants and fine-tuned baselines.
- **LEAN-LLM-OPT (2601.09635v3): GPT-4.1 configuration, 65%** on its corrected benchmark version; gpt-oss-20B configuration reports 59%. Its table also reports Gemini 3 Pro at 65%, GPT-5.2 at 56%, GPT-5 at 58%, and baselines. The paper defines accuracy by matching the ground-truth optimal value, with a Gurobi optimality gap of 1e-4; the exact answer-key name is not given.
- **NEMO (2601.21372v3): 76%** on its table's IndustryOR result. NEMO states that 15 invalid ground truths are excluded for an 85-problem evaluable set. Its ablation table reports 60%, 60%, 62%, 63%, and 63% across progressively augmented variants. Comparability is unclear because the headline table and ablation report different evaluable totals.
- **OptiTree (2510.22192v1): DeepSeek-V3 + OptiTree, 54%** in Table 1; GPT-4o + OptiTree reports 48%. Table 9 separately reports tree-construction variants, up to 54%. The paper describes solving accuracy as equality to ground truth; protocol and answer-key details are not stated.
- **TriVAL (2605.23966v1): 86.9% with GPT-5.1 and 89.9% with DeepSeek-V3.2.** It reports 99 IndustryOR instances, a relative error rule below 1e-6, and best of five runs for evaluated prompt/agent systems. It also counts either integral or continuous settings as correct where variable type is unspecified.
- **StepORLM (2509.22558v2): StepORLM+GenPRM, 61.9%** on the cleaned IndustryOR table; the standard StepORLM row is 52.4%. The paper labels the table Pass@1 and marks some baseline values as copied from earlier publications, so the table is not a single uniform-run comparison.
- **COOPA (2606.27611v1): its highest COOPA row is 76% with GPT-5.2**; it also reports 75% with GPT-5 and Gemini-3-Flash, 73% with o3, and 72% with o4-mini. It evaluates 100 problems and defines correctness as objective value within 0.1 absolute error. Each backbone has separate baseline rows in `records.jsonl`.
- **Agora-Opt (2604.25847v1): 74%** for Agora-Opt (GPT-4o + DeepSeek-V3) in its main comparison table. A separate backbone-combination table reports 76% for DeepSeek-V3 + Gemini-2.5-Pro and 83% for GPT-4o + Gemini-2.5-Pro. The paper uses the IndOR label for IndustryOR; these are distinct method configurations and table contexts.

## Reading the records

`records.jsonl` contains one row per recorded table score, including baselines, variants, and ablations where extracted. Unknown frame values remain null. A few papers' evaluation details are too sparse to establish comparability even when their percentages look similar. For that reason, the figures above describe each paper's own reported result and do not imply a cross-paper ordering.
