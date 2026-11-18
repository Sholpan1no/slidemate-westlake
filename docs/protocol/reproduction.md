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

`freeze` validates the submitted JSON and writes a new manifest. Archive raw order records and frozen inputs together. A changed frozen contract requires a new freeze/output path; resume rejects incompatible records. The production path below uses `slidemate.llm` without a researcher-written callback. Generation and its model settings are unaffected.

## Production judge configuration (setup only; no calls)

Save a private configuration, for example `judge-config.json`, using the existing experiment configuration schema:

```json
{
  "name": "frozen_preference",
  "pipeline": "judge",
  "judge_provider": {
    "kind": "openai_compat",
    "base_url": "${SLIDEMATE_JUDGE_BASE_URL}",
    "model": "glm-flash",
    "api_key_env": "SLIDEMATE_JUDGE_API_KEY",
    "timeout_s": 180,
    "supports_json_mode": true,
    "text_only": true,
    "retry": {"max_attempts": 1}
  },
  "params": {"temperature": 0, "max_tokens": 4096, "json_mode": true},
  "cache": {"enabled": false}
}
```

Set `SLIDEMATE_JUDGE_BASE_URL` to the actual authorized API base and supply `SLIDEMATE_JUDGE_API_KEY` through the environment using your normal private credential setup. Do not put credentials in JSON, shell history, URLs, issues or archives. `${VAR}` expansion and `api_key_env` follow `ExperimentConfig` and the existing provider factory. Missing named credentials, endpoints, models or selected role sections fail before inference. Omitting `api_key_env` intentionally permits a keyless local provider. Endpoints must not contain user information, query strings or fragments; redirects are refused.

The model must exactly match `bundle.json`'s frozen `protocol.judges.primary` identity. `responses` is also supported with `api_base`; its transport does not implement seed/stop, so non-default seed/stop settings are rejected, and the effective seed is recorded as unknown/not sent. Provider-specific `extra_body` options may be supplied for Chat Completions, but cannot override the frozen messages, model or configured decoding, or contain credentials. No health check or model-discovery call is made.

For a secondary judge, explicitly add `second_judge_provider` with its selected `kind`, endpoint, model and credential environment reference. There is **no secondary model or endpoint default**. Its model must match `protocol.judges.secondary`. For example, use `${SLIDEMATE_SECOND_JUDGE_BASE_URL}`, `${SLIDEMATE_SECOND_JUDGE_MODEL}` and `api_key_env: "SLIDEMATE_SECOND_JUDGE_API_KEY"`. Resolve the model/family before freezing it; changing the frozen mapping requires a new bundle. Merely changing gateway aliases does not prove a different model family.

## Production execution (the following judge commands make real API calls)

From the repository root, after separate authorization for the actual experiment:

```sh
python tools/frozen_preference.py judge bundle.json run/orders.jsonl --config judge-config.json --judge primary
```

An explicitly configured secondary uses the identical path and ledger:

```sh
python tools/frozen_preference.py judge bundle.json run/orders.jsonl --config judge-config.json --judge secondary
```

Selected roles must already exist in the frozen bundle. `--judge` is repeatable; omitting it selects all frozen roles and requires all their provider sections. Running only primary does not select or configure a secondary. The positional output path controls all output locations; the configuration's ordinary experiment `output` section is not used.

Each order sends exactly the unchanged registered v3 system prompt and one blind user payload, including the required stimuli and shared evidence. No prior conversation, previous verdict, pair key, system name or acquisition metadata is sent. Identity/verdict metadata in frozen content is rejected before acquisition rather than silently removed. The command uses the provider factory and existing call recorder, with one transport attempt per frozen attempt. Shared LLM caching is disabled even if the ordinary experiment config enables it: cached responses omit the raw provider envelope and can conflate independent orders. The frozen order ledger supplies completed-work reuse.

Outputs adjacent to `run/orders.jsonl`:

- `orders.jsonl`: append-only terminal order records, original frozen hashes and display-to-canonical mapping, parsed decisions, raw judge text, available raw provider JSON, usage, duration and non-secret effective settings/hashes.
- `orders.jsonl.calls.jsonl`: existing `RecordingProvider` call ledger, including error records.
- `orders.jsonl.attempts.jsonl`: durable start/finish journal, flushed before inference, linking attempts and terminal records.
- `orders.jsonl.lock`: POSIX advisory lock preventing concurrent writers; released by the operating system when the process exits. Production execution requires POSIX file locking (Linux/macOS); offline analysis is platform-independent.

Archive the bundle and all execution ledgers together. Requested aliases, available returned model labels and verified backend identities are distinct. A missing returned model is `null`, even if the provider's convenience `Response.model` falls back to the requested alias; a returned label alone does not verify a backend revision. Usage and response fields not exposed by the provider remain unknown. HTTP/transport failures do not expose raw bodies through the existing provider interface; this absence is recorded explicitly. Credential-echo responses are withheld with hashes, never rewritten as apparently original evidence.

## Resume, retry and reconstruction

Re-run the same production command to resume. Completed unchanged orders are reused without another provider invocation. Endpoint, effective decoding, provider options, model, prompt and frozen-input changes reject inappropriate reuse. A selected judge cannot mix callback records with production records. Provider-level retries are fixed at one (an explicitly configured higher count is rejected); only HTTP 429/503 provider failures and received judge-text/schema failures use the frozen `retry_attempts` budget, cumulatively across resumes. Successful votes, disagreements and unfavorable outcomes are never retried. Non-retryable failures remain failed, and missing/failed orders never become ties.

An ambiguous transport failure (including HTTP 408 or server/gateway errors other than 503) is saved but not automatically retried, even on resume. A durable start without a terminal order blocks resume for manual reconciliation; partial/invalid JSONL is also rejected. Inspect the attempt journal and provider/operator evidence before deciding what happened. There is no automatic replay, journal-clearing or force-resume switch. Preserve the original evidence and record any separately reviewed recovery decision; do not edit ledgers merely to enable resending. A complete terminal order remains usable if interruption occurred before its finish-journal entry.

Offline reconstruction makes no API calls and does not require provider configuration or credentials:

```sh
python tools/frozen_preference.py analyze bundle.json run/report.json --records run/orders.jsonl
```

Copy `bundle.json` and `orders.jsonl` to another directory and run the same analysis there to reproduce the report. Keep the call and attempt ledgers for the acquisition audit and future resume. The analysis validates production settings/metadata hashes and rejects mixed effective settings for one judge. Existing frozen normalization and opponent-specific analysis are unchanged.

The supported callback interface remains available for controlled offline/custom integrations: `--adapter module:function --judges '<JSON matching the frozen model mapping>'`. It still receives `(model, prompt, payload)` and returns JSON text/object. It is mutually exclusive with `--config`, retains its existing behavior, and is not the production execution path documented above.

`analyze` never imports a provider adapter. `human` reconstructs the actual saved judge outputs, validates linkage and canonical labels, and reports primary-only agreement with explicit denominators. Independent overlap labels remain separate; no adjudication/substitution or kappa gate. Formal study preparation/collection and additional analyses remain #5.
