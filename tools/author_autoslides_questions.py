#!/usr/bin/env python3
"""Apply the existing Auto-Slides + prompt adapter to completed native final TEX.

No instructor goal is sent to this external baseline. Goal mapping is a separate
review step; generated frame numbers are not original lecture evidence pages.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from slidemate.core.prompts import verify_manifest
from slidemate.core.types import to_dict
from slidemate.experiments.baselines import autoslides_prompt
from slidemate.experiments.config import ExperimentConfig
from slidemate.experiments.pairing import digest
from slidemate.llm.factory import build_provider
from slidemate.llm.recorder import RecordingProvider


def file_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--native-run',type=Path,required=True)
    ap.add_argument('--upstream-package',type=Path,required=True)
    ap.add_argument('--lecture-package',type=Path,required=True)
    ap.add_argument('--config',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--run-id',required=True)
    ap.add_argument('--count',type=int,default=12)
    args = ap.parse_args()
    if args.count<1 or args.count>60:
        raise SystemExit('Declare a question count between 1 and 60')
    out = args.output.resolve()
    if out.exists():
        raise SystemExit('Output exists; preserve it and use a new run ID')
    from research_provenance import published_source
    provenance = published_source(ROOT)
    native = json.loads((args.native_run/'run-manifest.json').read_text())
    lecture = json.loads((args.lecture_package/'source-manifest.json').read_text())
    expected_commit = json.loads((args.upstream_package/'config.json').read_text())['upstream_commit']
    if native['status']!='completed' or native['source_commit']!=expected_commit or native['input_pdf_sha256']!=lecture['sha256']:
        raise SystemExit('Completed native acquisition for the exact lecture is required')
    tex = list((args.native_run/'working-source/output/tex').glob('*/output.tex'))
    if len(tex)!=1 or file_sha(tex[0])!=native['output_tex_sha256']:
        raise SystemExit('Final TEX identity mismatch')
    from autoslides_tex_bridge import extract_frames
    frames = extract_frames(tex[0].read_text())
    if not frames or any(len(r['text'])>10000 or len(r['title'])>200 for r in frames):
        raise SystemExit('Frames would be empty or truncated by the existing adapter')
    config = ExperimentConfig.from_file(args.config,env=os.environ)
    provider = build_provider(config.provider,env=os.environ)
    hashes = verify_manifest(['baseline-plain.v1.txt'])
    out.mkdir(parents=True,mode=0o700)
    (out/'archive').mkdir()
    encoded = ''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in frames)
    archive = out/'archive/autoslides.jsonl';archive.write_text(encoded)
    manifest = {'status':'running','run_id':args.run_id,'system':'autoslides_prompt',
                'lecture_id':args.lecture_package.name,'revision':lecture['sha256'],'language':lecture['language'],
                'requested_questions':args.count,'goal_treatment':'mapping_only','instructor_goals_sent':False,
                'generation_params':config.generation_params().to_dict(),'json_schema_retries':1,
                'prompt_hashes':hashes,'provider':provider.describe(),
                'native_manifest_sha256':file_sha(args.native_run/'run-manifest.json'),
                'bridge_helper_sha256':file_sha(Path(__file__).with_name('autoslides_tex_bridge.py')),
                'bridge_policy':'literal balanced Beamer environments and shorthand frames; no TEX execution or macro expansion',
                'source_commit':native['source_commit'],'final_tex_sha256':native['output_tex_sha256'],
                'archive_sha256':file_sha(archive),'helper_sha256':file_sha(Path(__file__)),
                'visual_context':'text and image references from final generated frames; no image bytes',
                'started_at_utc':datetime.now(timezone.utc).isoformat(),'cost_usd':None,
                'code_provenance':provenance}
    def save():
        (out/'authoring-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    save()
    (out/'candidates.jsonl').touch()
    provider = RecordingProvider(provider,out/'provider-records.private.jsonl',run_id=args.run_id,store_text=True)
    adapter_lecture = SimpleNamespace(deck=SimpleNamespace(language=lecture['language']),archived=lambda name:frames if name=='autoslides' else [])
    stages=[]
    try:
        tasks=autoslides_prompt(adapter_lecture,provider,count=args.count,params=config.generation_params(),stages=stages,retries=1)
        rows=[]
        unit=f"autoslides_prompt|{args.lecture_package.name}|{args.run_id}"
        for task in tasks:
            content=to_dict(task);cid=f"autoslides_prompt|{args.lecture_package.name}|{task.id}"
            rows.append({'candidate_id':cid,'item_id':task.id,'system':'autoslides_prompt','run_id':args.run_id,
                         'generation_id':unit,'lecture_id':args.lecture_package.name,'revision':lecture['sha256'],
                         'language':lecture['language'],'replicate':'rep1','content':content,'content_hash':digest(content),
                         'provenance':{'acquisition':'external','acquisition_id':unit,'archive_hash':manifest['archive_sha256'],
                                       'source_hash':lecture['sha256'],'provider':manifest['provider'],'goal_treatment':'mapping_only',
                                       'native_source_commit':native['source_commit'],'native_manifest_sha256':manifest['native_manifest_sha256'],
                                       'final_tex_sha256':native['output_tex_sha256'],'input_hash':digest(frames),'prompt_hashes':hashes}})
        (out/'candidates.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
        manifest.update(status='generated_pending_goal_mapping',returned=len(rows))
    except Exception as exc:
        manifest.update(status='failed',error_type=type(exc).__name__)
    finally:
        manifest['stages']=stages
        manifest['finished_at_utc']=datetime.now(timezone.utc).isoformat()
        save()
    print(json.dumps({k:manifest.get(k) for k in ('status','lecture_id','requested_questions','returned')}))
    return 0 if manifest['status']=='generated_pending_goal_mapping' else 1


if __name__ == '__main__':
    raise SystemExit(main())
