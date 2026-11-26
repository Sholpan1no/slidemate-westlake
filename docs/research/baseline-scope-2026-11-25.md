# Baseline scope decision — November 25, 2026

Auto-Slides + prompt is removed from the current question-generation baseline comparison. Auto-Slides is retained in an auxiliary role: generating an explanatory slide in response to a student's question, using the lecture as context.

## Question-generation evaluation

The active baseline roster is Plain LLM, Bloom-CoT, and archived NotebookLM. Auto-Slides + prompt is excluded from baseline generation, comparison tables, Bloom-distribution comparisons, and the planned pairwise opponent set. Its earlier question-generation outputs are not evidence for the revised primary comparison. Existing results and manifests retain their original identities and denominators; any revised analysis must create a new selection manifest with the exclusion recorded.

The separate 20-lecture × 5-run × 12-question protocol remains direct DeepSeek generation, with English output. This scope decision does not make that direct condition equivalent to the SlideMate system or change its frozen prompt, inputs, or planned request count. It also does not change the repeat counts or decoding settings of other experiment configurations.

## Auxiliary student-facing tool

The intended workflow is: student question + source lecture context → one explanatory slide → preview and review → explicit insertion confirmation. A question may request clarification, a worked example, a comparison, or a derivation. The feature supplements study of the lecture and has no role in producing the question banks evaluated in the baseline comparison.

The existing local augmentation implementation is architecturally inspired by Auto-Slides. It does not execute the external Auto-Slides pipeline or copy its code. The student can enter a question as an explanation request; automatic routing from chat into slide generation is not established by this documentation change. Implementation details and limits are in [slide-generation.md](../app/slide-generation.md).

Recommended manuscript wording:

> Auto-Slides is retained as an auxiliary reference for generating explanatory slides in response to students' questions. Our local lecture-augmentation feature follows this role and is separate from the question-generation baseline comparison.

## Historical artifacts and implementation

The default baseline configuration and active baseline registry exclude `autoslides_prompt`. The generic baseline dispatcher rejects that retired condition before any generation call. The standalone historical reproduction helper and archive format remain available explicitly; they are not advertised as active baselines.

Earlier versioned contracts, frozen pairs, raw ledgers, source inventories, and cost calculations remain historical records. Older model-selection planning that includes an Auto-Slides question stage is superseded for the current scope, and its budgets must not be reused as current estimates without recalculation. No historical score is silently reclassified as an auxiliary-tool result.

This update changes the local baseline configuration, documentation, and manuscript draft. It does not add an external integration, run generation or judging, validate slide quality or learning effects, or establish Overleaf synchronization.
