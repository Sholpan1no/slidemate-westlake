# Current research state

Checkpoint date: 2026-11-24 (Asia/Shanghai)

This checkpoint records the state of the `slidemate-westlake` worktree before learner-model redesign work. The checkpoint branch was created from the working tree while its pre-existing changes were left in place. The files listed in `UNCOMMITTED_FILES.md` were not folded into this checkpoint commit.

## Repository state

- Repository: `Sholpan1no/slidemate-westlake`
- Remote: `https://github.com/Sholpan1no/slidemate-westlake.git` (`origin`)
- Branch before checkpoint: `main`
- Checkpoint branch: `codex/freeze-research-state-before-learner-model-redesign`
- Current commit at branch creation: `ab217256aab9f654ac3b843c7fde3f6e1c4eb5f5`
- Upstream: `origin/main`
- Last available divergence count: `HEAD...origin/main = 1 12` (1 ahead, 12 behind)
- Remote refresh: `git ls-remote` could not resolve `github.com` in this environment, so the divergence count is against the existing local `origin/main` tracking ref and could not be refreshed during capture.

## Prompt manifest and versions

The manifest is `src/slidemate/core/prompts/manifest.json`. At capture it declared manifest schema/version `1`; its working-tree SHA-256 was `2cf510605b9b812ccab44843b2740d59c6adc74874f257f5063ae04072769b40`. The manifest contains the versioned `agent`, `baseline`, `critic`, `curator`, `improvement`, `judge`, `learning`, `personal-slides`, `questioner`, `socratic`, `student`, and `tutor` prompts. Existing prompt versions include v1 and the manifest's v2 pairwise/questioner entries; the worktree also contains the newly present `baseline-bloom-goal.v1.txt`, `baseline-plain-goal.v1.txt`, `judge-pairwise.v2.txt`, and `judge-pairwise.v3.txt`. The manifest and these prompt files are pre-existing worktree changes and are intentionally not part of this checkpoint commit.

## Experiment and judging configuration

The configuration model is `src/slidemate/experiments/config.py`; it supports authoring, practice, simulation, baseline, judging, calibration, and agreement pipelines. Configuration files captured under `experiments/configs/` include `authoring_full.json`, `authoring_ablation.json`, `authoring_multimodal.json`, `baselines_authoring.json`, `judge_authoring.json`, `judge_calibration.json`, `judge_sanity.json`, `assessment_agreement.json`, `practice_calibration.json`, `simulate_tutoring.json`, and `ci_mock.json`, plus `_provider_defaults.json`.

Relevant judging code and prompt/config changes are present in the pre-existing worktree status (`frozen_judging.py`, `tools/frozen_preference.py`, prompt files, and related tests/tools). This PR records them; it does not change or validate their functional behavior.

## Evidence and provenance status

The local evidence map records five-lecture generation as 174/180 available candidates: SlideMate 54/60, Plain LLM 60/60, and Bloom-CoT 60/60. The frozen bundle retains missing and invalid slots. Primary judging was incomplete (6 successful assignments and 210 timeout/provider-transport failures); the earlier secondary judge had no valid records and no independently verified backend identity. Auto-Slides and NotebookLM comparisons are excluded from qualified comparative claims. Offline summaries distinguish acquisition pool (315), external mappings (135), and route-fixed valid preference pairs (17); these denominators must not be conflated.

No completed learner study, independent human validation, learning effect, ablation result, or general superiority claim is established by this checkpoint. Chapter 7.3 material and private/provider-derived examples remain private or provisional pending permission and provenance checks. Existing manuscript and Overleaf synchronization limitations remain unresolved.

## Privacy and scope

The root `.gitignore` already excluded `results/`, credentials/environment files, caches, local environments, and private lecture directories. This checkpoint adds `/output/` and `/.paper-draft/` because those local trees contain generated reports/analysis and a private manuscript checkout. No credentials, raw provider responses, private lecture payloads, or access-bearing URLs are staged. The checkpoint commit contains documentation and these two ignore-rule additions only.
