"""One entry point: research commands (ingest, run, merge, eval, report, dataset, prompts) and the app (serve, demo, test)."""
import argparse
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

from .paths import PROJECT_ROOT, cache_dir, data_dir, results_dir

CONFIG_DIR = PROJECT_ROOT / 'experiments' / 'configs'


def main(argv=None):
    parser = argparse.ArgumentParser(prog='slidemate', description='SlideMate: lecture-grounded practice and its research pipelines')
    commands = parser.add_subparsers(dest='command', required=True)

    ingest = commands.add_parser('ingest', help='Turn PDF/HTML lectures into deck directories (deck.json + page images)')
    ingest.add_argument('sources', nargs='+', type=Path)
    ingest.add_argument('--out', type=Path, required=True, help='Output root; each source becomes <out>/<deck-id>/')
    ingest.add_argument('--deck-id', help='Deck id for a single source (default: file stem)')
    ingest.add_argument('--language', default='en', choices=['en', 'zh'])
    ingest.add_argument('--title')
    ingest.add_argument('--no-render', action='store_true', help='Text only; skip page images (PDF only; HTML decks never render images)')
    ingest.add_argument('--notes', type=Path, help='JSON {page: text} of speaker notes')
    ingest.add_argument('--transcript', type=Path, help='Lecture transcript: JSON {page: text}, or SRT/VTT/timestamped text (needs --slide-times)')
    ingest.add_argument('--slide-times', type=Path, help='Slide change times for aligning a timed transcript: JSON {page: seconds} or CSV page,start')

    run_options = argparse.ArgumentParser(add_help=False)
    run_options.add_argument('--shard', default='0/1', help='index/count for Slurm job arrays')
    run_options.add_argument('--run-id')
    run_options.add_argument('--no-resume', action='store_true')
    run_options.add_argument('--no-cache', action='store_true')
    run_options.add_argument('--provider-base-url')
    run_options.add_argument('--model')
    run_options.add_argument('--judge-base-url')
    run_options.add_argument('--judge-model')
    run_options.add_argument('--wait-for-provider', type=float, default=0.0, help='Seconds to wait for the provider health check (vLLM startup)')
    run_options.add_argument('--dry-run', action='store_true', help='Print the planned units and exit')
    run_options.add_argument('--max-items', type=int)
    run_options.add_argument('--store-text', action='store_true', help='Also store response text in calls.jsonl')
    run_options.add_argument('--smoke', action='store_true', help='Use synthetic fixtures where a pipeline supports them')

    run = commands.add_parser('run', parents=[run_options], help='Run an experiment config (resumable, shardable)')
    run.add_argument('--config', type=Path, required=True)

    merge = commands.add_parser('merge', help='Merge shard files of a run and recompute metrics')
    merge.add_argument('run_dir', type=Path)

    evaluate = commands.add_parser('eval', parents=[run_options], help='Run a named config from experiments/configs (run with the same options)')
    evaluate.add_argument('experiment')
    evaluate.add_argument('--config', type=Path)

    report = commands.add_parser('report', help='Render a run as Markdown, or compare several runs')
    report.add_argument('run_dirs', nargs='+', type=Path)
    report.add_argument('--json', action='store_true')

    dataset = commands.add_parser('dataset', help='Validate or build a consent-gated JSONL dataset')
    dataset.add_argument('operation', choices=['validate', 'build'])
    dataset.add_argument('--input', type=Path, required=True)
    dataset.add_argument('--output', type=Path)

    prompts = commands.add_parser('prompts', help='Print prompt hashes; --verify checks them against the manifest')
    prompts.add_argument('--verify', action='store_true')

    export = commands.add_parser('export-study', help='Export classroom study events from a private SQLite database as JSONL')
    export.add_argument('--db', type=Path, required=True)
    export.add_argument('--out', type=Path, required=True)

    serve = commands.add_parser('serve', help='Serve the classroom app locally')
    serve.add_argument('--web-root', type=Path)
    serve.add_argument('--deck')
    serve.add_argument('--host')
    serve.add_argument('--port', type=int)

    configure = commands.add_parser('configure-provider', help='Set the shared server provider once; key entry is hidden')
    configure.add_argument('--config', type=Path, default=Path.home() / '.config/slidemate/config.json')
    configure.add_argument('--base-url', default='https://hpc-api.westlake.edu.cn/v1')
    configure.add_argument('--model', default='deepseek-flash')
    configure.add_argument('--kind', choices=['openai_compat', 'responses'], default='openai_compat')
    configure.add_argument('--key-env', help='Read the key from this environment variable instead of the hidden prompt')

    demo = commands.add_parser('demo', help='Run an isolated demonstration of the app')
    demo.add_argument('topic', choices=['workspace', 'eigen', 'determinants', 'courses'])
    demo.add_argument('--output', type=Path)
    demo.add_argument('--data-dir', type=Path)
    demo.add_argument('--mock-events', action='store_true')
    demo.add_argument('--port', type=int)
    demo.add_argument('--mock', action='store_true')
    demo.add_argument('--provider-config', type=Path, help='Explicit private server-provider JSON for the workspace')

    test = commands.add_parser('test', help='Run Python and JavaScript checks')
    test.add_argument('--suite', choices=['unit', 'python', 'browser', 'all'], default='unit')

    args = parser.parse_args(argv)
    try:
        return dispatch(args, parser)
    except (ValueError, OSError) as exc:
        parser.exit(2, str(exc) + '\n')


