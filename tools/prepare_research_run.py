#!/usr/bin/env python3
"""Historical five-lecture preparation, retained for reproducing the earlier protocol.

This historical design keeps all five systems in coverage, including Auto-Slides.
It is superseded for current baseline selection by docs/research/baseline-scope-2026-11-25.md.
Missing acquisitions remain missing; generation-input mappings are not qualified human review.
"""
import argparse
import copy
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from slidemate.core.prompts import verify_manifest
from slidemate.experiments.pairing import IDENTITY, acquisition_reasons, digest, eligibility, freeze, validate_bundle
from slidemate.experiments.frozen_judging import _expected
from slidemate.experiments.frozen_provider import _validate_payload

SYSTEMS = ('slidemate', 'plain_llm', 'bloom_cot', 'autoslides_prompt', 'notebooklm')


def read_rows(path):
    return [json.loads(line) for line in path.read_text().split('\n') if line.strip()]


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + '\n')


def write_rows(path, rows):
    path.write_text(''.join(json.dumps(r, ensure_ascii=False, sort_keys=True) + '\n' for r in rows))


def assemble(source_dirs, inventory):
    candidates, calls, transformations, sources = [], [], [], []
    seen = set()
    cells = {(c['lecture_id'], c['goal_id']): c for c in inventory['strata']}
    for source in source_dirs:
        manifest = json.loads((source / 'generation-manifest.json').read_text())
        if manifest['status'] not in ('partial', 'complete', 'failed'):
            raise ValueError('Source run is not finalized')
        if manifest.get('inventory_id') != inventory['inventory_id']:
            raise ValueError('Source run inventory mismatch')
        names = ['questioner.v2.txt', 'critic.v1.txt', 'baseline-plain-goal.v1.txt', 'baseline-bloom-goal.v1.txt']
        if manifest.get('prompt_hashes') != verify_manifest(names):
            raise ValueError('Source run prompt provenance mismatch')
        sources.append({'directory': str(source), 'manifest': manifest,
                        'files_sha256': {name: __import__('hashlib').sha256((source/name).read_bytes()).hexdigest()
                                         for name in ('generation-manifest.json', 'candidates.jsonl', 'calls.jsonl', 'coverage.json')}})
        calls.extend({**r, 'source_run_id': manifest['run_id']} for r in read_rows(source/'calls.jsonl'))
        for original in read_rows(source/'candidates.jsonl'):
            row = copy.deepcopy(original)
            if row['run_id'] != manifest['run_id'] or row['content_hash'] != digest(row['content']):
                raise ValueError('Source candidate provenance/hash mismatch')
            if row['provenance'].get('prompt_hashes') != manifest['prompt_hashes'] or row['provenance'].get('provider') != manifest['provider']:
                raise ValueError('Candidate provider/prompt does not match its source manifest')
            parts = row['candidate_id'].split('|')
            if len(parts) != 4 or (parts[1], parts[2]) not in cells:
                raise ValueError('Candidate outside frozen inventory')
            cell = cells[(parts[1], parts[2])]
            if any(row[k] != cell[k] for k in IDENTITY[:4]):
                raise ValueError('Candidate source revision/identity mismatch')
            if row['system'] == 'slidemate':
                match = re.fullmatch(re.escape(parts[2]) + r'-q([12])-1', row['content']['id'])
                if not match:
                    raise ValueError('Cannot verify original question slot')
                parts[3] = 'q' + match[1]
                corrected = '|'.join(parts)
                if corrected != row['candidate_id']:
                    transformations.append({'source_candidate_id':row['candidate_id'], 'candidate_id':corrected,
                                            'source_run_id':row['run_id'], 'reason':'original_content_task_slot'})
                    row['provenance']['source_candidate_id'] = row['candidate_id']
                    row['candidate_id'] = row['item_id'] = corrected
            if row['candidate_id'] in seen:
                raise ValueError('Duplicate slot across runs; no discretionary replacement permitted')
            seen.add(row['candidate_id'])
            old = row['provenance']['acquisition_id']
            row['provenance']['source_acquisition_id'] = old
            row['provenance']['acquisition_id'] = row['generation_id']
            row['provenance']['source_directory'] = str(source)
            if manifest.get('supplemental_evidence_repair'):
                row['provenance']['supplemental_evidence_repair'] = manifest['supplemental_evidence_repair']
            candidates.append(row)
    return candidates, calls, transformations, sources


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source-run', type=Path, action='append', required=True)
    ap.add_argument('--inventory', type=Path, default=ROOT/'data/research/five_lecture_inventory_v0.2.json')
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    if args.output.exists():
        raise SystemExit('Output exists; use a new directory')
    inventory = json.loads(args.inventory.read_text())
    candidates, calls, corrections, sources = assemble(args.source_run, inventory)
    cells = {(c['lecture_id'],c['goal_id']):c for c in inventory['strata']}
    mappings = []
    for row in candidates:
        cell = cells[(row['lecture_id'],row['candidate_id'].split('|')[2])]
        reasons = eligibility(row['content']) + acquisition_reasons(row['provenance'])
        mappings.append({'candidate_id':row['candidate_id'], 'concept_id':cell['concept_id'], 'goal_id':cell['goal_id'],
                         'mapper':'generation-input', 'reviewer':'not-reviewed', 'eligible':not reasons, 'reasons':reasons})
    ledger = []
    for cell in inventory['strata']:
        for system in SYSTEMS:
            actual = [r for r in calls if r['system']==system and r['lecture_id']==cell['lecture_id'] and r['goal_id']==cell['goal_id']]
            ledger.append({**{k:cell[k] for k in IDENTITY}, 'system':system,
                           'requested_slots':2 if system in SYSTEMS[:3] else None,
                           'generation_calls':sum(r.get('calls',0) for r in actual) if actual else None,
                           'generation_failures':sum(s.get('status')=='failed' for r in actual for s in r.get('stages',[])) if actual else None})
    protocol = {'version':1, 'retention_cap':2, 'selection_seed':20261119, 'systems':list(SYSTEMS),
                'judges':{'primary':'glm-flash','secondary':'gpt-5.5'}, 'retry_attempts':1,
                'prompt_hash':verify_manifest(['judge-pairwise.v3.txt'])['judge-pairwise.v3.txt'], 'generation_ledger':ledger}
    bundle = freeze({'version':1,'strata':inventory['strata']},candidates,mappings,protocol)
    validate_bundle(bundle)
    assignments = []
    for pair in bundle['pairs']:
        for role in protocol['judges']:
            for order in ('ab','ba'):
                meta,payload = _expected(bundle,pair,role,order)
                _validate_payload(payload)
                assignments.append({**meta,'payload':payload})
    args.output.mkdir(parents=True)
    write_json(args.output/'bundle.json',bundle)
    write_rows(args.output/'assignments.jsonl',assignments)
    write_rows(args.output/'generation-calls.jsonl',calls)
    write_rows(args.output/'candidates.jsonl',candidates)
    write_json(args.output/'source-manifests.json',sources)
    write_json(args.output/'identity-transformations.json',corrections)
    missing = [{'system':s,'lecture_id':c['lecture_id'],'goal_id':c['goal_id'],'slot':f'q{q}',
                'item_id':f"{s}|{c['lecture_id']}|{c['goal_id']}|q{q}"}
               for c in inventory['strata'] for s in SYSTEMS for q in (1,2)
               if f"{s}|{c['lecture_id']}|{c['goal_id']}|q{q}" not in {r['candidate_id'] for r in candidates}]
    write_rows(args.output/'missing-slots.jsonl',missing)
    status = {'status':'prepared_pending_qualified_review_and_external_acquisitions',
              'candidates':len(candidates),'pairs':len(bundle['pairs']),'assignments':len(assignments),
              'missing_slots':len(missing),'qualified_goal_mapping_review':False,
              'external_systems_pending':['autoslides_prompt','notebooklm'], 'bundle_manifest_hash':bundle['manifest_hash']}
    write_json(args.output/'preparation-status.json',status)
    print(json.dumps(status))


if __name__ == '__main__':
    main()
