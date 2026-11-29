#!/usr/bin/env python3
"""Append-only recovery of invalid slots from one frozen SlideMate run."""
import argparse
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'tools'))
from slidemate.core.ingest import read_deck
from slidemate.core.agents import curator
from slidemate.core.pipelines.authoring import author_unit
from slidemate.core.pipelines.budgeted import _allocation
from slidemate.core.policy import AuthoringPolicy
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import from_dict, AuthoredItem, to_dict
from slidemate.core.validation import quote_in
from slidemate.llm.base import GenerationParams
from slidemate.llm.factory import build_provider
from slidemate.llm.recorder import RecordingProvider
try:
    from pilot_slidemate_ten_v3 import InputRecorder, save, sha
except ModuleNotFoundError:
    from tools.pilot_slidemate_ten_v3 import InputRecorder, save, sha


def inspect_prior(prior):
    manifest = json.loads((prior / 'manifest.json').read_text())
    if manifest['status'] != 'complete' or manifest['planned_slots'] != 104:
        raise ValueError('Prior run must be a complete 104-slot acquisition')
    config = json.loads((prior.parent / 'config.json').read_text())
    policy = AuthoringPolicy(**config['policy'])
    params = GenerationParams(**config['params'])
    prompts = DEFAULT_PROMPTS.with_overrides(config['prompt_files']).verify(('curator', 'questioner', 'critic'))
    deck = read_deck(prior / 'inputs')
    catalog = from_dict(__import__('slidemate.core.types', fromlist=['Catalog']).Catalog,
                        json.loads((prior / 'catalog.json').read_text()))
    frozen = json.loads((prior / 'allocation.json').read_text())
    computed, contexts = _allocation(deck, catalog, policy, 104)
    if computed != frozen:
        # Older acquisitions used the same slot allocation but stored the
        # effective policy SHA on units rather than individual slots. Convert
        # only this known schema difference, then require exact equality,
        # including the original content hash.
        legacy = json.loads(json.dumps(computed))
        legacy.pop('draft_batch_size', None)
        legacy.pop('draft_order', None)
        for slot in legacy['slots']:
            slot.pop('effective_policy_sha', None)
        for unit in legacy['units']:
            unit['effective_policy_sha'] = unit.pop('unit_allocation_policy_sha')
        legacy.pop('sha256', None)
        legacy['sha256'] = hashlib.sha256(json.dumps(legacy, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if legacy != frozen:
            raise ValueError('Prior allocation differs from current source, catalog or policy')
    items = json.loads((prior / 'items.json').read_text())
    if len(items) != 104:
        raise ValueError('Prior items are not 104 slots')
    by_slot = {slot['slot_id']: slot for slot in frozen['slots']}
    ordered_slots = [by_slot[slot_id] for unit in frozen['units'] for slot_id in unit['slots']]
    for idx, (item, slot) in enumerate(zip(items, ordered_slots)):
        if item['concept_id'] != slot['concept_id']:
            raise ValueError(f'Item {idx + 1} differs from allocated concept')
    return config, policy, params, prompts, deck, catalog, frozen, ordered_slots, contexts, items


def verify(items, ordered_slots, deck):
    if len(items) != 104:
        raise ValueError('Expected 104 item records')
    bad = []
    questions = set()
    for index, (item, slot) in enumerate(zip(items, ordered_slots), 1):
        if item['status'] != 'ok' or not item.get('task'):
            bad.append(f'{index}: status {item["status"]}')
            continue
        task = item['task']
        if task['id'] != slot['task_id'] or task['kind'] != slot['kind'] or task['concept_id'] != slot['concept_id']:
            bad.append(f'{index}: task id/kind/concept mismatch')
        q = ' '.join(task['question'].lower().split())
        if q in questions:
            bad.append(f'{index}: exact duplicate question')
        questions.add(q)
        scope = set(slot['source_context_pages'])
        for evidence in task['evidence']:
            page = evidence['page']
            if page not in scope or not quote_in(evidence['quote'], deck.slide(page).grounding_text()):
                bad.append(f'{index}: invalid or out-of-scope citation on page {page}')
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--prior', type=Path, required=True)
    ap.add_argument('--config', type=Path, default=ROOT / 'experiments/configs/beijing_normal_uni_104_slidemate_v3.json')
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--execute', action='store_true')
    ap.add_argument('--attempts-per-slot', type=int, default=3)
    args = ap.parse_args()
    if args.output.exists():
        ap.error('Output must be a fresh directory; never modify prior evidence')
    if args.attempts_per_slot < 1:
        ap.error('attempts-per-slot must be positive')
    prior_config, policy, params, _, deck, catalog, allocation, ordered_slots, contexts, original = inspect_prior(args.prior)
    config = json.loads(args.config.read_text())
    if any(config.get(k) != prior_config.get(k) for k in ('policy', 'params', 'provider', 'budget', 'lecture')):
        ap.error('Recovery config must preserve source run policy, decoding, provider and budget')
    prompts = DEFAULT_PROMPTS.with_overrides(config['prompt_files']).verify(('curator', 'questioner', 'critic'))
    invalid = [i for i, x in enumerate(original) if x['status'] != 'ok']
    if any(original[i]['status'] != 'invalid' for i in invalid):
        ap.error('Only invalid slots are eligible for this recovery')
    if len(invalid) != 21:
        ap.error(f'Expected 21 invalid slots, found {len(invalid)}')
    # Verify the accepted base before any API call.
    base = [dict(x) for x in original]
    for i in invalid:
        base[i] = {'status': 'invalid', 'task': None, 'concept_id': original[i]['concept_id']}
    retained_hashes = {str(i + 1): sha(json.dumps(original[i], sort_keys=True, ensure_ascii=False).encode())
                       for i in range(104) if i not in invalid}
    plan = {'status': 'offline_preflight_passed', 'prior': str(args.prior),
            'prior_items_sha256': sha((args.prior / 'items.json').read_bytes()),
            'allocation_sha256': sha((args.prior / 'allocation.json').read_bytes()),
            'retained_ok': 83, 'invalid_to_recover': 21, 'planned_slots': 104,
            'retained_item_hashes': retained_hashes, 'config_sha256': sha(args.config.read_bytes()),
            'prompt_hashes': prompts.hashes(('curator', 'questioner', 'critic'))}
    if not args.execute:
        print(json.dumps({k: v for k, v in plan.items() if k != 'retained_item_hashes'}))
        return
    if not os.environ.get(config['provider']['api_key_env']):
        ap.error('Configured API key is missing')
    args.output.mkdir(parents=True)
    save(args.output / 'manifest.json', {**plan, 'status': 'running'})
    save(args.output / 'items.partial.json', original)
    items = list(original)
    stages = []
    provider = InputRecorder(RecordingProvider(build_provider(config['provider'], env=os.environ),
                                               args.output / 'calls.private.jsonl',
                                               run_id=args.output.name, store_text=True),
                             args.output / 'requests.private.jsonl')
    for i in invalid:
        slot = ordered_slots[i]
        concept = catalog.concept(slot['concept_id'])
        slides = contexts[concept.id]
        scoped = replace(deck, slides=slides)
        effective = replace(policy, kinds=(slot['kind'],))
        for attempt in range(1, args.attempts_per_slot + 1):
            try:
                authored = author_unit(concept, slides, scoped, provider, effective,
                                       language=deck.language, prompts=prompts, params=params,
                                       stages=stages, id_prefix='recovery-q', index_offset=slot['slot_index'])
                item = authored[0]
                if item.status == 'ok' and item.task is not None:
                    task = replace(item.task, id=slot['task_id'])
                    candidate = to_dict(replace(item, task=task))
                    proposal = list(items)
                    proposal[i] = candidate
                    errors = [e for e in verify(proposal, ordered_slots, deck) if e.startswith(f'{i + 1}:')]
                    if not errors:
                        items[i] = candidate
                        break
                    reason = '; '.join(errors)
                else:
                    reason = item.error or item.status
            except Exception as exc:
                reason = f'{type(exc).__name__}: {exc}'
            with (args.output / 'recovery_attempts.jsonl').open('a') as f:
                f.write(json.dumps({'slot': i + 1, 'attempt': attempt, 'status': 'rejected', 'reason': reason}) + '\n')
        save(args.output / 'items.partial.json', items)
        save(args.output / 'stages.partial.json', stages)
        print(json.dumps({'slot': i + 1, 'status': items[i]['status']}), flush=True)
    errors = verify(items, ordered_slots, deck)
    unchanged = all(sha(json.dumps(items[i], sort_keys=True, ensure_ascii=False).encode()) == retained_hashes[str(i + 1)]
                    for i in range(104) if i not in invalid)
    if not unchanged:
        errors.append('Accepted base changed')
    counts = {status: sum(x['status'] == status for x in items)
              for status in ('ok', 'flagged', 'invalid', 'error')}
    save(args.output / 'items.json', items)
    save(args.output / 'stages.json', stages)
    final = {**plan, 'status': 'complete' if not errors and counts['ok'] == 104 else 'incomplete',
             'counts': counts, 'verification_errors': errors}
    save(args.output / 'manifest.json', final)
    print(json.dumps({'output': str(args.output), 'status': final['status'], 'counts': counts,
                      'verification_errors': errors}))


if __name__ == '__main__':
    main()
