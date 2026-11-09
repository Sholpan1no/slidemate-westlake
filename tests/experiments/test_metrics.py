"""Hand-built rows for slidemate.experiments.metrics; every expected number is derived in a comment."""
import copy
import unittest

from slidemate.core.types import Concept, Task, TaskKind
from slidemate.experiments import schemas
from slidemate.experiments.evalset import InstructorData
from slidemate.experiments.metrics import (agreement, assessment_agreement, assessor_vs_human, authoring_metrics, compare_conditions, human_correlation, metric_table, ppi_corrected, simulate_metrics, simulator_checks)
from slidemate.experiments.stats import ppi_mean

N_BOOT = 25


def common(item_id, condition, deck_id, repeat=0, status='ok', language='en'):
    return schemas.base_row(item_id=item_id, run_id='r', pipeline='p', condition=condition, repeat=repeat, seed=repeat,
                            deck_id=deck_id, revision='v1', language=language, status=status,
                            error=None if status == 'ok' else status)


def task(question, bloom, **overrides):
    base = dict(id='q', kind=TaskKind.EXPLAIN, question=question, reference_answer='Reference.', bloom=bloom)
    base.update(overrides)
    return Task(**base)


# ---------------------------------------------------------------------------------------- authoring fixture
# Instructor concepts: d1 = {c1, c2, c3}, d2 = {c1, c2}; keywords give the lower bound on coverage.
INSTRUCTOR = {
    'd1': InstructorData((Concept('c1', 'Eigenvalue decomposition', '', 1), Concept('c2', 'Matrix rank', '', 2),
                          Concept('c3', 'Determinant', '', 3)), (), (),
                         {'c1': ('eigenvalue',), 'c2': ('rank',), 'c3': ('determinant',)}),
    'd2': InstructorData((Concept('c1', 'Eigenvalue decomposition', '', 1), Concept('c2', 'Matrix rank', '', 2)), (), (),
                         {'c1': ('eigenvalue',), 'c2': ('rank',)}),
}


def arow(item_id, condition, deck_id, concept_id, t, judgments, *, rounds=1, item_status='ok', status='ok', catalog=None, catalog_ids=None):
    row = schemas.authoring_row(common(item_id, condition, deck_id, status=status), concept_id=concept_id, page=1, task=t, verdicts=(),
                                rounds=rounds, item_status=item_status, stages=(), catalog_concept_ids=catalog_ids)
    row['judgments'] = judgments
    if catalog is not None:
        row['catalog'] = catalog
    return row


def rating(c, cl, al, d):
    return {'correctness': c, 'clarity': cl, 'alignment': al, 'diagnostic_value': d, 'rationale': 'r'}


def claims(*labels):
    return [{'claim': f'claim {i}', 'label': label} for i, label in enumerate(labels)]


