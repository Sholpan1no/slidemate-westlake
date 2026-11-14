# C: external evaluation search log

Bounded first pass, opened on 2026-11-15 (Asia/Shanghai). No models called, sources scraped through inference endpoints, ranking/selection decisions, or candidate deployment matches inferred. URLs below were opened before recording facts.

- Opened https://artificialanalysis.ai/leaderboards/models : evaluator-produced result discovery; retain model detail links/settings, not page order as our ranking.
- Opened https://artificialanalysis.ai/methodology/intelligence-benchmarking : index definition and settings; observed version v5.0.1. Inclusion: relevant broad and scientific capability context, not educational judge validation.
- Opened https://arena.ai/leaderboard/text : redirected to https://arena.ai/leaderboard/chat/text ; complementary text preferences, not the agent homepage metric. Preserve displayed uncertainty and votes.
- Opened https://arena.ai/how-it-works : web fetch timeout (400). Methodology not obtained from this URL; seek evaluator FAQ/other official description. Source contents unknown, not a retrieved methodological claim.

In progress: individual evaluator pages and source-supported matches with stream B. Family/display-name correspondence is weaker than a verified API snapshot/deployment match.

## Detail-page batch (all opened 2026-11-15; external_evaluation)

Each URL was followed from the evaluator's own model leaderboard. Inclusion: nominal version correspondence with B, keeping exact evaluated API IDs unknown.

- https://artificialanalysis.ai/models/claude-fable-5-2 — model summary and Further details/FAQ; max/default-fallback and alternative effort scores retained together.
- https://artificialanalysis.ai/models/claude-opus-5-5 — model summary, Further details/FAQ; default-fallback setting retained.
- https://artificialanalysis.ai/models/gemini-4-carbon — model summary and FAQ; high effort.
- https://artificialanalysis.ai/models/gemini-4-argon — model summary and Further details/FAQ; high effort.
- https://artificialanalysis.ai/models/gpt-6-astra — model summary and FAQ; max effort.
- https://artificialanalysis.ai/models/gpt-6-1-sol — model summary and FAQ; max effort.
- https://artificialanalysis.ai/models/deepseek-v4-1-flash-1017 — Further details/FAQ; explicitly dated 1017 evaluator label.
- https://artificialanalysis.ai/models/glm-5-3 — Further details/FAQ; max effort.
- https://artificialanalysis.ai/models/mistral-large-4 — Further details/FAQ; high effort.
- https://artificialanalysis.ai/models/qwen3-8-max — model summary/Further details; 0902 label, not B's Qwen4 preview. Adjacent historical observation, not a match.
- https://artificialanalysis.ai/faq — opened evaluator context; not a source of model-specific settings.
- https://arena.ai/faq — evaluator's Bradley-Terry/community-vote account; recovered method context after how-it-works timed out.

Navigation/find queries included `Model Name`, `has 5 effort`, `Gemini 4 Argon has`, `scores 34`, `Temperature`, `General Testing Parameters`, `Astra`, `Mistral Large 4`, `1017`, and `Flash-2026`. These are within-page queries, not an invented systematic literature search. A negative find does not prove a model is absent from all evaluator surfaces.

## Findings / contradictions / stop

- Preserved both evaluators independently as results, not new model candidates. Their scales and workloads are incompatible; no average, ranking, or statistical top group is calculated.
- Publisher B reported qwen4-max-preview; inspected evaluator surfaces expose older Qwen3.8 labels. No exact current Qwen4 evaluation established in this pass.
- DeepSeek's AA1017 label differs from Text Arena20260910. No snapshot equivalence inferred. In particular, neither measures our campus gateway.
- Text Arena page is dated 2026-11-11 despite retrieval on2026-11-15. API IDs, exact inference budgets, and confidence level behind displayed plus/minus remain unknown in extracted rows. General AA temperature rules are not proof of a particular lab override.
- AA pages use several chart/population denominators. The exact distinct-version comparison population needed by the research criteria is unresolved; raw chart counts must not become a frontier certification.
- Stop after ten AA detail labels, Text Arena checks, and two organisations' methodology sources. Remaining work: explicit per-request identity/override mapping, evaluator benchmark-level grounding/math/visual results, and corroboration for unmatched current releases. This is an effort-bound first pass, not exhaustive search.
