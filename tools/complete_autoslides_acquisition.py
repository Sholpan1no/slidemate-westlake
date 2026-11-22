#!/usr/bin/env python3
"""Run remaining baseline stages once per lecture, preserving every failed attempt."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-root', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--hpc-address', required=True)
    p.add_argument('--lecture', action='append', required=True)
    p.add_argument('--existing-extraction', type=Path)
    p.add_argument('--extraction', action='append', default=[], metavar='LECTURE=PATH',
                   help='Reuse completed exact-source extraction for a named lecture')
    args = p.parse_args()
    reused = {}
    for value in args.extraction:
        lecture, separator, path = value.partition('=')
        if not separator or lecture not in args.lecture or lecture in reused or not path:
            p.error('Each --extraction must name a unique selected lecture and path')
        reused[lecture] = Path(path).resolve()
    from research_provenance import published_source
    code = published_source(ROOT)
    if args.output.exists():
        raise SystemExit('Use a new acquisition directory')
    args.output.mkdir(parents=True, mode=0o700)
    source = args.source_root.resolve()
    upstream = source/'results/chapter73-private-vpn-session-20261116/autoslides-upstream-v1'
    weights = source/'results/agent-autoslides-setup-20261121/model-download-verification.json'
    assets = weights.with_name('extra-runtime-assets.json')
    config = source/'data/research/goal_conditioned_generation.local.json'
    states = []
    def save():
        (args.output/'coordinator.json').write_text(json.dumps({'code_provenance':code,'lectures':states},indent=2)+'\n')
    def run(script, argv, log, live=False):
        command = [sys.executable]
        if live:
            command += [str(ROOT/'tools/campus_python.py'),'--hpc-address',args.hpc_address]
        command += [str(ROOT/'tools'/script),*map(str,argv)]
        env = dict(os.environ, TORCH_DEVICE='mps', OMP_NUM_THREADS='4')
        with log.open('w') as stream:
            return subprocess.call(command,cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT)
    for index, lecture in enumerate(args.lecture):
        package = source/'data/lectures'/lecture
        directory = args.output/lecture; directory.mkdir()
        state = {'lecture_id':lecture,'status':'extracting'}; states.append(state);save()
        extraction = reused.get(lecture) or (args.existing_extraction.resolve() if index==0 and args.existing_extraction else directory/'extraction')
        if not extraction.exists():
            result = run('extract_autoslides_sources.py', ['--upstream-package',upstream,'--lecture-package',package,
                '--model-verification',weights,'--auxiliary-verification',assets,'--output',extraction,
                '--recognition-batch-size','1'], directory/'extraction-launch.log')
            if result:
                state.update(status='extraction_failed',exit_code=result);save();continue
        if json.loads((extraction/'extraction-manifest.json').read_text())['status']!='extracted_pending_upstream_slide_generation':
            state.update(status='extraction_not_finalized');save();continue
        state.update(status='native_generation');save()
        native = directory/'native'
        run_id = 'complete-'+lecture.replace('_','-')
        result = run('run_autoslides_from_extraction.py', ['--upstream-package',upstream,'--lecture-package',package,
            '--extraction',extraction,'--model-verification',weights,'--generation-config',config,
            '--output',native,'--run-id',run_id,'--execute'], directory/'native-launch.log',live=True)
        if result:
            state.update(status='native_failed',exit_code=result);save();continue
        state.update(status='question_generation');save()
        result = run('author_autoslides_questions.py', ['--native-run',native/'manual-runs'/run_id,
            '--upstream-package',upstream,'--lecture-package',package,'--config',config,
            '--output',directory/'questions','--run-id',run_id+'-questions','--count','12'],
            directory/'questions-launch.log',live=True)
        state.update(status='questions_generated_pending_mapping' if result==0 else 'questions_failed',exit_code=result);save()
    print(json.dumps(states))
    return int(any(x['status']!='questions_generated_pending_mapping' for x in states))


if __name__ == '__main__':
    raise SystemExit(main())
