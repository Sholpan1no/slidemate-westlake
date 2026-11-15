# Model selection: criteria and search plan

Status: criteria revised on 2026-11-15 after Sholpan rejected the expensive PR #9 proposals and set a total USD 50 cap for five lectures. See the [budget revision](model-selection-table.md). No model has been selected, no endpoint has been tested for this document, and no paid or scored run is authorized here. Numerical search targets and expansion designs below are proposals, not an approved experimental allocation.

Owner: Sholpan prepares evidence and recommendations. Wenjia selects model versions and approves allocations within Sholpan's current USD 50 ceiling under [#1](https://github.com/Sholpan1no/slidemate-westlake/issues/1). The delivery belongs to [#4](https://github.com/Sholpan1no/slidemate-westlake/issues/4), depends on the [#3 protocol](https://github.com/Sholpan1no/slidemate-westlake/blob/dea1c44fa300d16bf4d84d58129ab412479b14bd/docs/protocol/contract-v1.md), and supplies fixed judge outputs for later [#5 human validation](https://github.com/Sholpan1no/slidemate-westlake/issues/5).

## Objective and supervisor priorities

Choose a reproducible, accessible configuration that tests SlideMate with strong, recognizable contemporary models and fits an agreed budget. Sholpan reports the professor's priorities as popular models, frontier capability, and broader model coverage to strengthen the paper's interest and evidence.

Keep these evidence dimensions separate, with the current resource cap taking priority:

- **Recognition and adoption:** document why readers will recognize the model or family, using dated research usage and adoption evidence.
- **Capability, with frontier standing optional:** establish the standing of the exact version and inference configuration in relevant evaluations. A famous family, recent release, large parameter count, or vendor's “frontier” label alone is insufficient.
- **Breadth with a purpose:** each additional tested model must answer an identified research question. More generator backbones can test portability; a second judge tests evaluation sensitivity. Neither more aliases nor more models automatically establishes validity or independent replication.

The current selection starts with the USD 50 total resource constraint, verified access, and task suitability. Recognizable efficient models used by related educational projects belong in the core search. Frontier-only generator/judge selection is no longer a requirement: it produced unaffordable proposals without establishing task-specific judge validity. A premium reference can be considered only if it has a defined purpose and fits the same total cap. Do not call an efficient candidate frontier without evidence. The earlier ten-repeat design remains explicit; a one-repeat feasibility proposal does not amend the experiment protocol.

## Roles and controls

- **Generator:** Curator, Questioner, Pedagogy Critic, and the controllable question-generation stages of the authoring baselines. Map the actual stage-to-model assignments before selection. Within a generator condition, use the same backbone at comparable controllable stages and record exceptions, prompts, inputs, question budgets and repair opportunities. Equal backbone does not imply equal calls or token use.
- **Primary judge:** the preselected main preference evaluator on frozen concept/goal pairs.
- **Second judge:** a second fixed evaluator on the same pairs, context and two presentation orders. Prefer a different lineage from the primary; record relationships to every generator. Different vendors or families do not prove independent errors or absence of self-preference.

NotebookLM remains an external authoring baseline with an opaque underlying model. Do not certify its family independence. For Auto-Slides, record slide-generation and question-generation models separately, including externally acquired artifacts. Assessor/Tutor selection for the learning study remains outside this work package.

## Selection criteria

### 1. Practical requirements before execution

Desk-research candidates may have unknown access or identity, but they cannot be marked ready until these requirements are resolved:

- **Identity and lifecycle:** publisher, family, exact model/API ID, checkpoint or snapshot when available, release/version date, update/deprecation policy and serving provider. Resolve a campus alias to the actual deployment. For open weights record repository commit, tokenizer/chat template, precision/quantization and serving stack. For closed APIs record the strongest available version guarantee and response metadata; do not promise bitwise reproducibility from a seed or snapshot.
- **Access:** account entitlement, endpoint, campus-network/VPN requirements, geographic/service restrictions, quota, rate/concurrency limits and expected availability throughout the run. A public catalog is evidence of an offering, not evidence of our access.
- **Input and output:** usable context/output limits for the actual lecture workload, supported languages, images when required, complete stimuli and valid structured outputs. A headline context size does not establish useful long-context reasoning. Vision capability in a model does not make the current text-based frozen payload image-compatible.
- **Integration:** compatibility with the repository's [providers](../provider.md), exact parameter support, timeouts and failure handling. The [frozen judging path](https://github.com/Sholpan1no/slidemate-westlake/blob/dea1c44fa300d16bf4d84d58129ab412479b14bd/docs/protocol/reproduction.md) requires an explicit real adapter; a working Chat Completions example alone does not certify that integration. Document any new adapter work.
- **Material handling:** permission to submit each lecture to that service, applicable retention/training terms and license/use restrictions. Keep restricted lecture files and credentials outside Git and release assets.
- **Resources:** a full-pipeline estimate for one and five lectures fits a proposed spending/compute and runtime cap. A “free” campus endpoint still has quotas, queueing and resource costs; unknown limits remain unknown.

