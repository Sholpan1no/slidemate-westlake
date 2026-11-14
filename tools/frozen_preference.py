#!/usr/bin/env python3
"""Paper-only frozen preference runner: freeze, execute, reconstruct (no legacy fallback)."""
import argparse
import importlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from slidemate.experiments.pairing import freeze, validate_bundle
from slidemate.experiments.frozen_judging import execute


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['freeze', 'judge', 'analyze', 'human'])
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--records', type=Path)
    parser.add_argument('--assignments', type=Path)
    parser.add_argument('--labels', type=Path)
    parser.add_argument('--adapter', help='Explicit module:function provider adapter; never loaded for analysis')
    parser.add_argument('--judges', help='JSON mapping judge identities to model identities')
    args = parser.parse_args()
    data = json.loads(args.input.read_text())
    if args.action == 'freeze':
        result = freeze(data['inventory'], data['candidates'], data['mappings'], data['protocol'])
    elif args.action == 'judge':
        validate_bundle(data)
        if not args.adapter or not args.judges:
            parser.error('judge requires --adapter and --judges; formal runs require reviewed protocol/resource cap')
        module, function = args.adapter.split(':')
        execute(data, json.loads(args.judges), args.output, getattr(importlib.import_module(module), function))
        return
    else:
        from slidemate.experiments.frozen_analysis import analyze
        if not args.records:
            parser.error('analyze requires --records')
        records = [json.loads(line) for line in args.records.read_text().splitlines() if line.strip()]
        result = analyze(data, records)
        if args.action == 'human':
            if not args.assignments or not args.labels:
                parser.error('human requires --assignments and --labels')
            from slidemate.experiments.frozen_analysis import human_agreement
            result = human_agreement(data, json.loads(args.assignments.read_text()), json.loads(args.labels.read_text()), result)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
