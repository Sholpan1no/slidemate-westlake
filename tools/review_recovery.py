#!/usr/bin/env python3
"""Audited selective regeneration; immutable originals, bounded attempts, explicit failures."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]
from recover_single_slidemate import inspect_prior, verify
from pilot_slidemate_ten_v3 import InputRecorder
from slidemate.core.pipelines.authoring import author_unit
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import Task, from_dict, to_dict
from slidemate.llm.factory import build_provider
from slidemate.llm.recorder import RecordingProvider

BASE = ROOT / 'artifacts/beijing_normal_uni_104_slidemate_recovery_01'
PRIOR = ROOT / 'artifacts/beijing_normal_uni_104_slidemate_04/beijing_normal_uni'
OUT = ROOT / 'artifacts/beijing_normal_uni_104_slidemate_recovery_02'
FIELDS = ['ID', '№', 'дефект', 'критерий', 'серьёзность', 'предложенное исправление']


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def save(path, value):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)


def write_csv(path, rows, fields):
    with path.open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def merge_defects(out):
    rows = []
    for role in ['a1', 'a2', 'a3']:
        matches = sorted((out / 'audit').glob(role + '*defect*.csv'))
        if len(matches) != 1:
            raise ValueError(f'Expected one {role} defect register; got {matches}')
        with matches[0].open(encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f):
                if not all(k in row for k in FIELDS):
                    raise ValueError(f'Unexpected defect schema: {matches[0]}: {list(row)}')
                rows.append({**{k: row[k] for k in FIELDS}, 'аудитор': role})
    rows.sort(key=lambda r: (int(r['№']), r['аудитор'], r['критерий']))
    write_csv(out / 'defect_register.csv', rows, FIELDS + ['аудитор'])
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path, default=OUT)
    ap.add_argument('--execute', action='store_true')
    ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--round', type=int, default=1, choices=(1, 2, 3))
    ap.add_argument('--review-defects', type=Path)
    args = ap.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    config, policy, params, _, deck, catalog, allocation, slots, contexts, _ = inspect_prior(PRIOR)
    if policy.use_images:
        for slide in deck.slides:
            if slide.image is None or hashlib.sha256(slide.image.payload()).hexdigest() != slide.image.sha256:
                raise ValueError(f'Missing or modified source image on physical page {slide.page}')
    original = json.loads((BASE / 'items.json').read_text())
    retained_manifest = json.loads((BASE / 'manifest.json').read_text())
    target_indexes = {}
    for unit in allocation['units']:
        ordered = [i for i, slot in enumerate(slots) if slot['concept_id'] == unit['concept_id']]
        for local_index, i in enumerate(ordered):
            target_indexes[original[i]['task']['id']] = (unit['bloom_index_offset'] + local_index
                if str(i+1) in retained_manifest['retained_item_hashes'] else slots[i]['slot_index'])
    frozen_hash = hashlib.sha256((BASE / 'items.json').read_bytes()).hexdigest()
    defects = merge_defects(out)
    if args.review_defects:
        with args.review_defects.open(encoding='utf-8-sig') as f:
            defects = list(csv.DictReader(f))
    # Medium content defects change reasoning/answer/level and are eligible;
    # minor defects remain logged only. Auditors explicitly grade substantive impact.
    selected = {r['ID'] for r in defects if r['серьёзность'] in ('крупный', 'средний')}
    reasons = {tid: '\n'.join(r['дефект'] + ' Correction: ' + r['предложенное исправление']
                             for r in defects if r['ID'] == tid) for tid in selected}
    prompts = DEFAULT_PROMPTS.with_overrides({**config['prompt_files'],
        'questioner': 'questioner.v8-after-review.txt', 'critic': 'critic.v7-after-review.txt'}).verify()
    policy = replace(policy, critic_max_rounds=2, retries=0)
    plan = {'original_sha256': frozen_hash, 'planned_slots': 104,
            'selected': sorted(selected), 'retained': 104-len(selected),
            'max_candidate_cycles_per_slot': 3, 'independent_round': args.round,
            'prompt_files': prompts.files, 'prompt_hashes': prompts.hashes(),
            'policy': to_dict(policy), 'params': to_dict(params),
            'inherited_bloom_targets': {tid: policy.bloom_target(index) for tid, index in target_indexes.items()},
            'allocation_sha256': hashlib.sha256((PRIOR / 'allocation.json').read_bytes()).hexdigest()}
    round_dir = out / f'generation_round_{args.round}'
    if not args.execute:
        save(out / f'plan_round_{args.round}.json', plan)
        print(json.dumps({'selected': len(selected), 'retained': 104-len(selected)}))
        return
    if not os.environ.get(config['provider']['api_key_env']):
        raise SystemExit('Configured research credential is unavailable')
    if round_dir.exists():
        raise SystemExit('Round exists: never overwrite execution evidence')
    round_dir.mkdir()
    save(round_dir / 'manifest.json', {**plan, 'status': 'running'})
    items = json.loads((out / 'items.json').read_text()) if args.round > 1 else list(original)
    changed = set()
    lock = threading.Lock()
    for i, item in enumerate(items):
        if item['task']['id'] in selected:
            items[i] = {**item, 'status': 'flagged', 'error': 'Awaiting content regeneration'}
    save(round_dir / 'items.partial.json', items)

    def work(unit):
        cid = unit['concept_id']
        indexes = [i for i, slot in enumerate(slots) if slot['concept_id'] == cid]
        accepted = [from_dict(Task, items[i]['task']) for i in indexes
                    if items[i]['task']['id'] not in selected and items[i]['status'] == 'ok']
        unit_dir = round_dir / cid
        unit_dir.mkdir()
        provider = InputRecorder(RecordingProvider(build_provider(config['provider'], env=os.environ),
            unit_dir / 'calls.private.jsonl', run_id=f'{out.name}-{args.round}-{cid}', store_text=True),
            unit_dir / 'requests.private.jsonl')
        concept = catalog.concept(cid)
        slides = contexts[cid]
        for i in indexes:
            slot = slots[i]
            tid = original[i]['task']['id']
            if tid not in selected:
                continue
            stages = []
            try:
                result = author_unit(concept, slides, replace(deck, slides=slides), provider,
                    replace(policy, kinds=(slot['kind'],)), language=deck.language,
                    prompts=prompts, params=params, stages=stages, id_prefix=tid.rsplit('q', 1)[0]+'q',
                    index_offset=target_indexes[tid], accepted_tasks=tuple(accepted),
                    initial_critique=reasons[tid], previous_task=from_dict(Task, items[i]['task']))[0]
                if result.task:
                    result = replace(result, task=replace(result.task, id=tid))
                candidate = to_dict(result)
                # Keep an inspectable draft even on a parse failure. Never restore its old ok status.
                if candidate['task'] is None:
                    candidate['task'] = {**items[i]['task'], 'flagged': True,
                                         'critique': candidate.get('error') or 'No valid replacement'}
                if candidate['status'] == 'ok':
                    proposal = list(items)
                    proposal[i] = candidate
                    errors = [e for e in verify(proposal, slots, deck) if e.startswith(f'{i+1}:')]
                    if errors:
                        candidate['status'] = 'invalid'
                        candidate['error'] = '; '.join(errors)
                    else:
                        accepted.append(result.task)
            except Exception as exc:
                candidate = {**items[i], 'status': 'error', 'error': f'{type(exc).__name__}: {exc}'}
            with lock:
                items[i] = candidate
                changed.add(tid)
                save(unit_dir / f'{tid}.json', {'item': candidate, 'stages': stages})
                save(round_dir / 'items.partial.json', items)
                print(json.dumps({'id': tid, 'status': candidate['status'], 'round': args.round}), flush=True)

    # Different concepts have separate context/accepted-sibling sets and ledgers.
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(work, allocation['units']))
    errors = verify(items, slots, deck)
    counts = {s: sum(x['status'] == s for x in items) for s in ('ok','flagged','invalid','error')}
    retained_manifest = json.loads((BASE / 'manifest.json').read_text())
    prior_provenance = {}
    if (out / 'provenance.csv').exists():
        with (out / 'provenance.csv').open(encoding='utf-8-sig') as f:
            prior_provenance = {r['ID']: r for r in csv.DictReader(f)}
    rows = []
    for i, (old, new) in enumerate(zip(original, items), 1):
        tid = old['task']['id']
        touched = tid in selected or prior_provenance.get(tid, {}).get('version') == 'v8-after-review'
        version = 'v8-after-review' if touched else ('v6' if str(i) in retained_manifest['retained_item_hashes'] else 'v7')
        if not touched and digest(old) != digest(new):
            raise AssertionError(f'Good question was changed: {tid}')
        rows.append({'ID': tid, '№': i, 'version': version, 'reason': reasons.get(tid, prior_provenance.get(tid, {}).get('reason', 'Unchanged; no substantive defect selected')),
            'original_sha256': digest(old), 'final_sha256': digest(new), 'status': new['status'],
            'source': str(BASE / 'items.json'), 'round': args.round if tid in selected else prior_provenance.get(tid, {}).get('round', 0)})
    write_csv(out / 'provenance.csv', rows, list(rows[0]))
    if hashlib.sha256((BASE / 'items.json').read_bytes()).hexdigest() != frozen_hash:
        raise AssertionError('Original changed')
    save(round_dir / 'items.json', items)
    save(out / 'items.json', items)
    final = {**plan, 'counts': counts, 'verification_errors': errors,
             'status': 'candidate_complete' if counts['ok'] == 104 and not errors else 'failed_acceptance',
             'independent_review': 'pending', 'code_hashes': {
                 str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in (ROOT / 'src/slidemate/core').rglob('*.py')}}
    save(round_dir / 'manifest.json', final)
    save(out / 'manifest.json', final)
    print(json.dumps({'counts': counts, 'errors': len(errors)}))


if __name__ == '__main__':
    main()
