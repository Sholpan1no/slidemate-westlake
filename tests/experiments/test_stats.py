"""Hand-verified checks for slidemate.experiments.stats (the arithmetic is spelled out in comments)."""
import ast
import inspect
import unittest

import slidemate.experiments
from slidemate.experiments import stats
from slidemate.experiments.stats import (
    bootstrap_ci, cluster_bootstrap_ci, cohen_kappa, holm_correction, krippendorff_alpha, macro_f1,
    mann_whitney_u, mean, normalized_gain, percentile, ppi_mean, rank, sign_test, spearman_rho, std,
    summarize, variance, vargha_delaney_a12, wilcoxon_signed_rank,
)

U, P, M = 'understood', 'partial', 'misconception'

# Wikipedia's Krippendorff's-alpha example: 3 coders, 15 units, None = not coded. Only units with >= 2
# values enter the coincidence matrix (units 1, 2 and 14 are dropped), giving n = 26 pairable values.
WIKIPEDIA_ALPHA_UNITS = [
    [None, 1, None],  # 1
    [None, None, None],  # 2
    [None, 2, 2],  # 3
    [None, 1, 1],  # 4
    [None, 3, 3],  # 5
    [3, 3, 4],  # 6
    [4, 4, 4],  # 7
    [1, 3, None],  # 8
    [2, None, 2],  # 9
    [1, None, 1],  # 10
    [1, None, 1],  # 11
    [3, None, 3],  # 12
    [3, None, 3],  # 13
    [None, None, None],  # 14
    [3, None, 4],  # 15
]


class DescriptiveTests(unittest.TestCase):
    def test_mean_and_variance(self):
        # [2,4,4,4,5,5,7,9]: mean 5; squared deviations 9+1+1+1+0+0+4+16 = 32 -> var 32/7 (ddof=1), 32/8 = 4 (ddof=0).
        data = [2, 4, 4, 4, 5, 5, 7, 9]
        self.assertEqual(mean(data), 5.0)
        self.assertAlmostEqual(variance(data), 32 / 7)
        self.assertEqual(variance(data, ddof=0), 4.0)
        self.assertEqual(std(data, ddof=0), 2.0)
        self.assertIsNone(mean([]))
        self.assertIsNone(variance([1]))
        self.assertIsNone(std([]))

    def test_percentile_interpolates_linearly(self):
        # Position (n-1)*q/100 on [1,2,3,4]: q=50 -> 1.5 -> 2.5; q=25 -> 0.75 -> 1 + 0.75 = 1.75.
        self.assertEqual(percentile([4, 1, 3, 2], 50), 2.5)
        self.assertEqual(percentile([1, 2, 3, 4], 25), 1.75)
        self.assertEqual(percentile([1, 2, 3, 4], 0), 1.0)
        self.assertEqual(percentile([1, 2, 3, 4], 100), 4.0)
        self.assertIsNone(percentile([], 50))
        with self.assertRaises(ValueError):
            percentile([1, 2], 101)

    def test_rank_averages_ties(self):
        # 20 occupies positions 2 and 3 -> shared rank 2.5.
        self.assertEqual(rank([10, 20, 20, 30]), [1.0, 2.5, 2.5, 4.0])
        self.assertEqual(rank([3, 1, 2]), [3.0, 1.0, 2.0])
        self.assertEqual(rank([]), [])

    def test_summarize(self):
        # 1..10: mean 5.5; sample std sqrt(82.5/9) = 3.02765; p95 at position 8.55 -> 9 + 0.55 = 9.55.
        summary = summarize(range(1, 11))
        self.assertEqual(summary['n'], 10)
        self.assertEqual(summary['mean'], 5.5)
        self.assertAlmostEqual(summary['std'], 3.0276503540974917)
        self.assertEqual(summary['median'], 5.5)
        self.assertEqual(summary['p50'], 5.5)
        self.assertAlmostEqual(summary['p95'], 9.55)
        self.assertEqual((summary['min'], summary['max']), (1, 10))
        empty = summarize([])
        self.assertEqual(empty['n'], 0)
        self.assertTrue(all(empty[key] is None for key in ('mean', 'std', 'median', 'p50', 'p95', 'min', 'max')))


