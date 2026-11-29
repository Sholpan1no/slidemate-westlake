#!/usr/bin/env python3
"""Execute one frozen lecture with an explicit question budget; dry run unless --execute."""
import argparse
from dataclasses import replace
import json
import os
import shutil
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from pilot_slidemate_ten_v3 import InputRecorder, code_hashes, save, sha
from slidemate.core.ingest import read_deck, write_deck
from slidemate.core.agents import curator
from slidemate.core.pipelines.budgeted import author_budgeted
from slidemate.core.policy import AuthoringPolicy
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import to_dict
from slidemate.llm.base import GenerationParams
from slidemate.llm.factory import build_provider
from slidemate.llm.recorder import RecordingProvider


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--corpus', type=Path, required=True, help='Frozen corpus manifest.json')
    ap.add_argument('--config', type=Path, default=ROOT/'experiments/configs/beijing_normal_uni_104_slidemate.json')
    ap.add_argument('--output', type=Path)
    ap.add_argument('--execute', action='store_true')
    ap.add_argument('--catalog-response', type=Path, help='Frozen Curator JSON response; validated against this lecture before any calls')
    ap.add_argument('--lecture', action='append', help='Explicit development subset; never reported as full20')
    args = ap.parse_args()
    corpus = json.loads(args.corpus.read_text())
    config = json.loads(args.config.read_text())
    if corpus['status'] != 'prepared' or len(corpus['lectures']) != 1:
        ap.error('Expected prepared single-lecture corpus')
    selected = set(args.lecture or [])
    rows = [r for r in corpus['lectures'] if not selected or r['lecture_id'] in selected]
    if selected and selected != {r['lecture_id'] for r in rows}:
        ap.error('Unknown lecture subset')
    budget = config['budget']
    if type(budget) is not int or budget < 2:
        ap.error('Budget must be an integer of at least two')
    policy = AuthoringPolicy(**config['policy'])
    params = GenerationParams(**config['params'])
    prompts = DEFAULT_PROMPTS.with_overrides(config['prompt_files']).verify(('curator','questioner','critic','critic_solve'))
    if not policy.use_images or not policy.require_explicit_context or not policy.require_task_plan or config['provider'].get('text_only'):
        ap.error('Requires complete visual input, explicit context and source-supported task plans')
    catalog_data = json.loads(args.catalog_response.read_text()) if args.catalog_response else None
    decks = {}
    for row in rows:
        path = Path(row['deck_path'])
        if sha(path.read_bytes()) != row['deck_sha256']:
            ap.error(f"Prepared deck changed: {row['lecture_id']}")
        deck = read_deck(path)
        if deck.id != row['lecture_id']:
            ap.error('Lecture identity differs from prepared corpus manifest')
        if len(deck.slides) > policy.max_images or len(deck.slides) != row['pages']:
            ap.error('Page count or image cap mismatch')
        for slide in deck.slides:
            if slide.image is None or sha(slide.image.payload()) != slide.image.sha256:
                ap.error(f"Missing/changed page image: {deck.id}:{slide.page}")
        # Builds locally, checking the same text budget used in live Curator calls.
        curator.build_request(deck, policy, prompts=prompts, params=params)
        if catalog_data is not None:
            curator.parse(catalog_data, deck, policy)
        decks[deck.id] = deck
    plan = {'status':'offline_preflight_passed', 'system':'slidemate', 'lectures':len(rows),
            'slots_per_lecture':budget, 'planned_slots':len(rows)*budget, 'subset':bool(selected),
            'corpus_manifest_sha256':sha(args.corpus.read_bytes()), 'config_sha256':sha(args.config.read_bytes()),
            'prompt_hashes':prompts.hashes(('curator','questioner','critic','critic_solve')), 'code_hashes':code_hashes(),
            'runner_sha256':sha(Path(__file__).read_bytes()),
            'catalog_response_sha256':sha(args.catalog_response.read_bytes()) if args.catalog_response else None, 'policy':to_dict(policy), 'params':params.to_dict(),
            'independent_quality_review':'pending', 'baseline_comparison':'not executed',
            'input_scope':'all physical page images and extracted text'}
    if not args.execute:
        print(json.dumps(plan));return
    if not args.output or args.output.exists():
        ap.error('--execute requires a fresh --output directory')
    if not os.environ.get(config['provider']['api_key_env']):
        ap.error('Missing configured API key')
    args.output.mkdir(parents=True)
    save(args.output/'corpus-manifest.json', corpus)
    save(args.output/'config.json', config)
    (args.output/'prompts').mkdir()
    for role in ('curator','questioner','critic','critic_solve'):
        (args.output/'prompts'/prompts.file(role)).write_text(prompts.text(role))
    plan['status']='running';plan['outcomes']=[{'lecture_id':r['lecture_id'],'status':'pending','planned_slots':budget} for r in rows]
    save(args.output/'manifest.json',plan)
    for index,row in enumerate(rows):
        out=args.output/row['lecture_id'];out.mkdir()
        plan['outcomes'][index]['status']='running';save(args.output/'manifest.json',plan)
        try:
            shutil.copytree(Path(row['deck_path']).parent, out/'inputs')
            if sha((out/'inputs/deck.json').read_bytes()) != row['deck_sha256']:
                raise ValueError('Input changed during snapshot')
            deck=read_deck(out/'inputs')
            if any(sha(s.image.payload()) != s.image.sha256 for s in deck.slides):
                raise ValueError('Image changed during snapshot')
            provider=InputRecorder(RecordingProvider(build_provider(config['provider'],env=os.environ),out/'calls.private.jsonl',
                                                    run_id=f'{args.output.name}/{deck.id}',store_text=True),out/'requests.private.jsonl')
            catalog=curator.parse(catalog_data,deck,policy) if catalog_data is not None else None
            result=author_budgeted(deck,provider,policy,budget=budget,prompts=prompts,params=params,catalog=catalog,
                on_catalog=lambda c:save(out/'catalog.json',to_dict(c)),
                on_allocation=lambda a:save(out/'allocation.json',a),
                on_progress=lambda i,s:(save(out/'items.partial.json',to_dict(i)),save(out/'stages.partial.json',s)))
            if len(result.outcome.items)!=budget:
                raise ValueError('Expected exactly the planned slot outcomes')
            save(out/'items.json',to_dict(result.outcome.items));save(out/'stages.json',result.outcome.stages)
            counts={s:sum(i.status==s for i in result.outcome.items) for s in ('ok','flagged','invalid','error')}
            result_row={'lecture_id':deck.id,'status':'complete','counts':counts,'planned_slots':budget}
        except Exception as exc:
            result_row={'lecture_id':row['lecture_id'],'status':'failed','planned_slots':budget,'error':f'{type(exc).__name__}: {exc}'}
        save(out/'manifest.json',result_row);plan['outcomes'][index]=result_row;save(args.output/'manifest.json',plan)
        print(json.dumps(result_row),flush=True)
    plan['status']='complete_with_failures' if any(r['status']=='failed' for r in plan['outcomes']) else 'complete'
    save(args.output/'manifest.json',plan)
    print(json.dumps({'output':str(args.output),'status':plan['status'],'planned_slots':plan['planned_slots']}))


if __name__=='__main__':main()
