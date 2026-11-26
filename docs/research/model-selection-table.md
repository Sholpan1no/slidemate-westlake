# Model-selection decision package for Wenjia

Historical planning scope: the November 25, 2026 [baseline scope decision](baseline-scope-2026-11-25.md) supersedes this package's inclusion of Auto-Slides + prompt as a question-generation baseline. Auto-Slides now has an auxiliary student-question-driven slide-generation role. The older proposals, family checks, and cost calculations below retain their original provenance and must not be treated as current-scope estimates without recalculation.

Status: conditional proposals for account verification and a resource decision; no configuration is execution-ready. Evidence date: 2026-11-15, Asia/Shanghai. Existing A–D evidence is unchanged.

## CONTEXT_BLOCK

```text
Goal: issue #4 model selection only: primary/backup configurations, conditional costs and one Gate R question.
Audited repository: a2dec2ff145fc176a80d5c4c2d809dc87380cb8b; PR #8 is evidence groundwork, not a model decision.
Current source: user-supplied SlideMate_Sholpan_NAACL_Demo_Track-4.pdf, SHA-256 57014c2a18abbe526db3baebed4f62e863e1304c05e190fcb0dae270b937a396.
The attached PDF has a human study in section 4.3, no section 4.5, and no simulated-student evaluation.
Four roles and ten repeats are the user-confirmed costing proposal; no candidate is the paper’s selected model.
Roles: shared generator, primary judge, second judge, and conditional small/cheap simulated student.
Shared generator must reach all controllable systems; upstream Auto-Slides API compatibility is unknown.
Primary judge must differ from all evaluated-system families under the requested stricter rule; NotebookLM/upstream families are unknown.
Second judge uses a third planning family; version changes do not establish family independence.
Google candidates are flagged: LearnLM is Gemini-related, but is related work in this PDF; NotebookLM family remains unknown.
Each generator/judge needs separate zh/en evidence; current task-specific bilingual evidence is unknown.
Provider retention/training and permission to process Westlake materials can disqualify a candidate; permission is unknown.
Cost both orders and two judges as 4P, plus generation, matching, student/support and held-out/auxiliary scoring; unknowns do not become zero.
No inference, endpoint probes, existing-evidence edits or publication; S01/S02 cleanup is separate, and pilot/#5/#6 work is deferred.
Only Gate R remains: Wenjia chooses configuration and spending/call/retry/runtime caps for one and five lectures.
```

## Source check and decision boundaries

The supplied PDF supersedes the older section references as evidence of the current manuscript. On PDF page 6, sections 4.1–4.2 specify a shared generator, four authoring opponents, goal-matched frozen pairs, two presentation orders and two fixed judges. The primary-judge wording there is different family from the generator; the stricter all-evaluated-systems rule below comes from the user’s request. Section 4.3 on page 7 is a human user study. LearnLM appears as related work on page 3 and a Gemini-related reference on page 9, not as an evaluated authoring baseline. Section G on page 15 calls for language-specific real-answer assessment reporting. The attached PDF names no selected model.

**Unresolved held-out scope:** section 4.1 describes instructor held-out retention/transfer items broadly; section 4.3 and Appendix F concern the user study, while audited issue #4 limits required held-out tests to its two user-study lectures. This package neither adds tests to every computational lecture nor deletes their possible cost. Applicability, scoring occasions and counts remain `unknown` in the calculator. No #5/#6 implementation is proposed.

Numbers marked `sourced` are observations or repository defaults; using a default as a workload allocation is still an `assumption`. `calculated` numbers follow those inputs. `unknown` means no verified value, never free/zero. All prices below are `sourced`, in USD per 1M text tokens, standard direct-provider list observations, not account quotations. Cache discounts are not assumed.

**Separate quick cleanup:** S01/G5 structural-validation repair and S02/G6 protocol-link repair remain a separate small task; neither was executed here and neither is on this selection path. **Optional S03/G7:** not run; EducationQ evidence does not change these conditional role choices because they depend on present identities, access, bilingual suitability, terms and list rates, not historical teaching-model rankings. Revisit D08 only if a concrete claim would change a candidate priority or role.

