# Third-party material

The quote checks compare agent-supplied quotes against the text of the cited papers, so this project uses arXiv's HTML renderings of those papers. This repository includes a paper only if its arXiv license allows redistribution. Everything else is downloaded from its source:

```bash
python3 scripts/paper_cache.py fetch          # the 2 papers (4 files) the IndustryOR tests and the monitor need
python3 scripts/paper_cache.py fetch --all    # also the BRIGHT papers (only to rebuild the BRIGHT pilot labels)
```

Each download is checked against the SHA-256 in [`scripts/paper_cache_manifest.tsv`](scripts/paper_cache_manifest.tsv), so the text is byte-identical to the copy the evidence quotes were checked against. The licenses below were read from arXiv's metadata on 2026-12-09.

## Included (redistribution permitted)

These are unmodified arXiv HTML renderings, in [`industryor/paper_cache/`](industryor/paper_cache/). Identical copies of all of them except the two `2508.10047` files are in [`benchmark_evaluators/industryor/evaluator/papers/`](benchmark_evaluators/industryor/evaluator/papers/).

| arXiv | Paper | Files | Licence |
| :-- | :-- | :-- | :-- |
| [2508.10047](https://arxiv.org/abs/2508.10047) | Xiao et al., *A Survey of Optimization Modeling Meets LLMs: Progress and Future Directions* | `2508.10047v1.html`, `2508.10047.html` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [2509.22558](https://arxiv.org/abs/2509.22558) | Zhou et al., *StepORLM: A Self-Evolving Framework With Generative Process Supervision For Operations Research Language Models* | `2509.22558v2.html` | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) |
| [2510.22192](https://arxiv.org/abs/2510.22192) | Liu et al., *OptiTree: Hierarchical Thoughts Generation with Tree Search for LLM Optimization Modeling* | `2510.22192v1.html` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [2601.09635](https://arxiv.org/abs/2601.09635) | Liang et al., *Large-Scale Optimization Model Auto-Formulation: Harnessing LLM Flexibility via Structured Workflow* | `2601.09635v3.html` | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) |
| [2601.21372](https://arxiv.org/abs/2601.21372) | Song et al., *NEMO: Execution-Aware Optimization Modeling via Autonomous Coding Agents* | `2601.21372v3.html` | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) |
| [2602.15983](https://arxiv.org/abs/2602.15983) | Lian et al., *ReLoop: Structured Modeling and Behavioral Verification for Reliable LLM-Based Optimization* | `2602.15983v6.html` | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) |
| [2606.27611](https://arxiv.org/abs/2606.27611) | Li et al., *COOPA: A Modular LLM Agent Architecture for Operations Research Problems* | `2606.27611v1.html` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [2607.27918](https://arxiv.org/abs/2607.27918) | Xiu et al., *OptGraph: Large Language Models Enhanced Evolutionary Optimization Via Graph Retrieval-Augmented Generation* | `2607.27918v1.html` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

The copyright in each paper remains with its authors. The CC BY-NC-SA papers are shared for non-commercial research use under that license.

## Not included: downloaded with `scripts/paper_cache.py`

These papers are under arXiv's default license, which grants distribution rights to arXiv only.

| arXiv | Used by | Files |
| :-- | :-- | :-- |
| [2604.25847](https://arxiv.org/abs/2604.25847) (Agora-Opt) | IndustryOR tests and monitor quote checks | `industryor/paper_cache/2604.25847v1.html` and the evaluator copy |
| [2605.23966](https://arxiv.org/abs/2605.23966) (TriVAL) | IndustryOR tests and monitor quote checks | `industryor/paper_cache/2605.23966v1.html` and the evaluator copy |

The BRIGHT primary sources are not included either. No test needs them; they are needed only to rebuild the BRIGHT pilot labels, and `fetch --all` downloads the arXiv ones into `bright/paper_cache/`:

| Source | Version used in this project | Licence | Retrieval |
| :-- | :-- | :-- | :-- |
| BRIGHT, [2407.12883](https://arxiv.org/abs/2407.12883); Rank1, [2502.18418](https://arxiv.org/abs/2502.18418); ReasonIR, [2504.20595](https://arxiv.org/abs/2504.20595); RaDeR, [2505.18405](https://arxiv.org/abs/2505.18405); DIVER, [2508.07995](https://arxiv.org/abs/2508.07995) | versions in the manifest | CC BY 4.0 | `fetch --all` |
| JudgeRank, [2411.00142](https://arxiv.org/abs/2411.00142); ReasonRank, [2508.07050](https://arxiv.org/abs/2508.07050) | versions in the manifest | arXiv default license | `fetch --all` |
| BRIGHT code, [github.com/xlang-ai/BRIGHT](https://github.com/xlang-ai/BRIGHT) (`run.py`, `retrievers.py`, `rerank.py`, `README.md`) | `main` at `d99e8391d9` (2025-09-13) | not established | manual, at that commit |
| BRIGHT data card and correction notes, [huggingface.co/datasets/xlangai/BRIGHT](https://huggingface.co/datasets/xlangai/BRIGHT), with its commit history | `main` at `c12d4458a136` (2026-11-07) | not established | manual, at that commit |
| BRIGHT leaderboard, [brightbenchmark.github.io](https://brightbenchmark.github.io/) | snapshot of 2026-11-16 | not established | not re-retrievable identically |
| `2407.12883v4.txt` | text extracted from the v4 PDF | derived from a CC BY 4.0 paper | not re-retrievable identically |

The files that cannot be retrieved identically are listed as `manual` in the manifest, with their SHA-256, so that a retrieved copy can be compared.
