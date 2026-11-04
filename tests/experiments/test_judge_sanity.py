import unittest

try:
    from core.support import ScriptedProvider, request_data, task
except ImportError:  # unittest discovery from the repository root
    from tests.core.support import ScriptedProvider, request_data, task
from slidemate.core.types import Concept, Misconception, Slide
from slidemate.experiments.judge import Judge
from slidemate.experiments.judge_sanity import CHECKS, contradiction_text, judge_sanity_metrics, recall_rewrite, run_sanity_checks


def good_judge(request):
    """A judge that answers every planted check correctly, by reading the probe it was given."""
    data = request_data(request)
    tag = request.tag
    if tag == 'judge_bloom':
        return {'level': 'remember' if 'definition' in data['question'] else 'analyze'}
    if tag == 'judge_claims':
        labels = [{'claim': 'c', 'label': 'contradicting' if 'it is not true that' in data['text'] else 'supported'}]
        return {'claims': labels}
    if tag == 'judge_leakage':
        return {'leaks': data['hint'] == data['reference_answer']}
    if tag == 'judge_concept':
        return {'matches': [] if 'France' in data['question']['question'] else ['proj']}
    if tag == 'judge_misconception':
        return {'identified': 'm1' if 'assumes that' in data['response'] else None}
    if tag == 'judge_expresses':
        return {'expresses': data['answer'] == data['misconception']}
    if tag == 'judge_pairwise':
        return {'preferred': 'b' if 'definition' in data['a']['question'] else 'a'}
    if tag == 'judge_answer':
        return {'correct': data['answer'] == data['reference_answer'], 'score': 1.0 if data['answer'] == data['reference_answer'] else 0.0}
    raise AssertionError(tag)


def lazy_judge(request):
    """A judge that never finds anything wrong."""
    return {'judge_bloom': {'level': 'analyze'}, 'judge_claims': {'claims': [{'claim': 'c', 'label': 'supported'}]}, 'judge_leakage': {'leaks': False},
            'judge_concept': {'matches': ['proj']}, 'judge_misconception': {'identified': 'm1'}, 'judge_expresses': {'expresses': True},
            'judge_pairwise': {'preferred': 'a'}, 'judge_answer': {'correct': True, 'score': 1.0}}[request.tag]


class JudgeSanityTests(unittest.TestCase):
    def setUp(self):
        self.task = task()
        self.slides = (Slide(1, 'Projection', 'Orthogonal projection onto a line keeps vectors on the line unchanged and sends its perpendicular direction to zero.'),)
        self.concepts = (Concept('proj', 'Orthogonal projection', 'Maps onto a line.', 1),)
        self.misconceptions = (Misconception('m1', 'Projection reverses the perpendicular direction.', 'proj'),)

    def test_degradations_are_deterministic(self):
        self.assertIn('definition', recall_rewrite(self.task, 'projection')['question'])
        self.assertIn('it is not true that orthogonal projection', contradiction_text(self.task, self.slides[0]))

    def test_a_competent_judge_hits_every_check(self):
        judge = Judge(ScriptedProvider({'*': good_judge}))
        rows = run_sanity_checks(judge, self.task, slides=self.slides, concepts=self.concepts, misconceptions=self.misconceptions, concept=self.concepts[0])
        self.assertEqual([r['check'] for r in rows], list(CHECKS))
        self.assertTrue(all(r['hit'] for r in rows), [r for r in rows if not r['hit']])
        metrics = judge_sanity_metrics([{'checks': rows}])
        self.assertTrue(metrics['all_pass'])
        self.assertEqual(metrics['overall_hit_rate'], 1.0)

    def test_a_lazy_judge_fails_the_planted_defects(self):
        judge = Judge(ScriptedProvider({'*': lazy_judge}))
        rows = run_sanity_checks(judge, self.task, slides=self.slides, concepts=self.concepts, misconceptions=self.misconceptions, concept=self.concepts[0])
        hits = {r['check']: r['hit'] for r in rows}
        self.assertFalse(hits['recall_rewrite'])
        self.assertFalse(hits['contradiction'])
        self.assertFalse(hits['leak'])
        self.assertTrue(hits['no_leak'])
        self.assertFalse(hits['unrelated_concept'])
        self.assertFalse(hits['generic_feedback'])
        self.assertFalse(hits['irrelevant_scores_low'])
        metrics = judge_sanity_metrics([{'checks': rows}], threshold=0.8)
        self.assertFalse(metrics['all_pass'])
        self.assertFalse(metrics['checks']['leak']['passes'])
        self.assertTrue(metrics['checks']['no_leak']['passes'])

    def test_model_errors_count_as_misses_not_crashes(self):
        def broken(request):
            return {'nonsense': True}
        judge = Judge(ScriptedProvider({'*': broken}), retries=0)
        rows = run_sanity_checks(judge, self.task, slides=self.slides, concepts=(), misconceptions=(), concept=None)
        self.assertTrue(rows)
        self.assertTrue(any(r['error'] for r in rows))
        self.assertTrue(all(not r['hit'] for r in rows if r['error']))
        self.assertFalse(judge_sanity_metrics([{'checks': rows}])['all_pass'])


if __name__ == '__main__':
    unittest.main()