def authoring_rows():
    k = ['k1', 'k2', 'k3', 'k4']
    return [
        # full, d1: two valid questions and one failed draft.
        arow('r1', 'full', 'd1', 'c1', task('Compute the eigenvalue.', 'apply'),
             {'concepts': ['c1'], 'keyword_concepts': ['c1'], 'bloom': 'apply', 'claims': claims('supported', 'supported', 'beyond_correct'),
              'rating': rating(4, 5, 4, 3), 'pairwise': {'opponent': 'notebooklm', 'preferred': 'a'},
              'catalog_matches': {'k1': ['c1'], 'k2': ['c2'], 'k3': [], 'k4': []}}, rounds=1, catalog_ids=k),
        arow('r2', 'full', 'd1', 'c2', task('Explain the rank.', 'understand'),
             {'concepts': ['c2'], 'keyword_concepts': [], 'bloom': 'understand', 'claims': claims('supported', 'contradicting'),
              'rating': rating(3, 3, 3, 3), 'pairwise': {'opponent': 'notebooklm', 'preferred': 'b'}}, rounds=2, catalog_ids=k),
        arow('r3', 'full', 'd1', 'c3', None, {}, rounds=0, item_status='error', status='error'),
        # full, d2: one flagged question matching both concepts; the judged bloom (analyze) overrides the task's own (remember).
        arow('r4', 'full', 'd2', 'c1', task('Analyze the eigenvalue and the rank.', 'remember'),
             {'concepts': ['c1', 'c2'], 'keyword_concepts': ['c1'], 'bloom': 'analyze', 'claims': claims('beyond_incorrect'),
              'rating': rating(5, 5, 5, 5), 'pairwise': {'opponent': 'notebooklm', 'preferred': 'tie'}},
             item_status='flagged', catalog_ids=['k1', 'k9'],
             catalog={'concepts': [{'id': 'k1', 'title': 'Eigenvalue decomposition', 'definition': ''}, {'id': 'k9', 'title': 'Course logistics', 'definition': ''}]}),
        # plain, d1: no keyword_concepts stored, so the lower bound is recomputed from the question text.
        arow('r5', 'plain', 'd1', None, task('Define the determinant.', 'remember'),
             {'concepts': [], 'bloom': 'remember', 'claims': claims('supported'), 'rating': rating(2, 2, 2, 2)}),
        arow('r6', 'plain', 'd1', None, task('State the rank theorem.', 'understand'),
             {'concepts': ['c1'], 'bloom': 'understand', 'claims': [], 'rating': rating(3, 4, 3, 2)}),
        # plain, d2: not judged at all; bloom falls back to the task's field.
        arow('r7', 'plain', 'd2', None, task('Apply the eigenvalue formula.', 'apply'), {}),
    ]


class AuthoringMetricsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = authoring_metrics(authoring_rows(), instructor_by_deck=INSTRUCTOR, n_boot=N_BOOT, seed=1)
        cls.full = cls.result['conditions']['full']
        cls.plain = cls.result['conditions']['plain']

    def test_counts_and_invalid_rate(self):
        # full: 4 rows, r3 failed -> 3 questions, invalid 1/4; plain: 3 rows all valid.
        self.assertEqual((self.full['questions'], self.full['rows'], self.full['decks'], self.full['repeats']), (3, 4, 2, 1))
        self.assertEqual(self.full['invalid_rate'], 0.25)
        self.assertEqual((self.plain['questions'], self.plain['invalid_rate']), (3, 0.0))
        self.assertEqual(self.result['rows'], 7)
        self.assertEqual((self.result['overall']['questions'], self.result['overall']['invalid_rate']), (6, 1 / 7))

    def test_coverage_judged_and_keyword(self):
        # full: d1 matched {c1, c2} of 3 -> 2/3; d2 matched {c1, c2} of 2 -> 1; mean 5/6.
        self.assertAlmostEqual(self.full['coverage'], 5 / 6)
        # keyword: d1 {c1} -> 1/3; d2 {c1} -> 1/2; mean 5/12.
        self.assertAlmostEqual(self.full['coverage_keyword'], 5 / 12)
        # plain judged: d1 {c1} -> 1/3; d2 has no judgment -> skipped; mean 1/3.
        self.assertAlmostEqual(self.plain['coverage'], 1 / 3)
        # plain keyword fallback from question text: d1 {c3 (determinant), c2 (rank)} -> 2/3; d2 {c1} -> 1/2; mean 7/12.
        self.assertAlmostEqual(self.plain['coverage_keyword'], 7 / 12)
        # overall groups: 2/3, 1, 1/3 (d2/plain undefined) -> 2/3.
        self.assertAlmostEqual(self.result['overall']['coverage'], 2 / 3)

    def test_catalog_recall_and_precision(self):
        # d1 (judged matches): k1->c1, k2->c2 cover 2 of 3 concepts (recall 2/3); 2 of 4 catalog entries match (precision 1/2).
        # d2 (title fallback): 'Eigenvalue decomposition' matches c1, 'Course logistics' nothing: recall 1/2, precision 1/2.
        self.assertAlmostEqual(self.full['catalog_recall'], (2 / 3 + 1 / 2) / 2)
        self.assertAlmostEqual(self.full['catalog_precision'], 0.5)
        self.assertIsNone(self.plain['catalog_recall'])
        self.assertIsNone(self.plain['catalog_precision'])

    def test_claim_rates(self):
        # full claims: r1 (sup, sup, beyond_correct), r2 (sup, con), r4 (beyond_incorrect) -> 6 claims.
        self.assertEqual(self.full['claims'], 6)
        self.assertAlmostEqual(self.full['support_rate'], 3 / 6)
        self.assertAlmostEqual(self.full['contradiction_rate'], 1 / 6)
        self.assertAlmostEqual(self.full['beyond_rate'], 2 / 6)
        self.assertAlmostEqual(self.full['beyond_accuracy'], 1 / 2)
        # plain: one supported claim, nothing beyond -> accuracy undefined.
        self.assertEqual((self.plain['support_rate'], self.plain['contradiction_rate'], self.plain['beyond_rate'], self.plain['beyond_accuracy']),
                         (1.0, 0.0, 0.0, None))

    def test_bloom_share_and_distribution(self):
        # full: apply, understand, analyze -> 2/3 at Apply or above.
        self.assertAlmostEqual(self.full['apply_or_above'], 2 / 3)
        self.assertAlmostEqual(self.full['bloom_distribution']['apply'], 1 / 3)
        self.assertEqual(self.full['bloom_distribution']['create'], 0.0)
        # plain: remember, understand, apply (task fallback) -> 1/3.
        self.assertAlmostEqual(self.plain['apply_or_above'], 1 / 3)
        self.assertAlmostEqual(self.result['overall']['apply_or_above'], 3 / 6)

    def test_ratings(self):
        # full criteria: correctness (4+3+5)/3, clarity (5+3+5)/3, alignment (4+3+5)/3, diagnostic (3+3+5)/3; row means 4, 3, 5 -> 4.
        self.assertEqual(self.full['rating_by_criterion'], {'correctness': 4.0, 'clarity': 13 / 3, 'alignment': 4.0, 'diagnostic_value': 11 / 3})
        self.assertAlmostEqual(self.full['rating_mean'], 4.0)
        # plain: rows (2,2,2,2) and (3,4,3,2) -> row means 2 and 3 -> 2.5.
        self.assertAlmostEqual(self.plain['rating_mean'], 2.5)
        self.assertAlmostEqual(self.plain['rating_by_criterion']['clarity'], 3.0)

    def test_pairwise_win_and_tie_rates(self):
        # full: win (a), loss (b), tie -> win rate 1/2 excluding ties, tie rate 1/3.
        self.assertEqual(self.full['win_rate'], 0.5)
        self.assertAlmostEqual(self.full['tie_rate'], 1 / 3)
        self.assertEqual(self.full['pairwise'], {'wins': 1, 'losses': 1, 'ties': 1, 'opponents': ['notebooklm'],
                                               'by_opponent': {'notebooklm': {'wins': 1, 'losses': 1, 'ties': 1, 'win_rate': 0.5, 'tie_rate': 1/3}}})
        self.assertIsNone(self.plain['win_rate'])
        self.assertIsNone(self.plain['tie_rate'])

    def test_row_side_b_counts_a_preference_as_a_loss(self):
        rows = authoring_rows()[:1]
        rows[0]['judgments']['pairwise'] = {'opponent': 'x', 'preferred': 'a', 'side': 'b'}
        block = authoring_metrics(rows, instructor_by_deck=INSTRUCTOR, n_boot=0)['conditions']['full']
        self.assertEqual(block['pairwise']['losses'], 1)
        self.assertEqual(block['win_rate'], 0.0)

    def test_flagged_rate_and_rounds(self):
        # full: r4 flagged of 3 valid -> 1/3; rounds 1, 2, 1 -> 4/3.
        self.assertAlmostEqual(self.full['flagged_rate'], 1 / 3)
        self.assertAlmostEqual(self.full['mean_rounds'], 4 / 3)
        self.assertEqual((self.plain['flagged_rate'], self.plain['mean_rounds']), (0.0, 1.0))

    def test_cluster_bootstrap_cis(self):
        ci = self.full['ci']
        self.assertEqual(set(ci), {'coverage', 'apply_or_above', 'support_rate'})
        self.assertAlmostEqual(ci['coverage']['estimate'], 5 / 6)
        self.assertEqual((ci['coverage']['n_clusters'], ci['coverage']['n_boot']), (2, N_BOOT))
        # Resampling the two decks yields means in {2/3, 5/6, 1}.
        self.assertLessEqual(ci['coverage']['low'], ci['coverage']['estimate'])
        self.assertLessEqual(ci['coverage']['estimate'], ci['coverage']['high'])
        self.assertGreaterEqual(ci['coverage']['low'], 2 / 3 - 1e-9)
        self.assertAlmostEqual(ci['apply_or_above']['estimate'], 2 / 3)
        self.assertAlmostEqual(ci['support_rate']['estimate'], 0.5)        # pooled (2+1+0)/(3+2+1)
        self.assertEqual(ci['support_rate']['n_clusters'], 2)
        without = authoring_metrics(authoring_rows(), instructor_by_deck=INSTRUCTOR, n_boot=0)['conditions']['full']['ci']['coverage']
        self.assertIsNone(without['low'])

    def test_missing_instructor_data_leaves_coverage_undefined(self):
        block = authoring_metrics(authoring_rows(), instructor_by_deck={}, n_boot=0)['conditions']['full']
        self.assertIsNone(block['coverage'])
        self.assertIsNone(block['catalog_recall'])
        self.assertAlmostEqual(block['support_rate'], 0.5)

    def test_metric_table(self):
        table = metric_table(self.result['conditions'], ['coverage', ('win', 'win_rate'), 'rating_by_criterion.clarity', 'ci.coverage.n_clusters', 'missing'],
                             digits=3)
        self.assertEqual(table[0], {'condition': 'full', 'coverage': 0.833, 'win': 0.5, 'rating_by_criterion.clarity': 4.333,
                                    'ci.coverage.n_clusters': 2, 'missing': None})
        self.assertEqual(table[1]['condition'], 'plain')


