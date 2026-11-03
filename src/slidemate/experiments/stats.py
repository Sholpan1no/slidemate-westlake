"""Pure-standard-library statistics for the SlideMate evaluation: agreement, rank tests, bootstrap CIs and PPI."""
import math
import random
import statistics
from collections import Counter
from typing import Any, Callable, Hashable, Iterable, Mapping, Optional, Sequence, Union

__all__ = [
    'mean', 'variance', 'std', 'percentile', 'rank',
    'cohen_kappa', 'krippendorff_alpha',
    'mann_whitney_u', 'vargha_delaney_a12',
    'bootstrap_ci', 'cluster_bootstrap_ci',
    'sign_test', 'wilcoxon_signed_rank', 'spearman_rho',
    'macro_f1', 'normalized_gain', 'ppi_mean', 'holm_correction', 'summarize',
]

Number = Union[int, float]
Statistic = Callable[[Sequence[Any]], Optional[float]]

_NORMAL = statistics.NormalDist()
_KAPPA_WEIGHTS = (None, 'linear', 'quadratic')
_ALPHA_LEVELS = ('nominal', 'ordinal', 'interval')
_MWU_METHODS = ('auto', 'exact', 'asymptotic')
_EXACT_MWU_LIMIT = 400


# --- descriptive helpers -------------------------------------------------------------------------

def mean(xs: Iterable[Number]) -> Optional[float]:
    """Arithmetic mean, or None for an empty sequence."""
    values = list(xs)
    return math.fsum(values) / len(values) if values else None


def variance(xs: Iterable[Number], ddof: int = 1) -> Optional[float]:
    """Variance with ``ddof`` delta degrees of freedom; None when there are not more than ``ddof`` values."""
    values = list(xs)
    n = len(values)
    if n - ddof <= 0:
        return None
    centre = math.fsum(values) / n
    return math.fsum((x - centre) ** 2 for x in values) / (n - ddof)


def std(xs: Iterable[Number], ddof: int = 1) -> Optional[float]:
    """Standard deviation with ``ddof`` delta degrees of freedom; None when undefined."""
    var = variance(xs, ddof)
    return None if var is None else math.sqrt(var)


def percentile(xs: Iterable[Number], q: Number) -> Optional[float]:
    """Linearly interpolated percentile for ``q`` in 0..100 (numpy's default rule); None for an empty sequence."""
    if not 0 <= q <= 100:
        raise ValueError('q must lie in 0..100')
    ordered = sorted(xs)
    if not ordered:
        return None
    position = (len(ordered) - 1) * q / 100
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (position - lower) * (ordered[upper] - ordered[lower])


def rank(xs: Iterable[Any]) -> list:
    """1-based ranks of ``xs`` with tied values sharing their average rank."""
    values = list(xs)
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    start = 0
    while start < len(order):
        stop = start
        while stop + 1 < len(order) and values[order[stop + 1]] == values[order[start]]:
            stop += 1
        shared = (start + stop + 2) / 2
        for position in range(start, stop + 1):
            ranks[order[position]] = shared
        start = stop + 1
    return ranks


def summarize(values: Iterable[Number]) -> dict:
    """Count, mean, sample std, median, p50, p95, min and max of ``values`` (None where undefined)."""
    data = list(values)
    if not data:
        return {'n': 0, 'mean': None, 'std': None, 'median': None, 'p50': None, 'p95': None, 'min': None, 'max': None}
    return {
        'n': len(data),
        'mean': mean(data),
        'std': std(data),
        'median': float(statistics.median(data)),
        'p50': percentile(data, 50),
        'p95': percentile(data, 95),
        'min': min(data),
        'max': max(data),
    }


def _tie_term(values: Iterable[Hashable]) -> int:
    """Sum of t^3 - t over the tie groups of ``values`` (shared by the rank-test variance corrections)."""
    return sum(t ** 3 - t for t in Counter(values).values() if t > 1)


def _continuity_corrected(deviation: float) -> float:
    """Shrink a deviation from the null mean by 0.5 towards zero (continuity correction)."""
    if deviation > 0.5:
        return deviation - 0.5
    if deviation < -0.5:
        return deviation + 0.5
    return 0.0


