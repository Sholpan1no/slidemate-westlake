#!/usr/bin/env python3
"""One auditable ten-slot SlideMate pilot on a single lecture."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from slidemate.core.ingest import read_deck
from slidemate.core.pipelines.budgeted import author_budgeted
from slidemate.core.policy import AuthoringPolicy
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import to_dict
from slidemate.llm.base import GenerationParams
from slidemate.llm.factory import build_provider
from slidemate.llm.recorder import RecordingProvider

CRITERIA = ('Sup', 'Con', 'Corr', 'Ans', 'Clar', 'Goal', 'Bloom', 'Diag', 'Cov', 'NonRed')
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / 'experiments/configs/pilot_slidemate_ten_v2.json'


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--lecture', help='Override the configured lecture ID')
    ap.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    ap.add_argument('--output', type=Path)
    ap.add_argument('--preflight', action='store_true', help='Check local inputs and configuration without calling the API')
    args = ap.parse_args()
    if not args.preflight and args.output is None:
        ap.error('--output is required for a live run')
    if args.output is not None and args.output.exists():
        raise SystemExit('Use a new output directory; pilot evidence is append only')
    if not os.environ.get('SLIDEMATE_API_KEY'):
        raise SystemExit('SLIDEMATE_API_KEY is required')
    config_bytes = args.config.read_bytes()
    config = json.loads(config_bytes)
    if config.get('schema_version') != 'slidemate.pilot.ten.v2' or config.get('budget') != 10:
        raise SystemExit('Expected the ten-slot v2 pilot configuration')
    model = config['provider']['model']
    if model != 'deepseek-flash':
        raise SystemExit('This pilot requires deepseek-flash')
    lecture = args.lecture or config['lecture']
    source = ROOT / 'data/lectures' / lecture / 'deck.json'
    deck = read_deck(source)
    prompts = DEFAULT_PROMPTS.with_overrides(config['prompt_files']).verify(('curator', 'questioner', 'critic'))
    prompt_hashes = prompts.hashes(('curator', 'questioner', 'critic'))
    policy = AuthoringPolicy(**config['policy'])
    params = GenerationParams(**config['params'])
    if policy.max_concepts != 10 or policy.use_images or params.temperature != 0.0 or params.top_p != 1.0 or params.seed is not None:
        raise SystemExit('Pilot requires ten concepts maximum, text-only input, temperature 0, top_p 1 and no seed')
    if args.preflight:
        print(json.dumps({'status':'ready', 'lecture':deck.id, 'pages':len(deck.slides),
                          'language':deck.language, 'model':model, 'budget':10,
                          'config_sha256':hashlib.sha256(config_bytes).hexdigest(),
                          'params':params.to_dict(), 'prompt_files':config['prompt_files'],
                          'prompt_hashes':prompt_hashes}))
        return
    args.output.mkdir(parents=True)
    provider = build_provider(config['provider'], env=os.environ)
    provider = RecordingProvider(provider, args.output / 'calls.private.jsonl', run_id=args.output.name, store_text=True)
    manifest = {'status':'running', 'lecture':lecture, 'deck_revision':deck.revision,
                'deck_sha256':hashlib.sha256(source.read_bytes()).hexdigest(), 'model':model,
                'provider':provider.describe(), 'params':params.to_dict(), 'policy':to_dict(policy),
                'config_sha256':hashlib.sha256(config_bytes).hexdigest(),
                'prompt_files':config['prompt_files'], 'prompt_hashes':prompt_hashes,
                'budget':10}
    save(args.output / 'manifest.json', manifest)
    try:
        result = author_budgeted(deck, provider, policy, budget=10, prompts=prompts, params=params,
                                 on_allocation=lambda allocation: save(args.output / 'allocation.json', allocation))
        save(args.output / 'catalog.json', to_dict(result.outcome.catalog))
        save(args.output / 'items.json', [to_dict(x) for x in result.outcome.items])
        save(args.output / 'stages.json', result.outcome.stages)
        slots_by_id = {slot['slot_id']: slot for slot in result.allocation['slots']}
        ordered_slots = [slots_by_id[slot_id] for unit in result.allocation['units'] for slot_id in unit['slots']]
        if len(ordered_slots) != 10 or len(result.outcome.items) != 10:
            raise ValueError('Pilot did not return exactly ten declared slot outcomes')
        save(args.output / 'review-template.json', {
            'criteria': list(CRITERIA),
            'scale': 'null until independent review; 1=passes, 0=fails',
            'items': [{'slot_id': slot['slot_id'], 'task_id': item.task.id if item.task else None,
                       'status': item.status, 'scores': {criterion: None for criterion in CRITERIA},
                       'notes': ''}
                      for slot, item in zip(ordered_slots, result.outcome.items)]})
        manifest['status'] = 'complete'
        manifest['counts'] = {status:sum(x.status == status for x in result.outcome.items)
                              for status in ('ok','flagged','invalid','error')}
    except Exception as exc:
        manifest['status'] = 'failed'
        manifest['error'] = f'{type(exc).__name__}: {exc}'
        raise
    finally:
        save(args.output / 'manifest.json', manifest)
    print(json.dumps({'output':str(args.output), 'counts':manifest['counts']}))


if __name__ == '__main__':
    main()
