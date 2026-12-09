# IndustryOR reported results

## Snapshot

The highest score in the specified papers' IndustryOR reports is **89.9%** for **TriVAL with DeepSeek-V3.2** (Table III). TriVAL also reports **86.9%** with GPT-5.1. In the ablation on the benchmark, the full method scores 89.9%; removing all validation lowers the reported five-run range to 76.8–78.8%.

| Reported system/result | IndustryOR score | Source and context |
|---|---:|---|
| TriVAL (DeepSeek-V3.2) | **89.9%** | [TriVAL v1](https://arxiv.org/abs/2605.23966v1), Table III; solving accuracy |
| TriVAL (GPT-5.1) | 86.9% | [TriVAL v1](https://arxiv.org/abs/2605.23966v1), Table III; solving accuracy |
| Agora-Opt (GPT-4o + Gemini-2.5-Pro) | 83.0% | [Agora-Opt v1](https://arxiv.org/abs/2604.25847v1), Table 2; backbone-combination run |
| OptGraph | 71.0% exact / 81.0% within 5% | [OptGraph v1](https://arxiv.org/abs/2607.27918v1), Table I; two reported tolerances |
| NEMO, curated SIRL benchmark | 76.0% | [NEMO v3](https://arxiv.org/abs/2601.21372v3), Table 1; curated setting |
| COOPA (GPT-5.2) | 76.0% | [COOPA v1](https://arxiv.org/abs/2606.27611v1), Table 2 |
| LEAN-LLM-OPT (GPT-4.1) | 65.0% | [LEAN-LLM-OPT v3](https://arxiv.org/abs/2601.09635v3), Table 7 |
| StepORLM + GenPRM (inference scaling) | 61.1% | [StepORLM v2](https://arxiv.org/abs/2509.22558v2), Table 2 |
| ReLoop (DeepSeek-V3.2 + ReLoop) | 62.0% | [ReLoop v6](https://arxiv.org/abs/2602.15983v6), Table 7; ε=10⁻⁶ |
| OptiTree (DeepSeek-V3) | 54.0% | [OptiTree v1](https://arxiv.org/abs/2510.22192v1), Table 1 |

## How to read this

These are **reported scores, not a controlled cross-paper ranking**. The papers use different evaluation tolerances, benchmark versions or subsets, and settings. In particular, the Agora-Opt combination result is from a backbone-combination analysis; NEMO's 76.0% is on a curated SIRL release; OptGraph reports both exact and 5%-tolerance accuracy; ReLoop states ε=10⁻⁶; and the remaining papers describe their own solving-accuracy or objective-match procedures. Use the linked paper and the table/variant label for comparisons within a compatible setup.

The CSV preserves each reported row separately, including plain-model and cited baselines, method variants, ablations, alternate backbones, and benchmark-specific diagnostic figures. It also records a small number of IndustryOR-specific dataset and analysis statistics, distinguished from accuracy metrics in the `metric` column.

## Breadth of reported comparisons

- **OptGraph** reports a 9-system main table, exact and 5%-tolerance scores, component ablations, graph-augmentation comparisons, and the validation-round gain.
- **ReLoop** reports Base, CoT, and +ReLoop results for five models, as well as cited prior baseline scores.
- **LEAN-LLM-OPT** reports baselines, plain LLMs, and its GPT-4.1 and gpt-oss-20B workflows.
- **NEMO** reports standard and curated benchmark rows, component ablations, and alternate ACA backbone results.
- **OptiTree** reports fine-tuned and prompt-based baselines, both tested backbones, depth and statement-thought ablations, more model backbones, and code-pass rates.
- **TriVAL** reports its two backbone groups, validation ablations, integration with OR-LLM-Agent, design ablations, and selected error/validation diagnostics.
- **StepORLM** reports baselines, its trained model, inference-scaling variants, and training ablations.
- **COOPA** reports all eight backbone-by-method comparisons, iterative-modeling ablations, and solver-dispatch counts.
- **Agora-Opt** reports the six-benchmark baseline table, backbone pairings, memory and debate ablations, centralized-selection comparisons, and debate generalization results.