If the endpoint cannot pin a revision, mark the version guarantee as limited and request operator clarification. A moving alias alone is unresolved. Any accepted residual limitation must be documented in the recommendation and reviewed by Wenjia; do not silently claim an immutable model.

### 2. Capability evidence within the budget

Use a dated selection cutoff and evaluate exact versions, not brands. Prioritize evidence from lecture-grounded generation, criticism and educational evaluation, plus role-relevant external evaluations. The earlier top-ten/frontier screen is withdrawn as a core admission rule. Record limits of evidence, price, lifecycle and the complete deployment identity; neither a high rank nor a low price validates a judge.

Do not count multiple reasoning-effort settings of one version as distinct models. Keep the actual evaluated setting, tools, prompts, inference budget and uncertainty where available. Two sites repeating the same vendor result are not two independent evaluations. A new flagship without external evidence can enter the longlist as provisional, not as a verified frontier selection.

Check both broad standing and task-relevant dimensions: mathematical/scientific reasoning, factual reliability, instruction following, long-context grounding, and visual/document understanding if our input requires it. Do not infer that the top coding agent is the best question generator or educational judge. “Frontier at selection time” is a dated operational description, not a permanent or universal property.

### 3. Popularity and research relevance

Record recognizable family-level adoption separately from evidence about the exact version. Useful signals include repeated use in independent relevant papers, reported deployment/adoption, and dated Hub downloads or repository activity for open models. Identify the source, observation window and what each number measures. Downloads, likes, Arena votes and publication counts are different signals and cannot be treated as interchangeable market share.

A newly released version may have little exact-version paper usage; say so. Historical family adoption can support recognition but cannot establish the new version's quality. Popularity raises priority among suitable candidates; it cannot compensate for unresolved identity, unsuitable inputs or weak task fit.

### 4. Role-specific suitability

For **generation**, inspect concept/goal alignment, correctness and completeness of questions/reference answers, grounding in lecture evidence, mathematical notation, chemistry diagrams, ML explanations and historically defensible answers. Include stimulus completeness, misconception/diagnosis support and structured-output reliability. Evaluate the stages actually used by SlideMate rather than a generic chat prompt.

