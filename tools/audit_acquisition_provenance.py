#!/usr/bin/env python3
"""Audit historical provenance without retroactively certifying missing source trees."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-root',type=Path,required=True)
    p.add_argument('--completion-root',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if args.output.exists():raise SystemExit('Preserve previous audits')
    from research_provenance import published_source
    code=published_source(ROOT)
    results=args.source_root/'results'
    runs=[]
    for name in ('five-lectures-fresh-20261120-234606','agent-recovery-live-20261121','agent-schema-repair-five-20261121'):
        source=results/name
        manifest=json.loads((source/'generation-manifest.json').read_text())
        expected=manifest.get('runner_sha256')
        matches=[]
        if expected:
            commits=subprocess.check_output(['git','-C',str(ROOT),'log','--all','--format=%H','--','tools/generate_goal_candidates.py'],text=True).splitlines()
            for commit in commits:
                payload=subprocess.run(['git','-C',str(ROOT),'show',commit+':tools/generate_goal_candidates.py'],capture_output=True)
                if payload.returncode==0 and hashlib.sha256(payload.stdout).hexdigest()==expected:matches.append(commit)
        candidates=[json.loads(x) for x in (source/'candidates.jsonl').read_text().splitlines()]
        runs.append({'run_id':name,'candidate_count':len(candidates),
            'recorded_runner_sha256':expected,'commits_with_matching_runner_file':matches,
            'original_full_source_commit':None,'published_before_execution_verified':False,
            'status':'historical_full_tree_provenance_unverified_retained_by_user_decision',
            'limitation':'A runner-file hash match does not establish the imported source tree or publication time.',
            'artifact_sha256':{f:sha(source/f) for f in ('generation-manifest.json','candidates.jsonl','calls.jsonl')}})
    old_external=[]
    for name in ('agent-autoslides-questions-chapter73-20261121','agent-autoslides-questions-mit18_05_s22_lec02-20261121'):
        directory=results/name
        m=json.loads((directory/'authoring-manifest.json').read_text())
        old_external.append({'run_id':m['run_id'],'lecture_id':m['lecture_id'],'questions':m['returned'],
            'native_upstream_commit':m['source_commit'],'recorded_helper_sha256':m['helper_sha256'],
            'operational_full_source_commit':None,'published_before_execution_verified':False,
            'authoring_manifest_sha256':sha(directory/'authoring-manifest.json'),
            'status':'historical_helper_fingerprint_available_full_tree_unverified'})
    new=[]
    for name in ('extraction-manifest.json','execution-declaration.json','authoring-manifest.json','import-manifest.json','mapping-manifest.json'):
        for path in sorted(args.completion_root.rglob(name)):
            m=json.loads(path.read_text())
            if 'code_provenance' in m:
                new.append({'manifest':str(path.relative_to(args.completion_root)),'manifest_sha256':sha(path),
                    'source_commit':m['code_provenance']['commit'],
                    'published_before_execution_verified':m['code_provenance']['published_head_verified_before_execution'],
                    'status':m.get('status'),'stage':m.get('stage'),
                    'does_not_certify_external_notebooklm_generation':name=='import-manifest.json'})
    report={'status':'audit_complete_with_disclosed_historical_limits',
        'historical_controlled_runs':runs,'historical_autoslides_question_runs':old_external,
        'new_execution_manifests':new,
        'notebooklm_external_product':{'generator_source_commit':None,'backend_identity':None,
            'uploaded_pdf_bytes_verified':None,'interpretation':'Capture/import hashes establish saved evidence; not the external generator code.'},
        'historical_reexecution':False,'user_decision':'Preserve original questions with explicit provenance limitation',
        'audit_code_provenance':code}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'historical_candidates':sum(x['candidate_count'] for x in runs),'historical_full_tree_verified':False,'new_manifests':len(new)}))


if __name__=='__main__':main()
