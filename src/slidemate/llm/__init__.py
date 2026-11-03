"""Provider-neutral model access for the research core.

`base` defines Request/Response and the Provider protocol; `openai_compat` talks to any
OpenAI-compatible Chat Completions endpoint (OpenAI, DeepSeek, GLM, Qwen, a campus gateway, or a
vLLM server on a GPU node); `responses` keeps the OpenAI Responses transport for the app;
`mock` scripts answers for tests; `cache` and `recorder` wrap any provider.
"""