def dispatch(args, parser):
    if args.command == 'configure-provider':
        from .app.provider_setup import configure
        return configure(args)
    if args.command == 'ingest':
        return cmd_ingest(args)
    if args.command == 'run':
        return cmd_run(args, config_path=args.config)
    if args.command == 'eval':
        config_path = args.config or CONFIG_DIR / f'{args.experiment}.json'
        if not config_path.is_file():
            raise ValueError(f'No experiment config at {config_path}')
        return cmd_run(args, config_path=config_path)
    if args.command == 'merge':
        from .experiments.runner import merge
        metrics = merge(args.run_dir)
        print(json.dumps({'run_dir': str(args.run_dir), 'rows': metrics.get('rows'), 'errors': metrics.get('errors')}))
        return 0
    if args.command == 'report':
        from .experiments.report import compare, load_run, render
        if len(args.run_dirs) == 1:
            metrics, manifest = load_run(args.run_dirs[0])
            print(json.dumps(metrics, indent=2, ensure_ascii=False) if args.json else render(metrics, manifest))
        else:
            print(compare(args.run_dirs))
        return 0
    if args.command == 'dataset':
        from .experiments.dataset import load_dataset, write_dataset
        records = load_dataset(args.input)
        if args.operation == 'build':
            if not args.output:
                parser.error('dataset build requires --output')
            write_dataset(records, args.output, data_dir=data_dir())
        print(json.dumps({'valid': True, 'records': len(records), 'operation': args.operation}))
        return 0
    if args.command == 'prompts':
        from .core.prompts import prompt_manifest, verify_manifest
        print(json.dumps(verify_manifest() if args.verify else prompt_manifest(), indent=2))
        return 0
    if args.command == 'export-study':
        from .app.study import export_study
        print(json.dumps(export_study(args.db, args.out)))
        return 0
    if args.command == 'serve':
        for key, value in [('PPT_WEB_ROOT', args.web_root), ('PPT_DECK', args.deck), ('HOST', args.host), ('PORT', args.port)]:
            if value is not None:
                os.environ[key] = str(value)
        from .app.server.app import main as serve_main
        serve_main()
        return 0
    if args.command == 'demo':
        return cmd_demo(args, parser)
    if args.command == 'test':
        from .app.testing import run_tests
        return run_tests(args.suite)
    parser.error('unknown command')


def cmd_ingest(args):
    from .core.ingest.html import parse_deck_html
    from .core.ingest.jsonl import write_deck
    def mapping(path):
        if not path:
            return {}
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        return {int(k): str(v) for k, v in data.items()}
    if args.deck_id and len(args.sources) != 1:
        raise ValueError('--deck-id applies to a single source')
    for source in args.sources:
        deck_id = args.deck_id or source.stem
        target = args.out / deck_id
        if source.suffix.lower() == '.pdf':
            from .core.ingest.pdf import load_pdf
            transcripts = {}
            if args.transcript:
                from .core.ingest.transcript import transcript_mapping
                transcripts = transcript_mapping(args.transcript, args.slide_times)
            deck = load_pdf(source, deck_id=deck_id, output_dir=target, render=not args.no_render, language=args.language,
                            title=args.title, notes=mapping(args.notes), transcripts=transcripts)
        elif source.suffix.lower() in ('.html', '.htm'):
            if args.notes or args.transcript or args.slide_times:
                raise ValueError('--notes, --transcript and --slide-times apply to PDF sources only')
            deck = parse_deck_html(source.read_text(encoding='utf-8'), deck_id=deck_id, title=args.title or deck_id, language=args.language)
            write_deck(deck, target)
        else:
            raise ValueError(f'Unsupported source {source}; give a PDF or HTML deck')
        print(json.dumps({'deck': deck.id, 'pages': len(deck.slides), 'revision': deck.revision, 'dir': str(target)}))
    return 0


