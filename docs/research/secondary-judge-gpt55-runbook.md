# GPT-5.5 secondary judge runbook

The planned frozen judge roles are:

- primary: `glm-flash` through the existing OpenAI-compatible campus endpoint;
- secondary: `gpt-5.5` through the Westlake `responses` proxy at `https://sub2api.westlakeagi.workers.dev/v1`.

The Codex settings (`model_provider`, `review_model`, `wire_api`, `disable_response_storage`, and `network_access`) are not read by the SlideMate experiment runner. Use the SlideMate config template and provide credentials only through environment variables:

```sh
export SLIDEMATE_JUDGE_API_KEY='...'
export SLIDEMATE_JUDGE2_API_KEY='...'
```

The frozen runner sends `store: false`, disables shared caching, and requires provider-level `retry.max_attempts=1`; the frozen executor owns order retries. The `responses` provider does not send a seed or stop parameter, so the config uses `seed: 0` and no `stop` value.

Before freezing the bundle, run a compatibility probe with the exact registered pairwise prompt and a non-research anchor payload. Verify:

1. `POST /v1/responses` accepts the JSON-object output format;
2. the proxy returns non-empty `output_text` and usage metadata;
3. the returned model identity is recorded;
4. the returned identity is demonstrably a GPT family backend, rather than inferred from the requested alias;
5. no credentials appear in response text or recorded metadata.

Do not run the research bundle until the secondary model identity and proxy compatibility are recorded in the frozen protocol. A returned alias alone is not backend verification.
