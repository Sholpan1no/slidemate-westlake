# Frozen paper preference reproduction

The paper preference entry point is `tools/frozen_preference.py`, using registered v3. Legacy `slidemate run --config .../judge_authoring.json` and preference calibration are compatibility utilities, not this protocol. Pending scientific choices are listed in [pending-wenjia.md](pending-wenjia.md).

## Offline engineering reproduction (no provider, no credentials)

From repository root, using Python 3.10+ with declared repository dependencies:

```
python tools/build_frozen_acceptance.py /tmp/frozen-example
python tools/frozen_preference.py freeze /tmp/frozen-example/inputs.json /tmp/frozen-example/refrozen.json
python tools/frozen_preference.py analyze /tmp/frozen-example/refrozen.json /tmp/frozen-example/reconstructed.json --records /tmp/frozen-example/orders.jsonl
python tools/frozen_preference.py human /tmp/frozen-example/refrozen.json /tmp/frozen-example/reconstructed-human.json --records /tmp/frozen-example/orders.jsonl --assignments /tmp/frozen-example/human-assignments.json --labels /tmp/frozen-example/human-labels.json
```

The builder constructs original fictional candidates, mappings, declarations and raw mock order records; it never calls a model provider. Saved artifacts also live in `tests/fixtures/frozen_preference`. The primary result is seven frozen/six valid pairs, W3/L1/T2, score2/3 and decisive-only3/4. Shared judge N5, agreement3/5, kappa7/17. Synthetic human labels exercise mechanics only; primary sampled7/valid6/missing1/shared6, agreement1. These are not research results or collected participant labels.

Copy only the bundle and orders to another directory to reconstruct the judge report; mutable generation paths are unnecessary. The acceptance suite forbids original fixture reads, network and provider execution and checks exact report equality. It also runs the commands above as subprocesses.

## Preparing a reviewed real freeze

Use the required [contract](contract-v1.md): preserve originals, explicit lecture revision/language/replicate/instructor concept/goal, acquisition evidence, reviewed mappings and structural reasons. Record known generation slots/calls/failures; retain zero-output strata and unknown historical values. Declare judge/model mapping, registered v3 hash and retry limit before freezing. Record actual generation controls and exceptions; `unknown`/`declared_only` comparability does not authorize a formal run.

`freeze` validates the submitted JSON and writes a new manifest. `judge` requires an explicit `--adapter module:function` callback and `--judges` JSON exactly equal to the frozen model mapping. The callback receives `(model, prompt, payload)` and must issue a fresh-context request and return JSON text/object. No paid adapter or resource cap is supplied here. An approved real adapter must document resolved decoding, model lineage and acquisition/cache behavior before the separately authorized #4 run. Archive raw order records and frozen inputs together. A changed execution contract requires a new freeze/output path; resume rejects incompatible records.

`analyze` never imports a provider adapter. `human` reconstructs the actual saved judge outputs, validates linkage and canonical labels, and reports primary-only agreement with explicit denominators. Independent overlap labels remain separate; no adjudication/substitution or kappa gate. Formal study preparation/collection and additional analyses remain #5.
