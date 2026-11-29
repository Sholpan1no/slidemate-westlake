"""Offline contracts only: no real documents, providers or evaluation results."""
from dataclasses import replace
import json
from pathlib import Path

import pytest

from slidemate.core.policy import AuthoringPolicy
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import ImageRef
from slidemate.llm.base import GenerationParams, ProviderError
from tests.core.test_budgeted import scenario
from tests.core.support import ScriptedProvider, request_data
from tools.run_authoring_pilot import execute, load_config, main, source_snapshot, validate_deck
from slidemate.core.agents import questioner, critic
from slidemate.core.types import Concept

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / 'experiments/configs/slidemate_pilot_ready_v1.json'
FULL = ROOT / 'experiments/configs/slidemate_single_lecture_ready_v1.json'


def test_launch_configs_only_differ_in_purpose_and_budget():
    pilot, *rest = load_config(PILOT)
    full, *_ = load_config(FULL)
    assert pilot['budget'] == 12 and full['budget'] == 104
    assert {k: v for k, v in pilot.items() if k not in ('purpose', 'budget')} == {
        k: v for k, v in full.items() if k not in ('purpose', 'budget')}
    assert pilot['params']['seed'] == 1


def test_config_only_preflight_is_offline_and_immutable(tmp_path):
    out = tmp_path / 'preflight'
    args = ['--config', str(PILOT), '--output', str(out)]
    assert main(args) == 0
    manifest_bytes = (out / 'manifest.json').read_bytes()
    assert json.loads(manifest_bytes)['status'] == 'config_validated_source_pending'
    assert not (out / 'calls.jsonl').exists()
    assert (out / 'source/tools/run_authoring_pilot.py').is_file()
    with pytest.raises(SystemExit):
        main(args)
    assert (out / 'manifest.json').read_bytes() == manifest_bytes


def test_pilot_cannot_run_on_test_split(tmp_path):
    with pytest.raises(SystemExit):
        main(['--config', str(PILOT), '--output', str(tmp_path / 'out'),
              '--deck', str(tmp_path / 'never-read'), '--split', 'test', '--execute'])
    assert not (tmp_path / 'out').exists()


def test_missing_images_fail_before_any_call():
    _, policy, params, prompts = load_config(PILOT)
    deck, _ = scenario(2)
    with pytest.raises(ValueError, match='Missing or changed'):
        validate_deck(deck, policy, prompts, params)


def test_snapshot_excludes_sibling_gold_and_preserves_image_payload(tmp_path):
    deck, _ = scenario(2)
    image = ImageRef.from_bytes(b'unit-test-image', 'image/png')
    deck = replace(deck, slides=tuple(replace(s, image=image) for s in deck.slides))
    (tmp_path / 'instructor.json').write_text('HELD_OUT_GOLD_NEVER_COPY')
    frozen = source_snapshot(deck, tmp_path / 'inputs')
    assert frozen.id == deck.id
    assert [s.image.payload() for s in frozen.slides] == [image.payload()] * 2
    assert not (tmp_path / 'inputs/instructor.json').exists()
    assert 'HELD_OUT_GOLD_NEVER_COPY' not in (tmp_path / 'inputs/deck.json').read_text()


