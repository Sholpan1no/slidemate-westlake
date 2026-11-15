# Model candidates for SlideMate generation and evaluation

Evidence date: 2026-11-15, Asia/Shanghai. Scope: candidate comparison for issue #4, covering shared question generation and two fixed evaluators. Role assignments are provisional; account access and task-specific validation remain open.

## Model comparison

| Model | Publisher and serving route | Exact model identifier | Proposed role | Context | Evidence and current status |
| --- | --- | --- | --- | --- | --- |
| DeepSeek V4.1 Flash | DeepSeek direct API | `deepseek-flash`; publisher currently maps this alias to V4.1-Flash-1017 | Shared generator in configuration A; primary judge in B | 1M, publisher notation | [API documentation](https://api-docs.deepseek.com/quick_start/pricing/). The alias can change; a campus deployment must be identified separately. Educational judge validity for this exact version is unverified. |
| Mistral Small 4 | Mistral API | `mistral-small-2603` | Primary judge in A; second judge in B | 256k, publisher notation | [Model documentation](https://docs.mistral.ai/models/mistral-small-4-0-26-03) lists GA v26.03 and structured outputs. Repository adapter compatibility and educational judging require verification. |
| GLM 5.3 Flash | Z.ai model served through Mistral API | `zai-glm-5-3-flash` on Mistral; publisher API uses `glm-5.3-flash` | Second judge in A; shared generator in B | 1M, publisher notation | [Host documentation](https://docs.mistral.ai/models/zai-glm-5-3-flash) reports an unmodified GLM model and structured outputs. [Publisher documentation](https://docs.z.ai/guides/vlm/glm-5.3-flash) requires thinking; host parameter support and output accounting need confirmation. |
| Qwen3-8B | Qwen; local or university deployment to be established | `Qwen/Qwen3-8B`; serving revision and precision unpinned | Exploratory local generator; optional simulated-student candidate | 32,768 native; up to 131,072 with YaRN | [Model card](https://huggingface.co/Qwen/Qwen3-8B): 8.2B parameters, Apache-2.0. Hardware, throughput, task performance and simulated-learner behavior are unverified. |
| GPT-4o-mini | OpenAI API; historical research comparator | `gpt-4o-mini-2024-07-18` | Reference model for related-work comparison | 128,000 | Used for generation in Instructional Agents, EduAgentQG and QA_GEN. The [current model page](https://developers.openai.com/api/docs/models/gpt-4o-mini) marks it deprecated; lifecycle and account availability must be resolved before considering an operational role. |

Context sizes are publisher specifications, not measured effective limits on SlideMate lectures. Hosted account access, quotas, material-processing permission and task-specific Chinese/English performance remain unverified. Public model documentation does not establish institutional access.

The serving route is part of the identity: a university alias must not be assumed equivalent to a publisher endpoint. Mistral-hosted GLM belongs to the GLM family; sharing a host with Mistral Small creates a service dependency without establishing shared model lineage or independent errors.

## Proposed configurations

- **Configuration A:** DeepSeek Flash for the shared generator, Mistral Small 4 for the primary judge, and GLM 5.3 Flash for the second judge. This is the first configuration proposed for verification.
- **Configuration B:** GLM 5.3 Flash for the shared generator, DeepSeek Flash for the primary judge, and Mistral Small 4 for the second judge. This is an alternative for comparison.

Within a configuration, the shared generator covers Curator, Questioner, Pedagogy Critic and comparable controllable question-generation stages of the baselines. Both judges remain fixed across the same frozen pairs and both presentation orders. Complete compatibility of upstream Auto-Slides stages remains unresolved.

The known generator and judge assignments use three model families. Compliance with the stricter primary-judge/different-from-all-evaluated-systems rule remains unknown because NotebookLM and upstream Auto-Slides identities are unresolved. A different family does not establish an unbiased or valid judge.

Qwen3-8B is an exploratory candidate rather than a selected student model. The supplied manuscript does not include simulated-student evaluation; adding that role requires an explicit experimental scope and separate validation.

## Evidence from related systems

- [Instructional Agents, EACL 2026](https://aclanthology.org/2026.eacl-long.191.pdf), §§4.1–4.2 and Appendix D, compares GPT-4o, GPT-4o-mini and o1-preview for instructional material generation and adopts GPT-4o-mini as the later default. Its automated reviewers show less discrimination than human reviewers, so the generation result does not establish judge validity.
- [EduAgentQG, arXiv v2](https://arxiv.org/html/2511.11635v2), §§4.2 and 4.7, uses Gemini-2.5-Flash, GPT-4o-mini and Qwen2.5-72B-Instruct as generation backbones. Its automatic judges are DeepSeek-V3 and GPT-4o. These role assignments support considering efficient generators while keeping judge selection a separate question.
- [QA_GEN author code](https://github.com/aminsmd/QA_GEN/blob/0f86a8cc5cd20bc2f7545dc6cabc4751104d12ea/agents.py), lines 284–294 and client bindings, specifies `gpt-4o-mini` in the custom request. The pinned file was checked through GitHub API; SHA-256 `c4c11799c3ff2e1a89465096bb94c8b1c665223c7cf9a7b791208404a0723213`. Static source does not establish the backend used in every published run.
- [KT4EQG](https://github.com/UCSB-NLP-Chang/KT4EQG), Training and Released Checkpoints, documents `Qwen/Qwen3-8B` as a training base with SFT/RL stages and uses task-trained checkpoints for evaluation. Its results must not be attributed to the unmodified base model. The observed README is a current repository description; the historical paper-run commit is unknown.
- [Auto-Slides](https://github.com/Westlake-AGI-Lab/Auto-Slides), CLI instructions, documents a configurable `--model` argument with `gpt-4o` as default. A configurable argument does not establish compatibility of every internal stage with another provider.

These are targeted task precedents rather than a popularity survey. Historical family-level use does not validate a newer exact model version. The [D-paper records](../../models/research/D-papers/evidence.yaml) preserve the distinctions between paper-reported roles, repository observations and unresolved experiment identities.

## Selection requirements

Verify deployment identity and lifecycle, authorized access, complete payload handling, structured output, Chinese/English correctness and fixed judge behavior before selecting a configuration. Judge checks must include invalid outputs, position sensitivity and known correctness defects. Keep model-selection diagnostics separate from formal results and the human agreement study in #5.

The [selection criteria](model-selection.md) define role requirements and controls. [Workload assumptions and reproducibility](model-selection-feasibility.md), [labelled inputs](model-selection-cost-inputs.json) and [calculated scenarios](model-selection-cost-results.json) provide supporting resource analysis. Final model selection and experimental scope remain pending review.