class CohenKappaTests(unittest.TestCase):
    def test_unweighted_two_by_two(self):
        # Agree on 8/10 pairs -> po = 0.8. Each rater says 1 half the time -> pe = 0.5*0.5 + 0.5*0.5 = 0.5.
        # kappa = (0.8 - 0.5) / (1 - 0.5) = 0.6.
        a = [1, 1, 1, 1, 1, 0, 0, 0, 0, 0]
        b = [1, 1, 1, 1, 0, 0, 0, 0, 0, 1]
        result = cohen_kappa(a, b)
        self.assertEqual(result['n'], 10)
        self.assertAlmostEqual(result['observed'], 0.8)
        self.assertAlmostEqual(result['expected'], 0.5)
        self.assertAlmostEqual(result['kappa'], 0.6)

    def test_quadratic_weighted_ordered_labels(self):
        # Ordered labels M < P < U (k = 3), quadratic weights ((i-j)/2)^2: distance 1 -> 0.25, distance 2 -> 1.
        # Pairs (U,U) 0, (U,P) 0.25, (P,P) 0, (M,M) 0, (M,U) 1 -> sum(w*O) = 1.25/5 = 0.25.
        # Marginals a: M 2/5, P 1/5, U 2/5; b: M 1/5, P 2/5, U 2/5.
        # sum(w*E) = .25*(2/5)(2/5) + 1*(2/5)(2/5) + .25*(1/5)(1/5) + .25*(1/5)(2/5) + 1*(2/5)(1/5) + .25*(2/5)(2/5)
        #          = 0.04 + 0.16 + 0.01 + 0.02 + 0.08 + 0.04 = 0.35.
        # kappa = 1 - 0.25/0.35 = 2/7; observed = 1 - 0.25 = 0.75; expected = 1 - 0.35 = 0.65.
        a = [U, U, P, M, M]
        b = [U, P, P, M, U]
        result = cohen_kappa(a, b, weights='quadratic', labels=[M, P, U])
        self.assertAlmostEqual(result['observed'], 0.75)
        self.assertAlmostEqual(result['expected'], 0.65)
        self.assertAlmostEqual(result['kappa'], 2 / 7)

    def test_linear_weighted_ordered_labels(self):
        # Same data with linear weights |i-j|/2: distance 1 -> 0.5, distance 2 -> 1.
        # sum(w*O) = (0.5 + 1)/5 = 0.3; sum(w*E) = 0.08 + 0.16 + 0.02 + 0.04 + 0.08 + 0.08 = 0.46 -> kappa = 1 - 0.3/0.46 = 8/23.
        result = cohen_kappa([U, U, P, M, M], [U, P, P, M, U], weights='linear', labels=[M, P, U])
        self.assertAlmostEqual(result['kappa'], 8 / 23)

    def test_weighted_integer_labels_are_inferred(self):
        # Perfect agreement on ints needs no explicit label order: sum(w*O) = 0 -> kappa = 1.
        self.assertAlmostEqual(cohen_kappa([1, 2, 3], [1, 2, 3], weights='quadratic')['kappa'], 1.0)
        with self.assertRaises(ValueError):
            cohen_kappa([U, P], [U, P], weights='quadratic')

    def test_kappa_undefined_when_expected_is_one(self):
        # Only one category used by both raters: pe = 1 -> kappa undefined.
        result = cohen_kappa([1, 1, 1], [1, 1, 1])
        self.assertAlmostEqual(result['observed'], 1.0)
        self.assertAlmostEqual(result['expected'], 1.0)
        self.assertIsNone(result['kappa'])

    def test_empty_and_mismatched_input(self):
        self.assertEqual(cohen_kappa([], []), {'n': 0, 'observed': None, 'expected': None, 'kappa': None})
        with self.assertRaises(ValueError):
            cohen_kappa([1, 2], [1])
        with self.assertRaises(ValueError):
            cohen_kappa([1], [1], weights='cubic')


