#!/usr/bin/env python3
"""Reproduce the historical external-baseline bundle without modifying source records.

Auto-Slides is included only to preserve that earlier design. Current baseline scope
is defined in docs/research/baseline-scope-2026-11-25.md and excludes Auto-Slides.
"""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(os.environ.get('SLIDEMATE_EVAL_CODE_ROOT', Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT / 'src'))
from slidemate.experiments.pairing import digest, freeze, validate_bundle
from slidemate.experiments.frozen_judging import _expected
from slidemate.experiments.frozen_provider import _validate_payload


def project(content):
    return {key: copy.deepcopy(content[key]) for key in
            ('kind', 'question', 'reference_answer', 'options', 'stimulus', 'requires_visual')
            if key in content}


def prepare(source, output):
    if output.exists():
        raise ValueError('Choose a new output directory')
    paths = [source / 'results/agent-frozen-five-lectures-20261121/bundle.json',
             source / 'results/completion-20261122/all-system-candidates.jsonl',
             source / 'results/completion-20261122/external-mapping-v2/mapping-registry.jsonl']
    raw = {str(p): p.read_bytes() for p in paths}
    original = json.loads(raw[str(paths[0])])
    validate_bundle(original)
    all_candidates = [json.loads(line) for line in raw[str(paths[1])].splitlines()]
    registry = [json.loads(line) for line in raw[str(paths[2])].splitlines()]
    by_id = {c['candidate_id']: c for c in all_candidates}
    if len(by_id) != len(all_candidates):
        raise ValueError('Duplicate source candidate')
    for c in all_candidates:
        if digest(c['content']) != c['content_hash']:
            raise ValueError('Source content hash mismatch')
    inventory = copy.deepcopy(original['inventory'])
    decks, lecture_sources = {}, {}
    for cell in inventory['strata']:
        lid = cell['lecture_id']
        if lid not in decks:
            path = source / 'data/lectures' / lid / 'deck.json'
            raw[str(path)] = path.read_bytes()
            deck = json.loads(raw[str(path)])
            if deck['id'] != lid or deck['revision'] != cell['revision']:
                raise ValueError('Lecture revision mismatch')
            pages = [{'page': s['page'], 'title': s['title'][:200],
                      'text': s['text'][:10000], 'notes': s.get('notes', '')[:5000],
                      'transcript': s.get('transcript', '')[:10000]} for s in deck['slides']]
            decks[lid] = json.dumps({'title': deck['title'], 'pages': pages}, ensure_ascii=False)
            lecture_sources[lid] = {'pages': len(pages), 'context_chars': len(decks[lid]),
                                   'context_hash': digest(decks[lid])}
        cell['context'] = decks[lid]
    candidates = [copy.deepcopy(c) for c in original['candidates'] if c['system'] == 'slidemate']
    ids = {c['candidate_id'] for c in candidates}
    mappings = [copy.deepcopy(m) for m in original['mappings'] if m['candidate_id'] in ids]
    exclusions = []
    for m in registry:
        c = by_id[m['candidate_id']]
        if m['content_hash'] != c['content_hash']:
            raise ValueError('Mapping content mismatch')
        if not m['structurally_eligible_and_goal_matched']:
            exclusions.append(copy.deepcopy(m))
            continue
        candidates.append(copy.deepcopy(c))
        mappings.append({k: m[k] for k in ('candidate_id', 'concept_id', 'goal_id', 'mapper', 'reviewer')}
                        | {'eligible': True, 'reasons': []})
    projection = []
    for c in candidates:
        original_hash = c['content_hash']
        c['content'] = project(c['content'])
        c['content_hash'] = digest(c['content'])
        c['provenance']['source_original_content_hash'] = original_hash
        projection.append({'candidate_id': c['candidate_id'], 'original_content_hash': original_hash,
                           'display_content_hash': c['content_hash']})
    protocol = {k: copy.deepcopy(original['protocol'][k]) for k in
                ('version', 'retention_cap', 'selection_seed', 'retry_attempts', 'prompt_hash')}
    protocol.update(systems=['slidemate', 'autoslides_prompt', 'notebooklm'],
                    judges={'primary': 'glm-flash', 'secondary': 'gpt-5.6'},
                    display_policy='question-reference-options-stimulus-v1',
                    context_policy='all-pages-text-10000-notes-5000-transcript-10000-v1')
    bundle = freeze(inventory, candidates, mappings, protocol)
    validate_bundle(bundle)
    for pair in bundle['pairs']:
        for order in ('ab', 'ba'):
            _, payload = _expected(bundle, pair, 'secondary', order)
            _validate_payload(payload)
    coverage = []
    for system in ('autoslides_prompt', 'notebooklm'):
        for lid in sorted(decks):
            source_rows = [m for m in registry if m['system'] == system and m['lecture_id'] == lid]
            pairs = [p for p in bundle['pairs'] if p['opponent'] == system and p['lecture_id'] == lid]
            coverage.append({'system': system, 'lecture_id': lid, 'acquired': len(source_rows),
                             'eligible_before_cap': sum(m['structurally_eligible_and_goal_matched'] for m in source_rows),
                             'pairs': len(pairs), 'matched_goals': len({p['goal_id'] for p in pairs}),
                             'target_goals': 6})
    declaration = {'created_at_utc': datetime.now(timezone.utc).isoformat(),
                   'scope': 'new external-baseline evaluation; do not pool with historical short-context evaluation',
                   'source_manifest_hash': original['manifest_hash'], 'manifest_hash': bundle['manifest_hash'],
                   'original_inputs_modified': False, 'question_answer_text_changed': False,
                   'display_policy': protocol['display_policy'], 'context_policy': protocol['context_policy'],
                   'qualified_human_mapping_review': False, 'retention_cap': 2,
                   'source_input_sha256': {k: hashlib.sha256(v).hexdigest() for k, v in raw.items()},
                   'lecture_sources': lecture_sources, 'coverage': coverage,
                   'planned_pairs': len(bundle['pairs']), 'planned_orders_per_judge': 2 * len(bundle['pairs']),
                   'limitations': ['historical generation source provenance unverified',
                                   'agent mapping, not independent expert review',
                                   'generation opportunity differs for external products',
                                   'aliases do not verify backend identity', 'text-only evidence'],
                   'research_calls_made': False}
    output.mkdir(parents=True, mode=0o700)
    for name, value in [('bundle.json', bundle), ('protocol-declaration.json', declaration),
                        ('display-projection.json', projection), ('excluded-candidates.json', exclusions),
                        ('source-mapping-registry.json', registry)]:
        (output / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'output': str(output), 'pairs': len(bundle['pairs']), 'coverage': coverage}))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', required=True, type=Path)
    ap.add_argument('--output', required=True, type=Path)
    args = ap.parse_args()
    prepare(args.source, args.output)
