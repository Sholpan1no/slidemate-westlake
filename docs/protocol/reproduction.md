# Offline frozen preference reproduction

From repository root with Python 3.10+:

```
python tools/build_frozen_acceptance.py /tmp/frozen-example
python tools/frozen_preference.py analyze /tmp/frozen-example/bundle.json /tmp/frozen-example/report.json --records /tmp/frozen-example/orders.jsonl
```

The builder uses only fictional inputs and a deterministic local callback, never a provider. `tests/fixtures/frozen_preference` contains original inputs, immutable snapshots/mappings/pairs/coverage, raw orders, expected arithmetic and reconstructed report. Pair IDs are SHA256 identities; `c1` through `c7` correspond to p1 through p7 in the strategy. A primary transport failure on p7 is unresolved, not a tie. The secondary failure on p3 never changes primary success.

Copy bundle.json and orders.jsonl alone to another directory: analysis consumes no mutable source lecture paths, no provider adapters, no environment credentials and no original inputs. The acceptance integration test checks this by forbidding provider execution.

The separate `freeze` action consumes {inventory,candidates,mappings,protocol} JSON. `judge` requires an explicit module:function callback adapter and JSON judge/model identities, writes append-only order records, validates resume fingerprints, and does not launch unrelated metrics. No built-in paid adapter is enabled. Preserve raw outputs. A changed freeze/prompt/model needs a new execution artifact rather than mixing histories.

Legacy runner outputs and legacy human calibration are not this paper protocol. Human preference uses frozen saved output linkage in frozen_analysis, not live judges or adjudication. Full instruments/recruitment and remaining #5 analyses are planned. Real inventory evidence, mapping qualification, generation treatment/budgets, provenance and proposed retention/bootstrap policies need Wenjia review. Issue #4 real execution/resources remain separate.