def test_budgeted_pipeline_outputs_and_failure_denominator(tmp_path, monkeypatch):
    deck, provider = scenario(2)
    provider.script.update({
        'slot_plan': lambda req: json.dumps({'supported': True, 'operation': 'Apply rule',
            'demand': 'Distinct operation ' + json.loads(req.messages[0].text)['slot']['slot_id'],
            'source_pages': json.loads(req.messages[0].text)['slot']['source_context_pages'][:1],
            'rationale': 'Source supported.'}),
        'slot_plan_review': json.dumps({'passed': True, 'certain': True, 'reason': 'Distinct and supported', 'overlap_id': None, 'application_evidence': {'procedure': 'Source rule', 'new_case': 'New input', 'required_work': 'Compute result', 'answer_present_in_source': False, 'only_retrieval_or_reordering': False}}),
            'independent_duplicate': json.dumps({'passed': True, 'certain': True, 'plan_adherent': True, 'kind_adherent': True, 'reason': 'Distinct operation', 'overlap_id': None, 'explanation_evidence': {'relationship': 'Supported relation', 'required_reasoning': 'Interpret relation', 'only_definition_or_listing': False}, 'application_evidence': {'procedure': 'Source rule', 'new_case': 'Stated new input', 'required_work': 'Compute result', 'answer_present_in_source': False, 'only_retrieval_or_reordering': False}}),
        'independent_source': json.dumps({'passed': True, 'certain': True, 'reason': 'Supported', 'claims_checked': 1}),
        'independent_premise': json.dumps({'passed': True, 'certain': True, 'reason': 'Solved',
                                                'diagnosis_evidence': {'false_proposition': 'False claim', 'source_contradiction': 'Source fact', 'correction': 'True claim', 'objectively_false': True}, 'solution': 'Apply the stated rule', 'boundary_cases_checked': ['Boundary input checked']}),
    })
    out = tmp_path / 'success'; out.mkdir()
    config = {'budget': 4}
    result = execute(config, AuthoringPolicy(), GenerationParams(seed=1), DEFAULT_PROMPTS,
                     deck, out, provider=provider)
    assert result['status'] == 'complete' and result['counts'] == {'ok': 4}
    assert len(json.loads((out / 'items.json').read_text())) == 4
    assert len(json.loads((out / 'bank.json').read_text())['tasks']) == 4
    assert (out / 'requests.jsonl').exists() and (out / 'allocation.json').exists()
    allocation = json.loads((out / 'allocation.json').read_text())
    assert len(allocation['slots']) == 4 and all(slot['plan']['supported'] for slot in allocation['slots'])
    drafts = [request_data(r) for r in provider.calls if r.tag == 'questioner']
    audits = [request_data(r) for r in provider.calls if r.tag == 'independent_duplicate']
    assert len(drafts) == len(audits) == 4
    assert all(d['fixed_slot_plan']['demand'] for d in drafts)
    assert [len(d['accepted_tasks']) for d in drafts] == [0, 1, 2, 3]
    assert [len(a['accepted_tasks']) for a in audits] == [0, 1, 2, 3]
    assert [len(a['accepted_plans']) for a in audits] == [0, 1, 2, 3]
    assert result['cost_usd'] is None

    reserve = tmp_path / 'reserve'; reserve.mkdir()
    reserved = execute({'budget': 4, 'accepted_target': 3}, AuthoringPolicy(), GenerationParams(seed=1),
                       DEFAULT_PROMPTS, deck, reserve, provider=provider)
    assert reserved['status'] == 'complete'
    candidates = json.loads((reserve / 'candidate_bank.json').read_text())['tasks']
    selected = json.loads((reserve / 'bank.json').read_text())['tasks']
    assert len(candidates) == 4 and selected == candidates[:3]
    assert len(json.loads((reserve / 'items.json').read_text())) == 4
    assert json.loads((reserve / 'selection.json').read_text())['selected_ids'] == [t['id'] for t in selected]

    # v8 protocol: stop generation at the target; no selection file, nothing over target.
    until = tmp_path / 'until'; until.mkdir()
    stopped = execute({'budget': 4, 'accepted_target': 3, 'stopping': 'until_target', 'dedup': 'verbatim'},
                      AuthoringPolicy(), GenerationParams(seed=1), DEFAULT_PROMPTS, deck, until, provider=provider)
    assert stopped['status'] == 'complete' and stopped['counts'] == {'ok': 3} and stopped['failure'] is None
    assert len(json.loads((until / 'bank.json').read_text())['tasks']) == 3
    assert len(json.loads((until / 'items.json').read_text())) == 3
    assert not (until / 'selection.json').exists() and not (until / 'candidate_bank.json').exists()
    v10 = tmp_path / 'v10'; v10.mkdir()
    flagged = execute({'budget': 4, 'accepted_target': 3, 'stopping': 'until_target', 'dedup': 'verbatim',
                       'coverage_pass': True, 'exact_plan_text_check': False},
                      AuthoringPolicy(), GenerationParams(seed=1), DEFAULT_PROMPTS, deck, v10, provider=provider)
    assert flagged['status'] == 'complete'
    record = json.loads((v10 / 'allocation.json').read_text())['coverage_pass']
    assert record['rule'] == 'coverage-pass-v1' and record['triggered'] is False   # every page already covered
    planned = json.loads((until / 'allocation.planned.json').read_text())
    assert planned['stopping']['slots_drafted'] == 3 and 'plan' not in json.loads((until / 'allocation.json').read_text())['slots'][0]

    from slidemate.core.pipelines.budgeted import author_budgeted
    from slidemate.core.types import Catalog, from_dict
    frozen = json.loads((out / 'allocation.json').read_text())
    catalog = from_dict(Catalog, json.loads((out / 'catalog.json').read_text()))
    plan_calls = provider.counts['slot_plan']
    replay = author_budgeted(deck, provider, AuthoringPolicy(), budget=4,
                             catalog=catalog, frozen_allocation=frozen, independent_validation=True)
    assert replay.allocation == frozen
    assert provider.counts['slot_plan'] == plan_calls

    import tools.run_authoring_pilot as runner
    original_save = runner.save
    def broken_bank(path, value):
        if path.name == 'bank.json':
            raise OSError('injected persistence failure')
        return original_save(path, value)
    failed_persistence = tmp_path / 'failed_persistence'; failed_persistence.mkdir()
    with monkeypatch.context() as patcher:
        patcher.setattr(runner, 'save', broken_bank)
        interrupted = execute(config, AuthoringPolicy(), GenerationParams(seed=1), DEFAULT_PROMPTS,
                              deck, failed_persistence, provider=provider)
    assert interrupted['counts'] == {'ok': 4}
    assert interrupted['status'] == 'complete_with_failures'
    assert interrupted['failure']['type'] == 'OSError'
    assert not (failed_persistence / 'bank.json').exists()

    def fail(request):
        raise ProviderError('Deliberate timeout', kind='timeout')
    out = tmp_path / 'failure'; out.mkdir()
    result = execute(config, AuthoringPolicy(), GenerationParams(seed=1), DEFAULT_PROMPTS,
                     deck, out, provider=ScriptedProvider({'curator': fail}))
    assert result['status'] == 'complete_with_failures'
    assert result['counts'] == {'error': 4}
    assert len(json.loads((out / 'items.json').read_text())) == 4
    assert json.loads((out / 'calls.jsonl').read_text())['error_kind'] == 'timeout'
    assert result['usage']['total_tokens'] is None
    assert result['observed_models'] == []