class KrippendorffAlphaTests(unittest.TestCase):
    # Coincidence matrix of WIKIPEDIA_ALPHA_UNITS (each unit of m values adds 1/(m-1) per ordered pair):
    #   o11 = 6, o13 = o31 = 1, o22 = 4, o33 = 7, o34 = o43 = 2, o44 = 3; marginals n1 = 7, n2 = 4, n3 = 10, n4 = 5; n = 26.

    def test_nominal_matches_published_value(self):
        # Do = (1+1+2+2)/26 = 6/26; De = (26^2 - (49+16+100+25)) / (26*25) = 486/650.
        # alpha = 1 - (6/26)/(486/650) = 1 - 150/486 = 0.6914 (published: 0.691).
        self.assertAlmostEqual(krippendorff_alpha(WIKIPEDIA_ALPHA_UNITS), 0.691, delta=1e-3)
        self.assertAlmostEqual(krippendorff_alpha(WIKIPEDIA_ALPHA_UNITS, level='nominal'), 1 - 150 / 486, places=9)

    def test_interval_matches_published_value(self):
        # Do = (1*4 + 1*4 + 2*1 + 2*1)/26 = 12/26.
        # De = 2*(7*4*1 + 7*10*4 + 7*5*9 + 4*10*1 + 4*5*4 + 10*5*1)/650 = 2*793/650 = 1586/650.
        # alpha = 1 - (12/26)/(1586/650) = 1 - 300/1586 = 0.8108 (published: 0.811).
        self.assertAlmostEqual(krippendorff_alpha(WIKIPEDIA_ALPHA_UNITS, level='interval'), 0.811, delta=1e-3)
        self.assertAlmostEqual(krippendorff_alpha(WIKIPEDIA_ALPHA_UNITS, level='interval'), 1 - 300 / 1586, places=9)

    def test_ordinal_hand_computed(self):
        # delta^2(c,k) = (sum_{g=c..k} n_g - (n_c + n_k)/2)^2 with n = (7, 4, 10, 5):
        #   (1,3): (21 - 8.5)^2 = 156.25; (3,4): (15 - 7.5)^2 = 56.25; (1,2): 30.25; (1,4): 400; (2,3): 49; (2,4): 210.25.
        # Do = (2*156.25 + 4*56.25)/26 = 537.5/26; De = 2*(847 + 10937.5 + 14000 + 1960 + 4205 + 2812.5)/650 = 69524/650.
        # alpha = 1 - (537.5/26)/(69524/650) = 1 - 13437.5/69524 = 0.8067.
        self.assertAlmostEqual(krippendorff_alpha(WIKIPEDIA_ALPHA_UNITS, level='ordinal'), 1 - 13437.5 / 69524, delta=1e-3)

    def test_undefined_cases(self):
        self.assertIsNone(krippendorff_alpha([[1, None], [None, 2]]))  # no unit with two values
        self.assertIsNone(krippendorff_alpha([[1, 1], [1, 1]]))  # one category: De = 0
        self.assertAlmostEqual(krippendorff_alpha([[1, 1], [2, 2], [3, 3]]), 1.0)
        with self.assertRaises(ValueError):
            krippendorff_alpha([[1, 2]], level='ratio')


