# Demo-paper experiment reproduction

This path keeps generation, matching, judging, and analysis reproducible from
the pushed repository commit. It does not claim that a live multi-lecture run
has been executed.

## 1. Generate from the repository

Install the pushed checkout and point the existing authoring runner at the
authorized generation endpoint. Use `deepseek-flash` for generation:

```sh
python -m pip install -e ".[test]"
export SLIDEMATE_BASE_URL="https://<authorized-generation-endpoint>/v1"
export SLIDEMATE_MODEL="deepseek-flash"
export SLIDEMATE_API_KEY="..."  # provide through the private environment
slidemate run --config experiments/configs/authoring_full.json
```

Prepare the lecture inventory with approximately six instructor goals per
lecture. The frozen input records the exact lecture revision, language,
replicate, concept, goal, checked evidence context, and generated candidates.
Set `retention_cap: 2` to retain at most two eligible questions per goal for
each system. `pairing.freeze` then matches the same goal strata across
SlideMate and each comparison system and records returned, ineligible,
unmatched, and failed strata in `coverage`.

## 2. Freeze the matched population

Build an input JSON containing `inventory`, `candidates`, `mappings`, and the
protocol contract from [contract-v1.md](contract-v1.md). Declare the generator
provenance and controls, the registered v3 prompt hash, and explicit judge
identities. Freeze it before any judge call:

```sh
python tools/frozen_preference.py freeze \
  run/inputs.json run/bundle.json
```

The freeze validates concept/goal identity, evidence context, candidate
completeness, acquisition provenance, generation controls, and one-to-one
per-goal matching. It never calls a provider.

## 3. Run the two independent judges

Configure `judge_provider` with `model: glm-flash` for the primary judge and
configure `second_judge_provider` with an explicit model from a third family
(for example, a Mistral model). Both must match the frozen `protocol.judges`
mapping. Run each role against the same frozen bundle and both display orders:

```sh
python tools/frozen_preference.py judge \
  run/bundle.json run/orders.jsonl \
  --config run/judge-config.json --judge primary
python tools/frozen_preference.py judge \
  run/bundle.json run/orders.jsonl \
  --config run/judge-config.json --judge secondary
```

The production command makes provider calls only when explicitly run with an
authorized configuration. It records provenance, coverage, calls, attempts,
pairing, raw responses, canonical votes, failures, and effective settings.

## 4. Reconstruct metrics offline

Analysis makes no provider calls and requires only the frozen bundle and order
ledger:

```sh
python tools/frozen_preference.py analyze \
  run/bundle.json run/report.json --records run/orders.jsonl
```

The report preserves pairwise preference, W/L/T and tie sources, missing and
failed orders, per-opponent judge agreement, and the coverage needed to audit
concept/goal matching. The generation run's existing metrics retain concept
coverage, grounding/support, and Apply+ share alongside these pairwise
results. The fixed-output human path is available with
`human`, `--assignments`, and `--labels` when human labels are authorized.

## Focused offline check

The acceptance, pairing, judging, and analysis tests use only the committed
fixture and forbid network/provider execution:

```sh
python -m pytest \
  tests/experiments/test_frozen_acceptance.py \
  tests/experiments/test_pairing.py \
  tests/experiments/test_frozen_judging.py \
  tests/experiments/test_frozen_analysis.py -q
```

Detailed execution, retry, journal and resume semantics: [execution reference](frozen-execution-details.md). Current Table 1 acquisition preparation: [run readiness](table1-run-readiness.md).
