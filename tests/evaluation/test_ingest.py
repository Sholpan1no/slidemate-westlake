import hashlib
import json

import pytest

from slidemate.evaluation.ingest import (
    freeze_slots, load_bloom_cot, load_notebooklm, load_plain_llm,
    load_slidemate, verify_checksums,
)


def candidate(index, **changes):
    return {'question': f'Synthetic question {index}?', 'stimulus': '', 'options': [],
            'ok': True, 'source': {'index': index}, 'meta': {}, **changes}


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')


def write_jsonl(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in values), encoding='utf-8')


def checksums(directory, names):
    (directory / 'SHA256SUMS.txt').write_text(''.join(
        f'{hashlib.sha256((directory / name).read_bytes()).hexdigest()}  {name}\n' for name in names))


def test_trim_is_deterministic_and_preserves_source_order():
    rows = [candidate(index) for index in range(108)]
    args = dict(system='plain_llm', lecture_id='synthetic', n=104, seed=1, missing_policy='fail')
    items, dropped = freeze_slots(rows, **args)
    assert (items, dropped) == freeze_slots(rows, **args)
    expected = sorted(sorted(range(108), key=lambda i: hashlib.sha256(
        f'1:plain_llm:synthetic:{i}'.encode()).hexdigest())[:104])
    assert [item.source['index'] for item in items] == expected
    assert len(dropped) == 4
    assert [item.slot for item in items] == list(range(104))
    assert items[0].item_id == 'plain_llm:synthetic:000'


@pytest.mark.parametrize(('policy', 'expected'), [('fail', 'failed'), ('exclude', 'excluded')])
def test_short_list_and_empty_question(policy, expected):
    items, _ = freeze_slots([candidate(0), candidate(1, question=' \n ')],
                           system='synthetic', lecture_id='lecture', n=3, missing_policy=policy)
    assert [item.state for item in items] == ['ok', 'failed', expected]
    assert items[1].question == items[2].question == ''


def test_checksum_mismatch_aborts_before_payload_parse(tmp_path):
    path = tmp_path / 'questions_all_20x104.jsonl'
    path.write_text('not JSON')
    checksums(tmp_path, [path.name])
    path.write_text('different non-JSON')
    with pytest.raises(ValueError, match='checksum mismatch'):
        load_bloom_cot(tmp_path, {}, root=tmp_path)


def test_plain_verifies_every_checksum_and_checks_revision_and_statuses(tmp_path):
    directory = tmp_path / 'plain'
    question = directory / 'questions' / 'q.jsonl'
    rows = [
        {'revision': 'r1', 'status': 'ok', 'item_status': 'ok', 'item_id': 'q0',
         'task': {'question': 'Public question?', 'options': [{'text': 'public', 'correct': True, 'id': 'secret'}]}},
        {'revision': 'r1', 'status': 'error', 'item_status': 'ok', 'task': {'question': 'Unused?'}},
        {'revision': 'r1', 'status': 'ok', 'item_status': 'error', 'task': {'question': 'Unused?'}},
        {'revision': 'r1', 'task': {'question': 'No status?'}},
    ]
    write_jsonl(question, rows)
    write_json(directory / 'index.json', {'lectures': [{'lecture_id': 'l', 'question_file': 'questions/q.jsonl'}]})
    # A same-named file under the repository root must never take precedence.
    write_jsonl(tmp_path / 'questions' / 'q.jsonl', [{'revision': 'wrong-root'}])
    (directory / 'extra.txt').write_text('original')
    checksums(directory, ['index.json', 'questions/q.jsonl', 'extra.txt'])
    found = load_plain_llm(directory, {'l': {'revision': 'r1'}}, root=tmp_path)['l']
    assert [row['ok'] for row in found] == [True, False, False, True]
    assert found[0]['options'] == ['public']
    assert found[0]['source']['line'] == 1
    assert found[0]['source']['path'] == str(question)
    with pytest.raises(ValueError, match='revision mismatch'):
        load_plain_llm(directory, {'l': {'revision': 'r2'}}, root=tmp_path)
    (directory / 'extra.txt').write_text('changed')
    with pytest.raises(ValueError, match='checksum mismatch'):
        load_plain_llm(directory, {'l': {'revision': 'r1'}}, root=tmp_path)