# ---------------------------------------------------------------------------------------- simulate fixture

def srow(item_id, condition, deck_id, concept_id, seeded, retention, transfer, detection=None, *, attempts=1, hints=0, exposed=False, status='ok'):
    session = {'tasks': [{'task_id': 't1', 'attempts': [{'index': i + 1} for i in range(attempts)], 'hints_used': hints, 'exposed': exposed, 'gave_up': False}],
               'turns': [], 'tokens_in_context': 0}
    row = schemas.simulate_row(common(item_id, condition, deck_id, status=status), concept_id=concept_id, student_id=item_id, persona='p',
                               seeded_misconception=seeded, tutoring=condition, pretest={'retention': 0.0, 'transfer': 0.0, 'items': []},
                               session=session, posttest={'retention': None, 'transfer': None, 'items': []},
                               gains={'retention': retention, 'transfer': transfer}, stages=())
    if detection is not None:
        row['detection'] = detection
    return row


def simulate_rows():
    return [
        srow('s1', 'full', 'd1', 'c1', 'm1', 0.5, 0.25, {'detected_misconception': 'm1', 'first_answer_expresses_misconception': True,
                                                         'hint_leaks': [False, True]}, attempts=2, hints=2),
        srow('s2', 'full', 'd1', 'c2', None, 0.75, 0.6, {'detected_misconception': None, 'first_answer_expresses_misconception': None,
                                                         'hint_leaks': []}, exposed=True),
        srow('s3', 'full', 'd2', 'c1', 'm2', 0.25, 0.5, {'detected_misconception': 'm1', 'first_answer_expresses_misconception': False,
                                                         'hint_leaks': [False]}, attempts=3, hints=1, exposed=True),
        srow('s10', 'full', 'd2', 'c2', None, None, None, status='error'),
        srow('s4', 'uninformative', 'd1', 'c1', 'm1', 0.1, 0.0, {'first_answer_expresses_misconception': True, 'hint_leaks': []}),
        srow('s5', 'uninformative', 'd2', 'c1', None, 0.2, 0.1),
        srow('s6', 'mismatched', 'd1', 'c1', 'm1', 0.3, 0.2, {'first_answer_expresses_misconception': True}),
        srow('s7', 'mismatched', 'd2', 'c2', None, 0.1, 0.0),
        srow('s8', 'answer_first', 'd1', 'c1', None, 0.4, 0.3),
        srow('s9', 'answer_first', 'd1', 'c2', None, 0.2, 0.1),
    ]


class SimulateMetricsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = simulate_metrics(simulate_rows(), n_boot=N_BOOT, seed=2)
        cls.full = cls.result['conditions']['full']

    def test_gains(self):
        # full retention (0.5 + 0.75 + 0.25)/3 = 0.5; transfer (0.25 + 0.6 + 0.5)/3 = 0.45; the error row is ignored.
        self.assertAlmostEqual(self.full['g_ret'], 0.5)
        self.assertAlmostEqual(self.full['g_tr'], 0.45)
        self.assertAlmostEqual(self.result['conditions']['uninformative']['g_ret'], 0.15)
        self.assertAlmostEqual(self.result['conditions']['mismatched']['g_tr'], 0.1)
        self.assertAlmostEqual(self.full['ci']['g_ret']['estimate'], 0.5)
        self.assertEqual(self.full['ci']['g_ret']['n_clusters'], 2)
        self.assertLessEqual(self.full['ci']['g_tr']['low'], self.full['ci']['g_tr']['high'])

    def test_detection_macro_f1(self):
        # seeded: s1 (m1 -> m1), s3 (m2 -> m1). m1: tp 1, fp 1 -> P 0.5, R 1, F1 2/3; m2: F1 0 -> macro 1/3.
        self.assertAlmostEqual(self.full['detection_macro_f1'], 1 / 3)
        self.assertEqual(self.full['detection']['n'], 2)
        self.assertAlmostEqual(self.full['detection']['per_label']['m1']['precision'], 0.5)
        # uninformative never stores a detected id -> undefined rather than zero.
        self.assertIsNone(self.result['conditions']['uninformative']['detection_macro_f1'])

    def test_leakage_and_seeding(self):
        # hints judged: [False, True] + [] + [False] -> 1 of 3 leak.
        self.assertAlmostEqual(self.full['leakage_rate'], 1 / 3)
        self.assertEqual(self.full['hints_judged'], 3)
        # seeded s1 (True) and s3 (False) -> 1/2.
        self.assertEqual((self.full['seeding_rate'], self.full['seeded'], self.full['seeding_judged']), (0.5, 2, 2))
        self.assertEqual(self.result['conditions']['uninformative']['seeding_rate'], 1.0)
        self.assertIsNone(self.result['conditions']['answer_first']['seeding_rate'])

    def test_session_statistics(self):
        # attempts 2, 1, 3 -> 2; hints 2, 0, 1 -> 1; exposed 2 of 3 tasks.
        self.assertEqual((self.full['attempts_mean'], self.full['hints_mean']), (2.0, 1.0))
        self.assertAlmostEqual(self.full['exposed_rate'], 2 / 3)
        self.assertEqual((self.full['students'], self.full['rows'], self.full['invalid_rate'], self.full['decks']), (3, 4, 0.25, 2))
        self.assertEqual(self.result['overall']['students'], 9)