**Deferred dependency:** lecture inventory/preparation, prereleases, PR #7 integration, and pilot execution (S04, S08–S12) remain deferred; readiness for those activities is not implied.

## Candidate tables

All ten existing B candidates are retained in the generator pool. The judge tables focus on the two proposals and flagged Google alternatives; omission from a judge table is not an exclusion. One sourced supplement is added only for the student role. `family` preserves the B wording and gives a conservative planning group: all GPT versions use group GPT, all Claude versions group Claude, and so on. Groups prevent treating versions as independent families; they do not prove independent errors or immutable checkpoints.

Access owner in every unknown cell is Sholpan as coordinator plus the authorized account holder, whose name is unknown. Method: inspect project/account entitlement, regional/service and quota documentation; do not probe endpoints. For zh/en, generic English documentation or a text modality claim does not establish lecture-grounded generation/judging in either language.

Cell references use `B:<id>.<field>` for `models/research/B-publishers/candidates.yaml` and `I:<JSON Pointer>` for [model-selection-cost-inputs.json](model-selection-cost-inputs.json). Those records include original URLs and observation dates. Prices/context newly observed here are supplements in I, not edits to B.

### Generator

| candidate (publisher/API label) | family | family constraint (yes/no/unknown + reason) | access (verified/unknown + owner + method) | zh/en evidence | context window and structured output | price per 1M tokens in/out | rate limits | retention/training terms | evidence ref (file + field) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OpenAI / `gpt-6-astra` | GPT-6; group GPT | unknown — complete system families unresolved; see A/B checks | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1050000; unknown | 10 / 50; long-input/tier conditions in B | unknown; account holder to inspect dashboard/docs | API training opt-in only; abuse logs normally up to 30 days; endpoint state differs; Westlake permission unknown (observations.openai_terms) | I:/models/B-gpt-6-astra; B:B-gpt-6-astra.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence |
| OpenAI / `gpt-6.1-sol` | GPT-6.1; group GPT | unknown — complete system families unresolved; see A/B checks | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1050000 (publisher count); publisher documents structured outputs; untested | 2 / 10; long-input/tier conditions in I | unknown; account holder to inspect dashboard/docs | API training opt-in only; abuse logs normally up to 30 days; endpoint state differs; Westlake permission unknown (observations.openai_terms) | I:/models/B-gpt-6.1-sol; B:B-gpt-6.1-sol.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence; I:/observations/sol/fields |
| Anthropic / `claude-fable-5-2` | Claude; group Claude | unknown — complete system families unresolved; see A/B checks | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1M (source notation; exact expansion unknown); unknown | 8 / 40 | unknown; account holder to inspect dashboard/docs | 30-day retention required; ZDR by express authorization; training unknown; Westlake permission unknown | I:/models/B-claude-fable-5-2; B:B-claude-fable-5-2.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence; I:/observations/fable/fields |
| Anthropic / `claude-opus-5-5` | Claude; group Claude | unknown — complete system families unresolved; see A/B checks | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1M (source notation; exact expansion unknown); unknown | 4 / 20 | unknown; account holder to inspect dashboard/docs | retention unknown; training unknown; Westlake processing permission unknown | I:/models/B-claude-opus-5-5; B:B-claude-opus-5-5.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence; I:/observations/opus/fields |
| Google / `gemini-4-carbon` | Gemini 4; group Gemini | unknown — FLAGGED: possible Google overlap; LearnLM conditional risk and opaque NotebookLM; Gate R | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1048576; publisher feature claim in B.evidence.generation_fit; untested | unknown / unknown | unknown; account holder to inspect dashboard/docs | retention unknown; training unknown; Westlake processing permission unknown | I:/models/B-gemini-4-carbon; B:B-gemini-4-carbon.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence |
| Google / `gemini-4-argon` | Gemini 4; group Gemini | unknown — FLAGGED: possible Google overlap; LearnLM conditional risk and opaque NotebookLM; Gate R | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1048576; publisher feature claim in B.evidence.generation_fit; untested | unknown / unknown | unknown; account holder to inspect dashboard/docs | retention unknown; training unknown; Westlake processing permission unknown | I:/models/B-gemini-4-argon; B:B-gemini-4-argon.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence |
| DeepSeek / `deepseek-flash` | DeepSeek V4.1 Flash; group DeepSeek | unknown — complete system families unresolved; see A/B checks | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1M (source notation; exact expansion unknown); publisher JSON output documented; untested | 0.30 / 1.20 (peak cache miss); off-peak 0.15 / 0.60 | publisher concurrency 2500; effective account RPM/TPM/concurrency unknown | retention unknown; training unknown; Westlake processing permission unknown | I:/models/B-deepseek-flash; B:B-deepseek-flash.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence; I:/observations/deepseek/fields |
| Z.ai / `glm-5.3` | GLM; group GLM | unknown — complete system families unresolved; see A/B checks | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | Source reports 1M context; exact expansion and workload effectiveness are unknown in this pass. No guessed integer is supplied.; unknown | unknown / unknown | unknown; account holder to inspect dashboard/docs | retention unknown; training unknown; Westlake processing permission unknown | I:/models/B-glm-5.3; B:B-glm-5.3.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence |
| Mistral AI / `mistral-large-4` | Mistral Large; group Mistral | unknown — complete system families unresolved; see A/B checks | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1M (source notation; exact expansion unknown); publisher documents structured outputs; untested | 0.70 / 2.10 | unknown; account holder to inspect dashboard/docs | retention unknown; training unknown; Westlake processing permission unknown | I:/models/B-mistral-large-4; B:B-mistral-large-4.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence; I:/observations/mistral/fields |
| Alibaba Cloud / `qwen4-max-preview` | Qwen; group Qwen | unknown — complete system families unresolved; see A/B checks | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | Source reports 1M context; exact expansion and workload effectiveness are unknown in this pass. No guessed integer is supplied.; unknown | unknown / unknown | unknown; account holder to inspect dashboard/docs | retention unknown; training unknown; Westlake processing permission unknown | I:/models/B-qwen4-max-preview; B:B-qwen4-max-preview.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence |

