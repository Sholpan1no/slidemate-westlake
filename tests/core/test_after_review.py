"""Regression contracts: actual Bloom, semantic peer gate, selective repairs."""
import json
import unittest
from unittest.mock import patch
from slidemate.core.agents import critic, questioner
from slidemate.core.errors import ModelOutputError
from slidemate.core.policy import AuthoringPolicy
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.pipelines.authoring import author_unit
from .support import CRITIC_PASS, ScriptedProvider, deck, questioner_script, request_data, task

PROMPTS=DEFAULT_PROMPTS.with_overrides({'questioner':'questioner.v8-after-review.txt','critic':'critic.v7-after-review.txt'})
def verdict(level='analyze',diverse=True):
    return dict(CRITIC_PASS,observed_bloom=level,required_operation='Trace dependency between invariant subspaces.',diversity_ok=diverse)

class AfterReviewTests(unittest.TestCase):
    def test_missing_local_premise_cannot_be_overridden_by_pass_flags(self):
        data = verdict('analyze')
        data['solution_audit'] = {
            'independent_solution': 'The winding fixes an integral, not the pointwise current.',
            'premise_check': 'Uniform phase gradient is not stated or derived.',
            'certificate_coverage': 'Algebra covers only the additional uniform-gradient assumption.',
            'premises_sufficient': False}
        result = critic.parse(data, requested_bloom='analyze', declared_bloom='analyze',
                              require_operation_review=True, require_solution_review=True)
        self.assertFalse(result.passed)
        self.assertFalse(result.grounded_ok)
        self.assertIn('Uniform phase gradient', result.feedback)

    def test_solution_audit_is_required_and_cannot_be_empty(self):
        for audit in (None, {}, {'premises_sufficient': True, 'independent_solution': '',
                               'premise_check': 'ok', 'certificate_coverage': 'ok'}):
            with self.subTest(audit=audit), self.assertRaises(ModelOutputError):
                critic.parse(dict(verdict(), solution_audit=audit), require_solution_review=True)

    def test_definitions_must_be_expanded_in_certificate(self):
        from slidemate.core.math_checks import check_math_certificate
        claim = {'kind': 'equality', 'lhs': 'y', 'rhs': '6*b',
                 'source_field': 'reference_answer', 'source_text': 'y=6b'}
        certificate = {'symbols': {'y': {'real': True}, 'b': {'real': True}}, 'claims': [claim]}
        self.assertFalse(check_math_certificate(certificate)['passed'])
        claim['lhs'] = '3*(2*b)'
        self.assertTrue(check_math_certificate(certificate)['passed'])

    def test_lookup_cannot_pass_requested_apply_by_relabeling(self):
        data=verdict('remember')
        data['required_operation']='Look up the year of the Josephson effect in the supplied list.'
        v=critic.parse(data,requested_bloom='apply',declared_bloom='remember',require_operation_review=True)
        self.assertFalse(v.passed);self.assertFalse(v.bloom_ok)
        self.assertIn('required=apply',v.feedback)

    def test_semantic_duplicate_fails_even_with_other_checks_true(self):
        v=critic.parse(verdict(diverse=False),requested_bloom='analyze',declared_bloom='analyze',require_operation_review=True)
        self.assertFalse(v.passed);self.assertFalse(v.own_words_ok)

    def test_operation_judgment_cannot_be_omitted(self):
        with self.assertRaises(ModelOutputError):critic.parse(CRITIC_PASS,require_operation_review=True)

    def test_target_and_peers_sent_to_both_agents(self):
        peer=task();d=deck();p=AuthoringPolicy(kinds=('explain',))
        q=request_data(questioner.build_request(None,d.slides,p,language='en',prompts=PROMPTS,accepted_tasks=(peer,)))
        c=request_data(critic.build_request(peer,None,d.slides,language='en',prompts=PROMPTS,requested_bloom='evaluate',accepted_tasks=(peer,)))
        self.assertEqual(q['accepted_tasks'][0]['id'],peer.id);self.assertEqual(c['requested_bloom'],'evaluate')
        self.assertEqual(c['accepted_tasks'],q['accepted_tasks'])

    def test_bad_slot_only_is_revised_and_math_failure_cannot_be_overridden(self):
        seen=[];review_count=[0]
        def q(req):seen.append(request_data(req));return questioner_script(req)
        def c(req):
            d=request_data(req);review_count[0]+=1
            return verdict(d['requested_bloom'])
        # First slot passes; second fails programmatic evidence, then passes a genuine revised check.
        checks=[{'passed':True,'status':'not_applicable','failures':[]},
                {'passed':False,'status':'fail','failures':[{'message':'Wrong variational sign'}]},
                {'passed':True,'status':'not_applicable','failures':[]}]
        p=AuthoringPolicy(kinds=('explain','apply'),critic_max_rounds=2,retries=0)
        with patch('slidemate.core.math_checks.check_task',side_effect=checks):
            items=author_unit(None,deck().slides,deck(),ScriptedProvider({'questioner':q,'critic':c}),p,language='en',prompts=PROMPTS)
        self.assertEqual([i.status for i in items],['ok','ok'])
        self.assertEqual(items[0].rounds,0);self.assertEqual(items[1].rounds,1)
        self.assertEqual(seen[1]['kinds'],['apply'])
        self.assertEqual(seen[1]['accepted_tasks'][0]['id'],items[0].task.id)
        self.assertIn('Wrong variational sign',seen[1]['critique'])
        self.assertTrue(any(e['event']=='programmatic_checks' for e in items[1].history))

    def test_certificate_survives_task_roundtrip_and_reaches_checker(self):
        from slidemate.core.types import Task, from_dict, to_dict
        from slidemate.core.math_checks import check_task
        certificate={'symbols': {'x': {'real': True}}, 'claims': [{'kind':'equality', 'lhs':'x+x', 'rhs':'2*x', 'source_field':'reference_answer', 'source_text':'x+x=2*x'}]}
        t=task(reference_answer='x+x=2*x', math_certificate=certificate)
        restored=from_dict(Task,to_dict(t))
        self.assertEqual(restored.math_certificate,certificate)
        self.assertTrue(check_task(to_dict(restored))['passed'])
        self.assertNotIn('math_certificate',restored.public_view())

    def test_schema_repair_counts_against_three_candidate_budget(self):
        drafts=[]
        def q(req):
            result=questioner_script(req);drafts.append(result)
            if len(drafts)==1: result['tasks'][0]['question']=''
            return result
        p=AuthoringPolicy(kinds=('explain',),critic_max_rounds=2,retries=0)
        with patch('slidemate.core.math_checks.check_task',return_value={'passed':True,'status':'not_applicable','failures':[]}):
            items=author_unit(None,deck().slides,deck(),ScriptedProvider({'questioner':q,'critic':verdict('remember')}),p,language='en',prompts=PROMPTS)
        self.assertEqual(len(drafts),3)
        self.assertEqual(items[0].status,'flagged')

    def test_three_failed_candidate_cycles_remain_visible(self):
        p=AuthoringPolicy(kinds=('explain',),critic_max_rounds=2,retries=0)
        with patch('slidemate.core.math_checks.check_task',return_value={'passed':True,'status':'not_applicable','failures':[]}):
            items=author_unit(None,deck().slides,deck(),ScriptedProvider({'questioner':questioner_script,'critic':verdict('remember')}),p,language='en',prompts=PROMPTS)
        self.assertEqual(items[0].status,'flagged');self.assertEqual(items[0].rounds,2)
        self.assertEqual(len(items[0].verdicts),3)
        self.assertIn('Bloom mismatch',items[0].task.critique)

