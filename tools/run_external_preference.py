#!/usr/bin/env python3
"""Probe a judge before a bounded, append-only external-baseline execution."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(os.environ.get('SLIDEMATE_EVAL_CODE_ROOT', Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'tools'))
from research_execution import private_environment
from slidemate.experiments.frozen_provider import ProductionJudgeAdapter
from slidemate.experiments.frozen_judging import PROMPT, execute
from slidemate.experiments.frozen_analysis import analyze
from slidemate.experiments.pairing import validate_bundle


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--directory', required=True, type=Path)
    ap.add_argument('--config', required=True, type=Path)
    ap.add_argument('--role', choices=['primary', 'secondary', 'all'], default='all')
    ap.add_argument('--preflight-only', action='store_true')
    ap.add_argument('--accept-secondary-gateway-deviation', action='store_true',
                    help='Explicit exploratory secondary-only run despite reported gateway setting mismatches')
    ap.add_argument('--max-new-orders', type=int, default=4)
    args = ap.parse_args()
    if args.accept_secondary_gateway_deviation and args.role != 'secondary':
        ap.error('gateway deviation is allowed only with --role secondary')
    if args.role == 'all':
        codes = []
        for role in ('primary', 'secondary'):
            command = [sys.executable, '-B', str(Path(__file__).resolve()),
                       '--directory', str(args.directory), '--config', str(args.config),
                       '--role', role, '--max-new-orders', str(args.max_new_orders)]
            if args.preflight_only:
                command.append('--preflight-only')
            codes.append(subprocess.call(command))
        raise SystemExit(0 if all(code == 0 for code in codes) else 2)
    directory = args.directory
    bundle = json.loads((directory / 'bundle.json').read_text())
    validate_bundle(bundle)
    env = private_environment()
    os.environ.update(env)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    probe = directory / ('preflight-' + args.role + '-' + stamp)
    adapter = ProductionJudgeAdapter.from_file(args.config, {args.role: bundle['protocol']['judges'][args.role]},
                                               Path(str(probe) + '.calls.jsonl'), env=env)
    payload = dict(concept_id='synthetic-addition', goal_id='synthetic-addition-apply',
                   concept='Addition', goal='Compute one plus one', context='One plus one equals two.',
                   a={'kind': 'open', 'question': 'What is one plus one?', 'reference_answer': 'Two'},
                   b={'kind': 'open', 'question': 'What is one plus one?', 'reference_answer': 'Two'})
    prompt = PROMPT.read_text()
    report = {'role': args.role, 'scope': 'synthetic transport/configuration probe; no research pair',
              'created_at_utc': datetime.now(timezone.utc).isoformat(), 'passed': False}
    try:
        result = adapter.call_judge(args.role, bundle['protocol']['judges'][args.role], prompt, payload)
        parsed = json.loads(result.raw_response)
        raw = result.metadata.get('raw_provider_response') or {}
        issues = []
        if parsed.get('preferred') not in ('a', 'b', 'tie') or not isinstance(parsed.get('rationale'), str):
            issues.append('invalid preference schema')
        params = adapter.execution_settings(args.role)['params']
        if 'instructions' in raw and raw['instructions'] != prompt:
            issues.append('returned instructions differ from registered prompt')
        if 'temperature' in raw and raw['temperature'] != params['temperature']:
            issues.append('returned temperature differs from requested')
        for field in ('max_output_tokens', 'max_tokens'):
            if field in raw and raw[field] != params['max_tokens']:
                issues.append('returned output limit differs from requested')
        accepted = bool(args.accept_secondary_gateway_deviation and issues
                        and 'invalid preference schema' not in issues)
        report.update(passed=not issues or accepted, issues=issues,
                      gateway_deviation_accepted=accepted,
                      interpretation='exploratory gateway-mediated judging; requested settings not verified' if accepted else 'standard preflight',
                      response=parsed, metadata=result.metadata,
                      execution_settings=adapter.execution_settings(args.role),
                      backend_identity='returned alias only; immutable backend unverified')
    except Exception as exc:
        report.update(error_type=type(exc).__name__, error=str(exc),
                      provider_metadata=getattr(exc, 'metadata', None))
    Path(str(probe) + '.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({k: v for k, v in report.items() if k not in
                      ('metadata', 'provider_metadata', 'execution_settings', 'response')}), flush=True)
    if not report['passed']:
        raise SystemExit(2)
    if args.preflight_only:
        return
    orders = directory / ('orders-' + args.role + '.jsonl')
    live = ProductionJudgeAdapter.from_file(args.config, {args.role: bundle['protocol']['judges'][args.role]},
                                            Path(str(orders) + '.calls.jsonl'), env=env)
    execute(bundle, bundle['protocol']['judges'], orders, live, selected_judges=[args.role],
            max_new_orders=args.max_new_orders, stop_after_failures=3)
    records = [json.loads(line) for line in orders.read_text().splitlines() if line.strip()]
    analysis = analyze(bundle, records)
    (directory / ('analysis-' + args.role + '-' + stamp + '.json')).write_text(
        json.dumps(analysis, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'role': args.role, 'saved_records': len(records),
                      'valid_pairs': sum(r['preferred'] is not None for r in analysis['labels'][args.role].values())}))
    combined_records = [json.loads(line) for path in directory.glob('orders-*.jsonl')
                        if path.name in ('orders-primary.jsonl', 'orders-secondary.jsonl')
                        for line in path.read_text().splitlines() if line.strip()]
    combined = analyze(bundle, combined_records)
    (directory / ('analysis-combined-' + args.role + '-' + stamp + '.json')).write_text(
        json.dumps(combined, indent=2, ensure_ascii=False) + '\n')
    summary = {'status': 'complete' if all(sum(r['preferred'] is not None for r in
               combined['labels'][role].values()) == len(bundle['pairs']) for role in bundle['protocol']['judges'])
               else 'partial', 'manifest_hash': bundle['manifest_hash'],
               'gateway_deviation_accepted': bool(report.get('gateway_deviation_accepted')),
               'interpretation': report.get('interpretation'),
               'saved_records': len(combined_records), 'reports': combined['reports'],
               'agreement_by_opponent': combined['agreement_by_opponent'],
               'backend_identity': 'requested/returned aliases; immutable backend unverified'}
    (directory / ('execution-status-' + args.role + '-' + stamp + '.json')).write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
