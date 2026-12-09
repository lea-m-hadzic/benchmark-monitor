# IndustryOR results across the nine specified papers

This summary covers the nine requested arXiv versions only. The source rows, including baselines and variants, are in [results.csv](results.csv). Every number below links to the paper version listed in the task.

## Strongest reported scores

The largest raw headline score in this set is **89.9%** from TriVAL with DeepSeek-V3.2. Agora-Opt reports **83.0%** for its GPT-4o + Gemini-2.5-Pro pairing, and **74.0%** in its main GPT-4o + DeepSeek-V3 configuration. These scores use different model setups and evaluation details, so read them as reported results rather than a controlled cross-paper ranking.

| Paper and reported configuration | IndustryOR result | Evaluation notes |
|---|---:|---|
| [TriVAL](https://arxiv.org/html/2605.23966v1), DeepSeek-V3.2 | **89.9%** | Main results table; accuracy. Its GPT-5.1 result is 86.9%. |
| [Agora-Opt](https://arxiv.org/html/2604.25847v1), GPT-4o + Gemini-2.5-Pro | **83.0%** | Backbone compatibility analysis; Pass@1 with 5% objective-value tolerance. Main GPT-4o + DeepSeek-V3 setting scores 74.0%. |
| [COOPA](https://arxiv.org/html/2606.27611v1), GPT-5.2 | **76.0%** | Main results table; GPT-5 with COOPA scores 75.0%, as does Gemini-3-Flash. |
| [NEMO](https://arxiv.org/html/2601.21372v3), curated IndustryOR, Claude Sonnet 4.5 | **76.4%** | Curated benchmark; standard IndustryOR result is 63.0% with Claude Sonnet 3.7. |
| [OptGraph](https://arxiv.org/html/2607.27918v1) | **71.0% exact / 81.0% within 5%** | Main table; both metrics are reported. |
| [ReLoop](https://arxiv.org/html/2602.15983v6), Claude Opus 4.6 + ReLoop | **68.0%** | Cross-benchmark table; accuracy at ε = 10⁻⁶. |
| [LEAN-LLM-OPT](https://arxiv.org/html/2601.09635v3), GPT-4.1 workflow | **65.0%** | Main small-benchmark table; ties Gemini 3 Pro at 65.0%. |
| [StepORLM](https://arxiv.org/html/2509.22558v2), StepORLM + GenPRM | **61.9%** | Main table; Pass@1 accuracy. The paper’s inference-scaling table also reports 61.9%. |
| [OptiTree](https://arxiv.org/html/2510.22192v1), DeepSeek-V3 | **54.0%** | Main table. The paper separately reports 57.0% for OptiTree built on DeepSeek-R1. |

## Reading the comparisons

- **Evaluation differs.** The papers report exact accuracy, objective-value matching, Pass@1, and—in OptGraph—exact plus 5%-tolerance accuracy. ReLoop uses ε = 10⁻⁶. Agora-Opt uses 5% objective-value tolerance. The benchmark releases and curated subsets also differ, so the raw percentages are not fully comparable.
- **Backbones differ.** Results range from fine-tuned 8B models to frontier models and multi-model teams. The table reports each paper’s high-water result, not a comparison under one shared backbone.
- **Published baseline rows are retained in the CSV.** The papers often rerun baselines under their own model or solver setup, and some copy scores from earlier work. `results.csv` keeps those rows alongside proposed methods, plain models, component removals, inference-time variants, and other reported measurements.
- **Disagreements between tables are preserved.** For example, StepORLM reports separate main, inference-scaling, and ablation values for similarly named configurations; NEMO reports standard and curated results. The CSV records table and configuration labels rather than collapsing these into a single score.

## Source versions

The files cover OptGraph (2607.27918v1), ReLoop (2602.15983v6), LEAN-LLM-OPT (2601.09635v3), NEMO (2601.21372v3), OptiTree (2510.22192v1), TriVAL (2605.23966v1), StepORLM (2509.22558v2), COOPA (2606.27611v1), and Agora-Opt (2604.25847v1). All source links point to the specified arXiv versions.