### Primary judge

| candidate (publisher/API label) | family | family constraint (yes/no/unknown + reason) | access (verified/unknown + owner + method) | zh/en evidence | context window and structured output | price per 1M tokens in/out | rate limits | retention/training terms | evidence ref (file + field) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Anthropic / `claude-fable-5-2` | Claude; group Claude | unknown — A/B known authoring families differ; NotebookLM/upstream unresolved | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1M (source notation; exact expansion unknown); unknown | 8 / 40 | unknown; account holder to inspect dashboard/docs | 30-day retention required; ZDR by express authorization; training unknown; Westlake permission unknown | I:/models/B-claude-fable-5-2; B:B-claude-fable-5-2.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence; I:/observations/fable/fields |
| Anthropic / `claude-opus-5-5` | Claude; group Claude | unknown — A/B known authoring families differ; NotebookLM/upstream unresolved | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1M (source notation; exact expansion unknown); unknown | 4 / 20 | unknown; account holder to inspect dashboard/docs | retention unknown; training unknown; Westlake processing permission unknown | I:/models/B-claude-opus-5-5; B:B-claude-opus-5-5.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence; I:/observations/opus/fields |
| Google / `gemini-4-carbon` | Gemini 4; group Gemini | unknown — FLAGGED: possible Google overlap; LearnLM conditional risk and opaque NotebookLM; Gate R | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1048576; publisher feature claim in B.evidence.generation_fit; untested | unknown / unknown | unknown; account holder to inspect dashboard/docs | retention unknown; training unknown; Westlake processing permission unknown | I:/models/B-gemini-4-carbon; B:B-gemini-4-carbon.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence |

### Second judge

