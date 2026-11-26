# Documentation index and reading order

**First 30 minutes.** Read in this order: the repository [README](../README.md) (what the system is, the storyline table, quick start) → [modules.md](modules.md) (what each package and module does) → [glossary.md](glossary.md) (paper terms versus code names) → [experiments.md](experiments.md) (pipelines, conditions, outputs, judge guards) → [data.md](data.md) (the files an experiment consumes). Then run `slidemate run --config experiments/configs/ci_mock.json` and read the resulting `metrics.json` and `report.md` next to [experiments/configs/README.md](../experiments/configs/README.md).

| Page | Status | Read it when |
|---|---|---|
| [modules.md](modules.md) | current | you need to know where something lives or how to add a flag, prompt, metric or provider |
| [glossary.md](glossary.md) | current | a paper term and a code name do not match |
| [experiments.md](experiments.md) | current | you run, extend or interpret an experiment |
| [data.md](data.md) | current | you prepare lectures, instructor files, annotations or archives |
| [hpc.md](hpc.md) | current | you run on Nibi; includes the Table 1 recipe |
| [provider.md](provider.md) | current | you add or configure a model endpoint |
| [study.md](study.md) | current | you plan the user study deployment |
| [research.md](research.md) | current status first, then the superseded first-release audit | you check what the code does and does not claim |
| [research/rsi-proposal.md](research/rsi-proposal.md) | proposed design; implementation and measurements pending | you review Recursive Self-Improvement (RSI), the Memory Bank, Table 3, and the answer-quality experiment |
| [architecture.md](architecture.md) | current overview, then legacy app notes | you touch the classroom product |
| [testing.md](testing.md) | current | you add tests or wonder what CI runs |
| [app/](app/) | legacy product docs, paths updated | you deploy or modify the classroom app |
| [app/frontend.md](app/frontend.md) | current | you touch browser code |
| [app/slide-generation.md](app/slide-generation.md) | current | you touch lecture augmentation, the AI-added explanatory slides |
| [app/README.zh-CN.md](app/README.zh-CN.md), [app/user-guide.zh-CN.md](app/user-guide.zh-CN.md) | Chinese product guides from before the restructure; paths may be outdated | you need the product described in Chinese |
