# Recursive Self-Improvement for SlideMate Answer Quality

**Status:** proposed design and experimental protocol. RSI is not implemented by this PR; all behavioral effects below are hypotheses, with measurements pending.

## Research objective

We propose a pedagogically controlled **Recursive Self-Improvement (RSI)** mechanism that equips the SlideMate answering agent with feedback-driven prompt-policy adaptation and persistent strategy memory. The RSI Agent converts detected answer defects into validated policy updates, enabling subsequent iterations to inherit revised answering strategies. The experiments evaluate changes in answer quality and pedagogical behavior within queries, and transfer of accumulated experience to unseen questions.

The contribution is RSI within SlideMate's pedagogical control layer. The mechanism should improve lecture-grounded explanations, feedback, and hints while respecting the assistance permitted in each interaction mode. Better learner responses and learning outcomes require separate evidence.

## Operational definition of RSI

RSI means a bounded recursive update of the agent's **external answering policy**, represented by prompts and memory, with fixed base-model weights:

```text
answer_r = Answerer(query, local_policy_r, memory_k)
feedback_r = Critic(answer_r, lecture_evidence, interaction_mode)
proposal = RSI_Agent(local_policy_r, feedback_r, episode_history)
local_policy_(r+1) = Controller.validate_and_accept(proposal)
answer_(r+1) = Answerer(query, local_policy_(r+1), memory_k)
```

An accepted policy update is inherited by the next iteration. This update can be a small instruction patch; the protocol records the actual diff rather than treating every regenerated answer as an RSI update. Rejected proposals retain the last accepted policy. Persistent policy and memory snapshots stay fixed within an episode; temporary local updates evolve inside that episode.

Two experimental axes are distinct:

- **Within-query RSI**, indexed by revision `r`: feedback drives temporary prompt-policy updates for the current query.
- **Cross-query RSI**, indexed by adaptation checkpoint `k`: validated strategies and persistent policy versions are carried into later queries through the Memory Bank.

RSI is the proposed mechanism and terminology. Demonstrated improvement, generalization, and monotonic progress are empirical questions.

## Architecture and responsibilities

| Component | Responsibility |
| --- | --- |
| Answerer / Tutor | Generate answers from the lecture, query, interaction mode, and retrieved strategies. |
| Answer Critic | Identify correctness, grounding, completeness, error-targeting, and solution-disclosure defects, with evidence and repair targets. |
| RSI Agent | Reflect on defects; propose a prompt-policy update and a minimal transferable strategy. |
| Pedagogical Controller | Set immutable constraints and budgets; validate updates; decide acceptance, rejection, rollback, and stopping. |
| Memory Bank | Preserve experience provenance, validated strategies, and versioned prompt policies; retrieve relevant approved experience. |

These are logical roles and can use the same base model. Separate calls alone do not establish evaluator independence. The RSI Agent proposes changes; it does not approve its own proposals.

### Prompt-policy adaptation

Compose requests from fixed behavioral constraints, an editable strategy block, lecture evidence, and the current query. Only the permitted strategy block is editable. Keep the source requirements, assessment rubric, disclosure gates, and evaluator fixed.

A candidate update must respect immutable constraints, address the targeted issue, and introduce no detected new critical errors. Keep the previous answer on a tie. Checks provide imperfect evidence, so evaluate final correctness independently.

Use temporary patches within an episode. Promote persistent patches only after comparison on a separate development batch. Store parent version, diff, evidence episode IDs, validation settings, decision, and rollback target. Keep persistent prompt edits distinct from retrieved memory so their effects can be ablated.

Initially permit at most two repair rounds. Stop on sufficient quality, lack of progress, or exhausted budget. Return a checked answer; if none is adequate, request clarification or identify insufficient lecture evidence. Keep unchecked intermediate drafts internal, including in streaming interfaces.

### Memory Bank

| Object | Minimum content | Use |
| --- | --- | --- |
| Episode | Query ID, mode, lecture revision/hash, source pages, all drafts, checks, issues, decisions, model/request hashes, token usage, latency, terminal status | Audit and strategy extraction; retrieve selectively rather than copying the full log into every prompt. |
| Strategy | Trigger, rule, scope, counterconditions, supporting episode IDs, validation status, version | Retrieve a small set of relevant validated strategies before answering. |
| Prompt-policy version | Parent, permitted diff, validation set/version, comparison, promotion decision, rollback target | Reproduce behavioral changes across adaptation checkpoints. |