| candidate (publisher/API label) | family | family constraint (yes/no/unknown + reason) | access (verified/unknown + owner + method) | zh/en evidence | context window and structured output | price per 1M tokens in/out | rate limits | retention/training terms | evidence ref (file + field) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OpenAI / `gpt-6.1-sol` | GPT-6.1; group GPT | unknown overall — third family in its proposed configuration; opaque systems unresolved | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1050000 (publisher count); publisher documents structured outputs; untested | 2 / 10; long-input/tier conditions in I | unknown; account holder to inspect dashboard/docs | API training opt-in only; abuse logs normally up to 30 days; endpoint state differs; Westlake permission unknown (observations.openai_terms) | I:/models/B-gpt-6.1-sol; B:B-gpt-6.1-sol.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence; I:/observations/sol/fields |
| Google / `gemini-4-argon` | Gemini 4; group Gemini | unknown — FLAGGED: possible Google overlap; LearnLM conditional risk and opaque NotebookLM; Gate R | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1048576; publisher feature claim in B.evidence.generation_fit; untested | unknown / unknown | unknown; account holder to inspect dashboard/docs | retention unknown; training unknown; Westlake processing permission unknown | I:/models/B-gemini-4-argon; B:B-gemini-4-argon.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence |
| DeepSeek / `deepseek-flash` | DeepSeek V4.1 Flash; group DeepSeek | unknown overall — third family in its proposed configuration; opaque systems unresolved | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1M (source notation; exact expansion unknown); publisher JSON output documented; untested | 0.30 / 1.20 (peak cache miss); off-peak 0.15 / 0.60 | publisher concurrency 2500; effective account RPM/TPM/concurrency unknown | retention unknown; training unknown; Westlake processing permission unknown | I:/models/B-deepseek-flash; B:B-deepseek-flash.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence; I:/observations/deepseek/fields |

### Simulated student

| candidate (publisher/API label) | family | family constraint (yes/no/unknown + reason) | access (verified/unknown + owner + method) | zh/en evidence | context window and structured output | price per 1M tokens in/out | rate limits | retention/training terms | evidence ref (file + field) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mistral AI / `ministral-3b-2512` | Ministral 3; group Mistral | unknown overall — Mistral differs from proposed Claude primary judges; learner behavior unverified | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 256k (source notation; exact expansion unknown); publisher documents structured outputs; untested | 0.10 / 0.10 | unknown; account holder to inspect dashboard/docs | weight license Apache 2.0 is not hosted-service terms; retention/training/Westlake permission unknown | I:/models/supplement-ministral-3b-2512; I:/observations/student/fields (new sourced supplement) |
| DeepSeek / `deepseek-flash` | DeepSeek V4.1 Flash; group DeepSeek | unknown overall — Mistral differs from proposed Claude primary judges; learner behavior unverified | unknown; Sholpan + account holder (name unknown); dashboard/entitlement docs | zh: unknown; en: unknown | 1M (source notation; exact expansion unknown); publisher JSON output documented; untested | 0.30 / 1.20 (peak cache miss); off-peak 0.15 / 0.60 | publisher concurrency 2500; effective account RPM/TPM/concurrency unknown | retention unknown; training unknown; Westlake processing permission unknown | I:/models/B-deepseek-flash; B:B-deepseek-flash.family/exact_model_id/context_limit/pricing/access_status/license_and_material_terms/evidence; I:/observations/deepseek/fields |

