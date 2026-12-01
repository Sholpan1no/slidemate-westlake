"""Command-line boundary for the four evaluation stages."""
import argparse
import subprocess
import sys

from .aggregate import aggregate
from .judge import judge
from .prepare import prepare
from .score import score


def parser():
    result = argparse.ArgumentParser(prog='python -m slidemate.evaluation')
    commands = result.add_subparsers(dest='command', required=True)
    for name in ('prepare', 'judge', 'score', 'aggregate'):
        command = commands.add_parser(name)
        command.add_argument('--config', required=True)
        command.add_argument('--out', required=True)
        if name in ('judge', 'score'):
            command.add_argument('--items', required=True)
        if name == 'judge':
            command.add_argument('--workers', type=int)
            command.add_argument('--limit', type=int)
            command.add_argument('--item-id', dest='item_ids', action='extend', nargs='+')
            command.add_argument('--systems', action='extend', nargs='+')
        elif name == 'score':
            command.add_argument('--lectures', required=True)
            command.add_argument('--forms', required=True)
        elif name == 'aggregate':
            command.add_argument('--scored', required=True)
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == 'prepare':
            prepare(args.config, args.out)
        elif args.command == 'judge':
            judge(args.config, args.items, args.out, workers=args.workers, limit=args.limit,
                  item_ids=args.item_ids, systems=args.systems)
        elif args.command == 'score':
            score(args.config, args.items, args.lectures, args.forms, args.out)
        else:
            aggregate(args.config, args.scored, args.out)
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        # File/JSON/schema/verification errors are user-facing contracts, not tracebacks.
        message = ' '.join(str(exc).splitlines())
        print(f'evaluation: {message}', file=sys.stderr)
        return 2
    return 0