For **judging**, inspect correctness reasoning and concept/goal adherence, supported verdict/rationale format, failures, order sensitivity, verbosity/style preference, generator-family relationships and possible self-preference. Public judge evaluations and defect checks can motivate a choice but cannot validate it for our educational pairs. The foundational [LLM-as-a-Judge study](https://arxiv.org/abs/2306.05685) documents position, verbosity and self-enhancement biases; #5 remains the separate domain-linked human check.

Compare evidence as supported, partial, unknown or contradicted, with notes and sources. Keep these dimensions separate instead of inventing a single score that lets low price offset an invalid contract. Use cost and latency to choose among scientifically suitable options and expose the tradeoffs.

## Where to search

### A. University catalog and deployments

Start with the user-supplied campus screenshot. It lists DeepSeek-V4.1-Flash (`deepseek-flash`), GLM-5.3-Flash (`glm-flash`) and Qwen 3.8 / Qwen3.8-27B (`Qwen`) as text/image offerings. These are screenshot-reported names and capabilities, not verified deployment identities or access measurements. The screenshot's date and live catalog URL have not been established.

“OpenAI” and “Claude” occur in its **API Format** column; they do not identify the underlying model family. Embedding and reranking entries do not fill our generator/judge roles. Entries labeled offline are not ready candidates until availability changes.

Obtain the catalog URL and administrator version/serving information. Resolve aliases, modalities, update policy, quota and material-handling rules, then test authorized access. Do not copy the screenshot, private endpoints or credentials into public artifacts.

The official [DeepSeek API documentation](https://api-docs.deepseek.com/) currently maps `deepseek-flash` to DeepSeek-V4.1-Flash-1017 and documents legacy IDs being served by the newer model. This supports checking alias drift; it does **not** prove that a university gateway serves that same revision.

### B. Global providers and model publishers

Search beyond the campus catalog, including US, Chinese, European and other publishers. Start with current official catalogs from [OpenAI](https://developers.openai.com/api/docs/models), [Anthropic](https://platform.claude.com/docs/en/models/overview), [Google](https://aistudio.google.com/docs/models), [DeepSeek](https://api-docs.deepseek.com/), [Qwen](https://huggingface.co/Qwen), [Z.ai](https://huggingface.co/zai-org) and [Mistral](https://docs.mistral.ai/models), and add publishers surfaced by relevant evaluations or papers. These are discovery routes, not a ranked or selected model list. Geography broadens discovery; it is not a proxy for quality or error independence.

Consult model cards, technical/system reports, API references, pricing, lifecycle pages and terms. Mark vendor evaluations as vendor-reported. The [Hub model-card documentation](https://huggingface.co/docs/hub/model-cards) explains the intended documentation of uses, limitations and evaluation results; a card is useful evidence, not an independent endorsement. Verify the original publisher, checkpoint and license rather than treating a community derivative as identical.

### C. External evaluations

Use [Artificial Analysis](https://artificialanalysis.ai/leaderboards/models) and its [methodology](https://artificialanalysis.ai/methodology/intelligence-benchmarking) to discover candidates and inspect capability/cost/speed evidence. Read the benchmark composition and inference settings behind an aggregate index. Use [Arena](https://arena.ai/leaderboard) and [its evaluation description](https://arena.ai/how-it-works) for complementary preference evidence, checking the relevant text, vision or document category. Neither establishes educational correctness or judge validity for SlideMate.

Prefer primary benchmark reports and evaluator-produced results over recycled ranking screenshots. Record evaluation version, retrieval date, model ID/effort, score/rank, uncertainty/sample size where available, tools/harness, and whether the exact deployment matches our candidate. Do not compare incompatible scores or infer meaningful superiority from a tiny uncertain rank difference.

### D. Papers with similar agent missions

Search ACL Anthology (including BEA and system demonstrations), arXiv, OpenReview and Hugging Face Papers. Use discovery indexes to locate the original paper and author code; social posts and summaries are leads. Search recent work first, then trace foundational work and follow citations. Log queries, date, inclusion reasons and whether a source is peer-reviewed or a preprint.

Example query families:

- `("question generation" OR "assessment generation") AND ("multi-agent" OR "LLM agents")`
- `("lecture slides" OR "lecture-grounded") AND (questions OR assessment OR agents)`
- `("pedagogical alignment" OR "learning objectives" OR "Bloom taxonomy") AND "large language models"`
- `("LLM-as-a-judge" OR "pairwise evaluation") AND (education OR correctness OR bias)`

Match missions to Curator-style extraction/grounding, Questioner-style generation, Critic-style verification and judge-style evaluation. Generic coding-agent papers are secondary unless they provide evidence about a relevant capability.

Seed papers located on 2026-11-14:

- [Instructional Agents (EACL 2026)](https://aclanthology.org/2026.eacl-long.191/): role-based collaboration for instructional material generation, including assessments. Relevant workflow lead.
- [CriticalBrew (ArgMining 2025)](https://aclanthology.org/2025.argmining-1.30/): multi-agent critical-question generation and LLM evaluation. Relevant generation/evaluation lead, with a different target task.
- [Chain-of-Exemplar (ACL 2024)](https://aclanthology.org/2024.acl-long.432/): multimodal educational question/distractor generation. Relevant visual-input lead.
- [Judging LLM-as-a-Judge (2023)](https://arxiv.org/abs/2306.05685): foundational judge-bias and human-agreement reference.

These are starting points identified from abstracts, not a completed review of their experiments. Before recording “the authors used model X,” inspect the methods/appendix and author configs. Extract exact model versions per role, input modalities, prompts, sampling/repair settings, budgets, human evaluation and limitations. If a paper gives only a family or alias, preserve that uncertainty. An older model's use in a relevant paper motivates investigation but does not establish current frontier standing.

## Search and comparison procedure

1. **Set the search date and inputs.** Record lecture formats/languages, diagram dependence, permitted services and known resource constraints. Keep unknowns visible; do not wait for every endpoint to be available before desk research.
2. **Build a bounded longlist.** Proposed first pass: about 8–12 exact model candidates across at least five distinct families, drawing from campus, global catalogs, external evaluations and about 6–10 closely related papers. These are effort bounds, not model quotas for the experiment or a claim of systematic-review completeness.
3. **Apply identity, access, suitability and cost screens.** Give each candidate a reasoned status: investigate, provisional, shortlist, blocked, excluded or selected after Wenjia's decision. Keep rejected alternatives and reasons. Campus and external candidates need the same task/contract checks; verify resource quotas instead of treating campus access as free.
4. **Prepare role-specific shortlists.** Aim for 2–3 credible options per role, with overlap allowed and disclosed. Attach evidence and a main/backup configuration. Do not multiply every possible generator–judge combination.
5. **Verify readiness under the agreed limits.** Start with documentation/account checks. If authorized, use a small predeclared development set for adapter, JSON, context, latency and failure checks. Paid calls require the agreed cap. Keep development diagnostics separate from formal outcomes and human-validation labels; do not select judges on favorable SlideMate wins or favorable human agreement.
6. **Cost and submit the recommendation.** Separate desk assumptions from access checks and measured diagnostics. Wenjia resolves model/resource choices; the #3 scientific protocol decisions remain separately pending until reviewed.

Expand the search when a role lacks viable affordable options, identity/access checks fail, task-relevant evidence is missing or an important alternative emerges. Stop the initial pass when each role has credible alternatives, the principal publisher/evaluation/literature routes have been covered, and two successive search batches add no option that changes the feasible shortlist or tradeoffs. Log the stopping decision and revisit lifecycle/access facts immediately before execution.

## How broader model coverage enters the study

The current #4 starting point remains one fixed generator configuration plus two fixed judges, one independent generation per system/lecture, first one lecture and then five. Preserve all four authoring baselines. Three roles do not imply a three-backbone generator comparison, and agent names are not model identities.

Propose a separately budgeted extension with **two or three generator families** if the pilot shows that inputs, matching and operation are usable and Wenjia approves the scientific scope. Within each generator block, compare SlideMate with the same controllable baselines under declared inputs/budgets. Keep the two judges fixed, separate the blocks and denominators, and predeclare handling of external baseline acquisitions. This tests whether conclusions transfer across backbones. Adding judges alone cannot answer that question.

Choose the expanded model roster and analysis before its scored outcomes. Use the operational pilot to estimate feasibility, including null/unfavorable results; do not expand only the configurations that favor SlideMate. Additional models are not additional independent lecture clusters or human participants, and five lectures do not establish broad generalization.

## Workload and budget accounting

For `P` frozen pairs and `J` judges, two fresh presentation orders require `2 * J * P` base judge requests. With two judges this is `4P`, before retries and other metrics. Across generator blocks use `4 * sum(P_g)`; pair yield may differ between blocks. Keep planned pair counts as scenarios until actual matching.

Account separately for Curator/Questioner/Critic calls and bounded repairs, every controllable baseline stage, Auto-Slides acquisition, external subscriptions/operator work, mapping/review work, auxiliary metrics, image/reasoning tokens, provider retries and protocol attempts. Prevent hidden multiplication of transport retries by outer retry policies. Log cache hits separately from fresh acquisition; cache replay is not an independent generation or judgment.

For one and five lectures, provide low/expected/high workload scenarios, dated token/unit rates, generation/matching assumptions, concurrency/rate-limit assumptions, estimated runtime and a bounded failure allowance. Separate API/compute spending from human preparation/review time. Reconcile estimates with measured calls, failures, usage and latency after the pilot; do not equate five lectures to exactly five times the first lecture.

## Evidence record and handoff

For each shortlisted candidate retain:

- Identity, publisher/lineage, release and access dates, exact serving route and version guarantee.
- Proposed roles/stages and links to official model/API/lifecycle/pricing/terms sources.
- Dated adoption and exact-version capability evidence, with evaluation settings and limitations; frontier standing only when claimed.
- Task-fit evidence from papers and any authorized development diagnostics, clearly distinguished.
- Parameters, context/modalities, adapter work, rate limits and retry/cache behavior.
- Full-pipeline budget assumptions, access status, unresolved questions and selection/exclusion rationale.

Source records distinguish **vendor claim**, **external evaluation**, **paper-reported use**, **campus-catalog claim**, **measured locally**, and **unknown**. Preserve a retrieval date and a permitted stable export or revision reference where possible. Do not turn a catalog assertion into a measured result.

Extend this file with the dated longlist/shortlist, evidence records, cost scenarios and final decision once researched. Link permitted machine-readable configs/calculations from it when available. It is the versioned rationale; executable configs, frozen run bundles and raw records remain separate artifacts.

Post a concise recommendation and decision questions in #4; put the coordination update in #1. Code/adapter changes belong in a PR. Follow #4's draft-to-prerelease handoff for reviewed pilot packages and results, including exact code commit, run/model/config/prompt identities and corresponding manuscript revision. Preserve reviewed versions; corrections receive a new revision. Update the manuscript with the selected configuration, method and limitations after the decision. No separate model-selection issue is required.