The one new student candidate is [Ministral 3 3B](https://docs.mistral.ai/models/ministral-3-3b-25-12), publisher API label `ministral-3b-2512`. Its [official standard USD pricing](https://docs.mistral.ai/inference/pricing) is 0.10 input / 0.10 output per 1M tokens. The publisher identifies a compact 3B model and documents structured outputs. Its ability to behave as the required in-context learner, zh/en task behavior and account access remain unknown. DeepSeek Flash is an existing-B alternative whose size and learner suitability are unknown; it is not certified as a small student.

## Primary and backup proposals

Both are **conditional priorities for human verification**, not ready configurations or established frontier/judge-quality selections. No current candidate has verified account access or task-specific zh/en evidence. Retention/training incompatibility or lack of Westlake processing permission can remove either proposal.

### A — primary proposal

- generator: `gpt-6.1-sol` (GPT planning family).
- primary_judge: `claude-fable-5-2` (Claude planning family).
- second_judge: `deepseek-flash` (DeepSeek planning family).
- simulated_student: `ministral-3b-2512` (Mistral planning family).

Family check, system by system:

- Auto-Slides question stage: GPT; primary-judge separation: yes, differs from Claude.
- Auto-Slides upstream stage: unknown; primary-judge separation: unknown.
- Bloom-CoT: GPT; primary-judge separation: yes, differs from Claude.
- NotebookLM: unknown; primary-judge separation: unknown.
- Plain LLM: GPT; primary-judge separation: yes, differs from Claude.
- SlideMate: GPT; primary-judge separation: yes, differs from Claude.
- Simulated student (proposed auxiliary role, not an authoring opponent): Mistral; no student-learning validity is asserted.
- Third-family check among generator / primary / second: **yes** at named planning-family level.
- Strict overall family check: **unknown**. Neither configuration can certify primary independence from every evaluated system while NotebookLM and upstream Auto-Slides are unresolved.

### B — backup proposal

- generator: `deepseek-flash` (DeepSeek planning family).
- primary_judge: `claude-opus-5-5` (Claude planning family).
- second_judge: `gpt-6.1-sol` (GPT planning family).
- simulated_student: `ministral-3b-2512` (Mistral planning family).

Family check, system by system:

- Auto-Slides question stage: DeepSeek; primary-judge separation: yes, differs from Claude.
- Auto-Slides upstream stage: unknown; primary-judge separation: unknown.
- Bloom-CoT: DeepSeek; primary-judge separation: yes, differs from Claude.
- NotebookLM: unknown; primary-judge separation: unknown.
- Plain LLM: DeepSeek; primary-judge separation: yes, differs from Claude.
- SlideMate: DeepSeek; primary-judge separation: yes, differs from Claude.
- Simulated student (proposed auxiliary role, not an authoring opponent): Mistral; no student-learning validity is asserted.
- Third-family check among generator / primary / second: **yes** at named planning-family level.
- Strict overall family check: **unknown**. Neither configuration can certify primary independence from every evaluated system while NotebookLM and upstream Auto-Slides are unresolved.

A prioritizes a lower-list-rate GPT generator over Astra and keeps Fable as the broad-capability primary-judge candidate. C records AA display scores for these versions, but those aggregate scores do not validate educational judging or bilingual task fit. B changes the generator to DeepSeek and uses Opus plus Sol as judges to lower the priced scenario subtotal while preserving three named families. The AA version matches remain partial; neither proposal establishes frontier standing or exact evaluated deployment equivalence. These are explicit feasibility tradeoffs, not a composite quality ranking.

**Shared-generator route check:** `src/slidemate/experiments/baselines.py:31–59` passes a common provider to Plain LLM, Bloom-CoT and the question stage after archived Auto-Slides output. `src/slidemate/llm/factory.py:26–52` provides `openai_compat`, `responses` and `mock` only. The external Auto-Slides pipeline is not implemented in that local path. A separate static check of [the official implementation at d07d547](https://github.com/Westlake-AGI-Lab/Auto-Slides/tree/d07d547553d91322215f9ee2de24e8346aef2345) found configurable `model_name` and `OPENAI_API_BASE` in the inspected `ChatOpenAI` construction, and `args.model` propagation in main calls. Static route configuration is therefore present, but compatibility of each candidate’s parameters, initialization order and every enabled LLM stage remains **unknown**. Its global `get_llm_interface` retains the first initialized model, so later arguments alone do not prove replacement. File hashes and locators are in I `/observations/auto_slides_static`. The operator must resolve the exact configuration and all-stage mapping; no endpoint was contacted and no author code was executed.

**Judge integration:** native Anthropic routing is not established by this repository provider factory. A configured compatible gateway, accepted parameters and its actual serving/terms/pricing are unknown. Fable requires omission of sampling parameters that the general adapter can send. Keep direct publisher list-rate arithmetic conditional; it is not evidence that a gateway has the same rate or identity.

**Google flag:** Gemini candidates remain in the tables. Under the requested strict rule, a Gemini primary judge would conflict if a Gemini/LearnLM system were evaluated; the current PDF does not evaluate LearnLM. Opaque NotebookLM and unknown upstream Auto-Slides also prevent certification. A Google generator would require non-Google primary and third-family judges under that rule. No Google candidate is labelled usable or unusable; the same unknown-family limitation also affects non-Google judges.

**Terms filter:** Fable’s required retention is a concrete constraint, not lecture permission. OpenAI API opt-in training and retention documentation is route/account dependent. Other hosted training/retention policies remain unknown here. Obtain both the applicable service terms and permission from the material rights holder; model weight licenses do not grant permission to submit Westlake slides.

## Reproducible calculation

```sh
python3 scripts/calculate_model_selection.py --output docs/research/model-selection-cost-results.json
python3 -m unittest discover -s tests/models -p test_calculate_model_selection.py -v
```

Inputs and all quantitative classifications: [model-selection-cost-inputs.json](model-selection-cost-inputs.json). Generated summary output: [model-selection-cost-results.json](model-selection-cost-results.json). Use `--details` to emit all component-level calls and costs. Calculator uses only the Python standard library, opens no source URLs and never invokes providers.

Illustrative workload assumptions: 10 repeats; one language version per lecture (not automatic zh/en duplication); 12 concept units and 60 retained questions per system; complete matching to all four opponents; low/expected/high uniformly use 0/1/3 revision rounds. The 60-question allocation mirrors 12×5 authoring defaults but is not an approved or measured budget. All systems are assigned the same retained count for this scenario; actual candidate/match yield remains unknown. Token budgets are assumptions, including all billable reasoning output, and are not verified provider limits.

For L lectures, R repeats, V language variants, B opponents and Q matched retained items: scenario P=L×R×V×B×Q; base judging requests = 2×J×P=4P. Here P is 2400 for one lecture and 12000 for five; judging calls are 9600 and 48000. These are scenario counts, not observed match counts. Do not apply the repeat multiplier again if P already includes all repeats.

Generation calls per lecture/repeat: 1 Curator + 12 initial drafts + Q×(1+r) Critic calls + Q×r revisions, plus one request each for Plain LLM, Bloom-CoT and the Auto-Slides question stage. External slide generation and NotebookLM acquisitions are separate unknown components. Calls/retries are not made by this calculator.

Priced authoring + pairwise subtotals, USD, conditional on those assumptions and direct-provider list rates:

- primary, 1 lecture(s): low 947.18; expected 966.98; high 1006.58 — **calculated partial subtotal; full cost unknown**.
- primary, 5 lecture(s): low 4735.90; expected 4834.90; high 5032.90 — **calculated partial subtotal; full cost unknown**.
- backup, 1 lecture(s): low 678.534; expected 681.144; high 686.364 — **calculated partial subtotal; full cost unknown**.
- backup, 5 lecture(s): low 3392.67; expected 3405.72; high 3431.82 — **calculated partial subtotal; full cost unknown**.

Unknown components are present, not omitted: matching/model mapping and human effort; student sessions and supporting agent calls; student held-out answers and independent scoring; zh/en auxiliary/Assessor scoring; external acquisitions/subscriptions; retry allowance; effective quota/concurrency/runtime. Supplemental call counts include all repeats and language variants for one applicable lecture and must not be multiplied a second time. Held-out applicability is independently unknown for both one- and five-lecture cases. The complete total stays `unknown` until each included component is specified or explicitly disabled as a labelled assumption. Human collection/scoring work under #5/#6 is not scheduled or priced as if its workload were known.

No blanket zero for caching, retries, instructor review, account entitlements, image/tool billing, long-prompt premiums or taxes is inferred from missing evidence. The priced core is text-only with short-prompt, standard-tier and no cache-discount assumptions; actual usage outside those assumptions invalidates that subtotal. Five-lecture arithmetic scales only this identical synthetic workload; actual five-lecture costs need not equal five times the first.

## One Gate R request — draft only

> Wenjia, would you choose conditional configuration A (Sol generator, Fable primary judge, DeepSeek Flash second judge, Ministral 3B student) or B (DeepSeek Flash generator, Opus primary judge, Sol second judge, Ministral 3B student), or specify a replacement? For both one and five lectures, please set caps on spending, calls, retries and runtime. The four-role/10-repeat scenario is a proposal; the supplied current paper has no simulated-student evaluation, and held-out applicability remains unknown. The quoted subtotals cover authoring and pairwise judging only; full costs are unknown pending the listed account, matching, student/scoring and acquisition inputs. Under the requested all-systems family rule, both proposals remain unknown because NotebookLM and upstream Auto-Slides families are unresolved: should Google-family options remain flagged alternatives, and what treatment of that unresolved family overlap do you accept? Selection and caps would not authorize inference while access, API compatibility or material-processing permission remains unresolved.

## Open items for account and pipeline holders

- **O1 — account holder, name unknown; Sholpan coordinates:** inspect account/project dashboard and written provider entitlement for each proposed API label, region, serving route and version guarantee. Record a dated, redacted confirmation; do not send a model or `/models` request.
- **O2 — account holder/operator, name unknown:** inspect effective RPM/TPM/concurrency, billing tier, cache/reasoning/long-input charges and invoices/official rate schedules. Published DeepSeek concurrency is not account verification. Keep unsupported values unknown.
- **O3 — Auto-Slides operator, name unknown:** use the recorded public revision as a starting point; inspect initialization order, model propagation through every enabled LLM stage, and candidate parameter compatibility against each intended route. Preserve any incompatible stage or missing provider support as unknown.
- **O4 — material custodian/rights holder, identity unknown; Sholpan coordinates:** determine permission to process Westlake lecture material through each proposed route and reconcile retention/training terms. A prohibition rules out that route for those materials; this task does not collect or prepare lectures.
- **O5 — provider account/data owner, name unknown:** obtain applicable retention/training and account opt-in/ZDR documentation. Fable requires express authorization for ZDR; do not substitute a weight license or public feature page for hosted terms.
- **O6 — Sholpan prepares evidence for Wenjia:** locate version-specific zh/en generation/judging evidence and clarify the student construct plus held-out/matching/scoring call counts. Evidence is unknown now; no inference-based validation is authorized here.

## Evidence references

- B: [publisher collection](../../models/research/B-publishers/candidates.yaml), per-record field paths in each table.
- C: [external observations](../../models/research/C-evaluations/evidence.yaml), `observations[].reported_model_label`, `result`, `match_status`; display correspondence is not deployment equivalence.
- I: [new supplemental observations and calculation inputs](model-selection-cost-inputs.json), `observations`, `models`, `workload`, `token_budgets`, `supplemental_components`; original evidence files are untouched.
- Source PDF: user-supplied `SlideMate_Sholpan_NAACL_Demo_Track-4.pdf`, 17 pages, digest above; do not copy it into Git.

- I `/observations/sol`: [sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol), inspected 2026-11-15; publisher claims only.
- I `/observations/fable`: [fable](https://platform.claude.com/docs/en/models/fable-5-2/overview), inspected 2026-11-15; publisher claims only.
- I `/observations/opus`: [opus](https://platform.claude.com/docs/en/models/opus-5-5/overview), inspected 2026-11-15; publisher claims only.
- I `/observations/deepseek`: [deepseek](https://api-docs.deepseek.com/quick_start/pricing/), inspected 2026-11-15; publisher claims only.
- I `/observations/mistral`: [mistral](https://docs.mistral.ai/models/mistral-large-4-0), inspected 2026-11-15; publisher claims only.
- I `/observations/student`: [student](https://docs.mistral.ai/models/ministral-3-3b-25-12), inspected 2026-11-15; publisher claims only.
- I `/observations/openai_terms`: [openai_terms](https://developers.openai.com/api/docs/guides/your-data), inspected 2026-11-15; publisher claims only.
- I `/observations/auto_slides_static`: [pinned public Auto-Slides files](https://github.com/Westlake-AGI-Lab/Auto-Slides/tree/d07d547553d91322215f9ee2de24e8346aef2345), inspected 2026-11-15; configuration support is not execution verification.
