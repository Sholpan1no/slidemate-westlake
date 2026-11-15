# Model selection under the USD 50 cap

Revised 2026-11-15, Asia/Shanghai, after Sholpan rejected PR #9's expensive configurations and specified **USD 50 total for five lectures, including generation and evaluation**. This replaces the primary/backup recommendations at PR head `c87263cdc5af2c4ae1a3e7587651d15c06db7b36`. No paid inference or endpoint probe was performed.

**Recommendation:** withdraw the flagship-first proposals. Start with affordable DeepSeek / Mistral Small / GLM candidates and verify the university routes. The full ten-repeat paid experiment still exceeds the cap. A one-repeat feasibility pass has a calculated generation-and-pairwise subtotal of **$24.88 in the one-revision scenario, $27.49 in the three-revision scenario**. Its complete cost remains unknown; it is not a replacement for the ten-repeat experiment or an execution-ready selection.

## What was wrong with the earlier proposal

- The primary and backup both made a premium Claude judge the default for every pair. At the old primary's own rates, its primary-judge stage alone cost $4,512 for five lectures; the complete priced core was $4,834.90 in the one-revision scenario. Moving to the backup still left $3,405.72 before unresolved costs. This was not a useful affordable backup.
- The frontier-only admission rule excluded efficient models already used in relevant projects. Frontier standing does not establish educational judge validity. The [selection criteria](model-selection.md) now prioritize the user's budget, access and role suitability.
- Ten repeats, four opponents, 60 retained questions, two judges and two orders produce 48,000 judge calls. Ten repeats is an earlier design/configuration, not a requirement established by the supplied manuscript. It must remain visible in every comparison, not be silently replaced to make a cheaper total.
- The earlier 16,000-token judge input was unmeasured; it is retained here. The earlier 1,500-token judge output was also unmeasured. This revision allows 4,096 **billable** output tokens including reasoning and tests 8,192. GLM's publisher documents mandatory thinking, so visible JSON length is not its billed output length.
- A baseline output allowance of 3,000 tokens for 60 complete questions and answers was only 50 tokens per question. This revision uses an illustrative 12,000-token baseline output allowance and 6,000 tokens for an initial five-question drafting unit. These larger allowances are still assumptions, not validated yields.

## What comparable projects actually use

These are targeted precedents, not a popularity survey or proof that one model is best for SlideMate. Paper roles, current repository defaults, and publisher deployment claims are distinct evidence.

