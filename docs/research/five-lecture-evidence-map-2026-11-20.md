# Five-lecture manuscript evidence map

This map separates completed generation/pair construction from incomplete live judging and unavailable external baselines.

| Item | Status | Evidence |
|---|---|---|
| Frozen inventory: five lectures, 30 goal cells | completed offline | [inventory](../../data/research/five_lecture_inventory_v0.2.json) |
| Five-lecture generation execution | complete for available candidates | [generation manifest](../../results/generation-v0.2-five-lectures/generation-manifest.json): 174/180; SlideMate 54/60, Plain LLM 60/60, Bloom-CoT 60/60 |
| Missing SlideMate outputs | explicit missingness | [missing slots](../../results/frozen-five-lectures-v0.2/missing-slots.jsonl): 6 slots |
| Frozen bundle preparation | complete for available candidates | [bundle](../../results/frozen-five-lectures-v0.2/bundle.json): 54 matched cells, 108 pairs, 432 assignments |
| AB/BA balance | verified offline | [assignments](../../results/frozen-five-lectures-v0.2/assignments.jsonl): 108 `ab`, 108 `ba` per judge role |
| Primary judge | failed/incomplete live judging | 216 assignments: 6 `ok`, 210 timeout/provider-transport failures; no comparative result |
| Secondary GPT-5.5 judge | incomplete | no valid records and no verified backend identity |
| Auto-Slides baseline | excluded | qualified archive absent |
| NotebookLM baseline | excluded | qualified archive absent |
| Offline analysis | blocked | wait for valid primary and secondary records |
| Manuscript comparative superiority claim | unsupported | [audit report](../../results/five-lecture-experiment-audit-20261120/REPORT.md) |