class MannWhitneyTests(unittest.TestCase):
    def test_exact_branch_fully_separated(self):
        # x = 1..5 never beats y = 6..10: U = 0. Under H0 only 1 of C(10,5) = 252 arrangements gives U = 0,
        # so the exact two-sided p is 2/252 = 0.0079365 (no ties and n1*n2 = 25 <= 400 -> exact branch).
        result = mann_whitney_u([1, 2, 3, 4, 5], [6, 7, 8, 9, 10])
        self.assertEqual(result['method'], 'exact')
        self.assertEqual((result['u'], result['u1'], result['u2']), (0, 0, 25))
        self.assertAlmostEqual(result['p_two_sided'], 2 / 252)
        self.assertIsNone(result['z'])
        self.assertAlmostEqual(mann_whitney_u([6, 7, 8, 9, 10], [1, 2, 3, 4, 5])['p_two_sided'], 2 / 252)

    def test_asymptotic_branch_fully_separated(self):
        # Forced normal approximation: mu = 12.5, sigma = sqrt(25*11/12) = 4.7871, continuity-corrected
        # z = (0 - 12.5 + 0.5)/4.7871 = -2.5067, p = 2*(1 - Phi(2.5067)) = 0.0122
        # (without the continuity correction it would be z = 2.611, p = 0.009).
        result = mann_whitney_u([1, 2, 3, 4, 5], [6, 7, 8, 9, 10], method='asymptotic')
        self.assertEqual(result['method'], 'asymptotic')
        self.assertAlmostEqual(result['z'], -2.5067, delta=1e-3)
        self.assertAlmostEqual(result['p_two_sided'], 0.0122, delta=5e-4)

    def test_ties_use_corrected_normal_approximation(self):
        # x = [1,2,2,3], y = [2,3,3,4]: wins 1 (3 > 2) + ties 4 (2=2, 2=2, 3=3, 3=3)*0.5 = 3 -> U = 3, U2 = 13.
        # Pooled tie groups: three 2s and three 3s -> sum(t^3 - t) = 48; N = 8.
        # sigma^2 = (16/12)*(9 - 48/56) = 10.857 -> sigma = 3.2950; z = (3 - 8 + 0.5)/3.2950 = -1.3657; p = 0.172.
        result = mann_whitney_u([1, 2, 2, 3], [2, 3, 3, 4])
        self.assertEqual(result['method'], 'asymptotic')
        self.assertEqual((result['u'], result['u2']), (3, 13))
        self.assertAlmostEqual(result['z'], -1.3657, delta=1e-3)
        self.assertAlmostEqual(result['p_two_sided'], 0.172, delta=1e-3)
        with self.assertRaises(ValueError):
            mann_whitney_u([1, 2, 2, 3], [2, 3, 3, 4], method='exact')

    def test_degenerate_inputs(self):
        result = mann_whitney_u([], [1, 2])
        self.assertIsNone(result['p_two_sided'])
        self.assertEqual((result['n1'], result['n2']), (0, 2))
        identical = mann_whitney_u([1, 1], [1, 1])  # all tied: sigma = 0 -> z and p undefined
        self.assertEqual(identical['u'], 2)
        self.assertIsNone(identical['p_two_sided'])

    def test_vargha_delaney_a12(self):
        # Identical samples: 2 ties*0.5 + 1 win = 2 of 4 pairs -> 0.5. Fully separated -> 1.0 / 0.0.
        self.assertEqual(vargha_delaney_a12([1, 2], [1, 2]), 0.5)
        self.assertEqual(vargha_delaney_a12([6, 7, 8, 9, 10], [1, 2, 3, 4, 5]), 1.0)
        self.assertEqual(vargha_delaney_a12([1, 2, 3, 4, 5], [6, 7, 8, 9, 10]), 0.0)
        self.assertEqual(vargha_delaney_a12([1, 2, 2, 3], [2, 3, 3, 4]), 3 / 16)  # U = 3 from the test above
        self.assertIsNone(vargha_delaney_a12([], [1]))