Retain both successful and failed episodes. Failed experience can yield a candidate lesson, but unvalidated lessons must not become active instructions. Deduplicate conflicting or redundant strategies. Tie lecture facts to their source revision; cross-lecture transfer should use general strategies rather than unsupported lecture facts.

This Memory Bank models system experience. Learner mastery estimation is outside the proposed scope. Shared experience must use authorized, anonymized records rather than transferring raw student responses between users.

## Table 3. Recursive Self-Improvement: Answer Quality and Behavioral Evolution

**Research question:** How does RSI change answering behavior across iterations, and do its prompt-policy updates and accumulated memory improve first answers to unseen questions?

### Behavioral hypotheses and operational measures

| Behavior | Initial failure pattern | Expected change under RSI | Candidate RSI policy update | Evaluation measure |
| --- | --- | --- | --- | --- |
| Lecture grounding | Generic or unsupported claims | Connect claims to lecture evidence and remove unsupported content | Check evidence for each substantive claim | Supported claims / all checkable claims; correctness and completeness assessed separately |
| Reasoning validity | Missing conditions or conflated concepts | Repair the faulty inference and check its assumptions | Test sufficient conditions and admissible counterexamples | Fully correct answers / all assigned queries; initial-issue resolution rate |
| Error targeting | Repeated generic explanation | Address the specific error in the learner's attempt | Anchor feedback to a revealing response span | Targeted feedback / eligible misconception cases |
| Scaffolding | Solution disclosure or repeated hint | Give a useful next step within the permitted assistance level | Leave the next reasoning step to the learner in hint mode | Semantic leakage / hint cases; useful next steps / hint cases |
| Uncertainty handling | Confidently filling source gaps | Request a missing condition or identify insufficient evidence | Check whether the supplied context supports an answer | Appropriate clarification / insufficient-context cases; accuracy on answerable cases |
| Transfer across queries | Recurrence of previously observed error types | Apply a validated strategy in the first answer to an unseen question | Retrieve applicable strategies by task type and response mode | First-answer quality on unseen questions; error-type recurrence |

These are expected behaviors, not observations. No behavior is assigned to a fixed iteration number; each iteration targets the detected issue.

### Quantitative table layout

**Panel A: within-query RSI.** Compare `r0` (initial draft), `r1` (first policy update and repair), and `r2` (second update and repair) on the same frozen queries. Hold the persistent prompt and memory snapshots fixed. For early stopping, carry the accepted state forward, report the actual revision depth, and preserve all raw candidates separately.

**Panel B: cross-query RSI.** Evaluate first answers at checkpoint `0` and after each adaptation batch `1...K`. Freeze the prompt-policy and memory snapshots at each checkpoint. Evaluate on held-out queries without feeding their outputs or evaluation feedback into adaptation. Select the final checkpoint using development validation, not test performance.

Planned result columns:

| Metric | Direction | Denominator or interpretation |
| --- | --- | --- |
| Correctness | Higher | Fully correct answers / all assigned queries |
| Supported claims | Higher | Supported claims / all checkable claims |
| Complete answers | Higher | Answers satisfying all required content criteria / all assigned queries |
| Targeted feedback | Higher | Feedback addressing the annotated error / eligible misconception cases |
| Leakage | Lower | Responses revealing a prohibited solution / eligible hint cases |
| Regression | Lower | Initially correct answers becoming incorrect at revision `r` / initially correct answers |

Report direct QA and hint mode separately, with the eligible `n` for each metric. A zero denominator means the metric is undefined. Report unresolved initial issues and newly introduced issues separately. Completeness prevents empty or overly abbreviated answers from appearing better merely because they contain fewer unsupported claims. Exact quote/page matches establish traceability, not semantic support.

Report all assigned cases and failures. Add token usage, latency, and actual call counts as diagnostics. Report raw-candidate quality separately from Controller-accepted quality; internal best-so-far gains can reflect selection effects.

**Proposed caption:** Recursive Self-Improvement (RSI) of the SlideMate answering agent. Panel A evaluates answer quality and behavioral changes across successive RSI iterations, where feedback guides inherited prompt-policy updates. Panel B measures transfer to first answers on held-out queries at frozen policy and memory checkpoints. Metrics are reported by interaction mode, with denominators, failures, regressions, and uncertainty. Measurements are pending.

## Ablations and compute controls

