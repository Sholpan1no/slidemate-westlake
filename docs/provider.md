# Model providers

`slidemate.llm.base.Provider` is the only way code talks to a model: `complete(Request) -> Response`, `health(timeout_s)`, `describe()`. A `Request` carries a system prompt, messages with optional images, `GenerationParams` (temperature, top_p, seed, max_tokens, json_mode, stop) and a `tag` naming the agent; `fingerprint()` hashes everything the model sees.

| Provider | Use | Notes |
|---|---|---|
| `OpenAICompatProvider(base_url, model, api_key, ...)` | experiments: OpenAI, DeepSeek, GLM, Qwen, a campus gateway, **vLLM** | Chat Completions; `json_mode` → `response_format=json_object`; `text_only=True` refuses images before any call; retries 408/429/5xx with backoff and `Retry-After`; never relays upstream error bodies |
| `ResponsesProvider(api_base, model, api_key)` | the app's operator endpoint | OpenAI Responses API with `store: false` |
| `MockProvider(script)` | tests and CI | answers by `request.tag`; records calls |
| `CachedProvider(inner, directory)` | every experiment | append-only JSONL shards per model; `inner=None` replays a cache |
| `RecordingProvider(inner, path, run_id)` | every experiment | one JSON line per call (hashes, latency, usage, cached, status) |

`llm.factory.build_provider(spec, env=...)` builds a provider from a config block (`kind`, `base_url`, `model`, `api_key_env`, `timeout_s`, `supports_json_mode`, `text_only`, `extra_body`); `wrap_provider` adds cache and recorder. Keys come from the environment variable named in `api_key_env`, never from the config file, and `describe()` never includes them.

In the app, `app.practice.adapters.provider_for_current_request()` returns a `UniversityProvider` bound to the student's own campus session when one is attached to the request, else the operator's `ResponsesProvider`. `UNIVERSITY_ENDPOINT` overrides the campus Chat Completions URL.
