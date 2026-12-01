"""One stateless judge form per question, with durable append-only resume.

Response caching is deliberately disabled. The forms ledger alone controls resume;
failed forms get fresh provider calls on the next invocation.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import contextvars
from dataclasses import replace
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import threading
import uuid

from slidemate.llm.base import GenerationParams, Message, ProviderError, Request
from slidemate.llm.factory import build_provider, wrap_provider

from . import rubric
from .schema import (FormRecord, Item, git_metadata, json_dumps, read_jsonl,
                     repository_root, resolve_path, sha256_file, write_json)


_USAGE_KEYS = ('prompt_tokens', 'completion_tokens', 'total_tokens')


def _utcnow():
    return datetime.now(timezone.utc).isoformat()


def _option_label(index):
    label = ''
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        label = chr(65 + remainder) + label
    return label


def render_user_message(item: Item, lecture_text: str) -> str:
    """Allowlist student-visible fields; never serialize source or metadata."""
    if not isinstance(lecture_text, str) or not isinstance(item.question, str):
        raise ValueError('lecture text and question must be strings')
    if not isinstance(item.stimulus, str):
        raise ValueError('stimulus must be a string')
    if not isinstance(item.options, list) or any(not isinstance(x, str) for x in item.options):
        raise ValueError('options must contain text strings only')
    parts = [f'<lecture>\n{lecture_text}\n</lecture>', f'<question>\n{item.question}']
    question = parts.pop()
    if item.stimulus:
        question += f'\n<stimulus>\n{item.stimulus}\n</stimulus>'
    if item.options:
        options = '\n'.join(f'{_option_label(i)}. {text}' for i, text in enumerate(item.options))
        question += f'\n<options>\n{options}\n</options>'
    question += '\n</question>'
    return parts[0] + '\n\n' + question


def generation_params(config):
    judge_config = config['judge']
    return GenerationParams(temperature=0, top_p=1, seed=config['seed'],
                            max_tokens=judge_config.get('max_tokens', 2000),
                            json_mode=judge_config['json_mode'])


def render_request(item, lecture_text, params):
    return Request(system=rubric.prompt_text(),
                   messages=(Message('user', render_user_message(item, lecture_text)),),
                   params=params, tag='eval_judge')


def parse_response(text):
    text = text.strip()
    if '```' in text:
        match = re.search(r'```(?:[A-Za-z0-9_-]+)?\s*([\s\S]*?)```', text)
        if match is None:
            raise ValueError('unclosed code fence')
        text = match.group(1)
    start, end = text.find('{'), text.rfind('}')
    if start < 0 or end < start:
        raise ValueError('no JSON object found')
    return json.loads(text[start:end + 1])


def validate_form(value):
    """Return (normalized form or None, all errors including harmless extras)."""
    if not isinstance(value, dict):
        return None, ['form must be an object']
    errors = []
    invalid = False
    normalized = {}

    def error(message):
        nonlocal invalid
        invalid = True
        errors.append(message)

    for key in value:
        if key not in rubric.FORM_KEYS:
            errors.append(f'ignored extra key: {key}')
    for key in rubric.FORM_KEYS:
        if key not in value:
            error(f'{key}: missing key')
            continue
        entry = value[key]
        if not isinstance(entry, dict):
            error(f'{key}: must be an object')
            continue
        if key == 'BLOOM':
            level = entry.get('level')
            if isinstance(level, str):
                level = level.lower()
                level = rubric.BLOOM_ALIASES.get(level, level)
            if level not in rubric.BLOOM_LEVELS:
                error('BLOOM.level: invalid level')
            operation = entry.get('operation')
            if not isinstance(operation, str):
                error('BLOOM.operation: must be a string')
            normalized[key] = {'level': level, 'operation': operation}
            allowed = {'level', 'operation'}
        else:
            answer = str(entry.get('answer')).strip().lower()
            if answer not in {'yes', 'no'}:
                error(f'{key}.answer: must be yes or no')
            reason = entry.get('reason')
            if not isinstance(reason, str):
                error(f'{key}.reason: must be a string')
            elif (answer == 'no' or (key == 'DIA3' and answer == 'yes')) and not reason.strip():
                error(f'{key}.reason: must be non-empty')
            allowed = {'answer', 'reason'}
            if key in rubric.GROUNDING_IDS:
                allowed.add('quotes')
                quotes = []
                if (key == 'G1' and answer == 'yes') or (key == 'G2' and answer == 'no'):
                    quotes = entry.get('quotes')
                    if (not isinstance(quotes, list) or not 1 <= len(quotes) <= 3
                            or any(not isinstance(q, str) or not q.strip() for q in quotes)):
                        error(f'{key}.quotes: require 1 to 3 non-empty strings')
                normalized[key] = {'answer': answer, 'quotes': quotes, 'reason': reason}
            else:
                normalized[key] = {'answer': answer, 'reason': reason}
        for extra in entry:
            if extra not in allowed:
                errors.append(f'ignored extra key: {key}.{extra}')
    return (None if invalid else normalized), errors


def _parse_validate(text):
    try:
        parsed = parse_response(text)
    except (ValueError, TypeError) as exc:
        return None, [f'invalid JSON: {exc}']
    return validate_form(parsed)


def judge_item(item, lecture_text, provider, params):
    """Call once, repairing invalid JSON/forms once; transport failures never repair."""
    request = render_request(item, lecture_text, params)
    first_sha = request.fingerprint()
    raw, errors = [], []
    model = None
    usage = {key: None for key in _USAGE_KEYS}
    have_usage = False
    form = None
    status, error_kind = 'judge_failed', None
    for attempts in (1, 2):
        try:
            response = provider.complete(request)
        except ProviderError as exc:
            errors.append(str(exc))
            error_kind = 'truncated' if exc.kind == 'truncated' else 'transport'
            break
        raw.append(response.text)
        model = response.model
        response_usage = response.usage.to_dict()
        for key in _USAGE_KEYS:
            if response_usage.get(key) is not None:
                have_usage = True
                usage[key] = (usage[key] or 0) + response_usage[key]
        form, validation_errors = _parse_validate(response.text)
        errors.extend(validation_errors)
        if form is not None:
            status = 'ok'
            break
        error_kind = 'invalid_form'
        if attempts == 1:
            request = replace(request, tag='eval_judge_repair', messages=(
                request.messages[0], Message('assistant', response.text),
                Message('user', 'Your previous reply was not valid: '
                        + '; '.join(validation_errors)
                        + '. Return only the complete corrected JSON object.')))
    return FormRecord(item_id=item.item_id, status=status, form=form, raw=raw,
                      errors=errors, error_kind=None if status == 'ok' else error_kind,
                      attempts=attempts, model=model, request_sha=first_sha,
                      usage=usage if have_usage else None, ts=_utcnow())


def _model_guard(provider_spec):
    model = provider_spec.get('model')
    if not isinstance(model, str) or not model.strip():
        raise ValueError('judge provider requires a model ID')
    if model == 'GLM_MODEL_ID_TO_CONFIRM':
        raise ValueError('confirm the GLM model ID before running judge')
    if any(family in model.lower() for family in ('deepseek', 'gemini')):
        raise ValueError('judge model must not be from a generator family (deepseek or gemini)')


def _write_manifest(path, manifest):
    temporary = path.with_suffix('.tmp')
    write_json(temporary, manifest)
    temporary.replace(path)


def judge(config_path, items_path, out, *, workers=None, limit=None, item_ids=None,
          systems=None, root=None):
    """Run judge using lectures.jsonl beside items; return the run manifest."""
    from .corpus import load_lecture_texts

    root = Path(root or repository_root())
    config_path = resolve_path(config_path, root)
    items_path = resolve_path(items_path, root)
    out = resolve_path(out, root)
    lectures_path = items_path.with_name('lectures.jsonl')
    config = json.loads(config_path.read_text(encoding='utf-8'))
    provider_spec = config['judge']['provider']
    _model_guard(provider_spec)
    params = generation_params(config)
    workers = config['judge'].get('workers', 8) if workers is None else workers
    if not isinstance(workers, int) or isinstance(workers, bool) or workers < 1:
        raise ValueError('workers must be a positive integer')
    if limit is not None and (not isinstance(limit, int) or isinstance(limit, bool) or limit < 0):
        raise ValueError('limit must be a nonnegative integer')
    hashes = {'prompt_sha256': rubric.prompt_sha256(), 'rubric_sha256': rubric.rubric_sha256(),
              'config_sha256': sha256_file(config_path), 'items_sha256': sha256_file(items_path),
              'lectures_sha256': sha256_file(lectures_path)}
    manifest_path = out / 'manifest.judge.json'
    forms_path = out / 'forms.jsonl'
    calls_path = out / 'calls.jsonl'
    manifest = None
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        for key, value in hashes.items():
            if manifest.get(key) != value:
                raise ValueError(f'judge version lock mismatch: {key}')
    elif forms_path.exists() and forms_path.stat().st_size:
        raise ValueError('forms.jsonl exists without manifest.judge.json')
    items = read_jsonl(items_path, Item)
    ids = [item.item_id for item in items]
    if len(ids) != len(set(ids)):
        raise ValueError('items.jsonl contains duplicate item IDs')
    if any(item.state not in {'ok', 'failed', 'excluded'} for item in items):
        raise ValueError('items.jsonl contains an invalid item state')
    if item_ids is not None and set(item_ids) - set(ids):
        raise ValueError('requested item ID is not present in items.jsonl')
    if systems is not None and set(systems) - set(config['systems']):
        raise ValueError('requested system is not present in config')
    latest = {}
    if forms_path.exists():
        for record in read_jsonl(forms_path, FormRecord):
            if record.item_id not in ids or record.status not in {'ok', 'judge_failed'}:
                raise ValueError('forms.jsonl contains an unknown item ID or invalid status')
            latest[record.item_id] = record
    pending = [item for item in items if item.state == 'ok'
               and (item.item_id not in latest or latest[item.item_id].status != 'ok')
               and (item_ids is None or item.item_id in item_ids)
               and (systems is None or item.system in systems)]
    if limit is not None:
        pending = pending[:limit]
    lecture_texts = load_lecture_texts(lectures_path,
                                     max_lecture_chars=config.get('max_lecture_chars', 60000), root=root)
    for item in pending:
        if item.lecture_id not in lecture_texts:
            raise ValueError(f'missing lecture for item {item.item_id}')
        render_user_message(item, lecture_texts[item.lecture_id])
    provider = build_provider(provider_spec, env=os.environ)
    out.mkdir(parents=True, exist_ok=True)
    if manifest is None:
        manifest = dict(hashes, provider=provider.describe(), params=params.to_dict(),
                        **git_metadata(repository_root()), start_time=_utcnow(), run_id=str(uuid.uuid4()))
        _write_manifest(manifest_path, manifest)
    context = contextvars.ContextVar('evaluation_item_id', default=None)
    # Explicitly pass no cache: a failed form must get a new call on every rerun.
    provider = wrap_provider(provider, cache_dir=None, record_path=calls_path,
                             run_id=manifest['run_id'], item_context=context)
    forms_path.touch(exist_ok=True)
    calls_path.touch(exist_ok=True)
    lock = threading.Lock()

    def worker(item):
        token = context.set(item.item_id)
        try:
            record = judge_item(item, lecture_texts[item.lecture_id], provider, params)
            with lock:
                with forms_path.open('a', encoding='utf-8') as stream:
                    stream.write(json_dumps(record) + '\n')
                    stream.flush()
                    os.fsync(stream.fileno())
            return record
        finally:
            context.reset(token)

    done = ok = failed = 0
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(contextvars.copy_context().run, worker, item) for item in pending]
        for future in as_completed(futures):
            record = future.result()
            latest[record.item_id] = record
            done += 1
            ok += record.status == 'ok'
            failed += record.status == 'judge_failed'
            if done % 50 == 0:
                print(f'done={done} ok={ok} judge_failed={failed}')
    calls = read_jsonl(calls_path)
    manifest.update(counts={'done': len(latest),
                            'ok': sum(record.status == 'ok' for record in latest.values()),
                            'judge_failed': sum(record.status == 'judge_failed' for record in latest.values())},
                    returned_models=sorted({call['model'] for call in calls
                                            if call.get('status') == 'ok' and call.get('model')}),
                    token_totals={key: sum((call.get('usage') or {}).get(key) or 0 for call in calls)
                                  for key in _USAGE_KEYS}, end_time=_utcnow())
    _write_manifest(manifest_path, manifest)
    return manifest