class BlindSolverTests(unittest.TestCase):
    def test_reference_and_target_are_not_sent(self):
        req=critic.build_solve_request(task(reference_answer='SECRET'),deck().slides,language='en',prompts=PROMPTS)
        data=request_data(req)
        self.assertNotIn('SECRET',json.dumps(data))
        self.assertNotIn('requested_bloom',data)
        self.assertNotIn('rubric',data)

    def test_missing_premise_overrides_positive_critic(self):
        prompts=PROMPTS.with_overrides({'critic':'critic.v9-after-review.txt'})
        review=verdict('apply')
        review['solution_audit']=dict(independent_solution='solution',premise_check='check',certificate_coverage='coverage',premises_sufficient=True)
        solver=dict(solution='Local value undetermined',assumptions='Uniformity absent',answerable=False,observed_bloom='apply',required_operation='Compute local value')
        provider=ScriptedProvider({'questioner':questioner_script,'critic':review,'critic_solve':solver})
        with patch('slidemate.core.math_checks.check_task',return_value={'passed':True,'status':'pass'}):
            items=author_unit(None,deck().slides,deck(),provider,AuthoringPolicy(kinds=('explain',),critic_max_rounds=0),language='en',prompts=prompts)
        self.assertEqual(items[0].status,'flagged')
        self.assertIn('Independent solution gate',items[0].task.critique)
