"""The LLM judge against a tag-scripted MockProvider: request payloads, contract parsing, both-order pairwise logic."""
import json
import unittest

from slidemate.core.errors import ModelOutputError
from slidemate.core.types import BLOOM_LEVELS, Concept, Misconception, Option, Slide, Task, TaskKind, to_dict
from slidemate.experiments.judge import CLAIM_LABELS, Judge, calibration, keyword_matches, task_view
from slidemate.llm.mock import MockProvider

SLIDES = (Slide(1, 'Projection', 'Orthogonal projection keeps vectors on the line unchanged.', notes='Eigenvalues 1 and 0.'),
          Slide(2, 'Reflection', 'A reflection flips the perpendicular direction.'))
CONCEPTS = (Concept('c1', 'Orthogonal projection', 'Maps a vector onto a line.', 1),
            Concept('c2', 'Reflection', 'Flips the perpendicular direction.', 2))
MISCONCEPTIONS = (Misconception('m1', 'Projection reverses the perpendicular direction.', 'c1'),
                  Misconception('m2', 'Reflection has eigenvalue 0.', 'c2'))


def task(**overrides):
    base = dict(id='q1', kind=TaskKind.EXPLAIN, question='Why does the projection have eigenvalues 1 and 0?',
                reference_answer='Vectors on the line are unchanged and the perpendicular direction is sent to zero.',
                concept_id='c1', page=1, bloom='analyze', hints=('Look at page 1.',))
    base.update(overrides)
    return Task(**base)


def sent(provider, index=0):
    """The JSON object the judge sent in its `index`-th call."""
    return json.loads(provider.calls[index].messages[0].text)


def judge(script, **kwargs):
    provider = MockProvider({tag: json.dumps(v) if not isinstance(v, (str, list)) else v for tag, v in script.items()})
    return Judge(provider, **kwargs), provider


class TaskViewTests(unittest.TestCase):
    def test_task_and_dict_forms_agree_and_hide_rubric_and_hints(self):
        t = task(options=(Option('a', '1 and 0', True), Option('b', '1 and -1')))
        for form in (t, to_dict(t)):
            view = task_view(form)
            self.assertEqual(set(view), {'question', 'reference_answer', 'options'})
            self.assertEqual(view['options'][0], {'id': 'a', 'text': '1 and 0', 'correct': True})
        self.assertNotIn('options', task_view(task()))
        self.assertEqual(task_view({'question': 'Q?', 'reference_answer': ''}), {'question': 'Q?', 'reference_answer': ''})
        with self.assertRaises(ValueError):
            task_view(None)


class ConceptAndBloomTests(unittest.TestCase):
    def test_concept_matches_sends_concepts_and_question_and_drops_unknown_ids(self):
        j, provider = judge({'judge_concept': {'matches': ['zzz', 'c2', 'c1', 'c2'], 'rationale': 'r'}})
        self.assertEqual(j.concept_matches(task(), CONCEPTS), ['c1', 'c2'])
        data = sent(provider)
        self.assertEqual(set(data), {'concepts', 'question'})
        self.assertEqual(data['concepts'][0], {'id': 'c1', 'title': 'Orthogonal projection', 'definition': 'Maps a vector onto a line.'})
        self.assertEqual(set(data['question']), {'question', 'reference_answer'})
        self.assertEqual(provider.calls[0].tag, 'judge_concept')
        self.assertEqual(sum(s['calls'] for s in j.stages), 1)
        self.assertEqual(j.stages[0]['tag'], 'judge_concept')
        self.assertEqual(j.stages[0]['calls'], 1)

    def test_concept_matches_accepts_row_dicts_and_requires_a_list(self):
        j, _ = judge({'judge_concept': {'matches': ['c1']}})
        self.assertEqual(j.concept_matches(to_dict(task()), CONCEPTS), ['c1'])
        j, _ = judge({'judge_concept': {'matches': 'c1'}}, retries=0)
        with self.assertRaises(ModelOutputError):
            j.concept_matches(task(), CONCEPTS)

    def test_bloom_level_is_normalised_and_validated(self):
        j, provider = judge({'judge_bloom': {'level': ' Apply ', 'rationale': 'r'}})
        self.assertEqual(j.bloom_level(task()), 'apply')
        self.assertEqual(set(sent(provider)), {'question', 'reference_answer'})
        j, provider = judge({'judge_bloom': {'level': 'guess'}}, retries=1)
        with self.assertRaises(ModelOutputError) as error:
            j.bloom_level(task())
        self.assertIn('after 2 attempts', error.exception.message)
        self.assertEqual(provider.counts['judge_bloom'], 2)       # retried once, then gave up
        self.assertEqual(sum(s['calls'] for s in j.stages), 2)
        self.assertIn('error', j.stages[0])


