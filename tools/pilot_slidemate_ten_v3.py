#!/usr/bin/env python3
"""Append-only ten-slot pilot and independent fixed-input repeats; no live preflight calls."""
import argparse
import datetime
import hashlib
import json
import os
import shutil
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from slidemate.core.agents import curator
from slidemate.core.ingest import read_deck
from slidemate.core.pipelines.budgeted import author_budgeted, _allocation
from slidemate.core.policy import AuthoringPolicy
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import to_dict
from slidemate.llm.base import GenerationParams
from slidemate.llm.factory import build_provider
from slidemate.llm.recorder import RecordingProvider


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def code_hashes():
    paths = sorted((ROOT / 'src/slidemate/core').rglob('*.py')) + sorted((ROOT / 'src/slidemate/llm').rglob('*.py')) + [Path(__file__)]
    return {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in paths}


class InputRecorder:
    """Record exact supplied messages before each call, including calls that fail."""
    def __init__(self, inner, path):
        self.inner, self.path, self.name = inner, path, inner.name

    def complete(self, request):
        with self.path.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'tag': request.tag, 'request_sha': request.fingerprint(),
                                     'request': request.canonical()}, ensure_ascii=False) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        return self.inner.complete(request)

    def describe(self):
        return self.inner.describe()


def review_template(allocation, items):
    slots = {s['slot_id']: s for s in allocation['slots']}
    ordered = [slots[s] for u in allocation['units'] for s in u['slots']]
    return {'assessment': 'Independent review pending; critic acceptance is not a quality rating.',
            'scale': 'Qualitative supported / concern / insufficient evidence; no formal scores.',
            'items': [{'slot_id': s['slot_id'], 'task_id': x.task.id if x.task else None,
                       'status': x.status, 'criteria': {k: None for k in ('Sup','Con','Corr','Ans','Clar','Goal','Bloom','Diag','OwnWords')},
                       'evidence_notes': '', 'previous_pilot_comparison': ''} for s, x in zip(ordered, items)],
            'set_level': {'Cov': None, 'NonRed': None, 'evidence_notes': ''},
            'previous_pilots': ['artifacts/pilot-slidemate-ten-manual-02', 'artifacts/pilot-slidemate-ten-v2-01']}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config', type=Path, default=ROOT/'experiments/configs/pilot_slidemate_ten_v3.json')
    ap.add_argument('--output', type=Path)
    ap.add_argument('--preflight', action='store_true')
    ap.add_argument('--repeat-from', type=Path, help='Freeze prior v3 catalog, source, goals and slots; make new independent calls')
    args = ap.parse_args()
    config_bytes = args.config.read_bytes()
    config = json.loads(config_bytes)
    if config['schema_version'] != 'slidemate.pilot.ten.v3' or config['budget'] != 10:
        ap.error('Expected the v3 ten-slot configuration')
    if not args.preflight and args.output is None:
        ap.error('--output is required for a live run')
    if args.output is not None and args.output.exists():
        ap.error('Use a new output directory; prior runs are immutable')
    if config['provider']['model'] != 'deepseek-flash':
        ap.error('This pilot requires the configured DeepSeek model')
    policy = AuthoringPolicy(**config['policy'])
    params = GenerationParams(**config['params'])
    if policy.max_concepts != 10 or not policy.require_explicit_context or params.temperature != 0 or params.top_p != 1 or params.seed is not None:
        ap.error('Requires explicit context, ten concepts maximum, temperature 0, top_p 1, no seed')
    source = ROOT/'data/lectures'/config['lecture']/'deck.json'
    deck = read_deck(source)
    if policy.use_images:
        if config['provider'].get('text_only') or policy.max_images < len(deck.slides):
            ap.error('Visual pilot requires an image-capable provider and a cap covering every page')
        for slide in deck.slides:
            if slide.image is None or sha(slide.image.payload()) != slide.image.sha256:
                ap.error(f'Missing or modified image for physical page {slide.page}')
    prompts = DEFAULT_PROMPTS.with_overrides(config['prompt_files']).verify(('curator','questioner','critic'))
    inventory_path = ROOT/config['inventory']
    inventory = json.loads(inventory_path.read_text())
    from slidemate.core.coverage import coverage_report, validate_inventory
    # Validate source inventory before any model calls; no questions are selected from it.
    catalog = None
    frozen = None
    setup = {'config_sha256': sha(config_bytes), 'deck_sha256': sha(source.read_bytes()),
             'prompt_hashes': prompts.hashes(('curator','questioner','critic')),
             'code_hashes': code_hashes(), 'inventory_sha256': sha(inventory_path.read_bytes())}
    if args.repeat_from:
        prior = json.loads((args.repeat_from/'manifest.json').read_text())
        for key, value in setup.items():
            if prior.get(key) != value:
                ap.error(f'Fixed-input repeat mismatch: {key}')
        catalog_bytes = (args.repeat_from/'catalog.json').read_bytes()
        if prior.get('catalog_sha256') != sha(catalog_bytes):
            ap.error('Fixed-input repeat catalog differs from recorded goals')
        catalog = curator.parse(json.loads(catalog_bytes), deck, policy)
        frozen = json.loads((args.repeat_from/'allocation.json').read_text())
        computed, _ = _allocation(deck, catalog, policy, 10)
        if frozen != computed:
            ap.error('Fixed-input repeat allocation differs')
    validate_inventory(deck, inventory)
    if args.preflight:
        print(json.dumps({'status':'offline_preflight_passed', 'lecture':deck.id, 'pages':len(deck.slides),
                          'model':config['provider']['model'], 'params':params.to_dict(), 'budget':10,
                          'repeat_from':str(args.repeat_from) if args.repeat_from else None, **setup}))
        return
    if not os.environ.get(config['provider']['api_key_env']):
        ap.error('SLIDEMATE_API_KEY is required for a live run; export it in Terminal')
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    manifest = {'schema_version':config['schema_version'], 'status':'running', **setup,
                'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
                'runtime':{'python':sys.version, 'platform':sys.platform},
                'lecture':deck.id, 'deck_revision':deck.revision, 'model':config['provider']['model'],
                'configuration':config, 'params':params.to_dict(), 'policy':to_dict(policy),
                'prompt_files':config['prompt_files'], 'budget':10,
                'repeat_from':str(args.repeat_from.resolve()) if args.repeat_from else None,
                'reproducibility_note':'Temperature 0 does not guarantee deterministic output. Repeats use fresh independent calls, no response cache.',
                'quality_assessment':'pending independent review', 'coverage_status':'provisional'}
    save(output/'manifest.json', manifest)
    save(output/'config.json', config)
    # Keep the exact source snapshot usable without relying on mutable originals.
    snapshot = to_dict(deck)
    image_records = []
    for slide in snapshot['slides']:
        for role in ('image', 'thumbnail'):
            ref = slide.get(role)
            if ref and ref.get('path'):
                original = Path(ref['path'])
                relative = Path('page-images') / f"{slide['page']:03d}-{role}{original.suffix}"
                (output/relative).parent.mkdir(exist_ok=True)
                shutil.copyfile(original, output/relative)
                ref['path'] = str(relative)
                if role == 'image':
                    image_records.append({'page':slide['page'], 'path':str(relative), 'sha256':ref['sha256']})
    save(output/'deck.json', snapshot)
    manifest['deck_snapshot_sha256'] = sha((output/'deck.json').read_bytes())
    manifest['page_images'] = image_records
    manifest['visual_input'] = bool(policy.use_images)
    save(output/'manifest.json', manifest)
    save(output/'lecture-inventory.json', inventory)
    (output/'prompts').mkdir()
    for role in ('curator','questioner','critic'):
        (output/'prompts'/config['prompt_files'][role]).write_text(prompts.text(role), encoding='utf-8')
    def on_catalog(value):
        save(output/'catalog.json', to_dict(value))
        manifest['catalog_sha256'] = sha((output/'catalog.json').read_bytes())
        save(output/'manifest.json', manifest)

    def on_progress(items, stages):
        save(output/'items.partial.json', [to_dict(x) for x in items])
        save(output/'stages.partial.json', stages)

    def on_allocation(allocation):
        if frozen is not None and allocation != frozen:
            raise ValueError('Repeat allocation changed before question generation')
        save(output/'allocation.json', allocation)
    try:
        provider = build_provider(config['provider'], env=os.environ)
        manifest['provider'] = provider.describe()
        provider = InputRecorder(RecordingProvider(provider, output/'calls.private.jsonl', run_id=output.name, store_text=True), output/'requests.private.jsonl')
        result = author_budgeted(deck, provider, policy, budget=10, prompts=prompts, params=params,
                                 catalog=catalog, frozen_allocation=frozen, on_catalog=on_catalog,
                                 on_allocation=on_allocation, on_progress=on_progress)
        save(output/'items.json', [to_dict(x) for x in result.outcome.items])
        save(output/'stages.json', result.outcome.stages)
        if len(result.outcome.items) != 10:
            raise ValueError('Expected ten preserved slot outcomes')
        save(output/'coverage.json', coverage_report(deck, result.outcome.catalog, result.allocation, inventory))
        save(output/'review-template.json', review_template(result.allocation, result.outcome.items))
        manifest['counts'] = {s:sum(x.status == s for x in result.outcome.items) for s in ('ok','flagged','invalid','error')}
        manifest['status'] = 'complete'
    except BaseException as exc:
        manifest['status'] = 'interrupted' if isinstance(exc, KeyboardInterrupt) else 'failed'
        manifest['error'] = f'{type(exc).__name__}: {exc}'
        raise
    finally:
        manifest['finished_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        save(output/'manifest.json', manifest)
    print(json.dumps({'output':str(output), 'status':manifest['status'], 'counts':manifest['counts'], 'independent_review':'pending'}))


if __name__ == '__main__':
    main()