def cmd_run(args, *, config_path):
    from .experiments.config import ExperimentConfig
    from .experiments.runner import Run
    from .llm.factory import build_provider
    config = ExperimentConfig.from_file(config_path, env=os.environ)
    provider_spec = dict(config.provider)
    if args.provider_base_url:
        provider_spec['base_url'] = args.provider_base_url
    if args.model:
        provider_spec['model'] = args.model
    judge_spec = dict(config.judge_provider) if config.judge_provider else None
    if judge_spec and args.judge_base_url:
        judge_spec['base_url'] = args.judge_base_url
    if judge_spec and args.judge_model:
        judge_spec['model'] = args.judge_model
    provider = build_provider(provider_spec, env=os.environ)
    judge_provider = build_provider(judge_spec, env=os.environ) if judge_spec else None
    second_judge = build_provider(config.second_judge_provider, env=os.environ) if config.second_judge_provider else None
    student = build_provider(config.student_provider, env=os.environ) if config.student_provider else None
    if args.wait_for_provider and not args.dry_run:
        for name, candidate in (('provider', provider), ('judge', judge_provider), ('second judge', second_judge), ('student', student)):
            if candidate is not None and not candidate.health(timeout_s=args.wait_for_provider):
                raise ValueError(f'The {name} provider did not become healthy within {args.wait_for_provider:.0f}s')
    index, count = (int(x) for x in args.shard.split('/'))
    if args.no_cache:
        config = config.with_overrides(cache={'enabled': False})
    if args.max_items:
        config = config.with_overrides(limits={'max_items': args.max_items})
    run = Run(config, env=os.environ, root=PROJECT_ROOT, results_root=results_dir(), cache_root=cache_dir(), run_id=args.run_id,
              shard=(index, count), resume=not args.no_resume, provider=provider, judge_provider=judge_provider,
              second_judge_provider=second_judge, student_provider=student, store_text=args.store_text, smoke=args.smoke)
    if args.dry_run:
        for unit in run.execute(dry_run=True):
            print(json.dumps(unit, ensure_ascii=False))
        return 0
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format='%(asctime)s %(levelname)s %(message)s')
    run.execute()
    print(json.dumps({'run_dir': str(run.run_dir), 'run_id': run.run_id, 'shard': run.shard, **run.counts}))
    return 0 if run.status == 'complete' and run.counts['failed'] == 0 and run.counts['done'] + run.counts['skipped'] > 0 else 1


def cmd_demo(args, parser):
    if args.topic == 'workspace':
        if args.output or args.mock:
            parser.error('workspace uses --data-dir and --mock-events')
        from .app.demos.workspace import main as workspace_main
        options = ['--port', str(args.port if args.port is not None else 8784)]
        if args.data_dir:
            options += ['--data-dir', str(args.data_dir)]
        if args.mock_events:
            options.append('--mock-events')
        if args.provider_config:
            options += ['--provider-config', str(args.provider_config)]
        workspace_main(options)
        return 0
    if not args.output:
        parser.error('this demo requires --output (an empty directory)')
    if args.data_dir or args.mock_events or args.provider_config:
        parser.error('--data-dir/--mock-events/--provider-config apply only to workspace')
    name = 'eigen' if args.topic in ('eigen', 'courses') else 'learning'
    command = [sys.executable, '-m', 'slidemate.app.demos.' + name, '--output', str(args.output), '--port', str(args.port if args.port is not None else 8782)]
    if args.topic == 'courses':
        command.append('--dashboard')
    if args.mock and name == 'learning':
        command.append('--mock')
    return subprocess.call(command, env=child_environment())


def child_environment():
    env = os.environ.copy()
    env['PYTHONPATH'] = str(PROJECT_ROOT / 'src') + os.pathsep + env.get('PYTHONPATH', '')
    return env
