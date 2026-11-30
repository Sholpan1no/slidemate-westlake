#!/usr/bin/env python3
"""Fresh, source-only single-lecture authoring; offline preflight unless --execute.

Unlike historical recovery scripts, this runner never selects or replaces slots
based on quality and never copies instructor.json, banks or prior questions.
"""
import argparse
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))
from slidemate.core.agents import curator
from slidemate.core.ingest import read_deck, write_deck, append_jsonl
from slidemate.core.pipelines.budgeted import ALLOCATION_PROTOCOLS, ALLOCATION_V1, author_budgeted
from slidemate.core.pipelines.independent_gates import DEDUP_MODES
from slidemate.core.policy import AuthoringPolicy
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import to_dict
from slidemate.llm.base import GenerationParams
from slidemate.llm.factory import build_provider
from slidemate.llm.recorder import RecordingProvider
from tools.v14_posthoc import review as posthoc_review, select as posthoc_select

ROLES = ('curator', 'questioner', 'critic', 'critic_solve')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, value):
    # Evidence files are immutable; progress uses a separate append-only ledger.
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def load_config(path):
    config = json.loads(Path(path).read_text())
    expected = {'schema', 'purpose', 'budget', 'prompt_files', 'policy', 'params', 'provider'}
    if set(config) - {'accepted_target', 'allocation', 'dedup', 'stopping', 'coverage_pass', 'exact_plan_text_check', 'independent_validation', 'include_prior_questions', 'selection', 'posthoc_review', 'batch_by_concept'} != expected or config['schema'] != 'slidemate.authoring-launch.v1':
        raise ValueError('Expected authoring-launch.v1 with exactly the documented keys')
    if config['purpose'] not in ('pilot', 'single_lecture'):
        raise ValueError('Unknown run purpose')
    if type(config['budget']) is not int or config['budget'] < 2:
        raise ValueError('Budget must be an integer >= 2')
    target = config.get('accepted_target')
    if config.get('dedup', 'semantic') not in DEDUP_MODES:
        raise ValueError(f'dedup must be one of {DEDUP_MODES}')
    for flag in ('coverage_pass', 'exact_plan_text_check', 'independent_validation', 'include_prior_questions', 'posthoc_review', 'batch_by_concept'):
        if flag in config and type(config[flag]) is not bool:
            raise ValueError(f'{flag} must be a boolean')
    if config.get('stopping', 'fixed_budget') not in ('fixed_budget', 'until_target'):
        raise ValueError('stopping must be fixed_budget or until_target')
    if config.get('stopping') == 'until_target' and target is None:
        raise ValueError('stopping=until_target requires accepted_target')
    if config.get('selection', 'first_accepted') not in ('first_accepted', 'exact_unique', 'reviewed_near_unique'):
        raise ValueError('Unknown selection mode')
    if config.get('posthoc_review', False) != (config.get('selection') == 'reviewed_near_unique'):
        raise ValueError('Post-hoc review requires reviewed_near_unique selection')
    if config.get('selection') == 'exact_unique' and (target is None or config.get('stopping') != 'fixed_budget'):
        raise ValueError('exact_unique selection needs a fixed budget and accepted_target')
    if config.get('selection') == 'reviewed_near_unique' and (target is None or config.get('stopping') != 'fixed_budget'):
        raise ValueError('Reviewed selection needs a fixed budget and accepted_target')
    if config.get('allocation', ALLOCATION_V1) not in ALLOCATION_PROTOCOLS:
        raise ValueError(f'allocation must be one of {ALLOCATION_PROTOCOLS}')
    if target is not None and (type(target) is not int or not 1 <= target <= config['budget']):
        raise ValueError('accepted_target must be an integer between 1 and candidate budget')
    policy = AuthoringPolicy(**config['policy'])
    params = GenerationParams(**config['params'])
    if type(params.seed) is not int:
        raise ValueError('An explicit integer seed is required; provider determinism is not guaranteed')
    if not (policy.use_catalog and policy.open_questions and policy.use_images):
        raise ValueError('Requires visual, catalog-based open questions')
    if config.get('independent_validation', True) and not policy.require_task_plan:
        raise ValueError('Independent validation requires task plans')
    prompts = DEFAULT_PROMPTS.with_overrides(config['prompt_files']).verify(ROLES)
    # Build only: validates the transport configuration without any network call.
    build_provider(config['provider'], env={})
    return config, policy, params, prompts