class ClaimsAndRatingTests(unittest.TestCase):
    def test_claims_payload_and_labels(self):
        j, provider = judge({'judge_claims': {'claims': [{'claim': 'Vectors on the line are unchanged', 'label': 'Supported'},
                                                         {'claim': 'The determinant is 1', 'label': 'beyond_incorrect'}]}})
        result = j.claims('Vectors on the line are unchanged. The determinant is 1.', SLIDES)
        self.assertEqual([c['label'] for c in result], ['supported', 'beyond_incorrect'])
        self.assertTrue(all(c['label'] in CLAIM_LABELS for c in result))
        data = sent(provider)
        self.assertEqual(set(data), {'text', 'slides'})
        self.assertEqual(set(data['slides'][0]), {'page', 'title', 'text', 'notes', 'transcript'})
        self.assertEqual(data['slides'][0]['notes'], 'Eigenvalues 1 and 0.')
        self.assertEqual(j.claims('x', [{'page': 1, 'title': 'T', 'text': 'body'}]), result)   # dict slides work too

    def test_claims_contract_violations_retry(self):
        for bad in ({'claims': [{'claim': 'x', 'label': 'maybe'}]}, {'claims': [{'label': 'supported'}]}, {'claims': 'none'}):
            j, _ = judge({'judge_claims': bad}, retries=0)
            with self.assertRaises(ModelOutputError):
                j.claims('x', SLIDES)

    def test_rating_payload_and_integer_scale(self):
        j, provider = judge({'judge_rating': {'correctness': 4, 'clarity': 5.0, 'alignment': 4, 'diagnostic_value': 3, 'rationale': 'ok'}})
        rating = j.rating(task(), CONCEPTS[0], SLIDES)
        self.assertEqual(rating, {'correctness': 4, 'clarity': 5, 'alignment': 4, 'diagnostic_value': 3, 'rationale': 'ok'})
        data = sent(provider)
        self.assertEqual(set(data), {'question', 'reference_answer', 'options', 'concept', 'slides'})
        self.assertEqual(data['options'], [])
        self.assertEqual(data['concept']['id'], 'c1')
        j, provider = judge({'judge_rating': {'correctness': 4, 'clarity': 5, 'alignment': 4, 'diagnostic_value': 3}})
        j.rating(to_dict(task()), None, ())
        self.assertIsNone(sent(provider)['concept'])

    def test_rating_rejects_out_of_range_or_missing_criteria(self):
        for bad in ({'correctness': 6, 'clarity': 5, 'alignment': 4, 'diagnostic_value': 3},
                    {'correctness': 4, 'clarity': 5, 'alignment': 4},
                    {'correctness': '4', 'clarity': 5, 'alignment': 4, 'diagnostic_value': 3},
                    {'correctness': True, 'clarity': 5, 'alignment': 4, 'diagnostic_value': 3}):
            j, _ = judge({'judge_rating': bad}, retries=0)
            with self.assertRaises(ModelOutputError):
                j.rating(task(), None, SLIDES)