| Project and primary source | Models and roles actually observed | Consequence for SlideMate |
| --- | --- | --- |
| [Instructional Agents, EACL 2026](https://aclanthology.org/2026.eacl-long.191.pdf), §§4.1–4.2 and Appendix D | Compares GPT-4o, GPT-4o-mini and o1-preview for instructional generation; chooses GPT-4o-mini as its later default after finding comparable quality in its setting. Also studies these models as automated reviewers. | Strong direct precedent for an efficient backend in multi-agent course/assessment generation. Its reviewer results also show limited discrimination versus humans; they do not validate cheap automated judges for us. |
| [EduAgentQG, arXiv v2](https://arxiv.org/html/2511.11635v2), §§4.2 and 4.7 | Generation conditions: Gemini-2.5-Flash, GPT-4o-mini, Qwen2.5-72B-Instruct. Automated judges: DeepSeek-V3 and GPT-4o, averaged. Counts all agent calls in its generation cost analysis. | Cheap generation is normal in closely matched educational-agent research. This paper does **not** establish that GPT-4o-mini or a small Mistral is a valid judge; do not mix up generation and judge roles. Its per-sample costs do not equal our full evaluation cost. |
| [QA_GEN author code, pinned agents.py](https://github.com/aminsmd/QA_GEN/blob/0f86a8cc5cd20bc2f7545dc6cabc4751104d12ea/agents.py), lines 284–294 and client bindings | The custom request specifies `gpt-4o-mini`. Rechecked through GitHub API; SHA-256 `c4c11799c3ff2e1a89465096bb94c8b1c665223c7cf9a7b791208404a0723213`. | A concrete efficient multi-agent question-generation implementation. Static source is not evidence of the model used in every published experiment. Existing [D06 observations](../../models/research/D-papers/evidence.yaml) keep that distinction. |
| [KT4EQG author repository](https://github.com/UCSB-NLP-Chang/KT4EQG), Training / Released Checkpoints | The documented training example uses `Qwen/Qwen3-8B`, with SFT and RL stages; evaluation uses released task-trained checkpoints. | An 8B open-model route deserves consideration when campus hardware is available. It is a trained exercise-generation system, not evidence that the unmodified base checkpoint works equally well. README observed on this date; historical paper-run commit is unknown. |
| [Auto-Slides author repository](https://github.com/Westlake-AGI-Lab/Auto-Slides), CLI instructions | Documents `--model`, with `gpt-4o` as default. | The default is configurable; a frontier flagship is not required by that CLI. Compatibility of every internal stage with a cheap replacement still needs verification. Slide generation and our question-generation stage remain separate. |

The original [D-paper evidence](../../models/research/D-papers/evidence.yaml) remains intact. No claim of market-wide adoption is made. Sources were checked on 2026-11-15. GitHub HTML/raw access to the pinned QA_GEN file failed; GitHub API retrieval verified its existing hash. No author code was executed.

## Affordable candidates and deployment identities

All prices below are uncached standard USD per one million **text** tokens, observed on 2026-11-15. No cache, batch, off-peak, free-tier or campus discount is assumed. Account access, quotas, material-processing permission and task-specific zh/en behavior are unverified for every hosted candidate.

| Candidate / route | Family; exact identifier for this route | Input / output | Evidence and role limits |
| --- | --- | ---: | --- |
| DeepSeek direct API | DeepSeek; `deepseek-flash`, currently publisher-mapped to V4.1-Flash-1017; alias is not an immutable deployment pin | $0.30 / $1.20, peak cache miss | [Official pricing](https://api-docs.deepseek.com/quick_start/pricing/). Affordable generator or judge candidate; historical DeepSeek-V3 judge usage does not validate this newer version. Campus alias equivalence unknown. |
| Mistral Small 4, Mistral API | Mistral; `mistral-small-2603`, GA v26.03 | $0.15 / $0.60 | [Model card](https://docs.mistral.ai/models/mistral-small-4-0-26-03), [pricing](https://docs.mistral.ai/inference/pricing). Publisher documents structured output and 256k context. Judge suitability unknown; keep as a calibration candidate, not a certified evaluator. |
| GLM 5.3 Flash, **Mistral-hosted** | GLM; `zai-glm-5-3-flash` | $0.15 / $0.50 | [Host model card](https://docs.mistral.ai/models/zai-glm-5-3-flash), [pricing](https://docs.mistral.ai/inference/pricing), [publisher behavior](https://docs.z.ai/guides/vlm/glm-5.3-flash). Host reports unmodified third-party model and structured output. This is a GLM family despite the Mistral bill. Mandatory thinking at the publisher requires host parameter/billing checks. |
| Qwen3-8B, local/campus | Qwen; `Qwen/Qwen3-8B`; serving checkpoint hash/precision not yet pinned | unknown compute cost | [Publisher model card](https://huggingface.co/Qwen/Qwen3-8B): 8.2B, Apache-2.0, 32,768 native context; extended context requires configuration. Candidate for a local generator exploration or conditional small student; no hardware reservation, throughput or learner validity established. |
| GPT-4o-mini, historical research route | GPT; `gpt-4o-mini-2024-07-18` | $0.15 / $0.60 list observation | [Current model page](https://developers.openai.com/api/docs/models/gpt-4o-mini) marks it **Deprecated**. Useful research precedent; not a current default without lifecycle/account confirmation. GPT-4.1-mini and GPT-5-mini pages are also marked Deprecated on this retrieval. |

GLM's Mistral-hosted rates must not be attributed to Z.ai's own API or to the university. An institution's `glm-flash` / `Qwen` labels still require deployment/operator resolution. Open weights do not imply free hosted inference, and an Apache/MIT license does not establish a hosted service's retention or lecture-processing terms. OpenAI geographic/account access also remains unresolved; no credentials or bypass are proposed.

The [labelled inputs](model-selection-cost-inputs.json) retain earlier publisher observations as historical evidence and add separate observations for these budget candidates. Exact-version educational judge evidence remains unknown; these choices are priorities for verification, not a claim of quality equivalence with the old judges.

## Conditional role configurations

| Role | A: first candidate for affordable feasibility | B: more expensive alternative to verify |
| --- | --- | --- |
| Shared generator at controllable stages | DeepSeek `deepseek-flash` | Mistral-hosted `zai-glm-5-3-flash` |
| Primary judge, fixed across all matched pairs | Mistral `mistral-small-2603` | DeepSeek `deepseek-flash` |
| Second judge, same pairs and both orders | Mistral-hosted `zai-glm-5-3-flash` | Mistral `mistral-small-2603` |
| Optional simulated student, outside current feasibility allocation | Qwen3-8B local/campus candidate; cost/behavior unknown | Same conditional candidate |

Both known configurations use three model families. Hosting GLM and Mistral on one service does not collapse their model families, but it does create a common service dependency and does not prove independent errors. The stricter primary-judge/different-from-all-evaluated-systems condition remains **unknown** because NotebookLM and upstream Auto-Slides families remain unresolved. Qwen is not a selected or validated simulated student. The supplied manuscript has no simulated-student evaluation; its proposed session/scoring costs are not silently included as zero.

If a low-cost judge fails bilingual correctness/calibration checks, it cannot become the main evaluator just because it fits a price target. First consider a verified university route or a revised, predeclared design; do not apply an expensive replacement only to difficult/disagreeing pairs and pool the results. Human agreement validation remains the separate #5 activity; a small selection check is not completion of #5.

## Cost comparison: separate model savings from design changes

Unchanged assumptions: four authoring opponents, 60 retained questions per system, complete matching, one language version per lecture, two judges and **both presentation orders**. Pairwise payload input allowance stays 16,000 tokens per call. All values are planning arithmetic, not measured bills.

| Five lectures | Repeats | Revision rounds/question | Judge billable output/call | Priced generation + pairwise subtotal |
| --- | ---: | ---: | ---: | ---: |
| Old PR #9 A, its original models and token budgets | 10 | 1 | 1,500 | $4,834.90 |
| Old PR #9 B, its original models and token budgets | 10 | 1 | 1,500 | $3,405.72 |
| New A, **old token budgets** for a model-only comparison | 10 | 1 | 1,500 | $176.52 |
| New A, larger draft/baseline allowances | 10 | 1 | 4,096 | $248.83 |
| New A, one-repeat feasibility proposal | 1 | 0 / 1 / 3 | 4,096 | $23.58 / $24.88 / $27.49 |
| New B, one-repeat feasibility proposal | 1 | 0 / 1 / 3 | 4,096 | $35.53 / $36.12 / $37.30 |
| New A, output-budget stress | 1 | 3 | 8,192 | $38.31 |
| New B, output-budget stress | 1 | 3 | 8,192 | $55.00 — exceeds the entire cap before other costs |

At matched old workloads, changing models alone cuts the old A subtotal by about 27 times. After increasing output allowances, ten repeats still cost about $249; **the full paid ten-repeat design does not fit $50**. One repeat reduces the number of judge calls from 48,000 to 4,800 and changes replication. It is proposed only for feasibility; experimental configs and the manuscript are not modified by this package. It cannot establish ten-run variance or the final study's statistical claims. If ten repeats must remain, prioritize verified campus compute/credits rather than promise a $50 paid run.

For A with one repeat, the one-revision subtotal per lecture is $4.98; all five total $24.88. Increasing revisions to three gives $27.49 for all five. These costs cover authoring and all planned pairwise calls only. Matching, calibration, extra scoring, external acquisition, retries and any optional student work still need explicit scopes/costs. Failed yields and schema repairs may consume budget without adding retained pairs.

## A spending envelope, not a full-cost claim

Proposed reservations for **the entire five-lecture feasibility pass**, summing to the user's $50 ceiling:

- Up to $30: shared generation and two-judge/two-order pairwise evaluation.
- Up to $10: model-selection checks, matching and any included auxiliary scoring, with counts specified before execution.
- Up to $5: required external artifact acquisition; verify actual entitlements and amortization, rather than assuming a new subscription costs $5.
- Up to $5: bounded retry contingency.

These are allocation ceilings, not estimates of unresolved costs or implemented runtime guards. A's $27.49 core scenario fits its proposed $30 suballocation; B does not. A's $38.31 reasoning stress also breaks that suballocation. If a complete verdict needs longer output, re-estimate and revise scope before executing; never truncate the evidence/verdict or skip an order to stay inside a spreadsheet allowance. With 16,000-input/8,192-output high-revision allowances, A plus 10% illustrative retry cost is $42.14, leaving only $7.86 for every other component; feasibility is therefore still conditional.

**Complete pipeline cost stays `unknown` in the calculator.** Neither the remaining headroom nor an empty cost field is proof that everything fits. A budget dispatcher and account-level limits would be needed to enforce an approved cap during actual execution; this desk-research change implements neither. No automatic flagship fallback or paid execution is authorized.

Before any full experiment, resolve exact routes and quotas, language-specific structured output and full payload lengths, adequate billable reasoning budgets, lecture-processing terms, external acquisition fees, family constraints, all supplemental call counts and the repeat design. If a required component cannot fit, stop and propose a smaller declared experiment or use verified institution resources. Do not describe a one-repeat subset as the completed ten-repeat study.

## Reproduce offline

```sh
python3 scripts/calculate_model_selection.py --output docs/research/model-selection-cost-results.json
python3 scripts/calculate_model_selection.py --repeats 10
python3 scripts/calculate_model_selection.py --judge-output-tokens 8192
python3 -m unittest discover -s tests/models -p 'test_calculate_model_selection.py'
```

CLI overrides are labelled assumptions in output and do not change files or experiment configs. The original models/budgets can be reproduced from PR head `c87263c` in Git. The model-only comparison above changes only its role assignments to A's three cheaper models, leaving the original repetitions, input/output budgets and other assumptions unchanged. Reproduce that comparison without modifying files:

```sh
python3 - <<'PY_COMPARE'
import json, subprocess
from scripts.calculate_model_selection import calculate
old = json.loads(subprocess.check_output([
    'git', 'show', 'c87263cdc5af2c4ae1a3e7587651d15c06db7b36:docs/research/model-selection-cost-inputs.json']))
current = json.load(open('docs/research/model-selection-cost-inputs.json'))
old['models'].update(current['models'])
old['configurations'] = {'model_only': current['configurations']['budget_primary']}
for row in calculate(old)['results']:
    if row['lectures']['value'] == 5 and row['scenario'] == 'expected':
        print(row['priced_core_subtotal_usd']['value'])  # 176.52
PY_COMPARE
```

 [Saved results](model-selection-cost-results.json) cover both current configurations, one/five lectures, and 0/1/3 revision scenarios; hashes identify the input and calculator bytes.

Sholpan's current $50 cap is fixed for this recommendation. Remaining policy choices belong with Wenjia, especially whether to accept a one-repeat feasibility subset or retain ten repeats using verified campus resources. No message to Wenjia or PR comment was sent by this revision.
