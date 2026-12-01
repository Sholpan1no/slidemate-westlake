"""Synthetic, offline contracts for the evaluation judge (MockProvider only)."""
from dataclasses import replace
import json
from pathlib import Path

import pytest

from slidemate.evaluation import judge as judge_module, rubric
from slidemate.evaluation.schema import Item, read_jsonl, write_jsonl
from slidemate.llm.base import GenerationParams, ProviderError
from slidemate.llm.mock import MockProvider


LECTURE = '[p.1]\nA synthetic system stores information using stable symbols.'
PARAMS = GenerationParams(temperature=0, top_p=1, seed=1, max_tokens=2000, json_mode=True)


def item(slot=0, system='plain_llm', state='ok'):
    return Item(f'{system}:synthetic:{slot:03d}', system, 'synthetic', slot, state,
                f'Explain synthetic symbols in case {slot}.', '', [], {}, {})


def valid_form():
    form = {key: {'answer': 'yes', 'reason': ''} for key in rubric.FORM_KEYS[:-1]}
    form['G1']['quotes'] = ['A synthetic system stores information using stable symbols.']
    form['G2']['quotes'] = []
    form['DIA3']['reason'] = 'Confusing symbol identity with its stored meaning.'
    form['BLOOM'] = {'level': 'apply', 'operation': 'Use the synthetic symbol rule.'}
    return form


def valid_text():
    return json.dumps(valid_form())


def test_one_valid_call_and_exact_request():
    provider = MockProvider({'eval_judge': valid_text()})
    result = judge_module.judge_item(item(), LECTURE, provider, PARAMS)
    assert result.status == 'ok'
    assert result.attempts == len(provider.calls) == 1
    assert result.raw == [valid_text()]
    assert result.form == valid_form()
    assert result.errors == []
    assert result.error_kind is None
    request = provider.calls[0]
    assert request.system == rubric.prompt_text()
    assert request.params == PARAMS
    assert request.tag == 'eval_judge'
    assert len(request.messages) == 1
    assert request.messages[0].role == 'user'
    assert result.request_sha == request.fingerprint()
    assert result.ts.endswith('+00:00')


def test_repair_has_exact_original_context():
    provider = MockProvider({'eval_judge': 'not json', 'eval_judge_repair': valid_text()})
    result = judge_module.judge_item(item(), LECTURE, provider, PARAMS)
    assert result.status == 'ok'
    assert result.attempts == len(provider.calls) == 2
    first, repair = provider.calls
    assert repair.messages[0] == first.messages[0]
    assert repair.messages[1].role == 'assistant'
    assert repair.messages[1].text == 'not json'
    assert repair.messages[2].role == 'user'
    assert repair.messages[2].text == ('Your previous reply was not valid: '
                                      + '; '.join(result.errors)
                                      + '. Return only the complete corrected JSON object.')
    assert repair.system == first.system
    assert repair.params == first.params
    assert result.request_sha == first.fingerprint()


def test_invalid_twice_fails_and_stops():
    provider = MockProvider({'*': 'broken'})
    result = judge_module.judge_item(item(), LECTURE, provider, PARAMS)
    assert result.status == 'judge_failed'
    assert result.error_kind == 'invalid_form'
    assert result.form is None
    assert result.attempts == len(provider.calls) == 2
    assert result.raw == ['broken', 'broken']
    assert len(result.errors) == 2


@pytest.mark.parametrize('kind,expected', [('truncated', 'truncated'), ('timeout', 'transport')])
def test_provider_failure_never_repairs(kind, expected):
    def fail(request):
        raise ProviderError('synthetic failure', kind=kind)
    provider = MockProvider({'*': fail})
    result = judge_module.judge_item(item(), LECTURE, provider, PARAMS)
    assert result.status == 'judge_failed'
    assert result.error_kind == expected
    assert result.attempts == len(provider.calls) == 1
    assert result.raw == []
    assert result.model is None
    assert result.usage is None


def test_transport_failure_during_repair_is_classified():
    def fail(request):
        raise ProviderError('synthetic timeout', kind='timeout')
    provider = MockProvider({'eval_judge': 'broken', 'eval_judge_repair': fail})
    result = judge_module.judge_item(item(), LECTURE, provider, PARAMS)
    assert result.status == 'judge_failed'
    assert result.error_kind == 'transport'
    assert result.attempts == 2
    assert result.raw == ['broken']
    assert len(result.errors) == 2


@pytest.mark.parametrize('render', [lambda text: '  ' + text + '\n',
                                  lambda text: 'preface\n```json\n' + text + '\n```\nafter',
                                  lambda text: 'preface ' + text + ' after'])