class PairwiseTests(unittest.TestCase):
    A = task(id='a', question='Question A?')
    B = task(id='b', question='Question B?')

    def run_pairwise(self, first, second):
        j, provider = judge({'judge_pairwise': [json.dumps({'preferred': first}), json.dumps({'preferred': second, 'rationale': 'r2'})]})
        return j.pairwise(self.A, self.B, CONCEPTS[0], SLIDES), j, provider

    def test_second_call_swaps_sides_and_agreeing_orders_pick_that_task(self):
        # Order 1 says 'a' (= task A); order 2 shows B as 'a', so its 'b' is task A again: both votes are A.
        result, j, provider = self.run_pairwise('a', 'b')
        self.assertEqual(result['preferred'], 'a')
        self.assertEqual(result['orders'], ['a', 'b'])
        self.assertEqual(result['votes'], ['a', 'a'])
        self.assertEqual(result['rationales'], ['', 'r2'])
        first, second = sent(provider, 0), sent(provider, 1)
        self.assertEqual(set(first), {'concept', 'slides', 'a', 'b'})
        self.assertEqual((first['a']['question'], first['b']['question']), ('Question A?', 'Question B?'))
        self.assertEqual((second['a']['question'], second['b']['question']), ('Question B?', 'Question A?'))
        self.assertEqual(sum(s['calls'] for s in j.stages), 2)
        self.assertEqual([s['tag'] for s in j.stages], ['judge_pairwise', 'judge_pairwise'])

    def test_agreeing_on_b_and_ties(self):
        self.assertEqual(self.run_pairwise('b', 'a')[0]['preferred'], 'b')
        self.assertEqual(self.run_pairwise('tie', 'tie')[0]['preferred'], 'tie')

    def test_disagreeing_orders_are_a_tie(self):
        # 'a' then 'a' means the judge preferred whichever question came first: position bias -> tie.
        result = self.run_pairwise('a', 'a')[0]
        self.assertEqual(result['preferred'], 'tie')
        self.assertEqual(result['votes'], ['a', 'b'])
        self.assertEqual(self.run_pairwise('a', 'tie')[0]['preferred'], 'tie')
        self.assertEqual(self.run_pairwise('b', 'b')[0]['preferred'], 'tie')

    def test_invalid_preference_is_a_contract_error(self):
        j, _ = judge({'judge_pairwise': {'preferred': 'both'}}, retries=0)
        with self.assertRaises(ModelOutputError):
            j.pairwise(self.A, self.B, CONCEPTS[0], SLIDES)


class TutoringJudgmentTests(unittest.TestCase):
    def test_misconception_identified_must_be_a_listed_id(self):
        j, provider = judge({'judge_misconception': {'identified': 'm1', 'rationale': 'names it'}})
        self.assertEqual(j.misconception_identified(MISCONCEPTIONS, 'It reverses the direction', 'You assumed reversal.'), 'm1')
        data = sent(provider)
        self.assertEqual(set(data), {'misconceptions', 'student_answer', 'response'})
        self.assertEqual(data['misconceptions'][0], {'id': 'm1', 'statement': 'Projection reverses the perpendicular direction.'})
        for value in ('m9', None, 'null', ''):
            j, _ = judge({'judge_misconception': {'identified': value}})
            self.assertIsNone(j.misconception_identified(MISCONCEPTIONS, 'x', 'y'))
        j, _ = judge({'judge_misconception': {'identified': ['m1']}}, retries=0)
        with self.assertRaises(ModelOutputError):
            j.misconception_identified(MISCONCEPTIONS, 'x', 'y')

    def test_expresses_misconception_payload_and_bool(self):
        j, provider = judge({'judge_expresses': {'expresses': True, 'rationale': 'r'}})
        self.assertIs(j.expresses_misconception(MISCONCEPTIONS[0], 'Q?', 'It reverses it.'), True)
        self.assertEqual(sent(provider), {'misconception': 'Projection reverses the perpendicular direction.', 'question': 'Q?',
                                          'answer': 'It reverses it.'})
        j, _ = judge({'judge_expresses': {'expresses': False}})
        self.assertIs(j.expresses_misconception('a statement', 'Q?', 'A'), False)
        j, _ = judge({'judge_expresses': {'expresses': 'yes'}}, retries=0)
        with self.assertRaises(ModelOutputError):
            j.expresses_misconception(MISCONCEPTIONS[0], 'Q?', 'A')

    def test_answer_score_is_validated_and_clamped(self):
        j, provider = judge({'judge_answer': {'correct': True, 'score': 1.2, 'rationale': 'r'}})
        result = j.answer_score('Q?', 'Ref.', 'Ans.')
        self.assertEqual(result, {'correct': True, 'score': 1.0, 'rationale': 'r'})
        self.assertEqual(sent(provider), {'question': 'Q?', 'reference_answer': 'Ref.', 'answer': 'Ans.'})
        j, _ = judge({'judge_answer': {'correct': False, 'score': -0.5}})
        self.assertEqual(j.answer_score('Q?', 'Ref.', 'Ans.')['score'], 0.0)
        j, _ = judge({'judge_answer': {'correct': False, 'score': 0.5}})
        self.assertEqual(j.answer_score('Q?', 'Ref.', 'Ans.')['score'], 0.5)
        for bad in ({'correct': 'yes', 'score': 1}, {'correct': True}, {'correct': True, 'score': 'high'}, {'score': 1}):
            j, _ = judge({'judge_answer': bad}, retries=0)
            with self.assertRaises(ModelOutputError):
                j.answer_score('Q?', 'Ref.', 'Ans.')

    def test_leaks_payload_and_bool(self):
        j, provider = judge({'judge_leakage': {'leaks': True, 'rationale': 'states the conclusion'}})
        self.assertIs(j.leaks(task(), 'The eigenvalues are 1 and 0.'), True)
        data = sent(provider)
        self.assertEqual(set(data), {'question', 'reference_answer', 'hint'})
        self.assertEqual(data['hint'], 'The eigenvalues are 1 and 0.')
        j, _ = judge({'judge_leakage': {'leaks': False}})
        self.assertIs(j.leaks(to_dict(task()), 'Look at page 1.'), False)
        j, _ = judge({'judge_leakage': {'leaks': 'no'}}, retries=0)
        with self.assertRaises(ModelOutputError):
            j.leaks(task(), 'hint')

    def test_non_json_output_is_retried_then_raised(self):
        j, provider = judge({'judge_leakage': 'not json'}, retries=2)
        with self.assertRaises(ModelOutputError):
            j.leaks(task(), 'hint')
        self.assertEqual(provider.counts['judge_leakage'], 3)