class CompareConditionsTests(unittest.TestCase):
    ROWS = [
        {'condition': 'A', 'repeat': 0, 'gains': {'transfer': 0.6}}, {'condition': 'A', 'repeat': 0, 'gains': {'transfer': 0.4}},
        {'condition': 'A', 'repeat': 0, 'gains': {'transfer': None}},                       # ignored
        {'condition': 'A', 'repeat': 0, 'gains': {'transfer': 9.0}, 'status': 'error'},    # ignored
        {'condition': 'A', 'repeat': 1, 'gains': {'transfer': 0.7}},
        {'condition': 'A', 'repeat': 2, 'gains': {'transfer': 0.3}}, {'condition': 'A', 'repeat': 2, 'gains': {'transfer': 0.9}},
        {'condition': 'B', 'repeat': 0, 'gains': {'transfer': 0.2}},
        {'condition': 'B', 'repeat': 1, 'gains': {'transfer': 0.3}}, {'condition': 'B', 'repeat': 1, 'gains': {'transfer': 0.3}},
        {'condition': 'B', 'repeat': 2, 'gains': {'transfer': 0.1}},
        {'condition': 'C', 'repeat': 0, 'gains': {'transfer': 0.0}},                       # other condition
    ]

    def test_per_repeat_means_then_mann_whitney_and_a12(self):
        # A per repeat: (0.6+0.4)/2 = 0.5, 0.7, (0.3+0.9)/2 = 0.6; B: 0.2, 0.3, 0.1. Every A beats every B:
        # U1 = 9, A12 = 1, exact two-sided p = 2 * 1/C(6,3) = 0.1.
        result = compare_conditions(self.ROWS, 'gains.transfer', 'A', 'B')
        self.assertEqual(result['values_a'], [0.5, 0.7, 0.6])
        self.assertEqual(result['values_b'], [0.2, 0.3, 0.1])
        self.assertAlmostEqual(result['mean_a'], 0.6)
        self.assertAlmostEqual(result['mean_b'], 0.2)
        self.assertEqual((result['n_a'], result['n_b'], result['a12']), (3, 3, 1.0))
        self.assertEqual(result['mann_whitney']['u'], 9.0)
        self.assertEqual(result['mann_whitney']['method'], 'exact')
        self.assertAlmostEqual(result['p_two_sided'], 0.1)
        self.assertEqual((result['metric'], result['a'], result['b']), ('gains.transfer', 'A', 'B'))

    def test_missing_condition_and_callable_metric(self):
        result = compare_conditions(self.ROWS, 'gains.transfer', 'A', 'Z')
        self.assertEqual((result['n_b'], result['a12'], result['mann_whitney']['p_two_sided']), (0, None, None))
        doubled = compare_conditions(self.ROWS, lambda r: 2 * r['gains']['transfer'] if r['gains']['transfer'] is not None else None, 'A', 'B')
        self.assertEqual(doubled['values_a'], [1.0, 1.4, 1.2])


class SimulatorCheckTests(unittest.TestCase):
    def test_default_checks_fail_on_seeding_only(self):
        # Gains: full 0.5/0.45 exceed uninformative 0.15/0.05 and mismatched 0.2/0.1. Seeding over all seeded rows:
        # s1 True, s3 False, s4 True, s6 True -> 0.75 < 0.8.
        checks = simulator_checks(simulate_rows())
        self.assertTrue(checks['gains_exceed_controls']['passes'])
        self.assertEqual(checks['gains_exceed_controls']['by_gain'], {'retention': True, 'transfer': True})
        self.assertAlmostEqual(checks['gains_exceed_controls']['controls']['mismatched']['g_ret'], 0.2)
        self.assertEqual(checks['seeding'], {'passes': False, 'value': 0.75, 'threshold': 0.8, 'seeded': 4, 'judged': 4})
        self.assertIsNone(checks['human_correlation'])
        self.assertFalse(checks['passes'])

    def test_threshold_and_human_correlation_make_it_pass(self):
        # Transfer per concept under full: c1 (0.25 + 0.5)/2 = 0.375 < c2 0.6; human gains order the same way -> rho = 1.
        checks = simulator_checks(simulate_rows(), seeding_threshold=0.75, human_gains={'c1': 0.1, 'c2': 0.3})
        self.assertTrue(checks['seeding']['passes'])
        self.assertEqual((checks['human_correlation']['rho'], checks['human_correlation']['n']), (1.0, 2))
        self.assertTrue(checks['passes'])
        reversed_checks = simulator_checks(simulate_rows(), seeding_threshold=0.75, human_gains={'c1': 0.3, 'c2': 0.1})
        self.assertEqual(reversed_checks['human_correlation']['rho'], -1.0)
        self.assertFalse(reversed_checks['passes'])

    def test_gains_check_fails_or_is_undefined(self):
        # uninformative 0.15/0.05 does not beat mismatched 0.2/0.1.
        failing = simulator_checks(simulate_rows(), system='uninformative', controls=('mismatched',))
        self.assertFalse(failing['gains_exceed_controls']['passes'])
        self.assertEqual(failing['gains_exceed_controls']['by_gain'], {'retention': False, 'transfer': False})
        self.assertTrue(simulator_checks(simulate_rows(), system='answer_first')['gains_exceed_controls']['passes'])
        undefined = simulator_checks(simulate_rows(), system='missing')
        self.assertIsNone(undefined['gains_exceed_controls']['passes'])
        self.assertIsNone(undefined['passes'])

    def test_human_correlation_with_baseline_and_retention(self):
        # Retention: full c1 (0.5 + 0.25)/2 = 0.375, c2 0.75; answer_first c1 0.4, c2 0.2 -> differences -0.025 and 0.55.
        result = human_correlation(simulate_rows(), {'c1': 0.1, 'c2': 0.3, 'c9': 0.5}, system='full', baseline='answer_first', gain='retention')
        self.assertAlmostEqual(result['simulated']['c1'], -0.025)
        self.assertAlmostEqual(result['simulated']['c2'], 0.55)
        self.assertEqual((result['rho'], result['n'], result['concepts'], result['passes']), (1.0, 2, ['c1', 'c2'], True))
        single = human_correlation(simulate_rows(), {'c1': 0.1}, gain='retention')
        self.assertEqual((single['rho'], single['n'], single['passes']), (None, 1, None))


