"""Matched 100-slot SlideMate authoring ablation; no quality-based replacement."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import contextvars
from dataclasses import replace
import hashlib
import http.client
import json
import os
from pathlib import Path
import runpy
import sys
import threading
from urllib import request as urlrequest

ROOT = Path(__file__).resolve().parents[2]
ARMS = ('full', 'no_critic', 'no_bloom', 'no_evidence', 'no_open')
SEED = 1


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    os.replace(tmp, path)


def selection(source, output):
    freeze = json.loads((source / 'docs/evaluation/v16_freeze_manifest.json').read_text())
    rows = []
    for lecture in freeze['lectures']:
        run = source / 'runs' / lecture['run']
        bank_path = source / 'runs' / lecture['bank']
        bank = json.loads(bank_path.read_text())
        catalog = json.loads((run / 'catalog.json').read_text())
        concepts = {c['id'] for c in catalog['concepts']}
        ranked = sorted(enumerate(bank['tasks']), key=lambda pair: hashlib.sha256(
            f"{SEED}:{lecture['lecture_id']}:{pair[1]['id']}".encode()).hexdigest())
        chosen = []
        used = set()
        for original_slot, task in ranked:
            concept_id = task['concept_id']
            if concept_id in used or concept_id not in concepts:
                continue
            used.add(concept_id)
            chosen.append({'item_id': f"{lecture['lecture_id']}:{len(chosen):02d}",
                           'lecture_id': lecture['lecture_id'], 'run': lecture['run'],
                           'source_item_id': task['id'], 'source_slot': original_slot,
                           'concept_id': concept_id, 'kind': task['kind'],
                           'target_bloom': task.get('bloom'),
                           'bank_sha256': sha(bank_path), 'catalog_sha256': sha(run / 'catalog.json'),
                           'deck_sha256': sha(run / 'inputs/deck.json')})
            if len(chosen) == 5:
                break
        if len(chosen) != 5:
            raise ValueError(f"{lecture['lecture_id']}: fewer than five distinct concepts")
        rows.extend(chosen)
    if len(rows) != 100 or len({r['item_id'] for r in rows}) != 100:
        raise ValueError('selection must contain exactly 100 distinct slots')
    save(output / 'selection.json', {'seed': SEED, 'source_freeze_sha256': sha(source / 'docs/evaluation/v16_freeze_manifest.json'),
                                     'rule': 'Five distinct concepts per lecture, selected by seeded hash of frozen v16 task ID; one task kind and target Bloom level per concept.',
                                     'slots': rows})
    print(json.dumps({'slots': len(rows), 'lectures': len(freeze['lectures']), 'selection_sha256': sha(output / 'selection.json')}))


def campus_route(source):
    env = runpy.run_path(str(source / 'tools/research_execution.py'))['private_environment']()
    runpy.run_path(str(source / 'tools/research_execution.py'))['check_hpc_network'](env)
    os.environ.update(env)
    for key in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY'):
        os.environ.pop(key, None)
    address = env['SLIDEMATE_SOURCE_ADDRESS']
    class BoundHTTPSHandler(urlrequest.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(lambda host, **kwargs: http.client.HTTPSConnection(
                host, source_address=(address, 0), **kwargs), req)
    urlrequest.install_opener(urlrequest.build_opener(urlrequest.ProxyHandler({}), BoundHTTPSHandler()))


def transport_failure(path):
    if not path.exists():
        return False
    result = json.loads(path.read_text())
    return result['status'] == 'error' and any(
        marker in (result.get('error') or '') for marker in ('HTTP 429', 'timeout', 'network'))


def generate(source, output, arm, workers, limit=None, retry_transport=False):
    if arm not in ARMS:
        raise ValueError(arm)
    campus_route(source)
    sys.path.insert(0, str(source / 'src'))
    from slidemate.core.ingest import read_deck
    from slidemate.core.types import Catalog, from_dict, to_dict
    from slidemate.core.pipelines.authoring import author_unit, concept_slides
    from slidemate.core.policy import AuthoringPolicy
    from slidemate.core.prompts import DEFAULT_PROMPTS
    from slidemate.llm.base import GenerationParams
    from slidemate.llm.factory import build_provider
    from slidemate.llm.recorder import RecordingProvider
    config_path = source / 'experiments/configs/pilot_slidemate_ten_v5.json'
    config = json.loads(config_path.read_text())
    prompts = DEFAULT_PROMPTS.with_overrides(config['prompt_files']).verify(('curator', 'questioner', 'critic'))
    params = GenerationParams(**config['params'])
    base_policy = AuthoringPolicy(**config['policy'])
    selected = json.loads((output / 'selection.json').read_text())['slots']
    arm_dir = output / 'generation' / arm
    arm_dir.mkdir(parents=True, exist_ok=True)
    save(arm_dir / 'manifest.json', {'arm': arm, 'selection_sha256': sha(output / 'selection.json'),
                                     'config_sha256': sha(config_path), 'prompt_hashes': prompts.hashes(('curator','questioner','critic')),
                                     'policy_overrides': {'no_critic': {'critic_enabled': False},
                                                          'no_bloom': {'bloom_targeting': False},
                                                          'no_evidence': {'evidence_spans': False},
                                                          'no_open': {'open_questions': False}}.get(arm, {})})
    context = contextvars.ContextVar('ablation_item_id', default=None)
    provider = RecordingProvider(build_provider(config['provider'], env=os.environ),
                                 arm_dir / 'calls.jsonl', run_id=f'ablation_100/{arm}',
                                 item_context=context, store_text=False)
    cache = {}
    for row in selected:
        run = source / 'runs' / row['run']
        if row['run'] not in cache:
            if sha(run / 'inputs/deck.json') != row['deck_sha256'] or sha(run / 'catalog.json') != row['catalog_sha256']:
                raise ValueError(f"Changed input: {row['run']}")
            cache[row['run']] = (read_deck(run / 'inputs'), from_dict(Catalog, json.loads((run / 'catalog.json').read_text())))
    lock = threading.Lock()
    def worker(row):
        target = arm_dir / (row['item_id'].replace(':', '__') + '.json')
        if target.exists() and not (retry_transport and transport_failure(target)):
            return json.loads(target.read_text())
        previous = json.loads(target.read_text()) if target.exists() else None
        token = context.set(row['item_id'])
        try:
            deck, catalog = cache[row['run']]
            concept = catalog.concept(row['concept_id'])
            slides = concept_slides(deck, concept)
            if arm == 'no_evidence':
                concept = replace(concept, evidence=())
            policy = replace(base_policy, kinds=(row['kind'],),
                             bloom_mix=(row['target_bloom'],) if row['target_bloom'] else base_policy.bloom_mix,
                             critic_enabled=arm != 'no_critic',
                             bloom_targeting=arm != 'no_bloom',
                             evidence_spans=arm != 'no_evidence',
                             open_questions=arm != 'no_open')
            stages = []
            try:
                items = author_unit(concept, slides, deck, provider, policy,
                                    language=deck.language, prompts=prompts, params=params,
                                    stages=stages, id_prefix=row['item_id'] + ':', index_offset=0)
                item = items[0] if len(items) == 1 else None
                result = {'item_id': row['item_id'], 'arm': arm, 'status': item.status if item else 'error',
                          'task': to_dict(item.task) if item and item.task else None,
                          'error': item.error if item else 'Expected exactly one task',
                          'stages': stages, 'source_item_id': row['source_item_id']}
            except Exception as exc:
                result = {'item_id': row['item_id'], 'arm': arm, 'status': 'error', 'task': None,
                          'error': f'{type(exc).__name__}: {exc}', 'stages': stages,
                          'source_item_id': row['source_item_id']}
            if previous:
                result['previous_attempt'] = {'status': previous['status'], 'error': previous.get('error')}
            with lock:
                save(target, result)
            return result
        finally:
            context.reset(token)
    pending = [row for row in selected if
               not (arm_dir / (row['item_id'].replace(':','__')+'.json')).exists()
               or (retry_transport and transport_failure(arm_dir / (row['item_id'].replace(':','__')+'.json')))]
    if limit is not None:
        pending = pending[:limit]
    results = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(contextvars.copy_context().run, worker, row) for row in pending]
        for future in as_completed(futures):
            results.append(future.result())
            if len(results) % 10 == 0:
                print(json.dumps({'arm': arm, 'done_new': len(results), 'total': len(selected),
                                  'new_statuses': dict(Counter(x['status'] for x in results))}), flush=True)
    print(json.dumps({'arm': arm, 'new': len(results), 'status': dict(Counter(x['status'] for x in results))}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare','generate'))
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--arm', choices=ARMS)
    parser.add_argument('--workers', type=int, default=3)
    parser.add_argument('--limit', type=int)
    parser.add_argument('--retry-transport', action='store_true')
    args = parser.parse_args()
    out = ROOT / 'results/ablation_100'
    if args.action == 'prepare':
        selection(args.source_root, out)
    else:
        if not args.arm:
            parser.error('--arm required for generate')
        generate(args.source_root, out, args.arm, args.workers, args.limit, args.retry_transport)

if __name__ == '__main__':
    main()