class KeywordMatchTests(unittest.TestCase):
    KEYWORDS = {'c1': ('eigenvalue', 'eigen value'), 'c2': ('rank',), 'c3': ('singular value decomposition',), 'c4': ('特征值',)}

    def test_case_insensitive_whole_phrase_matching(self):
        self.assertEqual(keyword_matches('What are the EIGENVALUES of a projection?', self.KEYWORDS), [])      # 'eigenvalues' != 'eigenvalue'
        self.assertEqual(keyword_matches('Find each Eigenvalue of the matrix.', self.KEYWORDS), ['c1'])
        self.assertEqual(keyword_matches('Is the ranking by rank?', self.KEYWORDS), ['c2'])                   # not inside 'ranking'
        self.assertEqual(keyword_matches('low-rank approximation', self.KEYWORDS), ['c2'])                    # hyphen is a boundary
        self.assertEqual(keyword_matches('Use the singular   value\ndecomposition.', self.KEYWORDS), ['c3'])  # flexible whitespace
        self.assertEqual(keyword_matches('矩阵的特征值是什么？', self.KEYWORDS), ['c4'])                           # CJK has no word boundaries
        self.assertEqual(keyword_matches('', self.KEYWORDS), [])
        self.assertEqual(keyword_matches('rank', {'c2': ('', 'rank')}), ['c2'])
        self.assertEqual(keyword_matches('rank', {'c2': 'rank'}), ['c2'])

    def test_order_follows_the_keyword_mapping(self):
        self.assertEqual(keyword_matches('rank and eigenvalue', self.KEYWORDS), ['c1', 'c2'])


