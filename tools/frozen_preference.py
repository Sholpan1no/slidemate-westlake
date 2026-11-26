#!/usr/bin/env python3
"""Paper-only frozen preference runner: freeze, execute, reconstruct (no legacy fallback)."""
import argparse
import importlib
import json
import os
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
    parser.add_argument('--max-new-orders', type=int, help='Bound this invocation; resume keeps saved records and frozen attempt limits')
    parser.add_argument('--stop-after-failures', type=int, default=3, help='Stop after consecutive failed calls; unattempted orders remain missing (default: 3)')
    execution = parser.add_mutually_exclusive_group()
    execution.add_argument('--adapter', help='Explicit module:function provider adapter; never loaded for analysis')
    execution.add_argument('--config', type=Path, help='Existing experiment JSON with explicit judge provider specs; judge makes real API calls')
    parser.add_argument('--judges', help='JSON mapping judge identities to model identities')
    parser.add_argument('--judge', choices=['primary', 'secondary'], action='append',
                        help='Run only this frozen judge role (repeatable); default: all frozen roles')
    args = parser.parse_args()
    data = json.loads(args.input.read_text())
    if args.action == 'freeze':
        result = freeze(data['inventory'], data['candidates'], data['mappings'], data['protocol'])
    elif args.action == 'judge':
        validate_bundle(data)
        if args.config:
            from slidemate.experiments.frozen_provider import ProductionJudgeAdapter
            judges = data['protocol']['judges']
            if args.judges and json.loads(args.judges) != judges:
                parser.error('--judges differs from the frozen model mapping')
            selected = args.judge or list(judges)
            if len(set(selected)) != len(selected) or set(selected) - set(judges):
                parser.error('--judge must select distinct roles present in the frozen bundle')
            try:
                adapter = ProductionJudgeAdapter.from_file(
                    args.config, {role: judges[role] for role in selected},
                    Path(str(args.output) + '.calls.jsonl'),
                    env=os.environ,
                )
                execute(data, judges, args.output, adapter, selected_judges=selected, max_new_orders=args.max_new_orders, stop_after_failures=args.stop_after_failures)
            except (ValueError, OSError) as exc:
                parser.error(str(exc))
        else:
            if not args.adapter or not args.judges:
                parser.error('judge requires --config or --adapter with --judges')
            module, function = args.adapter.split(':')
            execute(data, json.loads(args.judges), args.output,
                    getattr(importlib.import_module(module), function), selected_judges=args.judge, max_new_orders=args.max_new_orders, stop_after_failures=args.stop_after_failures)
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
