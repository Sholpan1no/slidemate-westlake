#!/usr/bin/env python3
"""Reconstruct an amended two-judge analysis offline, without rewriting records."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from slidemate.experiments.amended_judge_analysis import analyze_amended_judges


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('primary-bundle','primary-records','secondary-bundle','secondary-records','output'):
        ap.add_argument('--'+name,type=Path,required=True)
    args=ap.parse_args()
    snapshots=args.output.with_name(args.output.stem+'.inputs')
    if args.output.exists() or snapshots.exists():
        raise SystemExit('Preserve prior analysis; choose a new output path')
    inputs={name:getattr(args,name).read_bytes()
            for name in ('primary_bundle','primary_records','secondary_bundle','secondary_records')}
    def rows(data):
        if data and not data.endswith(b'\n'):
            raise ValueError('Order ledger has an unfinished record; wait before taking a snapshot')
        return [json.loads(line) for line in data.decode().split('\n') if line.strip()]
    report=analyze_amended_judges(json.loads(inputs['primary_bundle']),rows(inputs['primary_records']),
                                json.loads(inputs['secondary_bundle']),rows(inputs['secondary_records']))
    report['input_sha256']={name:hashlib.sha256(data).hexdigest() for name,data in inputs.items()}
    report['snapshot_at_utc']=datetime.now(timezone.utc).isoformat()
    snapshots.mkdir(parents=True,mode=0o700)
    for name,data in inputs.items():
        (snapshots/(name+('.jsonl' if name.endswith('records') else '.json'))).write_bytes(data)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'output':str(args.output),'models':report['models'],'coverage':report['coverage']}))


if __name__=='__main__':
    main()