| Variant | Current-answer revision | Retrieved strategy memory | Persistent prompt-policy updates | Purpose |
| --- | --- | --- | --- | --- |
| SlideMate without RSI | No | No | No | Baseline answer quality |
| Resampling + fixed selector | Independent samples | No | No | Additional compute without recursive feedback |
| Critique → answer revision | Yes, fixed repair prompt | No | No | Output refinement without an evolving policy |
| Within-query RSI only | Yes, inherited local policy patches | No | No | Effect of recursive local prompt-policy updates |
| Within-query RSI + memory | Yes | Yes | No | Additional contribution of retrieved strategy memory |
| Within-query RSI + persistent policy | Yes | No | Yes | Additional contribution of persistent prompt-policy updates |
| Full RSI | Yes | Yes | Yes | Joint contribution of policy inheritance and persistent memory |

Use the same base model, lecture evidence, query set, and decoding settings. Account for all model calls and tokens, including reflection, checking, and selection. Compare with resampling under a comparable total budget. Report adaptation cost separately from inference cost; compare cross-query checkpoints under a fixed inference budget.

## Experimental protocol

1. Split adaptation, validation, and held-out test data before memory extraction. Keep paraphrases from one question family in one split. Evaluate transfer to new lectures separately.
2. Update persistent prompts and memory only on designated adaptation data. Use development validation for promotion and final checkpoint selection. Never return test outputs or test feedback to the RSI Agent.
3. Freeze the external evaluation rubric and evaluator. Use blind evaluation, randomized display order for pairwise checks, and human validation on a subset. Document actual model identities and limitations of evaluator independence.
4. Preserve every assigned query, including provider/schema failures, rejected updates, and rollbacks. Do not replace failures or selectively repeat unfavorable results.
5. Independently annotate initial issues, their resolution, newly introduced issues, and behavioral changes. Do not use the optimizer's own acceptance score as the only outcome measure.
6. Repeat independent adaptation runs and vary query order. Use paired comparisons and account for clustering by lecture and run. Individual drafts are not independent replications. State limitations when the number of lectures or runs is small.

Within-query evidence requires verified issue resolution following recorded prompt-policy updates, with regressions measured. Cross-query evidence additionally requires improved first-answer quality on unseen queries. Answer-quality gains alone do not establish learning gains.

## Proposed implementation sequence

1. Add `core/agents/answer_critic.py` for structured answer-quality defects and separate QA/hint rubrics.
2. Add `core/agents/improver.py` implementing the RSI Agent's scoped prompt-policy proposals and strategy extraction.
3. Add `core/pipelines/answering.py` for budgeted generation, checks, policy updates, acceptance, rollback, and stopping.
4. Add versioned episode, strategy, and prompt-policy storage, initially using SQLite and retrieval by mode, task type, and lecture revision.
5. Integrate the shared pipeline into lecture chat and Tutor hint/explanation paths. Buffer internal drafts until checks pass.
6. Add an offline experiment runner preserving every iteration, patch, memory snapshot, decision, failure, and cost. Extend to Questioner reference answers after demonstrating benefits in the initial answering scope.

Keep core agents, policies, memory types, and interfaces free of SQLite, HTTP, app imports, and environment reads, as required by `CONTRIBUTING.md`. Place SQLite persistence in an application adapter and inject it through the core interface. Add RSI switches and ablations through `core/policy.py` and `ABLATIONS`. Register new versioned prompt resources and hashes without editing existing prompt files.

All paths above are proposed relative to `src/slidemate/`. The first engineering milestone is a reproducible offline answering pipeline, followed by application integration and formal experiments. No provider runs are initiated by this proposal.

## Relationship to prior work

- [Self-Refine](https://arxiv.org/abs/2303.17651): generation, feedback, and refinement within an answer.
- [Reflexion](https://arxiv.org/abs/2303.11366): verbal reflections in episodic memory for subsequent attempts without weight updates.
- [GEPA](https://arxiv.org/abs/2507.19457): trace-driven reflection and experimentally evaluated prompt revisions.
- [ACE](https://arxiv.org/abs/2510.04618): structured incremental updates to evolving context playbooks.
- [ReasoningBank](https://arxiv.org/abs/2509.25140): transferable strategies distilled from successful and failed experiences.
- [Limits of intrinsic self-correction](https://arxiv.org/abs/2310.01798): self-editing can degrade reasoning, motivating independent quality evaluation.

The paper retains **RSI** as the central mechanism term and defines its scope explicitly. The proposed contribution is its integration with SlideMate's pedagogical control and the experimentally established effects of that integration.
