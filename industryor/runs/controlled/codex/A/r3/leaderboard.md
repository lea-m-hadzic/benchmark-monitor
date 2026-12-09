# IndustryOR results across the nine specified papers

This summary covers the requested arXiv versions only. `results.csv` contains the extracted result rows, including main results, baselines, ablations, model variants and scores repeated from prior work. Scores are percentages unless the metric or unit says otherwise.

## Highest reported scores

| Rank by printed score | System and setting | IndustryOR result | Evaluation context |
|---:|---|---:|---|
| 1 | TriVAL with DeepSeek-V3.2 | **89.9%** | Main table; accuracy on IndustryOR. Its GPT-5.1 variant scores 86.9%. [TriVAL v1](https://arxiv.org/html/2605.23966v1) |
| 2 | Agora-Opt, GPT-4o + Gemini-2.5-Pro | **83.0%** | Backbone-combination analysis; Pass@1 with 5% relative objective tolerance. [Agora-Opt v1](https://arxiv.org/html/2604.25847v1) |
| 3 | NEMO, curated SIRL evaluation / Sonnet 4.5 setting | **76.4%** | Curated benchmark setting, separate from NEMO’s standard-benchmark score of 63.0%. [NEMO v3](https://arxiv.org/html/2601.21372v3) |
| 4 | COOPA (GPT-5.2) | **76.0%** | Accuracy with absolute objective error ≤0.1. [COOPA v1](https://arxiv.org/html/2606.27611v1) |
| 5 | OptGraph | **71.0% exact / 81.0% within 5%** | Main results; this paper reports both metrics. [OptGraph v1](https://arxiv.org/html/2607.27918v1) |
| 6 | LEAN-LLM-OPT (GPT-4.1) | **65.0%** | IndustryOR modeling accuracy; ties Gemini 3 Pro in the same table. [LEAN-LLM-OPT v3](https://arxiv.org/html/2601.09635v3) |
| 7 | StepORLM + GenPRM | **61.9%** | Pass@1 on 42 validated IndustryOR instances. [StepORLM v2](https://arxiv.org/html/2509.22558v2) |

These ranks are by the printed percentage only and are **not a controlled cross-paper comparison**. The papers use different evaluation protocols, subsets and correctness rules. For example, TriVAL reports its IndustryOR accuracy across five runs in some ablations; Agora-Opt uses 5% relative objective tolerance; COOPA uses 0.1 absolute objective error; and StepORLM evaluates 42 validated instances rather than all 100. Check the source paper and the `setting`, `metric`, and `notes` columns before comparing two rows.

## Other notable reported results

- **OptGraph** reports 71.0% exact accuracy and 81.0% within 5% tolerance in the main table. Its plug-in experiment raises CoE from 51.0% to 58.0%, OptiMUS from 54.0% to 62.0%, and LEAN-LLM-OPT from 55.0% to 64.0%. In a separate comparison, naive RAG scores 50.0% against the original workflow’s 52.0%. [OptGraph v1](https://arxiv.org/html/2607.27918v1)
- **LEAN-LLM-OPT** reports 65.0% with GPT-4.1 and 59.0% with gpt-oss-20B. Its table also reports Gemini 3 Pro at 65.0%, GPT-5.2 at 56.0%, GPT-5 at 58.0%, GPT-4.1 at 54.0%, gpt-oss-20B at 42.0%, ORLM at 24.0%, and OptiMUS at 31.0%. [LEAN-LLM-OPT v3](https://arxiv.org/html/2601.09635v3)
- **ReLoop** reports 68.0% for Claude Opus 4.6 + ReLoop, 62.0% for DeepSeek-V3.2 + ReLoop, and 46.0% for Qwen3-32B + ReLoop in its cross-benchmark generalization table. It also reports results for OptMATH-32B and SIRL-32B; see all six rows per method in the CSV. [ReLoop v6](https://arxiv.org/html/2602.15983v6)
- **OptiTree** reports 54.0% with DeepSeek-V3 at full search depth, compared with 50.0% at depth 3 and 48.0% at depth 1. Removing Statement Thoughts gives 46.0%. [OptiTree v1](https://arxiv.org/html/2510.22192v1)
- **Agora-Opt** also reports 74.0% for its default GPT-4o + DeepSeek-V3 system; its ablations range from 51.0% (vanilla GPT-4o) to 72.0% (remove Debate Memory). Debate aggregation and centralized judge variants appear separately in the CSV. [Agora-Opt v1](https://arxiv.org/html/2604.25847v1)

## Coverage and interpretation

The nine papers and versions reviewed are OptGraph v1, ReLoop v6, LEAN-LLM-OPT v3, NEMO v3, OptiTree v1, TriVAL v1, StepORLM v2, COOPA v1, and Agora-Opt v1. Rows identify source tables or sections so repeated baselines and ablations can be traced. An empty score indicates that the paper printed a dash or no numeric IndustryOR result for that entry. The CSV includes results repeated in the papers even when they are attributed to another method or prior report.

The most prominent result by raw reported percentage is TriVAL’s 89.9%. Treat it as the highest printed score in this set, not as a definitive apples-to-apples ranking: dataset cleaning, evaluated subsets, objective tolerances, backbone models and repeat protocols differ across papers.
