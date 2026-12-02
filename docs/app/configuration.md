# Configuration

## Integrated guided-practice demo

For `hpc-api.westlake.edu.cn`, the shared Chat Completions provider uses the direct campus route: bypass system proxies and, on macOS, bind to the current IPv4 address of `en0`. `SLIDEMATE_SOURCE_ADDRESS` can explicitly select the source address, matching the research runner. The original HTTPS hostname and certificate validation are preserved. This requires working campus DNS and routing; it does not edit VPN, system DNS or hosts files. Other provider hosts retain their existing transport.

The workspace now starts in shared operator mode. Configure its provider once with `python -m slidemate configure-provider --config ~/.local/share/slidemate-demo/provider.json`; key entry is hidden. `demo workspace --provider-config /absolute/private/provider.json` selects another private configuration. No provider call occurs at startup. The fixed student login remains `DEMO2026` / `DEMO2026`. Students do not need a personal token in this mode. See [guided pipeline](guided-pipeline.md) for instructor review and publishing. Legacy university settings below apply when that mode is explicitly selected.

`SLIDEMATE_APP_TIMEOUT_SECONDS` defaults to 180 seconds for a full-lecture Curator or Questioner call and is limited to 30–600 seconds. `tools/prepare_demo_practice.py --timeout 180` sets it explicitly for batch preparation.

Settings are read before server startup; restart after changes. `.env.example` is a reference and is not loaded automatically. Environment values override the private JSON selected by `PPT_CONFIG_PATH` (default `~/.config/slidemate/config.json`). Only `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_API_BASE`, `TEACHER_PASSWORD`, `CLASSROOM_DATA_DIR` are imported from that JSON. All other settings are environment-only.

## Serving and persistence

`HOST=127.0.0.1`, `PORT=8765`; workspace demo defaults to 8784. `ALLOWED_HOSTS=localhost,127.0.0.1,::1`, `ALLOWED_NETWORKS=127.0.0.0/8,::1/128`. Changing a bind or allowlist is not a public-deployment security design. The server does not trust arbitrary forwarded-IP headers.

`PPT_WEB_ROOT` defaults to the installed `slidemate/app/web/` package data. `PPT_DECK=deck.html` must be a filename within that directory. `PPT_DECK_ID=slidemate` identifies standalone classroom state; preserve it when intentionally migrating state. `CLASSROOM_DATA_DIR` defaults to `~/.local/share/slidemate/slidemate/`. `WORKSPACE_AUTH_DB` defaults to `CLASSROOM_DATA_DIR/accounts.sqlite3`, must be outside the web root, and should always be outside the repository. Uploads live beside that database in `lecture-files/`.

`slidemate demo workspace` uses its own private directory (`~/.local/share/slidemate-demo`), the fixed local student credential `DEMO2026` / `DEMO2026`, and a generated teacher password stored in `demo-access.json`; it forces loopback, disables the optional compiler/research configuration, uses university mode and clears inherited operator credentials. It creates no fake activity unless `--mock-events` is explicit. Seeds preserve edited accounts/courses while enforcing the documented local student password. Do not reuse a production directory for tests.

`LECTURE_UPLOAD_MB=40`; max 200 pages, synchronous PDF rendering. `LIBREOFFICE_BIN` optionally selects an absolute `soffice` path for static PPTX conversion. `TEACHING_ANONYMIZED=1` hides account IDs in teacher question responses; `0` exposes IDs, never student names. This affects presentation, not database storage or retention.

## Provider modes

`PPT_AI_MODE=university` is the student default and is always enforced for catalog lectures. Endpoint is fixed at `https://hpc-api.westlake.edu.cn/v1/chat/completions`. `UNIVERSITY_MODELS=deepseek-flash,glm-flash,Qwen` must be a subset of those case-sensitive aliases. `UNIVERSITY_SESSION_SECONDS=7200` (300–43200); `UNIVERSITY_REQUESTS_PER_HOUR=30` (1–200). Tokens are accepted through the same-origin connection UI only, never an environment file. No maintainer fallback or image/visual-practice requests. Server campus connectivity is necessary. Live compatibility remains unverified here.

For a separately designed HTTPS reverse proxy, `UNIVERSITY_PUBLIC_ORIGIN=https://slides.example.edu` configures an exact public origin and secure cookies. The proxy must terminate trusted TLS, preserve Host and connect over loopback; remote direct access to Python must be blocked. Plain remote HTTP token entry is refused. Do not set this as a shortcut around HTTPS.

`PPT_AI_MODE=operator` is the standalone legacy Responses path. Export `OPENAI_API_KEY` server-side; `OPENAI_API_BASE` defaults to `https://api.openai.com/v1`, `OPENAI_MODEL` to the inherited `gpt-5.5`, `MAX_OUTPUT_TOKENS=3000` (clamped 1–16000). These defaults do not establish model availability or multimodal compatibility. A vision-capable provider is required for visual practice. Student course pages continue to require individual campus connections.

`CHAT_REQUESTS_PER_HOUR=30`, `CHAT_REQUESTS_PER_DAY=200`, `CHAT_MAX_CONCURRENT=2` are process-local HTTP budgets, not token/cost caps. Visual start/attempt can each make three model calls. `TEACHER_PASSWORD` controls the separate standalone classroom teacher login; it is not a workspace account password.

## Research and optional execution

`LEARNING_STUDY_APPROVAL` plus HTTPS `LEARNING_STUDY_INFO` enable separate reviewed-bank research consent controls. Values are declarations, not approval. This does not change course question logging; see privacy documentation.

The optional C++ runner of the first release was removed; `CPP_RUNNER_*` variables are ignored.