class BootstrapTests(unittest.TestCase):
    def test_bootstrap_is_seed_deterministic(self):
        values = list(range(1, 11))
        first = bootstrap_ci(values, n_boot=200, seed=0)
        second = bootstrap_ci(values, n_boot=200, seed=0)
        other = bootstrap_ci(values, n_boot=200, seed=1)
        self.assertEqual(first, second)
        self.assertNotEqual((first['low'], first['high']), (other['low'], other['high']))
        self.assertEqual(first['estimate'], 5.5)
        self.assertEqual((first['n'], first['n_boot']), (10, 200))
        self.assertLessEqual(first['low'], first['estimate'])
        self.assertGreaterEqual(first['high'], first['estimate'])

    def test_bootstrap_accepts_other_statistics_and_empty_input(self):
        result = bootstrap_ci([1, 2, 3, 4], statistic=std, n_boot=50, seed=3)
        self.assertAlmostEqual(result['estimate'], std([1, 2, 3, 4]))
        self.assertIsNotNone(result['low'])
        self.assertEqual(bootstrap_ci([]), {'estimate': None, 'low': None, 'high': None, 'n': 0, 'n_boot': 1000})

    def test_cluster_bootstrap_keeps_whole_clusters(self):
        # Three constant clusters of size 3. Resampling whole clusters keeps every value's count a multiple of 3,
        # so this indicator statistic is 1.0 for every resample; per-value resampling would break it almost surely.
        clusters = [[1, 1, 1], [5, 5, 5], [9, 9, 9]]

        def whole_clusters(sample):
            return 1.0 if all(sample.count(value) % 3 == 0 for value in set(sample)) else 0.0

        result = cluster_bootstrap_ci(clusters, statistic=whole_clusters, n_boot=300, seed=0)
        self.assertEqual((result['estimate'], result['low'], result['high']), (1.0, 1.0, 1.0))
        self.assertEqual((result['n_clusters'], result['n_boot']), (3, 300))

    def test_cluster_bootstrap_is_deterministic_and_accepts_mappings(self):
        clusters = {'lecture-a': [1, 2, 3], 'lecture-b': [4, 5], 'lecture-c': [9]}
        first = cluster_bootstrap_ci(clusters, n_boot=200, seed=7)
        second = cluster_bootstrap_ci(list(clusters.values()), n_boot=200, seed=7)
        self.assertEqual(first, second)
        self.assertEqual(first['estimate'], 4.0)  # (1+2+3+4+5+9)/6
        self.assertEqual(first['n_clusters'], 3)
        # Singleton clusters make the cluster bootstrap an ordinary bootstrap (same seed -> same draws).
        values = list(range(1, 11))
        plain = bootstrap_ci(values, n_boot=200, seed=0)
        expected = {'estimate': plain['estimate'], 'low': plain['low'], 'high': plain['high'], 'n_clusters': 10, 'n_boot': 200}
        self.assertEqual(cluster_bootstrap_ci([[v] for v in values], n_boot=200, seed=0), expected)
        self.assertIsNone(cluster_bootstrap_ci([])['estimate'])


class SignTestTests(unittest.TestCase):
    def test_exact_binomial_excluding_ties(self):
        # 8 wins, 0 losses, one tie dropped: P(K >= 8) = 1/256 -> p = 2/256 = 0.0078125.
        result = sign_test([2] * 8 + [5], [1] * 8 + [5])
        self.assertEqual((result['n'], result['wins_x'], result['wins_y'], result['ties']), (8, 8, 0, 1))
        self.assertAlmostEqual(result['p_two_sided'], 0.0078125)

    def test_balanced_outcome_caps_at_one(self):
        # 3 wins of 5: P(K <= 3) = 26/32, P(K >= 3) = 16/32 -> p = min(1, 2*0.5) = 1.0.
        result = sign_test([1, 1, 1, 0, 0], [0, 0, 0, 1, 1])
        self.assertEqual(result['p_two_sided'], 1.0)
        self.assertEqual(sign_test([1, 1], [1, 1])['p_two_sided'], None)
        with self.assertRaises(ValueError):
            sign_test([1, 2], [1])