def _two_sided_normal_p(z: float) -> float:
    """Two-sided p-value of a standard-normal statistic."""
    return 2 * (1 - _NORMAL.cdf(abs(z)))


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    """Pearson correlation of two equal-length sequences; None when either has zero variance."""
    n = len(xs)
    centre_x = math.fsum(xs) / n
    centre_y = math.fsum(ys) / n
    sxy = math.fsum((x - centre_x) * (y - centre_y) for x, y in zip(xs, ys))
    sxx = math.fsum((x - centre_x) ** 2 for x in xs)
    syy = math.fsum((y - centre_y) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return None
    return sxy / math.sqrt(sxx * syy)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# --- inter-rater agreement -----------------------------------------------------------------------

def cohen_kappa(a: Iterable[Hashable], b: Iterable[Hashable], *, weights: Optional[str] = None,
                labels: Optional[Sequence[Hashable]] = None) -> dict:
    """Cohen's kappa; ``weights`` None/'linear'/'quadratic' uses disagreement weights |i-j|/(k-1) or its square."""
    a = list(a)
    b = list(b)
    if len(a) != len(b):
        raise ValueError('both label sequences must have the same length')
    if weights not in _KAPPA_WEIGHTS:
        raise ValueError(f'weights must be one of {_KAPPA_WEIGHTS}')
    n = len(a)
    if n == 0:
        return {'n': 0, 'observed': None, 'expected': None, 'kappa': None}
    pooled = a + b
    if labels is None:
        if weights is None:
            labels = list(dict.fromkeys(pooled))
        elif all(_is_int(v) for v in pooled):
            labels = list(range(min(pooled), max(pooled) + 1))
        else:
            raise ValueError('labels is required for weighted kappa unless every label is an int')
    labels = list(labels)
    index = {label: i for i, label in enumerate(labels)}
    if len(index) != len(labels):
        raise ValueError('labels must be unique')
    unknown = [v for v in pooled if v not in index]
    if unknown:
        raise ValueError(f'values outside labels: {unknown[:5]}')
    k = len(labels)

    def weight(i: int, j: int) -> float:
        if weights is None:
            return 0.0 if i == j else 1.0
        if k < 2:
            return 0.0
        distance = abs(i - j) / (k - 1)
        return distance if weights == 'linear' else distance * distance

    ia = [index[v] for v in a]
    ib = [index[v] for v in b]
    marginal_a = Counter(ia)
    marginal_b = Counter(ib)
    joint = Counter(zip(ia, ib))
    weighted_observed = math.fsum(weight(i, j) * count for (i, j), count in joint.items()) / n
    weighted_expected = math.fsum(
        weight(i, j) * marginal_a[i] * marginal_b[j] for i in marginal_a for j in marginal_b
    ) / (n * n)
    kappa = None if weighted_expected == 0 else 1 - weighted_observed / weighted_expected
    return {'n': n, 'observed': 1 - weighted_observed, 'expected': 1 - weighted_expected, 'kappa': kappa}


def krippendorff_alpha(units: Iterable[Sequence[Any]], *, level: str = 'nominal') -> Optional[float]:
    """Krippendorff's alpha via the coincidence matrix; ``level`` is 'nominal', 'ordinal' or 'interval'."""
    if level not in _ALPHA_LEVELS:
        raise ValueError(f'level must be one of {_ALPHA_LEVELS}')
    coincidence: Counter = Counter()
    n = 0
    for unit in units:
        values = [v for v in unit if v is not None]
        m = len(values)
        if m < 2:
            continue
        n += m
        share = 1 / (m - 1)
        for i, c in enumerate(values):
            for j, k in enumerate(values):
                if i != j:
                    coincidence[(c, k)] += share
    if n < 2:
        return None
    marginal: Counter = Counter()
    for (c, _), weight in coincidence.items():
        marginal[c] += weight
    categories = list(marginal) if level == 'nominal' else sorted(marginal)
    delta = _alpha_metric(level, categories, marginal)
    observed = math.fsum(weight * delta(c, k) for (c, k), weight in coincidence.items()) / n
    expected = math.fsum(
        marginal[c] * marginal[k] * delta(c, k) for c in categories for k in categories
    ) / (n * (n - 1))
    if expected == 0:
        return None
    return 1 - observed / expected


def _alpha_metric(level: str, categories: Sequence[Any], marginal: Mapping[Any, float]) -> Callable[[Any, Any], float]:
    """Squared-difference metric for Krippendorff's alpha at the given measurement level."""
    if level == 'nominal':
        return lambda c, k: 0.0 if c == k else 1.0
    if level == 'interval':
        return lambda c, k: float((c - k) ** 2)
    position = {c: i for i, c in enumerate(categories)}
    prefix = [0.0]
    for c in categories:
        prefix.append(prefix[-1] + marginal[c])

    def ordinal(c: Any, k: Any) -> float:
        i, j = sorted((position[c], position[k]))
        between = prefix[j + 1] - prefix[i]
        return (between - (marginal[c] + marginal[k]) / 2) ** 2

    return ordinal


# --- two-sample and paired tests -----------------------------------------------------------------

def mann_whitney_u(x: Iterable[Number], y: Iterable[Number], *, method: str = 'auto') -> dict:
    """Mann-Whitney U of x over y; exact p when n1*n2 <= 400 with no ties, else a corrected normal approximation."""
    if method not in _MWU_METHODS:
        raise ValueError(f'method must be one of {_MWU_METHODS}')
    x = list(x)
    y = list(y)
    n1, n2 = len(x), len(y)
    result = {'u': None, 'u1': None, 'u2': None, 'n1': n1, 'n2': n2, 'z': None, 'p_two_sided': None, 'method': None}
    if n1 == 0 or n2 == 0:
        return result
    pooled = x + y
    u1 = math.fsum(rank(pooled)[:n1]) - n1 * (n1 + 1) / 2
    u2 = n1 * n2 - u1
    has_ties = len(set(pooled)) < len(pooled)
    if method == 'exact' and has_ties:
        raise ValueError('the exact Mann-Whitney distribution requires untied data')
    result.update(u=u1, u1=u1, u2=u2)
    if method == 'exact' or (method == 'auto' and not has_ties and n1 * n2 <= _EXACT_MWU_LIMIT):
        counts = _mann_whitney_counts(n1, n2)
        smaller = int(round(min(u1, u2)))
        lower_tail = sum(counts[:smaller + 1]) / math.comb(n1 + n2, n1)
        result.update(p_two_sided=min(1.0, 2 * lower_tail), method='exact')
        return result
    total = n1 + n2
    centre = n1 * n2 / 2
    tie_correction = _tie_term(pooled) / (total * (total - 1))
    spread = math.sqrt(max(0.0, n1 * n2 / 12 * ((total + 1) - tie_correction)))
    if spread > 0:
        z = _continuity_corrected(u1 - centre) / spread
        result.update(z=z, p_two_sided=_two_sided_normal_p(z))
    result['method'] = 'asymptotic'
    return result


def _mann_whitney_counts(n1: int, n2: int) -> list:
    """Number of x/y arrangements giving each U value 0..n1*n2 under H0 (recursion on the largest observation)."""
    rows = [[1] for _ in range(n2 + 1)]
    for a in range(1, n1 + 1):
        new_rows = [[1]]
        for b in range(1, n2 + 1):
            above = rows[b]
            left = new_rows[b - 1]
            current = []
            for u in range(a * b + 1):
                count = above[u - b] if 0 <= u - b < len(above) else 0
                if u < len(left):
                    count += left[u]
                current.append(count)
            new_rows.append(current)
        rows = new_rows
    return rows[n2]


def vargha_delaney_a12(x: Iterable[Number], y: Iterable[Number]) -> Optional[float]:
    """Vargha-Delaney A12: probability that a draw from x beats a draw from y, ties counting one half."""
    x = list(x)
    y = list(y)
    if not x or not y:
        return None
    n1 = len(x)
    u1 = math.fsum(rank(x + y)[:n1]) - n1 * (n1 + 1) / 2
    return u1 / (n1 * len(y))


def sign_test(x: Iterable[Number], y: Iterable[Number]) -> dict:
    """Exact two-sided sign test on the non-tied pairs of x and y (K ~ Binomial(n, 1/2))."""
    x = list(x)
    y = list(y)
    if len(x) != len(y):
        raise ValueError('paired sequences must have the same length')
    wins_x = sum(1 for a, b in zip(x, y) if a > b)
    wins_y = sum(1 for a, b in zip(x, y) if a < b)
    ties = len(x) - wins_x - wins_y
    n = wins_x + wins_y
    p = None
    if n:
        scale = 2 ** n
        lower = sum(math.comb(n, i) for i in range(0, wins_x + 1)) / scale
        upper = sum(math.comb(n, i) for i in range(wins_x, n + 1)) / scale
        p = min(1.0, 2 * min(lower, upper))
    return {'n': n, 'wins_x': wins_x, 'wins_y': wins_y, 'ties': ties, 'p_two_sided': p}


def wilcoxon_signed_rank(x: Iterable[Number], y: Iterable[Number]) -> dict:
    """Wilcoxon signed-rank test of x - y (zero differences dropped) with rank-biserial effect size."""
    x = list(x)
    y = list(y)
    if len(x) != len(y):
        raise ValueError('paired sequences must have the same length')
    diffs = [a - b for a, b in zip(x, y) if a != b]
    n = len(diffs)
    result = {'n': n, 'w_plus': None, 'w_minus': None, 'z': None, 'p_two_sided': None, 'rank_biserial': None}
    if n == 0:
        return result
    magnitudes = [abs(d) for d in diffs]
    ranks = rank(magnitudes)
    w_plus = math.fsum(r for r, d in zip(ranks, diffs) if d > 0)
    w_minus = math.fsum(r for r, d in zip(ranks, diffs) if d < 0)
    centre = n * (n + 1) / 4
    spread = math.sqrt(max(0.0, n * (n + 1) * (2 * n + 1) / 24 - _tie_term(magnitudes) / 48))
    result.update(w_plus=w_plus, w_minus=w_minus, rank_biserial=(w_plus - w_minus) / (w_plus + w_minus))
    if spread > 0:
        z = _continuity_corrected(w_plus - centre) / spread
        result.update(z=z, p_two_sided=_two_sided_normal_p(z))
    return result


def spearman_rho(x: Iterable[Number], y: Iterable[Number]) -> Optional[float]:
    """Spearman's rho as the Pearson correlation of average ranks; None if n < 2 or a side is constant."""
    x = list(x)
    y = list(y)
    if len(x) != len(y):
        raise ValueError('sequences must have the same length')
    if len(x) < 2:
        return None
    return _pearson(rank(x), rank(y))


# --- classification, learning gain and judge correction -------------------------------------------

def macro_f1(y_true: Iterable[Hashable], y_pred: Iterable[Optional[Hashable]], *,
             labels: Optional[Sequence[Hashable]] = None) -> dict:
    """Macro-averaged F1 with per-label precision/recall/f1/support; a None prediction is a miss without a false positive."""
    y_true = list(y_true)
    y_pred = list(y_pred)
    if len(y_true) != len(y_pred):
        raise ValueError('y_true and y_pred must have the same length')
    if labels is None:
        unique = list(dict.fromkeys(y_true))
        try:
            labels = sorted(unique)
        except TypeError:
            labels = unique
    per_label = {}
    for label in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == label and p == label)
        fp = sum(1 for t, p in zip(y_true, y_pred) if p == label and t != label)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == label and p != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_label[label] = {'precision': precision, 'recall': recall, 'f1': f1, 'support': tp + fn}
    score = mean(entry['f1'] for entry in per_label.values())
    return {'macro_f1': score, 'per_label': per_label}


