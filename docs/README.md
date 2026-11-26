# Documentation index and reading order

**First 30 minutes.** Read in this order: the repository [README](../README.md) (what the system is, the storyline table, quick start) → [modules.md](modules.md) (what each package and module does) → [glossary.md](glossary.md) (paper terms versus code names) → [experiments.md](experiments.md) (pipelines, conditions, outputs, judge guards) → [data.md](data.md) (the files an experiment consumes). Then run `slidemate run --config experiments/configs/ci_mock.json` and read the resulting `metrics.json` and `report.md` next to [experiments/configs/README.md](../experiments/configs/README.md).

| Page | Status | Read it when |
|---|---|---|
| [modules.md](modules.md) | current | you need to know where something lives or how to add a flag, prompt, metric or provider |
| [glossary.md](glossary.md) | current | a paper term and a code name do not match |
| [experiments.md](experiments.md) | current | you run, extend or interpret an experiment |
| [research/baseline-scope-2026-11-25.md](research/baseline-scope-2026-11-25.md) | current scope decision | you need the baseline roster and the auxiliary role of Auto-Slides |
| [data.md](data.md) | current | you prepare lectures, instructor files, annotations or archives |
| [hpc.md](hpc.md) | current | you run on Nibi; includes the Table 1 recipe |
| [provider.md](provider.md) | current | you add or configure a model endpoint |
| [research/model-selection.md](research/model-selection.md) | working criteria and search plan; models not selected | you investigate frontier generator/judge options and prepare the issue #4 resource decision |
| [study.md](study.md) | current | you plan the user study deployment |
| [research.md](research.md) | current status first, then the superseded first-release audit | you check what the code does and does not claim |
| [architecture.md](architecture.md) | current overview, then legacy app notes | you touch the classroom product |
| [testing.md](testing.md) | current | you add tests or wonder what CI runs |
| [app/](app/) | legacy product docs, paths updated | you deploy or modify the classroom app |
| [app/frontend.md](app/frontend.md) | current | you touch browser code |
| [app/slide-generation.md](app/slide-generation.md) | current | you touch lecture augmentation, the AI-added explanatory slides |
| [app/README.zh-CN.md](app/README.zh-CN.md), [app/user-guide.zh-CN.md](app/user-guide.zh-CN.md) | Chinese product guides from before the restructure; paths may be outdated | you need the product described in Chinese |

Current generation freeze: [SlideMate v5 manifest](protocol/slidemate-v5-freeze.json) records exact prompt, configuration and pipeline hashes from pilot v5-03. See [Table 1 preparation](protocol/table1-run-readiness.md) for remaining validation and execution commands. Private pilot artifacts and source materials are intentionally local.
