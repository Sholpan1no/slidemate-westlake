#!/usr/bin/env python3
"""Small live transport/schema pilot; not a Table 1 quality evaluation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

from slidemate.core.ingest import read_deck
from slidemate.core.types import to_dict
from slidemate.experiments.baselines import generate_baseline
from slidemate.llm.base import GenerationParams
from slidemate.llm.factory import build_provider
from slidemate.llm.recorder import RecordingProvider
from pilot_slidemate_ten_v3 import InputRecorder


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    config_path = Path('experiments/configs/westlake_smoke_one_lecture.json')
    config = json.loads(config_path.read_text())
    corpus = json.loads(Path('artifacts/beijing_normal_uni_source_slidemate/manifest.json').read_text())
    row = corpus['lectures'][0]
    deck_path = Path(row['deck_path'])
    assert hashlib.sha256(deck_path.read_bytes()).hexdigest() == row['deck_sha256']
    lecture = SimpleNamespace(deck=read_deck(deck_path))
    provider = InputRecorder(RecordingProvider(build_provider(config['provider'], env=os.environ),
        args.output/'calls.private.jsonl', run_id=args.output.name, store_text=True),
        args.output/'requests.private.jsonl')
    report = {'scope': 'one lecture, two questions per live baseline; transport/schema only',
              'input_scope': 'all extracted slide text (existing baseline implementation)',
              'config_sha256': hashlib.sha256(config_path.read_bytes()).hexdigest(),
              'deck_sha256': row['deck_sha256'], 'systems': {}}
    (args.output/'config.json').write_text(json.dumps(config, indent=2))
    for name in ('plain_llm', 'bloom_cot'):
        stages = []
        try:
            tasks = generate_baseline(name, lecture, provider, count=2,
                params=GenerationParams(**config['params']), retries=2, stages=stages)
            assert len(tasks) == 2 and all(t.question and t.reference_answer for t in tasks)
            (args.output/f'{name}.json').write_text(json.dumps(to_dict(tasks), ensure_ascii=False, indent=2))
            report['systems'][name] = {'status': 'schema_pass', 'count': len(tasks), 'stages': stages,
                                     'independent_quality_review': 'pending'}
        except Exception as exc:
            report['systems'][name] = {'status': 'failed', 'error': f'{type(exc).__name__}: {exc}', 'stages': stages}
        (args.output/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(name, report['systems'][name]['status'], flush=True)
    archived = Path('results/notebooklm-beijing-questions-104.jsonl')
    rows = [json.loads(line) for line in archived.read_text().splitlines() if line.strip()]
    report['systems']['notebooklm'] = {'status': 'archive_only', 'count': len(rows),
        'with_answers': sum(bool(r.get('reference_answer') or r.get('explanation')) for r in rows),
        'source': str(archived), 'sha256': hashlib.sha256(archived.read_bytes()).hexdigest(),
        'limitation': 'No new NotebookLM generation; missing answers cannot be invented.'}
    (args.output/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    return int(any(v['status'] == 'failed' for v in report['systems'].values()))


if __name__ == '__main__':
    raise SystemExit(main())