def validate_deck(deck, policy, prompts, params):
    if not deck.slides or len({s.page for s in deck.slides}) != len(deck.slides):
        raise ValueError('Source must have nonempty, uniquely numbered pages')
    if len(deck.slides) > policy.max_images:
        raise ValueError('Image limit would omit source pages')
    for slide in deck.slides:
        if slide.image is None or sha(slide.image.payload()) != slide.image.sha256:
            raise ValueError(f'Missing or changed source image on physical page {slide.page}')
    if not any(s.grounding_text().strip() for s in deck.slides):
        raise ValueError('No textual evidence: OCR or source notes are required before authoring')
    curator.build_request(deck, policy, prompts=prompts, params=params)


def source_snapshot(deck, output):
    images = output / 'pages'
    images.mkdir(parents=True)
    slides = []
    for slide in deck.slides:
        image = slide.image
        path = images / f'{slide.page:04d}.image'
        payload = image.payload()
        if sha(payload) != image.sha256:
            raise ValueError('Source changed while snapshotting')
        with path.open('xb') as stream:
            stream.write(payload)
        slides.append(replace(slide, image=replace(image, path=str(path.resolve()), data=None), thumbnail=None))
    write_deck(replace(deck, slides=tuple(slides)), output)
    return read_deck(output)


class RequestLedger:
    def __init__(self, inner, path):
        self.inner, self.path, self.name = inner, path, inner.name

    def complete(self, request):
        append_jsonl(self.path, {'tag': request.tag, 'request_sha': request.fingerprint(),
                                 'request': request.canonical()})
        return self.inner.complete(request)

    def describe(self):
        return self.inner.describe()