def test_parse_surrounding_text_and_code_fences(render):
    assert judge_module.parse_response(render(valid_text())) == valid_form()


def test_normalization_and_ignored_fields_are_not_repairs():
    value = valid_form()
    value['G1']['answer'] = ' Yes '
    value['BLOOM']['level'] = 'ANALYSE'
    value['ignored_score'] = -999
    value['COR1']['unused'] = 'ignored'
    value['G2']['quotes'] = 123
    provider = MockProvider({'eval_judge': json.dumps(value)})
    result = judge_module.judge_item(item(), LECTURE, provider, PARAMS)
    assert result.status == 'ok'
    assert len(provider.calls) == 1
    assert result.form['G1']['answer'] == 'yes'
    assert result.form['BLOOM']['level'] == 'analyze'
    assert result.form['G2']['quotes'] == []
    assert tuple(result.form) == rubric.FORM_KEYS
    assert 'ignored_score' not in result.form
    assert 'unused' not in result.form['COR1']
    assert len(result.errors) == 2


def test_all_validation_errors_collected():
    value = valid_form()
    del value['CLA1']
    value['COR1'] = {'answer': 'no', 'reason': ''}
    del value['DIA3']['reason']
    value['G1']['quotes'] = []
    value['G2'] = {'answer': 'no', 'reason': 'Conflicts.', 'quotes': ['  ']}
    value['ANS1']['answer'] = True
    value['BLOOM'] = {'level': 'unknown', 'operation': 123}
    normalized, errors = judge_module.validate_form(value)
    assert normalized is None
    assert len(errors) == 8
    for field in ('CLA1', 'COR1.reason', 'DIA3.reason', 'G1.quotes', 'G2.quotes',
                  'ANS1.answer', 'BLOOM.level', 'BLOOM.operation'):
        assert any(field in error for error in errors)


@pytest.mark.parametrize('key,answer', [('COR1', 'no'), ('DIA3', 'yes'), ('G1', 'no')])
def test_required_reason_may_not_be_empty_or_missing(key, answer):
    for reason in ('', '   ', None):
        value = valid_form()
        value[key]['answer'] = answer
        value[key]['reason'] = reason
        assert judge_module.validate_form(value)[0] is None


@pytest.mark.parametrize('quotes', [None, [], [''], ['a', 'b', 'c', 'd'], [1]])
def test_g1_yes_requires_quotes(quotes):
    value = valid_form()
    value['G1']['quotes'] = quotes
    assert judge_module.validate_form(value)[0] is None


def test_quotes_are_not_verified_by_judge():
    value = valid_form()
    value['G1']['quotes'] = ['This text deliberately does not occur in the synthetic lecture.']
    provider = MockProvider({'eval_judge': json.dumps(value)})
    assert judge_module.judge_item(item(), LECTURE, provider, PARAMS).status == 'ok'


def test_render_only_student_visible_fields():
    candidate = replace(item(), stimulus='Synthetic stimulus.', options=['First option', 'Second option'],
                        source={'secret': 'SOURCE_SECRET'}, meta={'answer': 'ANSWER_SECRET'})
    text = judge_module.render_user_message(candidate, LECTURE)
    assert text == (f'<lecture>\n{LECTURE}\n</lecture>\n\n<question>\n{candidate.question}'
                    '\n<stimulus>\nSynthetic stimulus.\n</stimulus>'
                    '\n<options>\nA. First option\nB. Second option\n</options>\n</question>')
    for secret in ('SOURCE_SECRET', 'ANSWER_SECRET', candidate.item_id, candidate.system):
        assert secret not in text
    plain = judge_module.render_user_message(item(), LECTURE)
    assert '<stimulus>' not in plain
    assert '<options>' not in plain
    with pytest.raises(ValueError, match='text strings only'):
        judge_module.render_user_message(replace(item(), options=[{'text': 'x', 'correct': True}]), LECTURE)


@pytest.fixture
def run_setup(tmp_path, monkeypatch):
    from slidemate.evaluation import corpus
    monkeypatch.setattr(corpus, 'load_lecture_texts', lambda *args, **kwargs: {'synthetic': LECTURE})
    monkeypatch.setattr(judge_module, 'git_metadata', lambda root: {'git_commit': 'synthetic', 'git_dirty': False})
    config = {'seed': 1, 'systems': {'plain_llm': {}, 'bloom_cot': {}},
              'judge': {'provider': {'kind': 'mock', 'model': 'glm-synthetic'},
                        'max_tokens': 2000, 'json_mode': True, 'workers': 2,
                        'cache_dir': str(tmp_path / 'must-not-exist')}}
    config_path = tmp_path / 'config.json'
    config_path.write_text(json.dumps(config), encoding='utf-8')
    items_path = tmp_path / 'items.jsonl'
    write_jsonl(items_path, [item(0), item(1)])
    write_jsonl(tmp_path / 'lectures.jsonl', [{'lecture_id': 'synthetic'}])
    provider = MockProvider({'eval_judge': valid_text()}, model='glm-synthetic')
    monkeypatch.setattr(judge_module, 'build_provider', lambda spec, env: provider)
    return config_path, items_path, tmp_path / 'run', provider