class WilcoxonTests(unittest.TestCase):
    def test_all_positive_differences(self):
        # d = [1,2,3,4,5] -> ranks 1..5 all positive: W+ = 15, W- = 0, r = 1.
        # mu = 5*6/4 = 7.5, sigma = sqrt(5*6*11/24) = 3.7081, z = (15 - 7.5 - 0.5)/3.7081 = 1.8878, p = 0.0591.
        result = wilcoxon_signed_rank([2, 4, 6, 8, 10], [1, 2, 3, 4, 5])
        self.assertEqual((result['n'], result['w_plus'], result['w_minus'], result['rank_biserial']), (5, 15, 0, 1))
        self.assertAlmostEqual(result['z'], 1.8878, delta=1e-3)
        self.assertAlmostEqual(result['p_two_sided'], 0.0591, delta=1e-3)

    def test_ties_and_zero_differences(self):
        # d = [1,-1,2,2,3,0]: zero dropped (n = 5); |d| ranks 1.5, 1.5, 3.5, 3.5, 5.
        # W+ = 1.5 + 3.5 + 3.5 + 5 = 13.5, W- = 1.5, r = 12/15 = 0.8.
        # Tie correction: two groups of 2 -> sum(t^3 - t)/48 = 12/48 = 0.25; sigma = sqrt(13.75 - 0.25) = 3.6742.
        # z = (13.5 - 7.5 - 0.5)/3.6742 = 1.4969.
        result = wilcoxon_signed_rank([2, 1, 4, 5, 6, 3], [1, 2, 2, 3, 3, 3])
        self.assertEqual((result['n'], result['w_plus'], result['w_minus']), (5, 13.5, 1.5))
        self.assertAlmostEqual(result['rank_biserial'], 0.8)
        self.assertAlmostEqual(result['z'], 1.4969, delta=1e-3)

    def test_no_nonzero_differences(self):
        result = wilcoxon_signed_rank([1, 2], [1, 2])
        self.assertEqual(result['n'], 0)
        self.assertTrue(all(result[key] is None for key in ('w_plus', 'w_minus', 'z', 'p_two_sided', 'rank_biserial')))


class SpearmanTests(unittest.TestCase):
    def test_with_ties(self):
        # ranks x = [1, 2.5, 2.5, 4], y = [1, 3, 2, 4]; deviations from 2.5: dx = [-1.5, 0, 0, 1.5], dy = [-1.5, .5, -.5, 1.5].
        # rho = sum(dx*dy)/sqrt(sum(dx^2)*sum(dy^2)) = 4.5/sqrt(4.5*5) = sqrt(0.9) = 0.94868.
        self.assertAlmostEqual(spearman_rho([1, 2, 2, 3], [1, 3, 2, 4]), 0.9 ** 0.5)

    def test_monotone_and_undefined(self):
        self.assertAlmostEqual(spearman_rho([1, 2, 3], [10, 20, 300]), 1.0)
        self.assertAlmostEqual(spearman_rho([1, 2, 3], [3, 2, 1]), -1.0)
        self.assertIsNone(spearman_rho([1], [1]))
        self.assertIsNone(spearman_rho([1, 1, 1], [1, 2, 3]))


class MacroF1Tests(unittest.TestCase):
    # y_true = [a, a, b, b, c], y_pred = [a, b, b, None, c]:
    #   a: tp 1, fp 0, fn 1 -> P 1, R 0.5, F1 2/3;  b: tp 1, fp 1 (pos 1), fn 1 (the None) -> F1 0.5;  c: F1 1.
    TRUE = ['a', 'a', 'b', 'b', 'c']
    PRED = ['a', 'b', 'b', None, 'c']

    def test_none_prediction_is_a_miss_without_false_positive(self):
        result = macro_f1(self.TRUE, self.PRED)
        self.assertAlmostEqual(result['macro_f1'], (2 / 3 + 0.5 + 1) / 3)
        self.assertEqual(result['per_label']['b'], {'precision': 0.5, 'recall': 0.5, 'f1': 0.5, 'support': 2})
        self.assertEqual(list(result['per_label']), ['a', 'b', 'c'])
        self.assertNotIn(None, result['per_label'])

    def test_explicit_labels_are_used_exactly(self):
        # An absent label scores 0 and widens the average: (2/3 + 0.5 + 1 + 0)/4.
        with_absent = macro_f1(self.TRUE, self.PRED, labels=['a', 'b', 'c', 'd'])
        self.assertAlmostEqual(with_absent['macro_f1'], (2 / 3 + 0.5 + 1) / 4)
        self.assertEqual(with_absent['per_label']['d']['support'], 0)
        # Restricting to a and b ignores c entirely: (2/3 + 0.5)/2.
        restricted = macro_f1(self.TRUE, self.PRED, labels=['a', 'b'])
        self.assertAlmostEqual(restricted['macro_f1'], (2 / 3 + 0.5) / 2)
        self.assertEqual(list(restricted['per_label']), ['a', 'b'])

    def test_length_mismatch(self):
        with self.assertRaises(ValueError):
            macro_f1(['a'], [])