def test_bloom_drops_generation_metadata_and_uses_only_required_checksum(tmp_path):
    path = tmp_path / 'questions_all_20x104.jsonl'
    write_jsonl(path, [{'lecture_id': 'l', 'item_id': 'q', 'question': 'A synthetic question?',
                       'bloom': 'SYNTHETIC_SECRET_SENTINEL_817', 'generation_reasoning': 'SYNTHETIC_SECRET_SENTINEL_817', 'stimulus': 'SYNTHETIC_SECRET_SENTINEL_817',
                       'options': ['SYNTHETIC_SECRET_SENTINEL_817']},
                      {'lecture_id': 'l', 'item_id': 'bad', 'question': 'Still present?', 'status': 'error'}])
    checksums(tmp_path, [path.name])
    with (tmp_path / 'SHA256SUMS.txt').open('a') as stream:
        stream.write('0' * 64 + '  unrelated_missing_file\n')
    result = load_bloom_cot(tmp_path, {'l': {}}, root=tmp_path)['l']
    assert result[0]['ok']
    assert result[0]['stimulus'] == ''
    assert result[0]['options'] == []
    assert 'SYNTHETIC_SECRET_SENTINEL_817' not in json.dumps(result)
    assert not result[1]['ok']


def test_notebooklm_rejects_unmapped_source_and_missing_lecture(tmp_path):
    path = tmp_path / 'notebook.jsonl'
    lectures = {'l': {'source_filename': 'synthetic.pdf'}}
    write_jsonl(path, [{'source_file': 'unknown.pdf', 'question': '?', 'is_duplicate': 'нет'}])
    with pytest.raises(ValueError, match='unmapped source_file'):
        load_notebooklm(path, lectures)
    write_jsonl(path, [])
    with pytest.raises(ValueError, match='missing lectures'):
        load_notebooklm(path, lectures)