def run_judge(setup, **kwargs):
    config_path, items_path, out, provider = setup
    return judge_module.judge(config_path, items_path, out, root=config_path.parent, **kwargs)


def test_resume_uses_forms_only_and_retries_failures_fresh(run_setup):
    config, items, out, provider = run_setup
    provider.script = {'eval_judge': [valid_text(), 'bad'], 'eval_judge_repair': 'bad'}
    first = run_judge(run_setup, workers=1)
    first_bytes = (out / 'forms.jsonl').read_bytes()
    assert first['counts'] == {'done': 2, 'ok': 1, 'judge_failed': 1}
    assert len(provider.calls) == 3
    provider.script = {'eval_judge': valid_text()}
    second = run_judge(run_setup, workers=1)
    assert second['counts'] == {'done': 2, 'ok': 2, 'judge_failed': 0}
    assert len(provider.calls) == 4
    assert (out / 'forms.jsonl').read_bytes().startswith(first_bytes)
    assert len(read_jsonl(out / 'forms.jsonl')) == 3
    run_judge(run_setup, workers=1)
    assert len(provider.calls) == 4
    assert not (config.parent / 'must-not-exist').exists()
    assert len(read_jsonl(out / 'calls.jsonl')) == 4
    assert second['returned_models'] == ['glm-synthetic']


@pytest.mark.parametrize('changed', ['prompt', 'rubric', 'config', 'items', 'lectures'])
def test_version_lock_rejects_each_input_hash(run_setup, monkeypatch, changed):
    config, items, out, provider = run_setup
    run_judge(run_setup)
    if changed in ('prompt', 'rubric'):
        monkeypatch.setattr(rubric, changed + '_sha256', lambda: 'changed')
    else:
        path = {'config': config, 'items': items, 'lectures': items.with_name('lectures.jsonl')}[changed]
        path.write_bytes(path.read_bytes() + b'\n')
    with pytest.raises(ValueError, match='version lock mismatch'):
        run_judge(run_setup)
    assert len(provider.calls) == 2


@pytest.mark.parametrize('model', ['deepseek-v3', 'vendor/DeepSeek-r1', 'GEMINI-model', 'GLM_MODEL_ID_TO_CONFIRM'])
def test_model_guard_refuses_before_any_call(run_setup, model):
    config, items, out, provider = run_setup
    value = json.loads(config.read_text())
    value['judge']['provider']['model'] = model
    config.write_text(json.dumps(value), encoding='utf-8')
    with pytest.raises(ValueError):
        run_judge(run_setup)
    assert provider.calls == []
    assert not out.exists()


def test_threads_preserve_item_context_and_ignore_non_ok_slots(run_setup, capsys):
    config, items, out, provider = run_setup
    rows = [item(slot) for slot in range(51)] + [item(51, state='failed'), item(52, state='excluded')]
    write_jsonl(items, rows)
    result = run_judge(run_setup, workers=8)
    assert result['counts'] == {'done': 51, 'ok': 51, 'judge_failed': 0}
    calls = read_jsonl(out / 'calls.jsonl')
    assert {row['item_id'] for row in calls} == {row.item_id for row in rows[:51]}
    assert len(calls) == 51
    assert capsys.readouterr().out == 'done=50 ok=50 judge_failed=0\n'
    assert len(read_jsonl(out / 'forms.jsonl')) == 51


def test_limit_and_explicit_filters(run_setup):
    config, items, out, provider = run_setup
    rows = [item(0), item(1), item(0, system='bloom_cot'), item(1, system='bloom_cot')]
    write_jsonl(items, rows)
    run_judge(run_setup, systems=['bloom_cot'], item_ids=[rows[2].item_id, rows[3].item_id], limit=1)
    records = read_jsonl(out / 'forms.jsonl')
    assert [row['item_id'] for row in records] == [rows[2].item_id]
    assert len(provider.calls) == 1


def test_zero_limit_still_creates_output_files(run_setup):
    config, items, out, provider = run_setup
    result = run_judge(run_setup, limit=0)
    assert result['counts'] == {'done': 0, 'ok': 0, 'judge_failed': 0}
    for filename in ('forms.jsonl', 'calls.jsonl', 'manifest.judge.json'):
        assert (out / filename).exists()
    assert provider.calls == []
