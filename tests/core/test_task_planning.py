import unittest

from slidemate.core.agents import critic, curator
from slidemate.core.errors import ModelOutputError
from slidemate.core.pipelines.budgeted import author_budgeted
from slidemate.core.policy import AuthoringPolicy
from slidemate.core.types import TaskKind
from .support import task, CRITIC_PASS
from .test_budgeted import scenario


class TaskPlanningTests(unittest.TestCase):
    def test_plan_selects_only_source_supported_kind_and_preserves_budget(self):
        deck, provider = scenario(2)
        # Read the mock catalog without a model call, then freeze a deliberately
        # limited supported-kind plan. No artificial counterexamples are needed.
        concepts = {'concepts': [dict(id=f'c{i}', title='Rule', definition='Rule', page=i,
                      objective='Apply the rule', evidence=[{'page': i, 'quote': deck.slides[i-1].text}],
                      task_kinds=['apply'], kind_rationale='The source states a usable rule.') for i in (1, 2)]}
        policy = AuthoringPolicy(require_task_plan=True)
        catalog = curator.parse(concepts, deck, policy)
        result = author_budgeted(deck, provider, policy, budget=10, catalog=catalog)
        self.assertEqual(len(result.outcome.items), 10)
        self.assertEqual({s['kind'] for s in result.allocation['slots']}, {'apply'})
        self.assertTrue(all(s['kind_selection'] == 'curator_source_plan_before_drafting' for s in result.allocation['slots']))
        self.assertNotIn('curator', provider.counts)

    def test_required_plan_cannot_be_missing(self):
        deck, _ = scenario(2)
        with self.assertRaises(ModelOutputError):
            curator.parse({'concepts':[{'id':'c1','title':'Rule','definition':'Rule','page':1,
                                       'evidence':[{'page':1,'quote':deck.slides[0].text}]}]},
                          deck, AuthoringPolicy(require_task_plan=True))

    def test_explicit_no_counterexample_draft_cannot_be_accepted(self):
        from .support import ScriptedProvider, questioner_script
        def draft(request):
            data = questioner_script(request)
            for item in data['tasks']:
                item['reference_answer'] = 'No counterexample can be constructed from the supplied pages.'
            return data
        from .support import full_script
        script = full_script()
        script.update(questioner=draft, critic=CRITIC_PASS)
        from slidemate.core.pipelines.authoring import author_deck
        from .support import deck as fixture_deck
        result = author_deck(fixture_deck(), ScriptedProvider(script),
                            AuthoringPolicy(kinds=('counterexample',), critic_max_rounds=0))
        self.assertTrue(all(x.status == 'flagged' for x in result.items))
        self.assertTrue(all(x.history[-2]['event'] == 'critic_raw_verdict' for x in result.items))

    def test_negative_statement_about_a_different_case_is_not_blanket_rejected(self):
        t = task(kind=TaskKind.COUNTEREXAMPLE,
                 reference_answer='This concrete projection has eigenvalue zero. A reflection cannot be used as this example.')
        self.assertIsNone(critic.explicit_failure(t))