def normalized_gain(pre: Number, post: Number, maximum: Number) -> Optional[float]:
    """Hake's normalized gain (post - pre) / (max - pre); None when there is no room to gain."""
    if pre >= maximum:
        return None
    return (post - pre) / (maximum - pre)


def ppi_mean(judge_unlabeled: Iterable[Number], judge_labeled: Iterable[Number], human_labeled: Iterable[Number],
             *, alpha: float = 0.05) -> dict:
    """Prediction-powered mean (Angelopoulos et al. 2023): judge mean minus the labelled rectifier, with normal CIs."""
    if not 0 < alpha < 1:
        raise ValueError('alpha must lie strictly between 0 and 1')
    judge_unlabeled = list(judge_unlabeled)
    judge_labeled = list(judge_labeled)
    human_labeled = list(human_labeled)
    if len(judge_labeled) != len(human_labeled):
        raise ValueError('judge_labeled and human_labeled must have the same length')
    n = len(human_labeled)
    big_n = len(judge_unlabeled)
    z = _NORMAL.inv_cdf(1 - alpha / 2)
    result = {'estimate': None, 'low': None, 'high': None, 'rectifier': None, 'n': n, 'N': big_n,
              'classical_estimate': None, 'classical_low': None, 'classical_high': None}
    if n == 0:
        return result
    classical = mean(human_labeled)
    result['classical_estimate'] = classical
    human_var = variance(human_labeled)
    if human_var is not None:
        half = z * math.sqrt(human_var / n)
        result.update(classical_low=classical - half, classical_high=classical + half)
    errors = [j - h for j, h in zip(judge_labeled, human_labeled)]
    rectifier = mean(errors)
    result['rectifier'] = rectifier
    if big_n == 0:
        return result
    estimate = mean(judge_unlabeled) - rectifier
    result['estimate'] = estimate
    judge_var = variance(judge_unlabeled)
    error_var = variance(errors)
    if judge_var is not None and error_var is not None:
        half = z * math.sqrt(judge_var / big_n + error_var / n)
        result.update(low=estimate - half, high=estimate + half)
    return result


