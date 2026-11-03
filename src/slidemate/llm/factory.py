"""Build providers from a plain spec and an explicit environment mapping (the process environment is never read)."""
from __future__ import annotations

from .cache import CachedProvider
from .mock import MockProvider
from .openai_compat import OpenAICompatProvider
from .recorder import RecordingProvider
from .responses import ResponsesProvider
from .retry import RetryPolicy

KINDS = ('openai_compat', 'responses', 'mock')


def _retry(spec):
    value = spec.get('retry')
    if value is None:
        return None
    if isinstance(value, RetryPolicy):
        return value
    fields = {k: value[k] for k in ('max_attempts', 'base_s', 'cap_s', 'jitter') if k in value}
    if 'retry_status' in value:
        fields['retry_status'] = tuple(int(s) for s in value['retry_status'])
    return RetryPolicy(**fields)


def build_provider(spec, *, env):
    """`spec['kind']` selects the class; `api_key_env` names the key in `env` (absent → no key)."""
    kind = spec.get('kind')
    if kind not in KINDS:
        raise ValueError(f'unknown provider kind {kind!r}; expected one of {KINDS}')
    if kind == 'mock':
        return MockProvider(spec.get('script'), model=spec.get('model') or 'mock-model', name=spec.get('name') or 'mock',
                            latency_ms=int(spec.get('latency_ms', 0)))
    model = spec.get('model')
    if not model:
        raise ValueError(f'provider spec of kind {kind!r} needs a model')
    key_name = spec.get('api_key_env')
    api_key = env.get(key_name, '') if key_name else ''
    timeout_s = float(spec.get('timeout_s', 120.0 if kind == 'openai_compat' else 90.0))
    if kind == 'openai_compat':
        base_url = spec.get('base_url') or spec.get('api_base')
        if not base_url:
            raise ValueError('openai_compat spec needs base_url')
        return OpenAICompatProvider(base_url, model, api_key, timeout_s=timeout_s, retry=_retry(spec),
                                    supports_json_mode=bool(spec.get('supports_json_mode', True)),
                                    text_only=bool(spec.get('text_only', False)), extra_body=spec.get('extra_body'),
                                    name=spec.get('name') or 'openai-compat')
    api_base = spec.get('api_base') or spec.get('base_url')
    if not api_base:
        raise ValueError('responses spec needs api_base')
    return ResponsesProvider(api_base, model, api_key, timeout_s=timeout_s, retry=_retry(spec),
                             name=spec.get('name') or 'openai-responses')


def wrap_provider(provider, *, cache_dir=None, shard='local', record_path=None, run_id='', item_context=None,
                  store_text=False):
    """Recording(Cached(provider)); a layer whose argument is None is skipped."""
    if cache_dir is not None:
        provider = CachedProvider(provider, cache_dir, shard=shard)
    if record_path is not None:
        provider = RecordingProvider(provider, record_path, run_id=run_id, item_context=item_context,
                                     store_text=store_text)
    return provider
