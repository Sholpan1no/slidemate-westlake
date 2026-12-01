"""Offline CLI integration using generated fixtures and the existing MockProvider."""
import hashlib
import json

from slidemate.evaluation import corpus, rubric
from slidemate.evaluation.cli import main, parser
from slidemate.evaluation.schema import read_jsonl, write_json, write_jsonl

TEXT = 'Synthetic blue beads occupy one box while red beads occupy another box.'


def checksum_file(directory, paths):
    (directory / 'SHA256SUMS.txt').write_text(''.join(
        f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n' for path in paths),
        encoding='utf-8')


def test_two_lecture_two_system_three_item_pipeline(tmp_path, monkeypatch):
    # The production requirement stays at 20; only this synthetic test changes the boundary.
    monkeypatch.setattr(corpus, 'REGISTRY_SIZE', 2)
    entries, plain_index, bloom_rows = [], [], []
    plain_dir, bloom_dir = tmp_path / 'plain', tmp_path / 'bloom'
    plain_dir.mkdir()
    bloom_dir.mkdir()
    plain_files = []
    for index in range(2):
        lecture_id = f'synthetic-{index}'
        deck = tmp_path / f'{lecture_id}.json'
        write_json(deck, {'id': lecture_id, 'revision': 'synthetic-revision', 'slides': [
            {'page': 1, 'title': 'Beads', 'text': TEXT}]})
        entries.append({'lecture_id': lecture_id, 'deck_path': str(deck),
                        'deck_sha256': hashlib.sha256(deck.read_bytes()).hexdigest(),
                        'source_filename': f'{lecture_id}.pdf'})
        rows = []
        for slot in range(3):
            question = f'Explain how to sort synthetic bead collection {slot} into boxes.'
            rows.append({'lecture_id': lecture_id, 'revision': 'synthetic-revision',
                         'status': 'ok', 'item_status': 'ok', 'item_id': f'q-{slot}',
                         'task': {'question': question, 'reference_answer': 'PRIVATE_SYNTHETIC_ANSWER'}})
            bloom_rows.append({'lecture_id': lecture_id, 'item_id': f'q-{slot}',
                               'question': question, 'generation_reasoning': 'PRIVATE_SYNTHETIC_REASONING'})
        path = plain_dir / f'{lecture_id}.jsonl'
        write_jsonl(path, rows)
        plain_files.append(path)
        plain_index.append({'lecture_id': lecture_id, 'question_file': path.name})
    index_path = plain_dir / 'index.json'
    write_json(index_path, {'lectures': plain_index})
    checksum_file(plain_dir, [index_path, *plain_files])
    bloom_path = bloom_dir / 'questions_all_20x104.jsonl'
    write_jsonl(bloom_path, bloom_rows)
    checksum_file(bloom_dir, [bloom_path])
    registry = tmp_path / 'registry.json'
    write_json(registry, {'lectures': entries})
    form = {check: {'answer': 'yes', 'reason': ''} for check in rubric.FORM_KEYS[:-1]}
    form['G1']['quotes'] = [TEXT]
    form['G2']['quotes'] = []
    form['DIA3']['reason'] = 'Confusing bead color with box position.'
    form['BLOOM'] = {'level': 'apply', 'operation': 'Apply a sorting rule.'}
    config = tmp_path / 'config.json'
    write_json(config, {'registry': str(registry), 'seed': 1, 'slots_per_lecture': 3,
        'systems': {
            'plain_llm': {'adapter': 'plain_llm', 'path': str(plain_dir), 'missing_policy': 'fail'},
            'bloom_cot': {'adapter': 'bloom_cot', 'path': str(bloom_dir), 'missing_policy': 'fail'}},
        'target': 'slidemate', 'baselines': ['plain_llm', 'bloom_cot'],
        'judge': {'provider': {'kind': 'mock', 'model': 'glm-synthetic',
                              'script': {'eval_judge': json.dumps(form)}},
                  'max_tokens': 2000, 'json_mode': True, 'workers': 2}})
    prepared, run = tmp_path / 'prepared', tmp_path / 'run'
    assert main(['prepare', '--config', str(config), '--out', str(prepared)]) == 0
    judge_args = ['judge', '--config', str(config), '--items', str(prepared / 'items.jsonl'),
                  '--out', str(run), '--systems', 'plain_llm', 'bloom_cot']
    assert main(judge_args) == 0
    assert main(['score', '--config', str(config), '--items', str(prepared / 'items.jsonl'),
                 '--lectures', str(prepared / 'lectures.jsonl'), '--forms', str(run / 'forms.jsonl'),
                 '--out', str(run)]) == 0
    assert main(['aggregate', '--config', str(config), '--scored', str(run / 'scored.jsonl'),
                 '--out', str(run)]) == 0
    for name in ('items.jsonl', 'lectures.jsonl', 'manifest.prepare.json'):
        assert (prepared / name).is_file()
    for name in ('forms.jsonl', 'calls.jsonl', 'manifest.judge.json', 'scored.jsonl',
                 'manifest.score.json', 'lecture_table.jsonl', 'lecture_table.csv',
                 'system_table.jsonl', 'system_table.csv', 'comparisons.json', 'wtl.json', 'summary.md'):
        assert (run / name).is_file()
    assert len(read_jsonl(prepared / 'items.jsonl')) == 12
    assert len(read_jsonl(run / 'calls.jsonl')) == 12
    assert all(row['composite'] == 8 and row['supported'] for row in read_jsonl(run / 'scored.jsonl'))
    systems = read_jsonl(run / 'system_table.jsonl')
    assert len(systems) == 2
    assert all(row['complete'] and row['n_lectures_present'] == row['n_lectures_scored'] == 2 for row in systems)
    assert json.loads((run / 'comparisons.json').read_text()) == []
    before = (run / 'calls.jsonl').read_bytes()
    assert main(judge_args) == 0
    assert (run / 'calls.jsonl').read_bytes() == before


def test_cli_contract_error_has_no_traceback(tmp_path, capsys):
    assert main(['prepare', '--config', str(tmp_path / 'missing.json'), '--out', str(tmp_path)]) == 2
    error = capsys.readouterr().err
    assert error.startswith('evaluation: ')
    assert len(error.splitlines()) == 1
    assert 'Traceback' not in error


def test_repeatable_item_id_and_system_filters():
    args = parser().parse_args(['judge', '--config', 'config', '--items', 'items', '--out', 'run',
                               '--item-id', 'a', 'b', '--item-id', 'c',
                               '--systems', 'plain_llm', 'notebooklm', 'bloom_cot'])
    assert args.item_ids == ['a', 'b', 'c']
    assert args.systems == ['plain_llm', 'notebooklm', 'bloom_cot']