class NormalizedGainTests(unittest.TestCase):
    def test_hake_gain(self):
        self.assertAlmostEqual(normalized_gain(4, 7, 10), 0.5)  # (7-4)/(10-4)
        self.assertAlmostEqual(normalized_gain(4, 2, 10), -1 / 3)  # losses are negative
        self.assertIsNone(normalized_gain(10, 10, 10))
        self.assertIsNone(normalized_gain(11, 12, 10))


class PPITests(unittest.TestCase):
    def test_perfect_judge_matches_classical_estimate_with_narrower_ci(self):
        # Judge equals the humans on the labelled set -> rectifier 0, estimate = mean(judge_unlabeled) = 3 = classical.
        # PPI SE = sqrt(var(unlabeled)/N) with var = 40*10/199 -> half-width 1.96*0.1003 = 0.1965;
        # classical SE = sqrt(2.5/5) = 0.7071 -> half-width 1.3859.
        human = [1, 2, 3, 4, 5]
        result = ppi_mean([1, 2, 3, 4, 5] * 40, human, human)
        self.assertEqual((result['n'], result['N']), (5, 200))
        self.assertEqual(result['rectifier'], 0.0)
        self.assertAlmostEqual(result['estimate'], result['classical_estimate'])
        self.assertAlmostEqual(result['estimate'], 3.0)
        self.assertAlmostEqual(result['low'], 3 - 0.1965, delta=1e-3)
        self.assertAlmostEqual(result['classical_low'], 3 - 1.3859, delta=1e-3)
        self.assertLess(result['high'] - result['low'], result['classical_high'] - result['classical_low'])

    def test_biased_judge_is_rectified(self):
        # judge - human on the labelled set = [1, 0, 0, 0] -> rectifier 0.25; judge mean on unlabeled = 0.6 -> 0.35.
        result = ppi_mean([1, 1, 1, 0, 0, 0, 1, 0, 1, 1], [1, 0, 1, 1], [0, 0, 1, 1])
        self.assertAlmostEqual(result['rectifier'], 0.25)
        self.assertAlmostEqual(result['estimate'], 0.35)
        self.assertAlmostEqual(result['classical_estimate'], 0.5)
        self.assertLess(result['low'], result['estimate'])
        self.assertGreater(result['high'], result['estimate'])

    def test_validation(self):
        with self.assertRaises(ValueError):
            ppi_mean([1, 2], [1, 2], [1])
        with self.assertRaises(ValueError):
            ppi_mean([1], [1], [1], alpha=1.5)
        single = ppi_mean([1, 2, 3], [2], [1])  # n = 1: estimate defined, variances (and CIs) are not
        self.assertAlmostEqual(single['estimate'], 1.0)
        self.assertIsNone(single['low'])


class HolmTests(unittest.TestCase):
    def test_step_down_adjustment(self):
        # Sorted: 0.01*3 = 0.03, 0.03*2 = 0.06, 0.04*1 = 0.04 -> monotone max 0.06; back in input order.
        self.assertEqual(holm_correction([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])
        self.assertEqual(holm_correction([0.5, 0.6]), [1.0, 1.0])  # 0.5*2 = 1.0 caps and carries forward
        self.assertEqual(holm_correction([]), [])


class ModuleBoundaryTests(unittest.TestCase):
    ALLOWED = {'math', 'random', 'statistics', 'itertools', 'collections', 'dataclasses', 'typing'}

    def test_only_allowed_standard_library_imports(self):
        source = inspect.getsource(stats)
        imported = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or '').split('.')[0])
        self.assertTrue(imported <= self.ALLOWED, imported - self.ALLOWED)
        self.assertNotIn('slidemate.app', source)
        self.assertNotIn('environ', source)

    def test_package_docstring(self):
        self.assertIn('SlideMate paper', slidemate.experiments.__doc__)
        self.assertEqual(sorted(stats.__all__), sorted(name for name in stats.__all__))
        for name in stats.__all__:
            self.assertTrue(callable(getattr(stats, name)), name)


if __name__ == '__main__':
    unittest.main()
