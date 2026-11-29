#!/usr/bin/env python3
"""Validate a Plain LLM run without making model calls."""
import argparse
import json
from collections import Counter
from pathlib import Path


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_dir', type=Path)
    parser.add_argument('--lectures', type=int, required=True)
    parser.add_argument('--questions-per-lecture', type=int, required=True)
    args = parser.parse_args()

    items = rows(args.run_dir / 'items.main.jsonl')
    calls = rows(args.run_dir / 'calls.main.jsonl')
    expected = args.lectures * args.questions_per_lecture
    questions = [r for r in items if r.get('status') == 'ok']
    invalid = [r['item_id'] for r in questions if r.get('task', {}).get('reference_answer')]
    counts = Counter(r['deck_id'] for r in questions)
    errors = [r for r in items if r.get('status') != 'ok']
    report = {
        'items_ok': len(questions), 'items_expected': expected,
        'lectures_ok': len(counts), 'lectures_expected': args.lectures,
        'per_lecture_counts': dict(sorted(counts.items())),
        'error_rows': len(errors), 'calls_ok': sum(c.get('status') == 'ok' for c in calls),
        'calls_error': sum(c.get('status') != 'ok' for c in calls),
        'answers_present': len(invalid),
    }
    report['passed'] = (len(questions) == expected and len(counts) == args.lectures and
                        all(n == args.questions_per_lecture for n in counts.values()) and
                        not errors and not invalid)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