def execute(config, policy, params, prompts, deck, output, *, provider=None):
    """Always retain all budget slots, including a whole-lecture Curator failure."""
    provider = provider or build_provider(config['provider'], env=os.environ,
                                          audit_path=output / 'transport.jsonl', run_id=output.name)
    provider = RequestLedger(RecordingProvider(provider, output / 'calls.jsonl',
                             run_id=output.name, store_text=True), output / 'requests.jsonl')
    started = time.monotonic()
    selection_record = None
    try:
        result = author_budgeted(deck, provider, policy, budget=config['budget'],
            prompts=prompts, params=params,
            independent_validation=config.get('independent_validation', True),
            allocation_protocol=config.get('allocation', ALLOCATION_V1),
            dedup=config.get('dedup', 'semantic'),
            coverage=config.get('coverage_pass', False),
            exact_plan_text_check=config.get('exact_plan_text_check', True),
            accepted_target=config['accepted_target'] if config.get('stopping') == 'until_target' else None,
            include_prior_questions=config.get('include_prior_questions', True),
            batch_by_concept=config.get('batch_by_concept', False),
            on_catalog=lambda c: save(output / 'catalog.json', to_dict(c)),
            on_allocation=lambda a: save(output / 'allocation.json', a),
            on_progress=lambda items, stages: append_jsonl(output / 'progress.jsonl',
                {'items': to_dict(items), 'stages': stages}))
        items = to_dict(result.outcome.items)
        bank = to_dict(result.outcome.bank)
        if config.get('selection') == 'reviewed_near_unique':
            save(output / 'candidate_bank.json', {**bank, 'items': items})
            reviews = posthoc_review(result.outcome.items, result.allocation, result.outcome.catalog,
                                     deck, provider, policy, prompts, params)
            save(output / 'review.json', reviews)
            selected, selection_record = posthoc_select(items, result.allocation, reviews, config['accepted_target'])
            save(output / 'selection.json', selection_record)
            bank = {**bank, 'tasks': selected}
        elif config.get('selection') == 'exact_unique':
            save(output / 'candidate_bank.json', bank)
            seen, selected, duplicates = {}, [], []
            for task in bank['tasks']:
                key = (task['question'], task.get('stimulus') or '')
                if key in seen:
                    duplicates.append({'id': task['id'], 'same_as': seen[key]})
                else:
                    seen[key] = task['id']
                    if len(selected) < config['accepted_target']:
                        selected.append(task)
            bank = {**bank, 'tasks': selected}
            save(output / 'selection.json', {'protocol': 'exact-unique-first-v1',
                 'accepted_target': config['accepted_target'], 'candidate_budget': config['budget'],
                 'selected_ids': [t['id'] for t in selected], 'exact_duplicates': duplicates,
                 'rule': 'Exact question and stimulus strings; first occurrence wins; no model scoring or refill.'})
        elif config.get('accepted_target') is not None and config.get('stopping') != 'until_target':
            save(output / 'candidate_bank.json', bank)
            bank = {**bank, 'tasks': bank['tasks'][:config['accepted_target']]}
            save(output / 'selection.json', {'protocol': 'bounded-candidates-first-accepted-v1',
                 'accepted_target': config['accepted_target'], 'candidate_budget': config['budget'],
                 'selected_ids': [t['id'] for t in bank['tasks']],
                 'rule': 'First accepted tasks in recorded generation order; all candidates retained; no score ranking.'})
        save(output / 'bank.json', bank)
        if config.get('stopping') == 'until_target':
            save(output / 'allocation.planned.json', result.allocation)
        save(output / 'stages.json', result.outcome.stages)
        failure = None
    except Exception as exc:
        # Partial completed units remain in progress.jsonl even if persistence fails.
        # Do not silently replace partial evidence or declare a finished bank.
        failure = {'type': type(exc).__name__, 'message': str(exc)}
        progress = output / 'progress.jsonl'
        prior = json.loads(progress.read_text().splitlines()[-1])['items'] if progress.exists() and progress.stat().st_size else []
        items = list(prior) + [{'status': 'error', 'task': None, 'error': failure,
                                'planned_slot': i + 1}
                               for i in range(len(prior), config['budget'])]
    save(output / 'items.json', items)
    counts = dict(Counter(item['status'] for item in items))
    calls = [json.loads(line) for line in (output / 'calls.jsonl').read_text().splitlines()] if (output / 'calls.jsonl').exists() else []
    usage = {}
    for field in ('prompt_tokens', 'completion_tokens', 'total_tokens'):
        values = [(call.get('usage') or {}).get(field) for call in calls]
        usage[field] = sum(values) if values and all(v is not None for v in values) else None
    required_outputs = ('items.json', 'bank.json', 'stages.json', 'allocation.json', 'catalog.json')
    if config.get('posthoc_review'):
        required_outputs += ('candidate_bank.json', 'review.json', 'selection.json')
    persisted = all((output / name).is_file() for name in required_outputs)
    target = config.get('accepted_target', config['budget'])
    until = config.get('stopping') == 'until_target'
    selected_count = len(bank['tasks']) if failure is None else 0
    finished = (counts.get('ok', 0) == target and len(items) <= config['budget']) if until else (
        len(items) == config['budget'] and (selected_count >= target if config.get('selection') in ('exact_unique', 'reviewed_near_unique')
                                           else counts.get('ok', 0) >= target))
    return {'status': 'complete' if failure is None and persisted and finished else 'complete_with_failures',
            'stopping': 'stop-at-accepted-target-v1' if until else 'fixed-budget', 'slots_drafted': len(items),
            'counts': counts, 'accepted_target': target, 'selected_count': selected_count,
            'selection_protocol': ('v14-reviewed-slot-order-v1' if config.get('selection') == 'reviewed_near_unique' else
                                   'exact-unique-first-v1' if config.get('selection') == 'exact_unique' else
                                   'none: generation stopped at target' if until else
                                   'bounded-candidates-first-accepted-v1' if 'accepted_target' in config else 'fixed-budget-v1'),
            'planned_slots': config['budget'], 'drop_counts': selection_record['drop_counts'] if selection_record else None,
            'shortfall': selection_record['shortfall'] if selection_record else None, 'failure': failure,
            'elapsed_seconds': time.monotonic() - started, 'provider_calls': len(calls),
            'transport_attempts': sum(c.get('attempts') or 0 for c in calls), 'usage': usage,
            'cost_usd': None, 'cost_note': 'No verified tariff supplied; unknown is not zero.',
            'observed_models': sorted({c['model'] for c in calls if c.get('model') and c.get('status') == 'ok'}),
            'semantic_quality': 'not independently evaluated'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--deck', type=Path, help='Explicit deck.json or source deck directory')
    parser.add_argument('--output', type=Path, required=True, help='New directory under runs/')
    parser.add_argument('--split', choices=('dev', 'test'), help='Declare before any generation')
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error('Output must be a new directory; resume/overwrite is not supported')
    if args.execute and (not args.deck or not args.split):
        parser.error('Execution needs --deck and an explicit --split')
    config, policy, params, prompts = load_config(args.config)
    if args.execute and config['purpose'] == 'pilot' and args.split != 'dev':
        parser.error('A pilot cannot consume the held-out test split')
    if args.execute and not os.environ.get(config['provider'].get('api_key_env', '')):
        parser.error('Configured API key is absent; use tools/research_execution.py')
    deck = read_deck(args.deck) if args.deck else None
    if deck is not None:
        validate_deck(deck, policy, prompts, params)
    args.output.mkdir(parents=True, exist_ok=False)
    save(args.output / 'config.json', config)
    prompt_dir = args.output / 'prompts'; prompt_dir.mkdir()
    for role in ROLES:
        with (prompt_dir / prompts.file(role)).open('x') as stream:
            stream.write(prompts.text(role))
    code = {str(p.relative_to(ROOT)): sha(p.read_bytes()) for folder in ('src/slidemate/core', 'src/slidemate/llm')
            for p in sorted((ROOT / folder).rglob('*.py'))}
    code[str(Path(__file__).relative_to(ROOT))] = sha(Path(__file__).read_bytes())
    if config.get('posthoc_review'):
        code['tools/v14_posthoc.py'] = sha((ROOT / 'tools/v14_posthoc.py').read_bytes())
    for relative in ('src/slidemate/__init__.py', 'pyproject.toml', 'requirements.lock.txt',
                     'tools/research_execution.py', 'src/slidemate/core/prompts/manifest.json'):
        code[relative] = sha((ROOT / relative).read_bytes())
    for role in ROLES:
        relative = 'src/slidemate/core/prompts/' + prompts.file(role)
        code[relative] = sha((ROOT / relative).read_bytes())
    save(args.output / 'code_hashes.json', code)
    # A dirty commit plus hashes alone cannot reconstruct uncommitted code.
    for relative, expected_sha in code.items():
        raw = (ROOT / relative).read_bytes()
        if sha(raw) != expected_sha:
            raise ValueError('Code changed while freezing the run')
        target = args.output / 'source' / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(raw)
    save(args.output / 'packages.json', sorted([{'name': d.metadata['Name'], 'version': d.version}
         for d in importlib.metadata.distributions()], key=lambda d: d['name'].lower()))
    manifest = {'schema': config['schema'], 'created_at': datetime.now(timezone.utc).isoformat(),
        'purpose': config['purpose'], 'split': args.split or 'unassigned',
        'git_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'git_dirty': bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True).strip()),
        'config_sha256': sha(args.config.read_bytes()), 'prompt_hashes': prompts.hashes(ROLES),
        'params': params.to_dict(), 'provider': config['provider'], 'python': sys.version,
        'command': [sys.executable, str(Path(__file__).resolve()), *(argv if argv is not None else sys.argv[1:])],
        'planned_slots': config['budget'], 'model_access_verified': False,
        'source': {'id': deck.id, 'revision': deck.revision,
                   'deck_file_sha256': sha((args.deck / 'deck.json' if args.deck.is_dir() else args.deck).read_bytes()),
                   'pages': len(deck.slides),
                   'truncated_pages': [s.page for s in deck.slides if len(s.title)>200 or len(s.text)>10000 or len(s.notes)>5000 or len(s.transcript)>10000]} if deck else None,
        'failure_rule': 'Keep every planned slot; invalid/error/flagged are not clean passes. No quality-based refill.',
        'fairness': 'Same model and per-call limits do not imply equal total token/call budget; comparison is not certified.',
        'status': 'preflight_passed' if deck else 'config_validated_source_pending'}
    if not args.execute:
        save(args.output / 'manifest.json', manifest)
        print(json.dumps({'output': str(args.output), 'status': manifest['status'], 'model_calls': 0}))
        return 0
    save(args.output / 'manifest.started.json', {**manifest, 'status': 'running'})
    try:
        frozen = source_snapshot(deck, args.output / 'inputs')
        result = execute(config, policy, params, prompts, frozen, args.output)
    except KeyboardInterrupt:
        save(args.output / 'manifest.json', {**manifest, 'status': 'interrupted',
             'note': 'Partial requests/calls/progress retained; no automatic resume or refill.'})
        raise
    except Exception as exc:
        save(args.output / 'manifest.json', {**manifest, 'status': 'failed', 'error_type': type(exc).__name__, 'error': str(exc)})
        raise
    save(args.output / 'manifest.json', {**manifest, **result,
         'model_access_verified': bool(result['observed_models'])})
    print(json.dumps({'output': str(args.output), 'status': result['status'], 'counts': result['counts']}))
    return 0 if result['status'] == 'complete' else 1


if __name__ == '__main__':
    raise SystemExit(main())