def test_report_keeps_all_four_slot_statuses(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import tools.run_authoring_pilot as runner
    from slidemate.core.types import Bank
    deck, _ = scenario(2)
    statuses = ('ok', 'flagged', 'invalid', 'error')
    items = tuple({'status': status, 'task': None, 'error': None} for status in statuses)
    outcome = SimpleNamespace(items=items, bank=Bank(deck.id, deck.revision, (), 'policy'), stages=())
    monkeypatch.setattr(runner, 'author_budgeted', lambda *args, **kwargs: SimpleNamespace(outcome=outcome))
    result = execute({'budget': 4}, AuthoringPolicy(), GenerationParams(seed=1), DEFAULT_PROMPTS,
                     deck, tmp_path, provider=ScriptedProvider({}))
    assert result['status'] == 'complete_with_failures'
    assert result['counts'] == dict.fromkeys(statuses, 1)
    assert [row['status'] for row in json.loads((tmp_path / 'items.json').read_text())] == list(statuses)


def test_live_launcher_retains_every_transport_attempt(tmp_path, monkeypatch):
    """Offline transport injection; never evidence of live model success."""
    import io
    from slidemate.llm.factory import build_provider
    from slidemate.llm.base import Request, Message
    from slidemate.llm.audited import AuditedOpenAICompatProvider
    from slidemate.llm.retry import RetryPolicy
    from urllib.error import URLError

    config, *_ = load_config(PILOT)
    ledger = tmp_path / 'transport.jsonl'
    provider = build_provider(config['provider'], env={}, audit_path=ledger, run_id='offline-test')
    assert isinstance(provider, AuditedOpenAICompatProvider)
    provider.retry = RetryPolicy(max_attempts=2, base_s=0)
    partial = '{"concepts":['
    responses = [URLError('offline injected failure'), {'model': 'offline-test-model',
        'choices': [{'finish_reason': 'length', 'message': {'content': partial}}],
        'usage': {'prompt_tokens': 10, 'completion_tokens': 3, 'total_tokens': 13}}]

    def open_response(*args, **kwargs):
        response = responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return io.BytesIO(json.dumps(response).encode())

    provider._opener = open_response
    with pytest.raises(ProviderError, match='truncated'):
        provider.complete(Request('test', (Message('user', 'offline test'),),
                                  params=GenerationParams(seed=1)))
    entries = [json.loads(line) for line in ledger.read_text().splitlines()]
    assert [e['event'] for e in entries] == ['transport_error', 'upstream_response', 'parse_error']
    assert [e['attempt_index'] for e in entries] == [1, 2, 2]
    response = entries[1]['upstream_response']
    assert response['choices'][0]['message']['content'] == partial
    assert response['usage']['total_tokens'] == 13


def test_questions_only_prompt_and_parser_exclude_reference_answer():
    _, policy, params, prompts = load_config(PILOT)
    deck, _ = scenario(2)
    concept = Concept('c1', 'Rule', 'Rule 1.', 1)
    request = questioner.build_request(concept, deck.slides[:1], policy,
        language='en', prompts=prompts, params=params, kinds=('apply',))
    payload = json.loads(request.messages[0].text)
    assert 'language' not in payload
    assert 'reference_answer' not in request.system
    data = {'tasks': [{'kind': 'apply', 'question': 'How does Rule 1 apply to a stated new case?',
                      'bloom': 'apply', 'evidence': [{'page': 1, 'quote': deck.slides[0].text}],
                      'anticipated_misconceptions': []}]}
    task = questioner.parse(data, concept, deck, policy, kinds=('apply',), questions_only=True)[0]
    assert task.reference_answer == '' and task.rubric == ()
    review = critic.build_request(task, concept, deck.slides[:1], language='en',
                                  prompts=prompts, params=params)
    assert 'reference_answer' not in json.loads(review.messages[0].text)['task']
    assert 'language' not in json.loads(review.messages[0].text)
    with pytest.raises(Exception, match='reference answer'):
        questioner.parse({'tasks': [{**data['tasks'][0], 'reference_answer': 'answer'}]},
                         concept, deck, policy, kinds=('apply',), questions_only=True)


def test_diagnose_prompt_documents_objects_and_parser_rejects_wrong_shapes():
    from slidemate.core.errors import ModelOutputError
    _, policy, params, prompts = load_config(PILOT)
    deck, _ = scenario(2)
    concept = Concept('c1', 'Rule', 'Rule 1.', 1)
    request = questioner.build_request(concept, deck.slides[:1], policy,
        language='en', prompts=prompts, params=params, kinds=('diagnose',))
    assert '"anticipated_misconceptions":[{"id":"m1","statement":' in request.system
    assert 'never strings' in request.system
    task = {'kind': 'diagnose', 'question': 'Identify and correct the error in this student statement.',
            'bloom': 'evaluate', 'evidence': [{'page': 1, 'quote': deck.slides[0].text}],
            'anticipated_misconceptions': [{'id': 'm1', 'statement': 'Rule 1 never applies.'}],
            'stimulus': 'A student claims Rule 1 never applies.', 'planted_misconception_id': 'm1'}
    def parse(value):
        return questioner.parse({'tasks': [value]}, concept, deck, policy,
                                kinds=('diagnose',), questions_only=True)
    assert parse(task)[0].anticipated_misconceptions[0].statement == 'Rule 1 never applies.'
    for invalid in (['m1'], [], [{'id': 'other', 'statement': 'Rule 1 never applies.'}]):
        with pytest.raises(ModelOutputError, match='objects'):
            parse({**task, 'anticipated_misconceptions': invalid})


def test_until_target_exhausts_concept_and_reassigns_its_slots(tmp_path):
    from slidemate.core.pipelines.budgeted import author_budgeted
    deck, provider = scenario(3)
    def plan(req):
        slot = json.loads(req.messages[0].text)['slot']
        if slot['concept_id'] == 'c1' and slot['slot_id'] != 'q01':
            return json.dumps({'supported': False, 'rationale': 'No new question remains for c1.'})
        return json.dumps({'supported': True, 'operation': 'Apply rule', 'demand': 'Demand ' + slot['slot_id'],
                           'source_pages': slot['source_context_pages'][:1], 'rationale': 'Supported.'})
    ok_review = {'passed': True, 'certain': True, 'reason': 'Fine', 'overlap_id': None,
                 'application_evidence': {'procedure': 'Rule', 'new_case': 'New', 'required_work': 'Work',
                                          'answer_present_in_source': False, 'only_retrieval_or_reordering': False}}
    provider.script.update({'slot_plan': plan, 'slot_plan_review': json.dumps(ok_review),
        'independent_duplicate': json.dumps({**ok_review, 'plan_adherent': True, 'kind_adherent': True,
            'explanation_evidence': {'relationship': 'R', 'required_reasoning': 'I', 'only_definition_or_listing': False}}),
        'independent_source': json.dumps({'passed': True, 'certain': True, 'reason': 'Supported', 'claims_checked': 1}),
        'independent_premise': json.dumps({'passed': True, 'certain': True, 'reason': 'Solved', 'solution': 'S',
            'boundary_cases_checked': ['b'], 'diagnosis_evidence': {'false_proposition': 'F', 'source_contradiction': 'C',
            'correction': 'T', 'objectively_false': True}})})
    result = author_budgeted(deck, provider, AuthoringPolicy(), budget=9, accepted_target=6,
                             independent_validation=True, dedup='verbatim')
    statuses = [(i.concept_id, i.status) for i in result.outcome.items]
    # q04 (c1 refill) is refused once; c1 is then exhausted and q07 goes elsewhere.
    assert statuses[3] == ('c1', 'flagged')
    assert sum(s == 'ok' for _, s in statuses) == 6 and len(statuses) == 7
    assert result.allocation['exhausted_concepts'] == ['c1']
    assert [r['from'] for r in result.allocation['reassigned_slots']] == ['c1']
    assert all(c != 'c1' for c, _ in statuses[4:])


def test_reassigned_slots_keep_plan_and_task_ids_in_sync():
    # Regression (readiness_v8_math_20261129_181236): q25 was reassigned to c5, and the
    # next c5 slot (q26) still recorded task_id c5-q3 while it produced c5-q4.
    from slidemate.core.pipelines.budgeted import author_budgeted
    deck, provider = scenario(3)
    def plan(req):
        slot = json.loads(req.messages[0].text)['slot']
        if slot['concept_id'] == 'c1' and slot['slot_id'] != 'q01':
            return json.dumps({'supported': False, 'rationale': 'No new question remains for c1.'})
        return json.dumps({'supported': True, 'operation': 'Apply rule', 'demand': 'Demand ' + slot['slot_id'],
                           'source_pages': slot['source_context_pages'][:1], 'rationale': 'Supported.'})
    ok = {'passed': True, 'certain': True, 'reason': 'Fine', 'overlap_id': None,
          'application_evidence': {'procedure': 'Rule', 'new_case': 'New', 'required_work': 'Work',
                                   'answer_present_in_source': False, 'only_retrieval_or_reordering': False}}
    provider.script.update({'slot_plan': plan, 'slot_plan_review': json.dumps(ok),
        'independent_duplicate': json.dumps({**ok, 'plan_adherent': True, 'kind_adherent': True,
            'explanation_evidence': {'relationship': 'R', 'required_reasoning': 'I', 'only_definition_or_listing': False}}),
        'independent_source': json.dumps({'passed': True, 'certain': True, 'reason': 'Supported', 'claims_checked': 1}),
        'independent_premise': json.dumps({'passed': True, 'certain': True, 'reason': 'Solved', 'solution': 'S',
            'boundary_cases_checked': ['b'], 'diagnosis_evidence': {'false_proposition': 'F', 'source_contradiction': 'C',
            'correction': 'T', 'objectively_false': True}})})
    result = author_budgeted(deck, provider, AuthoringPolicy(), budget=12, accepted_target=10,
                             independent_validation=True, dedup='verbatim')
    slots = result.allocation['slots']
    drafted = [i for i in result.outcome.items]
    assert result.allocation['reassigned_slots'], 'scenario must exercise a reassignment'
    # Every drafted slot records exactly the id its task received.
    for slot, item in zip(slots, drafted):
        if item.task is not None:
            assert slot['task_id'] == item.task.id, (slot['slot_id'], slot['task_id'], item.task.id)
    # The case from the pilot: a later slot of the receiving concept had a stale scheduled id.
    assert any('scheduled_task_id' in s for s in slots[:len(drafted)])
    ids = [i.task.id for i in drafted if i.task is not None]
    assert len(ids) == len(set(ids))
