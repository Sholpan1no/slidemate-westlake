"""Provider-neutral model access for the research core.

`base` defines Request/Response and the Provider protocol; `openai_compat` talks to any
OpenAI-compatible Chat Completions endpoint (OpenAI, DeepSeek, GLM, Qwen, a campus gateway, or a
vLLM server on a GPU node); `responses` keeps the OpenAI Responses transport for the app;
`mock` scripts answers for tests; `cache` and `recorder` wrap any provider.
"""
from .base import GenerationParams, Message, Provider, ProviderError, Request, Response, Usage
from .cache import CachedProvider
from .factory import build_provider, wrap_provider
from .mock import MockProvider
from .openai_compat import OpenAICompatProvider
from .recorder import RecordingProvider
from .responses import ResponsesProvider, extract_output_text
from .retry import RetryPolicy, run_with_retry

__all__ = ['GenerationParams', 'Message', 'Provider', 'ProviderError', 'Request', 'Response', 'Usage',
           'RetryPolicy', 'run_with_retry', 'OpenAICompatProvider', 'ResponsesProvider', 'extract_output_text',
           'MockProvider', 'CachedProvider', 'RecordingProvider', 'build_provider', 'wrap_provider']
