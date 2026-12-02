import copy
from dataclasses import replace
import io
import json
import tempfile
import unittest
from pathlib import Path
from contextlib import contextmanager
import sqlite3
from types import SimpleNamespace
from unittest.mock import Mock, patch

from slidemate.app.practice.lecture import LecturePractice
from slidemate.app.server import practice as practice_http
from slidemate.app.teaching import TeachingError
from slidemate.core.errors import InputError, PolicyError, ModelOutputError
from slidemate.llm.base import ProviderError, Usage
from .practice_fixture import SOURCE, provider


class Database:
    def __init__(self, path): self.path = path

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path); db.row_factory = sqlite3.Row
        try:
            with db: yield db
        finally: db.close()


class Course:
    changed = False
    hidden = False

    def lecture(self, course, lecture, teacher=None):
        if course != 'algebra' or lecture not in ('first', 'other') or (teacher and teacher != 'teacher') or (self.hidden and not teacher):
            raise TeachingError(404, 'Not found')
        return {}, {'title': lecture, 'slides': [{'title': 'Projection', 'text': SOURCE + (' Updated.' if self.changed else '')}]}

    def notes(self, course, lecture): return {}


class LecturePracticeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.db = Database(str(Path(self.temp.name) / 'state.sqlite3'))
        self.course = Course(); self.service = LecturePractice(self.db, self.course); self.provider = provider()
        self.teacher = {'id': 'teacher', 'is_teacher': True}; self.student = {'id': 'student', 'is_teacher': False}

    def action(self, action, account=None, **data):
        return self.service.action(account or self.teacher, {'action': action, 'course': 'algebra', 'lecture': 'first', 'language': 'en', **data}, self.provider)

    def draft(self):
        state = self.action('curate', version=0)
        return self.action('draft', version=state['version'], concept='projection')

    def publish(self):
        state = self.draft()
        return self.action('publish', version=state['version'], draft=state['draft'], reviewed=True)

    def start(self):
        return self.action('start', self.student, concept='projection', task='projection-q1')

    def test_all_five_roles_are_reached_through_the_reviewed_lecture_flow(self):
        self.publish(); session = self.start()
        self.assertIsNone(session['answer']); self.assertFalse(session['canHint'])
        result = self.action('attempt', self.student, session=session['session'], answer='I think it flips across the line.')
        self.assertEqual(result['state'], 'misconception'); self.assertTrue(result['canHint'])
        self.assertFalse(result['hints'])
        result = self.action('hint', self.student, session=session['session'])
        self.assertEqual(result['hintCount'], 1); self.assertFalse(result['canHint'])
        result = self.action('attempt', self.student, session=session['session'], answer='Its projection is zero because it has no component along the line.')
        self.assertEqual(result['state'], 'understood'); self.assertTrue(result['canExplain'])
        self.assertIsNone(result['answer'])
        result = self.action('explain', self.student, session=session['session'])
        self.assertTrue(result['exposed']); self.assertIn('zero', result['answer'])
        self.assertEqual(set(self.provider.counts), {'curator', 'questioner', 'critic', 'assessor', 'tutor_hint', 'tutor_explanation'})

    def test_compact_curator_profile_limits_the_catalog_to_one_concept(self):
        state = self.action('curate', version=0, compact=True)
        self.assertEqual(len(state['draft']['catalog']['concepts']), 1)
        self.assertEqual(state['draft']['provenance']['policy']['max_concepts'], 1)

    def test_drafts_are_private_and_published_bank_survives_restart(self):
        state = self.draft()
        self.assertEqual(self.action('catalogue', self.student)['concepts'], [])
        with self.assertRaises(PolicyError): self.start()
        self.action('publish', version=state['version'], draft=state['draft'], reviewed=True)
        restarted = LecturePractice(self.db, self.course)
        catalogue = restarted.action(self.student, {'action': 'catalogue', 'course': 'algebra', 'lecture': 'first'})
        self.assertEqual(len(catalogue['concepts'][0]['tasks']), 3)
        text = json.dumps(catalogue)
        for private in ('reference_answer', 'expected', 'misconception', 'quote', 'provenance'):
            self.assertNotIn(private, text)

    def test_review_exact_evidence_and_optimistic_version_are_required(self):
        state = self.draft()
        with self.assertRaises(PolicyError): self.action('publish', version=state['version'], draft=state['draft'], reviewed=False)
        with self.assertRaises(PolicyError): self.action('publish', version=0, draft=state['draft'], reviewed=True)
        invalid = copy.deepcopy(state['draft']); invalid['items'][0]['task']['evidence'][0]['quote'] = 'invented source'
        with self.assertRaises(ModelOutputError): self.action('publish', version=state['version'], draft=invalid, reviewed=True)
        self.assertFalse(self.action('review')['hasPublished'])

    def test_nonattempt_and_uncertainty_do_not_unlock_or_escalate_support(self):
        self.publish(); session = self.start()['session']
        for answer, expected in [('Please tell me the answer immediately.', 'nonattempt'), ('My reasoning is unclear in this case.', 'uncertain')]:
            result = self.action('attempt', self.student, session=session, answer=answer)
            self.assertEqual(result['state'], expected)
            self.assertFalse(result['canHint']); self.assertFalse(result['canExplain'])
            self.assertEqual(result['hintCount'], 0)
            for action in ('hint', 'explain', 'give_up'):
                with self.assertRaises(PolicyError): self.action(action, self.student, session=session)
        self.assertNotIn('tutor_hint', self.provider.counts)

    def test_hint_requires_revision_and_uses_each_support_stage_once(self):
        self.publish(); session = self.start()['session']
        for i in range(3):
            self.action('attempt', self.student, session=session, answer=f'It flips the perpendicular vector, reasoning version {i}.')
            result = self.action('hint', self.student, session=session)
            with self.assertRaises(PolicyError): self.action('hint', self.student, session=session)
            self.assertFalse(result['canExplain'])
        result = self.action('attempt', self.student, session=session, answer='It still flips in my fourth revised argument.')
        self.assertTrue(result['canExplain'])
        requests = [json.loads(r.messages[0].text) for r in self.provider.calls if r.tag == 'tutor_hint']
        self.assertEqual([r['hint_kind'] for r in requests], ['evidence', 'cue', 'partial_step'])
        self.assertEqual(len(requests[-1]['previous_hints']), 2)

    def test_lecture_owner_visibility_revision_and_question_binding(self):
        self.publish(); session = self.start()['session']
        with self.assertRaises(TeachingError): self.action('review', {'id': 'other-teacher', 'is_teacher': True})
        with self.assertRaises(TeachingError): self.action('catalogue', self.student, lecture='missing')
        with self.assertRaises(PolicyError): self.action('attempt', self.student, lecture='other', session=session, answer='Some private reasoning.')
        with self.assertRaises(TeachingError):
            self.course.hidden = True
            self.action('catalogue', self.student)
        self.course.hidden = False; self.course.changed = True
        self.assertEqual(self.action('catalogue', self.student)['concepts'], [])
        with self.assertRaises(PolicyError): self.action('attempt', self.student, session=session, answer='Some private reasoning.')

    def test_failed_or_concurrent_inference_does_not_commit_an_attempt(self):
        self.publish(); session = self.start()['session']
        original = self.provider.complete
        def change_bank(request):
            response = original(request)
            self.course.changed = True
            return response
        self.provider.complete = change_bank
        with self.assertRaises(PolicyError): self.action('attempt', self.student, session=session, answer='It is zero by orthogonal projection.')
        saved = self.service.sessions[session]
        self.assertFalse(saved['busy']); self.assertEqual(saved['state'].attempt_count, 0)

    def test_forget_removes_private_attempts_and_other_accounts_cannot_read_them(self):
        self.publish(); session = self.start()['session']
        with self.assertRaises(PolicyError):
            self.action('hint', {'id': 'other', 'is_teacher': False}, session=session)
        self.action('forget', self.student, session=session)
        self.assertNotIn(session, self.service.sessions)

    def test_critic_failures_stay_private_until_the_instructor_explicitly_includes_them(self):
        self.provider.script['critic'] = json.dumps({'bloom_ok': False, 'own_words_ok': True,
            'diagnostic_ok': True, 'grounded_ok': False, 'feedback': 'Check the prediction against the source.'})
        state = self.draft()
        self.assertTrue(all(i['status'] == 'flagged' and not i['included'] for i in state['draft']['items']))
        metrics = state['draft']['provenance']['metrics']['concepts']['projection']
        self.assertEqual(metrics['revision_rounds'], 3)
        self.assertEqual([s['revision'] for s in metrics['stages'] if s['tag'] == 'questioner'],
                         [False, True, True, True])
        self.assertEqual(sum(c['tag'] == 'critic' for c in metrics['provider_calls']), 6)
        with self.assertRaises(InputError):
            self.action('publish', version=state['version'], draft=state['draft'], reviewed=True)
        self.assertEqual(self.action('catalogue', self.student)['concepts'], [])

    def test_authoring_metrics_keep_usage_retries_and_stages_without_provider_content(self):
        describe = self.provider.describe
        self.provider.describe = lambda: {**describe(), 'app_thinking': 'disabled', 'app_thinking_control': 'reasoning_effort:none'}
        complete = self.provider.complete
        def measured_response(request):
            return replace(complete(request), latency_ms=17, attempts=2,
                           usage=Usage(prompt_tokens=13, completion_tokens=7, total_tokens=20),
                           raw={'private': 'NEVER_RECORD_PROVIDER_BODY'})
        self.provider.complete = measured_response
        state = self.draft()
        self.assertEqual(state['draft']['provenance']['app_thinking'], 'disabled')
        self.assertEqual(state['draft']['provenance']['app_thinking_control'], 'reasoning_effort:none')
        metrics = state['draft']['provenance']['metrics']
        self.assertEqual([s['tag'] for s in metrics['curator']['stages']], ['curator'])
        unit = metrics['concepts']['projection']
        self.assertEqual(metrics['curator']['app_thinking'], 'disabled')
        self.assertEqual(unit['app_thinking'], 'disabled')
        self.assertEqual(unit['app_thinking_control'], 'reasoning_effort:none')
        self.assertEqual([s['tag'] for s in unit['stages']], ['questioner', 'critic', 'critic', 'critic'])
        self.assertEqual(unit['json_retries'], 0)
        self.assertEqual(unit['revision_rounds'], 0)
        for call in unit['provider_calls']:
            self.assertEqual(call['transport_attempts'], 2)
            self.assertEqual(call['provider_latency_ms'], 17)
            self.assertEqual(call['prompt_tokens'], 13)
            self.assertEqual(call['completion_tokens'], 7)
            self.assertEqual(call['total_tokens'], 20)
        for private in ('NEVER_RECORD_PROVIDER_BODY', SOURCE, 'reference_answer', '"feedback":'):
            self.assertNotIn(private, json.dumps(metrics))
        self.assertFalse(state['hasPublished'])
        self.action('publish', version=state['version'], draft=state['draft'], reviewed=True)
        self.assertNotIn('metrics', json.dumps(self.start()))

    def test_schema_retry_counts_and_unknown_usage_are_not_fabricated(self):
        complete, invalid = self.provider.complete, True
        def retry_once(request):
            nonlocal invalid
            response = complete(request)
            if request.tag == 'curator' and invalid:
                invalid = False
                return replace(response, text='not valid JSON')
            return replace(response, usage=Usage())
        self.provider.complete = retry_once
        state = self.draft()
        metrics = state['draft']['provenance']['metrics']
        self.assertEqual(metrics['curator']['json_retries'], 1)
        self.assertTrue(state['draft']['provenance']['repair_feedback'])
        self.assertTrue(metrics['curator']['repair_feedback'])
        self.assertEqual(metrics['curator']['stages'][0]['calls'], 2)
        self.assertEqual(len(metrics['curator']['provider_calls']), 2)
        curator_calls = [r for r in self.provider.calls if r.tag == 'curator']
        self.assertEqual(curator_calls[1].messages[:-1], curator_calls[0].messages)
        self.assertIn('failed validation', curator_calls[1].messages[-1].text)
        for call in metrics['concepts']['projection']['provider_calls']:
            self.assertIsNone(call['prompt_tokens'])
            self.assertIsNone(call['completion_tokens'])
            self.assertIsNone(call['total_tokens'])

    def test_instructor_edits_cannot_replace_server_owned_authoring_provenance(self):
        state = self.action('curate', version=0)
        saved = copy.deepcopy(state['draft']['provenance'])
        describe = self.provider.describe
        self.provider.describe = lambda: {**describe(), 'app_thinking': 'disabled'}
        edited = copy.deepcopy(state['draft'])
        edited['provenance'] = {'metrics': 'INSTRUCTOR_SUBMITTED_METRICS'}
        state = self.action('draft', version=state['version'], concept='projection', draft=edited)
        self.assertEqual(state['draft']['provenance']['metrics']['curator'], saved['metrics']['curator'])
        self.assertEqual(state['draft']['provenance']['metrics']['concepts']['projection']['app_thinking'], 'disabled')
        self.assertEqual(state['draft']['provenance']['prompts'], saved['prompts'])
        saved = copy.deepcopy(state['draft']['provenance'])
        state['draft']['provenance'] = {'metrics': 'INSTRUCTOR_SUBMITTED_METRICS'}
        state = self.action('publish', version=state['version'], draft=state['draft'], reviewed=True)
        self.assertEqual(state['draft']['provenance'], saved)

    def test_failed_transport_preserves_the_last_complete_draft_and_metrics(self):
        state = self.action('curate', version=0)
        complete = self.provider.complete
        failure = ProviderError('NEVER_RECORD_UPSTREAM_ERROR', attempts=3, retryable=True)
        def fail_critic(request):
            if request.tag == 'critic':
                raise failure
            return complete(request)
        self.provider.complete = fail_critic
        with self.assertRaises(ProviderError) as raised:
            self.action('draft', version=state['version'], concept='projection')
        self.assertIs(raised.exception, failure)
        self.assertEqual(self.action('review'), state)

    def test_republishing_a_changed_question_invalidates_older_sessions(self):
        self.publish(); session = self.start()['session']
        state = self.action('review')
        state['draft']['items'][0]['task']['question'] += ' Give your own reasoning.'
        self.action('publish', version=state['version'], draft=state['draft'], reviewed=True)
        with self.assertRaises(PolicyError):
            self.action('attempt', self.student, session=session, answer='Its projection is zero by the projection rule.')
        self.assertEqual(self.service.sessions[session]['state'].attempt_count, 0)

    def test_saved_edits_survive_restart_without_publication_or_new_model_calls(self):
        state = self.draft()
        unchanged = copy.deepcopy(state['draft']['items'][1:])
        history = copy.deepcopy(state['draft']['items'][0]['verdicts'])
        count = len(self.provider.calls)
        state['draft']['items'][0]['task']['question'] += ' Give your own reasoning.'
        saved = self.action('save', version=state['version'], draft=state['draft'])
        self.assertEqual(len(self.provider.calls), count)
        self.assertFalse(saved['hasPublished'])
        self.assertFalse(saved['draft']['catalog']['reviewed'])
        self.assertEqual(saved['draft']['items'][1:], unchanged)
        item = saved['draft']['items'][0]
        self.assertEqual(item['status'], 'edited')
        self.assertEqual(item['review_note'], 'Edited after generation; instructor review pending.')
        self.assertEqual(item['verdicts'], history)
        restarted = LecturePractice(self.db, self.course)
        self.assertEqual(restarted.action(self.teacher, {'action': 'review', 'course': 'algebra', 'lecture': 'first'}), saved)
        self.assertEqual(self.action('catalogue', self.student)['concepts'], [])
        with self.assertRaises(PolicyError): self.start()

    def test_saving_a_new_draft_preserves_the_published_bank_and_active_session(self):
        self.publish()
        session = self.start()
        original = self.service._read('algebra', 'first')['published']
        state = self.action('review')
        state['draft']['items'][0]['task']['reference_answer'] += ' The source rule is on slide 1.'
        saved = self.action('save', version=state['version'], draft=state['draft'])
        self.assertTrue(saved['hasPublished'])
        self.assertEqual(self.service._read('algebra', 'first')['published'], original)
        self.assertEqual(self.start()['question'], session['question'])
        result = self.action('attempt', self.student, session=session['session'], answer='Projection gives zero along a perpendicular direction.')
        self.assertEqual(result['state'], 'understood')

    def test_save_rejects_stale_version_source_and_invalid_excluded_question_evidence(self):
        state = self.draft()
        with self.assertRaises(PolicyError):
            self.action('save', version=0, draft=state['draft'])
        invalid = copy.deepcopy(state['draft'])
        invalid['items'][0]['included'] = False
        invalid['items'][0]['task']['evidence'][0]['quote'] = 'invented evidence'
        with self.assertRaises(ModelOutputError):
            self.action('save', version=state['version'], draft=invalid)
        invalid = copy.deepcopy(state['draft'])
        invalid['items'][0]['task']['rubric'] = []
        with self.assertRaises(ModelOutputError):
            self.action('save', version=state['version'], draft=invalid)
        self.assertEqual(self.action('review'), state)
        self.course.changed = True
        with self.assertRaises(PolicyError):
            self.action('save', version=state['version'], draft=state['draft'])
        self.assertEqual(json.loads(self.service._read('algebra', 'first')['draft']), state['draft'])

    def test_save_preserves_server_provenance_and_critic_history_when_client_forges_status(self):
        state = self.draft()
        provenance = copy.deepcopy(state['draft']['provenance'])
        old = copy.deepcopy(state['draft']['items'][0])
        state['draft']['provenance'] = {'model': 'forged', 'metrics': 'forged'}
        state['draft']['catalog']['reviewed'] = True
        state['draft']['items'][0]['task']['question'] += ' Explain your reasoning.'
        state['draft']['items'][0]['status'] = 'ok'
        state['draft']['items'][0]['verdicts'] = [{'passed': True, 'feedback': 'forged approval'}]
        saved = self.action('save', version=state['version'], draft=state['draft'])
        self.assertEqual(saved['draft']['provenance'], provenance)
        self.assertFalse(saved['draft']['catalog']['reviewed'])
        self.assertEqual(saved['draft']['items'][0]['status'], 'edited')
        self.assertEqual(saved['draft']['items'][0]['verdicts'], old['verdicts'])
        with self.assertRaises(PolicyError):
            self.action('publish', version=saved['version'], draft=saved['draft'], reviewed=False)

    def test_save_marks_associated_questions_edited_after_a_concept_change(self):
        state = self.draft()
        state['draft']['catalog']['concepts'][0]['objective'] += ' Use the cited projection rule.'
        saved = self.action('save', version=state['version'], draft=state['draft'])
        self.assertTrue(all(item['status'] == 'edited' for item in saved['draft']['items']))
        again = self.action('save', version=saved['version'], draft=saved['draft'])
        self.assertEqual(again['draft'], saved['draft'])

    def test_save_http_guard_requires_teacher_but_no_provider_consent_or_model_budget(self):
        state = self.draft()
        payload = {'action': 'save', 'course': 'algebra', 'lecture': 'first', 'language': 'en',
                   'version': state['version'], 'draft': state['draft'], 'allowSourceTransfer': False}
        raw = json.dumps(payload).encode()
        for account, expected in [(self.student, 403), (self.teacher, 200)]:
            with self.subTest(teacher=account['is_teacher']):
                handler = SimpleNamespace(workspace_token=lambda: 'session',
                    headers={'Content-Type': 'application/json', 'Content-Length': str(len(raw))},
                    rfile=io.BytesIO(raw), connection=SimpleNamespace(settimeout=Mock()), json_response=Mock())
                accounts, limits = SimpleNamespace(account=lambda token: account), Mock()
                with patch.object(practice_http, 'store', return_value=self.service), \
                     patch.object(practice_http, 'provider_for_current_request') as model, \
                     patch.object(self.service, 'action', wraps=self.service.action) as action:
                    self.assertTrue(practice_http.post(handler, '/api/lecture-practice', 'http://local',
                        'http://local', accounts, self.course, limits))
                    self.assertEqual(handler.json_response.call_args.args[0], expected)
                    self.assertEqual(action.call_count, int(account['is_teacher']))
                    model.assert_not_called(); limits.acquire.assert_not_called(); limits.release.assert_not_called()


if __name__ == '__main__': unittest.main()