def holm_correction(p_values: Iterable[float]) -> list:
    """Holm-Bonferroni step-down adjusted p-values, returned in the input order and capped at 1."""
    ps = list(p_values)
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    adjusted = [None] * m
    running = 0.0
    for step, i in enumerate(order):
        running = max(running, (m - step) * ps[i])
        adjusted[i] = min(1.0, running)
    return adjusted


# --- bootstrap confidence intervals --------------------------------------------------------------

def bootstrap_ci(values: Iterable[Any], statistic: Statistic = mean, *, n_boot: int = 1000, seed: int = 0,
                 alpha: float = 0.05) -> dict:
    """Percentile bootstrap CI of ``statistic`` over ``values``; deterministic for a given seed."""
    data = list(values)
    n = len(data)
    result = {'estimate': None, 'low': None, 'high': None, 'n': n, 'n_boot': n_boot}
    if n == 0:
        return result
    result['estimate'] = statistic(data)
    if n_boot < 1:
        return result
    rng = random.Random(seed)
    draws = [statistic(rng.choices(data, k=n)) for _ in range(n_boot)]
    result.update(low=percentile(draws, 100 * alpha / 2), high=percentile(draws, 100 * (1 - alpha / 2)))
    return result


def cluster_bootstrap_ci(clusters: Union[Iterable[Sequence[Any]], Mapping[Any, Sequence[Any]]],
                         statistic: Statistic = mean, *, n_boot: int = 1000, seed: int = 0,
                         alpha: float = 0.05) -> dict:
    """Cluster (e.g. per-lecture) percentile bootstrap: whole clusters are resampled with replacement, then concatenated."""
    groups = clusters.values() if isinstance(clusters, Mapping) else clusters
    groups = [list(group) for group in groups]
    groups = [group for group in groups if group]
    n_clusters = len(groups)
    result = {'estimate': None, 'low': None, 'high': None, 'n_clusters': n_clusters, 'n_boot': n_boot}
    if n_clusters == 0:
        return result
    result['estimate'] = statistic([value for group in groups for value in group])
    if n_boot < 1:
        return result
    rng = random.Random(seed)
    draws = []
    for _ in range(n_boot):
        sample = [value for group in rng.choices(groups, k=n_clusters) for value in group]
        draws.append(statistic(sample))
    result.update(low=percentile(draws, 100 * alpha / 2), high=percentile(draws, 100 * (1 - alpha / 2)))
    return result