def test_notebooklm_preserves_duplicates_and_public_question_only(tmp_path):
    path = tmp_path / 'notebook.jsonl'
    rows = [{'source_file': 'synthetic.pdf', 'question': 'Same question?', 'is_duplicate': flag,
             'options': ['SYNTHETIC_SECRET_SENTINEL_817'], 'stimulus': 'SYNTHETIC_SECRET_SENTINEL_817', 'reference_answer': 'SYNTHETIC_SECRET_SENTINEL_817'}
            for flag in ['нет', 'да']]
    write_jsonl(path, rows)
    result = load_notebooklm(path, {'l': {'source_filename': 'synthetic.pdf'}})['l']
    assert len(result) == 2
    assert [row['meta'] for row in result] == [{'is_duplicate': False}, {'is_duplicate': True}]
    assert result[0]['source']['sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert 'SYNTHETIC_SECRET_SENTINEL_817' not in json.dumps(result)


def test_slidemate_rejects_incomplete_and_revision_mismatch_and_duplicate_run(tmp_path):
    run = tmp_path / 'run'
    write_json(run / 'manifest.json', {'status': 'incomplete'})
    write_json(run / 'bank.json', {'deck_id': 'l', 'revision': 'r1', 'tasks': []})
    lectures = {'l': {'revision': 'r1'}}
    with pytest.raises(ValueError, match='not complete'):
        load_slidemate([run], lectures)
    write_json(run / 'manifest.json', {'status': 'complete'})
    with pytest.raises(ValueError, match='revision mismatch'):
        load_slidemate([run], {'l': {'revision': 'r2'}})
    with pytest.raises(ValueError, match='duplicate run'):
        load_slidemate([run, run], lectures)
    sources = {}
    assert load_slidemate([run], lectures, sources=sources) == {'l': []}
    assert set(sources) == {str(run / 'manifest.json'), str(run / 'bank.json')}
    assert load_slidemate([], lectures) == {}


@pytest.mark.parametrize(('bank_id', 'canonical'), [
    ('chapter_7_3_eigenvectors', 'list-01-5f80684e5b'),
    ('chemistry_molecular_orbitals', 'tamu-chem362-s20-lec10'),
    ('mit18_05_s22_lec02', 'mit-18-05-s22-lec02'),
    ('mit_21h009_atlantic_revolutions', 'mit-21h-009-s14-lec12'),
])
@pytest.mark.parametrize('status', ['complete', 'complete_with_failures'])
def test_slidemate_explicit_aliases_preserve_revision_and_source_checks(tmp_path, bank_id, canonical, status):
    # IDs exercise the approved mapping; all deck/question content is synthetic.
    run = tmp_path / 'runs' / 'synthetic-run'
    write_json(run / 'manifest.json', {'status': status})
    write_json(run / 'bank.json', {'deck_id': bank_id, 'revision': 'synthetic-revision',
                                  'tasks': [{'id': 'q0', 'question': 'Which synthetic box holds a bead?'}]})
    original = (run / 'bank.json').read_bytes()
    sources = {}
    lectures = {canonical: {'revision': 'synthetic-revision'}}
    found = load_slidemate(['runs/synthetic-run'], lectures, root=tmp_path, sources=sources)
    assert list(found) == [canonical]
    assert found[canonical][0]['ok'] is True
    assert sources == {str(run / name): hashlib.sha256((run / name).read_bytes()).hexdigest()
                       for name in ('manifest.json', 'bank.json')}
    assert (run / 'bank.json').read_bytes() == original
    with pytest.raises(ValueError, match='revision mismatch'):
        load_slidemate(['runs/synthetic-run'], {canonical: {'revision': 'wrong'}}, root=tmp_path)
    with pytest.raises(ValueError, match='unknown deck_id'):
        load_slidemate(['runs/synthetic-run'], {'unrelated': {'revision': 'synthetic-revision'}}, root=tmp_path)


def test_slidemate_alias_and_canonical_runs_cannot_duplicate_one_lecture(tmp_path):
    canonical = 'list-01-5f80684e5b'
    for name, deck_id in [('alias', 'chapter_7_3_eigenvectors'), ('canonical', canonical)]:
        run = tmp_path / 'runs' / name
        write_json(run / 'manifest.json', {'status': 'complete'})
        write_json(run / 'bank.json', {'deck_id': deck_id, 'revision': 'synthetic', 'tasks': []})
    with pytest.raises(ValueError, match='duplicate run'):
        load_slidemate(['runs/alias', 'runs/canonical'], {canonical: {'revision': 'synthetic'}}, root=tmp_path)


def test_slidemate_unknown_alias_is_not_guessed(tmp_path):
    run = tmp_path / 'runs' / 'synthetic-run'
    write_json(run / 'manifest.json', {'status': 'complete'})
    write_json(run / 'bank.json', {'deck_id': 'chapter_7_3_eigenvectors_typo',
                                  'revision': 'synthetic', 'tasks': []})
    with pytest.raises(ValueError, match='unknown deck_id'):
        load_slidemate(['runs/synthetic-run'], {'list-01-5f80684e5b': {'revision': 'synthetic'}}, root=tmp_path)


def test_completed_runs_with_shortfalls_exclude_fifty_one_slots(tmp_path):
    from slidemate.evaluation.score import score_item

    # Synthetic banks reproduce only the approved count pattern, never real questions.
    shortfalls = [1, 9, 17, 13, 3, 8] + [0] * 14
    runs, lectures = [], {}
    for index, missing in enumerate(shortfalls):
        lecture_id = f'synthetic-{index:02d}'
        relative = f'runs/synthetic-run-{index:02d}'
        run = tmp_path / relative
        write_json(run / 'manifest.json', {'status': 'complete_with_failures' if missing else 'complete'})
        write_json(run / 'bank.json', {'deck_id': lecture_id, 'revision': 'synthetic',
            'tasks': [{'id': f'q-{slot}', 'question': f'Which synthetic bead fits box {slot}?'}
                      for slot in range(104 - missing)]})
        lectures[lecture_id] = {'revision': 'synthetic'}
        runs.append(relative)
    candidates = load_slidemate(runs, lectures, root=tmp_path)
    items = []
    for lecture_id, rows in candidates.items():
        slots, dropped = freeze_slots(rows, system='slidemate', lecture_id=lecture_id,
                                      missing_policy='exclude', invalid_policy='exclude')
        assert dropped == []
        items.extend(slots)
    assert len(items) == 2080
    assert sum(item.state == 'ok' for item in items) == 2029
    excluded = [item for item in items if item.state == 'excluded']
    assert len(excluded) == 51
    assert not any(item.state == 'failed' for item in items)
    for item in excluded:
        scored = score_item(item, None)
        assert scored.state == 'excluded'
        assert scored.supported is scored.contradicted is None
        assert scored.scores is scored.composite is scored.apply_plus is None


def test_slidemate_invalid_and_missing_slots_do_not_enter_quality_means(tmp_path):
    from slidemate.evaluation import rubric
    from slidemate.evaluation.aggregate import lecture_table
    from slidemate.evaluation.schema import FormRecord
    from slidemate.evaluation.score import score_item
    from slidemate.evaluation.verify import LectureEvidence

    text = 'Synthetic blue beads occupy a box with enough space for every bead.'
    run = tmp_path / 'runs' / 'synthetic-run'
    write_json(run / 'manifest.json', {'status': 'complete_with_failures'})
    write_json(run / 'bank.json', {'deck_id': 'synthetic', 'revision': 'synthetic', 'tasks': [
        {'id': 'valid', 'question': 'Explain how to sort synthetic beads.'},
        {'id': 'invalid', 'question': 'An unusable synthetic question?', 'status': 'invalid'},
        {'id': 'empty', 'question': '   '},
    ]})
    rows = load_slidemate(['runs/synthetic-run'], {'synthetic': {'revision': 'synthetic'}}, root=tmp_path)
    items, _ = freeze_slots(rows['synthetic'], system='slidemate', lecture_id='synthetic', n=4,
                            missing_policy='exclude', invalid_policy='exclude')
    assert [item.state for item in items] == ['ok', 'excluded', 'excluded', 'excluded']
    assert items[1].source['source_item_id'] == 'invalid'
    assert items[2].source['source_item_id'] == 'empty'
    assert all(item.question == '' for item in items[1:])
    form = {check: {'answer': 'yes', 'reason': ''} for check in rubric.CHECK_IDS}
    form['DIA3']['reason'] = 'Confusing bead color with box position.'
    form.update(G1={'answer': 'yes', 'quotes': [text], 'reason': ''},
                G2={'answer': 'yes', 'quotes': [], 'reason': ''},
                BLOOM={'level': 'apply', 'operation': 'Apply a sorting rule.'})
    record = FormRecord(items[0].item_id, 'ok', form, [], [], None, 1,
                        'mock-glm', 'synthetic', None, 'fixed')
    evidence = LectureEvidence.from_text(text)
    scored = [score_item(item, record if item.state == 'ok' else None, evidence) for item in items]
    summary = lecture_table(scored)[0]
    assert summary['n_slots'] == 4
    assert summary['n_ok'] == summary['n_scored'] == 1
    assert summary['n_excluded'] == 3 and summary['n_failed'] == 0
    assert summary['sup'] == summary['apply_plus'] == 100
    assert summary['con'] == 0
    assert [summary[key] for key in ('corr', 'ans', 'clar', 'diag')] == [2, 2, 2, 2]