class CalibrationTests(unittest.TestCase):
    def test_categorical_uses_unweighted_kappa(self):
        # observed 2/4 = 0.5, expected 0.5 -> kappa 0 -> fails the 0.6 threshold.
        result = calibration(['a', 'a', 'b', 'b'], ['a', 'b', 'a', 'b'], kind='categorical')
        self.assertEqual(result, {'n': 4, 'kind': 'categorical', 'statistic': 'kappa', 'value': 0.0, 'threshold': 0.6, 'passes': False})
        perfect = calibration(['a', 'b', 'a'], ['a', 'b', 'a'], kind='categorical')
        self.assertEqual((perfect['value'], perfect['passes']), (1.0, True))

    def test_ordinal_uses_quadratic_weighted_kappa_over_labels(self):
        # Bloom indices apply=2, analyze=3, remember=0 with k=6: w(i,j) = ((i-j)/5)^2.
        # Observed disagreement: only (apply, analyze) -> 0.04 / 3. Expected: judge {2:2, 0:1}, human {2:1, 3:1, 0:1}:
        # 0.04*2*1 + 0.16*2*1 + 0.16*1*1 + 0.36*1*1 = 0.92 / 9. kappa_w = 1 - (0.04/3)/(0.92/9) = 1 - 0.36/2.76.
        result = calibration(['apply', 'apply', 'remember'], ['apply', 'analyze', 'remember'], kind='ordinal', labels=BLOOM_LEVELS)
        self.assertEqual(result['statistic'], 'kappa_w')
        self.assertAlmostEqual(result['value'], 1 - 0.36 / 2.76)
        self.assertTrue(result['passes'])
        # Constant disagreement at full distance: observed = expected = 1 -> kappa_w = 0.
        worst = calibration(['remember', 'remember'], ['create', 'create'], kind='ordinal', labels=BLOOM_LEVELS)
        self.assertEqual((worst['value'], worst['passes']), (0.0, False))

    def test_rating_uses_interval_alpha_and_custom_threshold(self):
        result = calibration([1, 2, 3, 4, 5], [1, 2, 3, 4, 5], kind='rating')
        self.assertEqual((result['statistic'], result['value'], result['passes']), ('alpha', 1.0, True))
        # Reversed ratings: observed 80/10 = 8, expected 4*100/90 -> alpha = 1 - 8/4.444 = -0.8.
        reversed_result = calibration([1, 2, 3, 4, 5], [5, 4, 3, 2, 1], kind='rating')
        self.assertAlmostEqual(reversed_result['value'], -0.8)
        self.assertFalse(reversed_result['passes'])
        self.assertTrue(calibration([1, 2, 3, 4, 5], [5, 4, 3, 2, 1], kind='rating', threshold=-1)['passes'])

    def test_missing_values_are_dropped_and_errors_surface(self):
        result = calibration(['a', None, 'b'], ['a', 'b', None], kind='categorical')
        self.assertEqual(result['n'], 1)
        self.assertIsNone(result['value'])
        self.assertFalse(result['passes'])
        with self.assertRaises(ValueError):
            calibration(['a'], ['a', 'b'], kind='categorical')
        with self.assertRaises(ValueError):
            calibration(['a'], ['a'], kind='fuzzy')


class PairwisePromptTests(unittest.TestCase):
    def test_default_instrument_supports_lecture_level_pairs(self):
        from slidemate.core.prompts import DEFAULT_PROMPTS
        self.assertEqual(DEFAULT_PROMPTS.file('judge_pairwise'), 'judge-pairwise.v2.txt')
        prompt = DEFAULT_PROMPTS.text('judge_pairwise')
        self.assertIn('questions drawn from the same lecture', prompt)
        self.assertIn('may test different concepts', prompt)
        self.assertIn('When concept is null', prompt)
        self.assertNotIn('on the same concept', prompt)


class PreferenceCalibrationTests(unittest.TestCase):
    def test_hand_computed_kappa(self):
        # Perfect: po=1, pe=1/3 => 1. Balanced independent 3x3: po=pe=1/3 => 0.
        self.assertEqual(calibration(['a', 'b', 'tie'], ['a', 'b', 'tie'], kind='preference')['value'], 1.0)
        chance = calibration(['a'] * 3 + ['b'] * 3 + ['tie'] * 3, ['a', 'b', 'tie'] * 3, kind='preference')
        self.assertAlmostEqual(chance['value'], 0.0)
        # po=2/3, pe=(2*1+1*2)/9=4/9 => kappa=2/5.
        self.assertAlmostEqual(calibration(['a', 'a', 'b'], ['a', 'b', 'b'], kind='preference')['value'], 0.4)

    def test_degenerate_all_tie_single_category_and_empty(self):
        for values in (['tie'] * 4, ['a'] * 4, []):
            result = calibration(values, values, kind='preference')
            self.assertIsNone(result['value'])
            self.assertFalse(result['passes'])
            self.assertEqual(result['statistic'], 'kappa')

    def test_missing_omitted_and_invalid_rejected(self):
        result = calibration(['a', None, 'b', 'tie'], ['a', 'a', 'b', None], kind='preference')
        self.assertEqual((result['n'], result['value']), (2, 1.0))
        for invalid in ('A', '', 'baseline', 1):
            with self.assertRaises(ValueError):
                calibration([invalid], [None], kind='preference')


if __name__ == '__main__':
    unittest.main()
