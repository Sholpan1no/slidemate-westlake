"""Synthetic source fixtures only: no private inputs or provider calls."""
import json

from slidemate.evaluation.ingest import freeze_slots, load_slidemate


def test_slidemate_metadata_never_leaks_to_judge(tmp_path):
    # Written before the adapter: only the explicit public fields may cross this boundary.
    from slidemate.evaluation.judge import render_user_message
    run = tmp_path / 'run'
    run.mkdir()
    secrets = {
        'reference_answer': 'PRIVATE_REFERENCE_817',
        'evidence': [{'page': 1, 'quote': 'PRIVATE_EVIDENCE_817'}],
        'bloom': 'PRIVATE_BLOOM_817',
        'critique': 'PRIVATE_CRITIQUE_817',
        'hints': ['PRIVATE_HINT_817'],
        'rubric': [{'expected': 'PRIVATE_RUBRIC_817'}],
        'anticipated_misconceptions': ['PRIVATE_MISCONCEPTION_817'],
        'math_certificate': 'PRIVATE_CERTIFICATE_817',
    }
    task = {'id': 'PRIVATE_ID_817', 'question': 'Which box holds more?',
            'stimulus': 'Box one holds three beads.',
            'options': [{'id': 'PRIVATE_OPTION_ID_817', 'text': 'Box one', 'correct': True},
                        {'id': 'PRIVATE_OPTION_ID_818', 'text': 'Box two', 'correct': False}],
            'flagged': True, **secrets}
    (run / 'manifest.json').write_text(json.dumps({'status': 'complete'}))
    (run / 'bank.json').write_text(json.dumps({'deck_id': 'lecture', 'revision': 'r1', 'tasks': [task]}))
    rows = load_slidemate([run], {'lecture': {'revision': 'r1'}}, root=tmp_path)
    items, dropped = freeze_slots(rows['lecture'], system='slidemate', lecture_id='lecture', n=1, seed=1, missing_policy='fail')
    rendered = render_user_message(items[0], 'A synthetic lecture about boxes.')
    assert 'PRIVATE_' not in rendered
    assert 'slidemate' not in rendered
    assert 'flagged' not in rendered
    assert 'correct' not in rendered
    assert 'A. Box one' in rendered
    assert 'B. Box two' in rendered
    assert items[0].meta == {'flagged': True}
    assert items[0].options == ['Box one', 'Box two']
    assert dropped == []


def test_prepare_records_all_sources_counts_and_immutable_items(tmp_path):
    import hashlib
    import pytest
    from slidemate.evaluation.prepare import prepare
    from slidemate.evaluation.schema import read_jsonl

    entries, questions = [], []
    for index in range(20):
        lecture_id = f'lecture-{index:02d}'
        deck_path = tmp_path / f'{lecture_id}.json'
        deck_path.write_text(json.dumps({'id': lecture_id, 'revision': 'r1', 'slides': [
            {'page': 1, 'title': '', 'text': 'Only synthetic teaching material about colored beads.'}]}))
        entries.append({'lecture_id': lecture_id, 'deck_path': deck_path.name,
                        'deck_sha256': hashlib.sha256(deck_path.read_bytes()).hexdigest(),
                        'source_filename': f'{lecture_id}.pdf'})
        questions.append({'source_file': f'{lecture_id}.pdf', 'question': 'How many beads?', 'is_duplicate': 'нет'})
    registry = tmp_path / 'registry.json'
    registry.write_text(json.dumps({'lectures': entries}))
    notebook = tmp_path / 'notebook.jsonl'
    notebook.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in questions), encoding='utf-8')
    run = tmp_path / 'run'
    run.mkdir()
    (run / 'manifest.json').write_text(json.dumps({'status': 'complete'}))
    (run / 'bank.json').write_text(json.dumps({'deck_id': 'lecture-00', 'revision': 'r1', 'tasks': [
        {'id': 'synthetic-q', 'question': 'Which bead is blue?', 'flagged': False},
        {'id': 'synthetic-invalid', 'question': 'An unusable question?', 'status': 'invalid'}]}))
    config = {'registry': 'registry.json', 'seed': 1, 'slots_per_lecture': 3,
              'systems': {'notebooklm': {'adapter': 'notebooklm', 'path': 'notebook.jsonl', 'missing_policy': 'exclude'},
                          'slidemate': {'adapter': 'slidemate', 'runs': ['run'], 'missing_policy': 'exclude', 'invalid_policy': 'exclude'}}}
    config_path = tmp_path / 'config.json'
    config_path.write_text(json.dumps(config))
    out = tmp_path / 'prepared'
    manifest = prepare(config_path, out, root=tmp_path)
    original = (out / 'items.jsonl').read_bytes()
    assert len(read_jsonl(out / 'items.jsonl')) == 63
    assert len(read_jsonl(out / 'lectures.jsonl')) == 20
    assert manifest['counts']['notebooklm']['lecture-00'] == {
        'ok': 1, 'failed': 0, 'excluded': 2, 'dropped': 0, 'absent': 0}
    assert manifest['counts']['slidemate']['lecture-00']['excluded'] == 2
    assert manifest['counts']['slidemate']['lecture-00']['failed'] == 0
    assert len(manifest['absent']['slidemate']) == 19
    assert manifest['counts']['slidemate']['lecture-01']['absent'] == 1
    paths = {row['path'] for row in manifest['sources']}
    assert {str(config_path), str(registry), str(notebook), str(run / 'manifest.json'), str(run / 'bank.json')} <= paths
    assert manifest['items_sha256'] == hashlib.sha256(original).hexdigest()
    prepare(config_path, out, root=tmp_path)
    assert (out / 'items.jsonl').read_bytes() == original
    questions[0]['question'] = 'A changed synthetic question?'
    notebook.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in questions), encoding='utf-8')
    with pytest.raises(ValueError, match='refuses to overwrite'):
        prepare(config_path, out, root=tmp_path)
    assert (out / 'items.jsonl').read_bytes() == original