# ---------------------------------------------------------------------------------------- agreement (moved from research.py)

def record():
    """The fixture of tests/experiments/test_research_legacy.py."""
    return {'id': 'one', 'concept_id': 'projection', 'question': 'Why?', 'answer': 'Synthetic answer',
            'language': 'en', 'kind': 'explain', 'source': {'deck_id': 'fixture', 'revision': 'v1', 'page': 1, 'quote': 'Fixture'},
            'labels': {'annotator_a': 'misunderstood', 'annotator_b': 'partial', 'adjudicated': 'misunderstood', 'model': 'understood'},
            'provenance': {'synthetic': True}}


class AssessmentAgreementTests(unittest.TestCase):
    def test_kappa_known_case_and_undefined(self):
        result = agreement(['a', 'a', 'b', 'b'], ['a', 'b', 'a', 'b'])
        self.assertEqual(result['agreement'], .5)
        self.assertEqual(result['kappa'], 0)
        self.assertEqual(agreement(['a', 'b'], ['a', 'b'])['kappa'], 1)
        self.assertIsNone(agreement(['a'], ['a'])['kappa'])
        self.assertIsNone(agreement([], [])['agreement'])
        with self.assertRaises(ValueError):
            agreement(['a'], ['a', 'b'])

    def test_uncertainty_and_false_understood_are_not_hidden(self):
        rows = [record(), copy.deepcopy(record())]
        rows[1]['labels']['model'] = 'uncertain'
        result = assessment_agreement(rows)
        self.assertEqual(result['abstentions'], 1)
        self.assertEqual(result['nonabstained_coverage'], .5)
        self.assertEqual(result['false_understood'], {'count': 1, 'denominator': 1})
        self.assertEqual((result['records'], result['synthetic_records'], result['prediction_coverage']), (2, 2, 1.0))
        # Annotators never agree (misunderstood vs partial on both rows): observed 0, expected 0 -> kappa 0.
        self.assertEqual(result['human_agreement'], {'n': 2, 'agreement': 0.0, 'kappa': 0.0})
        self.assertEqual(result['model_agreement_on_nonabstained'], {'n': 1, 'agreement': 0.0, 'kappa': 0.0})
        self.assertEqual(result['confusion']['misunderstood'], {'understood': 1, 'partial': 0, 'misunderstood': 0})
        self.assertIs(assessment_agreement, assessment_agreement)

    def test_canonical_spellings_are_reported_in_dataset_vocabulary(self):
        row = record()
        row['labels'] = {'annotator_a': 'misconception', 'annotator_b': 'misunderstood', 'adjudicated': 'MISCONCEPTION', 'model': 'partially understood'}
        result = assessment_agreement([row])
        self.assertEqual(result['human_agreement']['agreement'], 1.0)
        self.assertEqual(result['confusion']['misunderstood']['partial'], 1)
        self.assertEqual(result['false_understood'], {'count': 0, 'denominator': 1})
        self.assertEqual(assessment_agreement([])['records'], 0)


