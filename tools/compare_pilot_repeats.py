#!/usr/bin/env python3
"""Describe content variation for fixed-input pilots; never manufacture quality scores."""
import argparse
import hashlib
import json
from pathlib import Path


def compare(paths):
    runs = [json.loads((p/'manifest.json').read_text()) for p in paths]
    allocations = [json.loads((p/'allocation.json').read_text()) for p in paths]
    catalogs = [(p/'catalog.json').read_bytes() for p in paths]
    for run, catalog in zip(runs, catalogs):
        if run.get('catalog_sha256') != hashlib.sha256(catalog).hexdigest():
            raise ValueError('Catalog differs from recorded goals')
    if any(c != catalogs[0] for c in catalogs[1:]):
        raise ValueError('Incomparable fixed-input runs: catalog goals differ')
    for run, allocation in zip(runs[1:], allocations[1:]):
        for key in ('config_sha256','deck_sha256','prompt_hashes','code_hashes','inventory_sha256'):
            if run[key] != runs[0][key]:
                raise ValueError(f'Incomparable fixed-input runs: {key} differs')
        if allocation != allocations[0]:
            raise ValueError('Incomparable fixed-input runs: goals, source contexts or slots differ')
    item_runs = [json.loads((p/'items.json').read_text()) for p in paths]
    ids = [sid for unit in allocations[0]['units'] for sid in unit['slots']]
    if any(len(items) != len(ids) for items in item_runs):
        raise ValueError('Missing slot outcomes; retain failures and do not compare a selected subset')
    fields = ('question','reference_answer','rubric','anticipated_misconceptions','bloom','stimulus','planted_misconception_id','evidence','kind')
    slots = []
    for index, sid in enumerate(ids):
        items = [items[index] for items in item_runs]
        slots.append({'slot_id':sid, 'statuses':[x['status'] for x in items],
                      'revision_counts':[x['rounds'] for x in items],
                      'distinct_content':{field:len({json.dumps((x.get('task') or {}).get(field), sort_keys=True,ensure_ascii=False) for x in items}) for field in fields},
                      'semantic_equivalence':'pending blinded independent review',
                      'quality_variation':'pending independent assessment of every outcome, including failures'})
    return {'runs':[str(p) for p in paths], 'fixed_inputs_match':True,
            'interpretation':'Exact content differences are descriptive, not semantic or quality scores; critic outcomes are not independent ratings.',
            'slots':slots, 'set_level_review':['Lecture coverage against independent inventory (provisional until reviewed)', 'NonRed across all ten slots per run']}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('runs',type=Path,nargs='+')
    args=ap.parse_args()
    if len(args.runs)<3:
        ap.error('Supply at least three independent runs with the same fixed inputs')
    if len({p.resolve() for p in args.runs}) != len(args.runs):
        ap.error('Use distinct independently executed run directories')
    print(json.dumps(compare(args.runs),ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
