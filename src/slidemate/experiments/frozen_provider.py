"""Production ``slidemate.llm`` adapter for the frozen preference command.

The frozen executor owns retries and order-level reuse. Providers make exactly one
transport attempt; shared response caching is deliberately not used for judging.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import time
from dataclasses import replace
from pathlib import Path
from urllib import request as urlrequest
from urllib.parse import urlsplit

from slidemate.llm.base import GenerationParams, Message, ProviderError, Request
from slidemate.llm.factory import build_provider
from slidemate.llm.recorder import RecordingProvider

from .config import ExperimentConfig
from .frozen_judging import FrozenJudgeResponse, _read_lines
from .pairing import digest

ADAPTER_VERSION = 1
_PROVIDER_FIELDS = {
    'kind', 'model', 'base_url', 'api_base', 'api_key_env', 'timeout_s',
    'supports_json_mode', 'text_only', 'extra_body', 'name', 'retry',
}
_EXTRA_RESERVED = {
    'model', 'messages', 'input', 'instructions', 'prompt', 'system', 'stream',
    'response_format', 'temperature', 'top_p', 'seed', 'max_tokens',
    'max_output_tokens', 'stop', 'store', 'tools', 'tool_choice',
    'previous_response_id', 'conversation', 'metadata', 'user',
}
_SENSITIVE_KEY = re.compile(r'authorization|password|secret|credential|api.?key|access.?token|headers', re.I)
_FORBIDDEN_PAYLOAD_KEYS = {
    'system', 'system_id', 'system_name', 'candidate_id', 'pair_id', 'judge',
    'model', 'run_id', 'item_id', 'generation_id', 'provenance', 'preferred',
    'canonical_vote', 'raw_choice', 'verdict', 'previous_verdict', 'research_key',
    'source_system', 'system_identity', 'source_model', 'generator',
    'generator_model', 'verdicts', 'previous_verdicts', 'research_keys',
}
_NORMALIZED_FORBIDDEN_KEYS = {re.sub(r'[^a-z0-9]', '', key) for key in _FORBIDDEN_PAYLOAD_KEYS}
_TASK_CONTENT_KEYS = {
    'id', 'kind', 'question', 'reference_answer', 'concept_id', 'page', 'bloom',
    'rubric', 'anticipated_misconceptions', 'evidence', 'hints', 'options',
    'stimulus', 'planted_misconception_id', 'flagged', 'critique', 'requires_visual',
}


class _NoRedirect(urlrequest.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # No credentials can be forwarded to a different destination by urllib.
        return None


def _secret_forms(secrets):
    forms = set()
    for secret in secrets:
        if secret:
            forms.add(secret)
            forms.add(json.dumps(secret, ensure_ascii=True)[1:-1])
            forms.add(json.dumps(secret, ensure_ascii=False)[1:-1])
            forms.add(secret.replace('/', '\\/'))
    return tuple(sorted(forms, key=len, reverse=True))


def _contains_secret(value, secrets):
    """Inspect original and decoded views, without changing persisted responses.

    A JSON rationale may contain an entirely Unicode-escaped credential. Scan
    nested JSON strings and mixed literal/escaped forms before the recorder or
    frozen schema parser can decode them into plaintext on disk.
    """
    if not secrets:
        return False
    pending, seen_text, seen_containers = [value], set(), {}
    unicode_escape = re.compile(r'\\u([0-9a-fA-F]{4})|\\U([0-9a-fA-F]{8})')

    def unescape(match):
        number = int(match.group(1) or match.group(2), 16)
        return chr(number) if number <= 0x10ffff else match.group(0)

    while pending:
        member = pending.pop()
        if isinstance(member, (dict, list, tuple)):
            if id(member) in seen_containers:
                continue
            seen_containers[id(member)] = member
            pending.extend(member.keys() if isinstance(member, dict) else member)
            if isinstance(member, dict):
                pending.extend(member.values())
        elif isinstance(member, str) and member not in seen_text:
            seen_text.add(member)
            if any(secret in member for secret in secrets):
                return True
            if '\\' in member:
                decoded = unicode_escape.sub(unescape, member).replace('\\\\', '\\').replace('\\/', '/')
                # Match non-ASCII credentials represented by JSON surrogate pairs.
                decoded = re.sub(r'([\ud800-\udbff])([\udc00-\udfff])',
                                 lambda m: chr(0x10000 + ((ord(m[1]) - 0xd800) << 10) + ord(m[2]) - 0xdc00), decoded)
                if decoded != member:
                    pending.append(decoded)
            if member.lstrip().startswith(('{', '[', '"')):
                try:
                    decoded_json = json.loads(member)
                except (ValueError, RecursionError):
                    pass
                else:
                    pending.append(decoded_json)
    return False


def _reject_sensitive_keys(value):
    if isinstance(value, dict):
        if _FORBIDDEN_PAYLOAD_KEYS.intersection(value):
            raise ValueError('Provider options must not contain identity or verdict metadata')
        for key, member in value.items():
            if _SENSITIVE_KEY.search(str(key)):
                raise ValueError('Provider options must not contain inline credentials or headers')
            _reject_sensitive_keys(member)
    elif isinstance(value, (list, tuple)):
        for member in value:
            _reject_sensitive_keys(member)


def _validate_payload(payload):
    expected = {'concept_id', 'goal_id', 'concept', 'goal', 'context', 'a', 'b'}
    if not isinstance(payload, dict) or set(payload) != expected:
        raise ValueError('Frozen judging requires exactly the blind payload fields')
    for side in ('a', 'b'):
        if not isinstance(payload[side], dict) or set(payload[side]) - _TASK_CONTENT_KEYS:
            raise ValueError('Frozen candidate content contains unsupported fields; review the blind content before judging')

    def walk(value):
        if isinstance(value, dict):
            if any(re.sub(r'[^a-z0-9]', '', str(key).lower()) in _NORMALIZED_FORBIDDEN_KEYS for key in value):
                raise ValueError('Frozen candidate content contains identity or verdict metadata')
            for member in value.values():
                walk(member)
        elif isinstance(value, list):
            for member in value:
                walk(member)

    walk(payload)


def _spec_for(config, role, frozen_model, env):
    section = {'primary': 'judge_provider', 'secondary': 'second_judge_provider'}.get(role)
    if section is None:
        raise ValueError('Production judging supports only primary and secondary roles')
    configured = getattr(config, section)
    if not configured:
        raise ValueError(f'{section} must be explicitly configured for {role} judging')
    spec = copy.deepcopy(configured)
    if set(spec) - _PROVIDER_FIELDS:
        raise ValueError('Unknown or unsupported frozen judge provider options')
    if spec.get('kind') not in ('openai_compat', 'responses'):
        raise ValueError('Frozen production judging requires openai_compat or responses')
    if not isinstance(spec.get('model'), str) or not spec['model'].strip():
        raise ValueError('Judge provider must have an explicit model')
    if spec['model'] != frozen_model:
        raise ValueError('Configured judge model differs from the frozen model mapping')
    endpoint = spec.get('base_url') or spec.get('api_base')
    if not isinstance(endpoint, str):
        raise ValueError('Judge provider must have an explicit endpoint')
    parsed = urlsplit(endpoint)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('Judge endpoint must be an HTTP(S) URL without credentials, query or fragment')
    if 'base_url' in spec and 'api_base' in spec and spec['base_url'] != spec['api_base']:
        raise ValueError('Judge endpoint options disagree')
    key_name = spec.get('api_key_env')
    if key_name is not None and (not isinstance(key_name, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', key_name)):
        raise ValueError('api_key_env must name a credential environment variable')
    if key_name and (not isinstance(env.get(key_name), str) or not env[key_name].strip()):
        raise ValueError(f'Required credential environment variable {key_name} is not set')
    timeout = spec.get('timeout_s', 120.0 if spec['kind'] == 'openai_compat' else 90.0)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('Judge timeout_s must be a finite positive number')
    retry = spec.get('retry') or {}
    if not isinstance(retry, dict) or set(retry) - {'max_attempts', 'base_s', 'cap_s', 'jitter', 'retry_status'}:
        raise ValueError('Invalid provider retry configuration')
    if retry.get('max_attempts', 1) != 1:
        raise ValueError('Frozen judging requires provider retry.max_attempts=1; executor owns retries')
    spec['retry'] = {'max_attempts': 1}
    extra = spec.get('extra_body') or {}
    if not isinstance(extra, dict) or _EXTRA_RESERVED.intersection(extra):
        raise ValueError('extra_body must not override model, blind context or configured decoding')
    _reject_sensitive_keys(extra)
    return spec


class _SafeProvider:
    """Guard provider material before it reaches the shared call recorder."""

    def __init__(self, inner, secrets):
        self.inner, self.secrets = inner, secrets
        self.name = inner.name
        self.last_metadata = None

    def describe(self):
        return self.inner.describe()

    def complete(self, request):
        started = time.monotonic()
        self.last_metadata = None
        try:
            response = self.inner.complete(request)
        except Exception as exc:
            kind = exc.kind if isinstance(exc, ProviderError) and isinstance(exc.kind, str) and re.fullmatch(r'[a-z_]{1,40}', exc.kind) else 'provider'
            if _contains_secret(kind, self.secrets):
                kind = 'provider'
            status = exc.status if isinstance(exc, ProviderError) and type(exc.status) is int else None
            attempts = getattr(exc, 'attempts', None)
            attempts = attempts if type(attempts) is int else None
            # Request/gateway timeouts and server failures may have completed
            # inference remotely. Only explicit rate-limit/unavailable responses
            # are eligible for an outer retry under this adapter's policy.
            ambiguous = ((status is None and kind not in ('auth', 'images_unsupported', 'truncated', 'empty'))
                         or status == 408 or (status is not None and status >= 500 and status != 503))
            retryable = bool(isinstance(exc, ProviderError) and exc.retryable
                             and status in (429, 503) and not ambiguous)
            error = ProviderError(f'Judge provider request failed ({kind})', status=status, retryable=retryable,
                                  kind=kind, attempts=attempts)
            error.ambiguous = ambiguous
            error.metadata = {
                'returned_model': None, 'verified_backend_identity': None,
                'raw_provider_response': None, 'usage': None,
                'duration_ms': int((time.monotonic() - started) * 1000),
                'latency_ms': None, 'finish_reason': None, 'cached': False,
                'transport_attempts': attempts,
                'provider_error_kind': kind, 'provider_http_status': status,
                'raw_response_unavailable': 'provider interface does not expose a response for this error',
            }
            self.last_metadata = error.metadata
            raise error from None
        metadata = {
            'returned_model': response.raw.get('model') if isinstance(response.raw, dict) else None,
            'verified_backend_identity': None,
            'raw_provider_response': response.raw,
            'usage': response.usage.to_dict(),
            'duration_ms': int((time.monotonic() - started) * 1000),
            'latency_ms': response.latency_ms, 'finish_reason': response.finish_reason,
            'cached': response.cached, 'transport_attempts': response.attempts,
        }
        if _contains_secret((response.text, response.model, metadata), self.secrets):
            error = ProviderError('Judge provider echoed a credential; response content withheld',
                                  kind='credential_echo', attempts=response.attempts)
            error.ambiguous = False
            error.metadata = {
                'returned_model': None, 'verified_backend_identity': None,
                'raw_provider_response': None, 'usage': None,
                'duration_ms': metadata['duration_ms'], 'latency_ms': None,
                'finish_reason': None, 'cached': False,
                'transport_attempts': response.attempts,
                'raw_response_unavailable': 'credential echo; content withheld',
                'withheld_response_sha': hashlib.sha256(response.text.encode()).hexdigest(),
                'withheld_provider_response_hash': digest(response.raw),
            }
            self.last_metadata = error.metadata
            raise error
        if response.cached or response.attempts != 1:
            error = ProviderError('Judge provider violated fresh single-attempt execution', kind='provider')
            error.ambiguous = True
            error.metadata = metadata
            self.last_metadata = metadata
            raise error
        self.last_metadata = metadata
        return response


class ProductionJudgeAdapter:
    """A role-aware production callback, configured using existing ExperimentConfig.

    ``judges`` contains the selected role/model subset. The executor still receives
    and validates the complete frozen mapping before selecting those roles.
    """

    def __init__(self, config, judges, record_path, *, env=None):
        if not isinstance(config, ExperimentConfig) or config.pipeline != 'judge':
            raise ValueError('Frozen judging requires an experiment config with pipeline="judge"')
        if not judges:
            raise ValueError('At least one explicit judge role is required')
        if config.prompts:
            raise ValueError('Frozen judging uses the frozen registered prompt, not config prompt overrides')
        env = dict(os.environ if env is None else env)
        self.params = config.generation_params()
        if type(self.params.json_mode) is not bool:
            raise ValueError('params.json_mode must be true or false')
        if type(self.params.max_tokens) is not int or self.params.max_tokens < 1:
            raise ValueError('params.max_tokens must be a positive integer')
        for value in (self.params.temperature, self.params.top_p):
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise ValueError('Judge decoding parameters must be finite numbers')
        if self.params.seed is not None and type(self.params.seed) is not int:
            raise ValueError('Judge seed must be an integer or null')
        if not isinstance(self.params.stop, (list, tuple)) or not all(isinstance(stop, str) for stop in self.params.stop):
            raise ValueError('Judge stop values must be strings')
        specs = {role: _spec_for(config, role, model, env) for role, model in judges.items()}
        secrets = _secret_forms(env[spec['api_key_env']] for spec in specs.values() if spec.get('api_key_env'))
        self._secrets = secrets
        if _contains_secret(self.params.to_dict(), secrets):
            raise ValueError('Credential values must not appear in decoding parameters')
        self._settings, self._providers, self._safe = {}, {}, {}
        self._record_path = Path(record_path)
        self.validate_recording()
        self._item_context = None
        self._attempt_context = None
        from .runner import git_info
        self._source = git_info(Path(__file__).resolve().parents[3])
        for role, spec in specs.items():
            # Prevent credential interpolation into anything destined for logs.
            public_spec = {k: v for k, v in spec.items() if k != 'api_key_env'}
            if _contains_secret(public_spec, secrets):
                raise ValueError('Credential values must appear only in the named environment variable')
            params = self.params
            if spec['kind'] == 'responses':
                if config.params.get('seed') is not None or config.seed != 0 or params.stop:
                    raise ValueError('Responses judging does not support seed or stop parameters')
                if spec.get('extra_body'):
                    raise ValueError('Responses provider does not support extra_body')
                params = replace(params, seed=None)
            inner = build_provider(spec, env=env)
            if getattr(inner, '_opener', None) is None:
                inner._opener = urlrequest.build_opener(_NoRedirect()).open
            described = inner.describe()
            if _contains_secret(described, secrets):
                raise ValueError('Provider description contains a configured credential')
            settings = {
                'adapter_version': ADAPTER_VERSION,
                'provider': {**described, 'retry': {'max_attempts': 1}},
                'params': params.to_dict(),
                'credential_env': spec.get('api_key_env'),
                'cache_policy': 'disabled; frozen order resume only',
                'redirect_policy': 'reject',
                'failure_policy': {
                    'retryable_http_statuses': [429, 503],
                    'ambiguous_http_statuses': '408 and 5xx except 503',
                    'unknown_transport': 'ambiguous',
                    'other_http_statuses': 'terminal',
                },
            }
            settings['config_hash'] = digest(settings)
            safe = _SafeProvider(inner, secrets)
            self._settings[role], self._safe[role] = settings, safe
            self._providers[role] = RecordingProvider(
                safe, record_path, run_id='frozen-preference',
                item_context=lambda: self._item_context, store_text=True,
            )

    @classmethod
    def from_file(cls, path, judges, record_path, *, env=None):
        env = dict(os.environ if env is None else env)
        return cls(ExperimentConfig.from_file(path, env=env), judges, record_path, env=env)

    def execution_settings(self, judge):
        if judge not in self._settings:
            raise ValueError('Judge role has not been configured')
        return copy.deepcopy(self._settings[judge])

    def validate_payload(self, payload):
        """Reject unsafe metadata without altering any frozen candidate content."""
        _validate_payload(payload)
        if _contains_secret(payload, self._secrets):
            raise ValueError('Frozen judge input contains a configured credential')

    def validate_recording(self):
        """Never append a call onto an incomplete or malformed JSONL record."""
        if any(not isinstance(row, dict) for row in _read_lines(self._record_path)):
            raise ValueError('Invalid provider recording ledger; reconcile it before judging')

    def set_attempt_context(self, context):
        """Local recorder linkage only; never part of the model request."""
        fields = ('pair_id', 'judge', 'order', 'attempt')
        self._attempt_context = ':'.join(str(context[field]) for field in fields)
        if _contains_secret(self._attempt_context, self._secrets):
            raise ValueError('Execution identity contains a configured credential')

    def call_judge(self, judge, model, prompt, payload):
        settings = self.execution_settings(judge)
        if model != settings['provider']['model']:
            raise ValueError('Requested model differs from the configured judge')
        self.validate_payload(payload)
        if _contains_secret(prompt, self._secrets):
            raise ValueError('Frozen judge input contains a configured credential')
        # Each order has one new system/user context; no previous conversation.
        params = dict(settings['params'])
        params['stop'] = tuple(params['stop'])
        request = Request(prompt, (Message('user', json.dumps(payload, ensure_ascii=False, sort_keys=True)),),
                          GenerationParams(**params), 'frozen_preference')
        self._item_context = self._attempt_context or f'{judge}:{request.fingerprint()}'
        common = {'requested_model': model, 'config_hash': settings['config_hash'],
                  'request_sha': request.fingerprint(), 'prompt_sha': request.prompt_sha(),
                  'call_id': self._item_context, 'source': copy.deepcopy(self._source)}
        try:
            response = self._providers[judge].complete(request)
        except ProviderError as exc:
            exc.metadata = {**common, **(getattr(exc, 'metadata', None) or {})}
            raise
        return FrozenJudgeResponse(raw_response=response.text,
                                   metadata={**common, **self._safe[judge].last_metadata})