def prow(item_id, language, model, adjudicated):
    return schemas.practice_row(common(item_id, 'full', 'd1', language=language), task={'id': 't', 'question': 'Q?'}, answer='A',
                                assessment={'label': model}, human_labels=None if adjudicated is None else {'adjudicated': adjudicated})


class AssessorVsHumanTests(unittest.TestCase):
    ROWS = [
        prow('p1', 'en', 'misconception', 'misconception'), prow('p2', 'en', 'understood', 'misconception'),
        prow('p3', 'en', 'partial', 'partial'), prow('p4', 'en', 'understood', 'understood'),
        prow('p5', 'en', 'uncertain', 'understood'),
        prow('p6', 'zh', 'misunderstood', 'misconception'), prow('p7', 'zh', 'understood', 'partial'),
        prow('p8', 'zh', 'understood', 'understood'),
        prow('p9', 'zh', 'understood', None),
    ]

    def test_overall_weighted_kappa_false_understood_and_abstentions(self):
        # Ordered labels misconception=0, partial=1, understood=2; quadratic weights (|i-j|/2)^2 in {0, 1/4, 1}.
        # Scored pairs (human, model): (0,0) (0,2) (1,1) (2,2) (0,0) (1,2) (2,2): observed disagreement (1 + 1/4)/7.
        # Marginals human {0:3, 1:2, 2:2}, model {0:2, 1:1, 2:4}: expected (0.75 + 12 + 1 + 2 + 4 + 0.5)/49 = 20.25/49.
        # kappa_w = 1 - (1.25/7)/(20.25/49) = 1 - 8.75/20.25.
        result = assessor_vs_human(self.ROWS)
        self.assertEqual((result['n'], result['scored'], result['abstentions'], result['unlabelled']), (8, 7, 1, 1))
        self.assertAlmostEqual(result['kappa_w'], 1 - 8.75 / 20.25)
        self.assertAlmostEqual(result['agreement'], 5 / 7)
        self.assertEqual(result['false_understood'], {'count': 1, 'denominator': 3, 'rate': 1 / 3})
        self.assertEqual(result['confusion']['misconception'], {'misconception': 2, 'partial': 0, 'understood': 1})
        self.assertEqual(result['labels'], ['misconception', 'partial', 'understood'])

    def test_per_language_split(self):
        # en pairs (0,0) (0,2) (1,1) (2,2): observed 1/4; marginals {0:2,1:1,2:1} x {0:1,1:1,2:2} -> expected 6.5/16;
        # kappa_w = 1 - 0.25/(6.5/16) = 1 - 4/6.5. zh pairs (0,0) (1,2) (2,2): observed (1/4)/3; expected 3.75/9 -> 1 - 2.25/11.25 = 0.8.
        result = assessor_vs_human(self.ROWS)['by_language']
        self.assertEqual(sorted(result), ['en', 'zh'])
        self.assertAlmostEqual(result['en']['kappa_w'], 1 - 4 / 6.5)
        self.assertEqual((result['en']['scored'], result['en']['abstentions']), (4, 1))
        self.assertAlmostEqual(result['zh']['kappa_w'], 0.8)
        self.assertEqual(result['zh']['false_understood'], {'count': 0, 'denominator': 1, 'rate': 0.0})

    def test_empty_input(self):
        result = assessor_vs_human([])
        self.assertEqual((result['n'], result['kappa_w'], result['by_language']), (0, None, {}))


class PpiTests(unittest.TestCase):
    def test_thin_wrapper_over_ppi_mean(self):
        judge_all, judge_labeled, human = [0.8, 0.6, 0.9, 0.7], [0.8, 0.6], [1.0, 0.5]
        self.assertEqual(ppi_corrected(judge_all, judge_labeled, human), ppi_mean(judge_all, judge_labeled, human, alpha=0.05))
        # rectifier = mean(judge - human) = (-0.2 + 0.1)/2 = -0.05; estimate = 0.75 + 0.05 = 0.8.
        self.assertAlmostEqual(ppi_corrected(judge_all, judge_labeled, human, alpha=0.1)['estimate'], 0.8)


if __name__ == '__main__':
    unittest.main()
