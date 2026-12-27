"""Scores for the evaluation. Pure functions, no database."""
import math
import random
from collections import Counter
from math import comb


def accuracy(labels: list, preds: list) -> float:
    return sum(a == b for a, b in zip(labels, preds)) / len(labels) if labels else math.nan


def wilson(hits: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95 % interval of a share; sound for small samples."""
    if not total:
        return math.nan, math.nan
    p = hits / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return centre - half, centre + half


def per_class(labels: list, preds: list) -> dict[str, dict]:
    """Precision, recall, F1 and support (number of labelled jobs) of every class named in labels or preds."""
    scores = {}
    for cls in sorted({*labels, *preds}, key=str):
        tp = sum(a == cls and b == cls for a, b in zip(labels, preds))
        fp = sum(a != cls and b == cls for a, b in zip(labels, preds))
        fn = sum(a == cls and b != cls for a, b in zip(labels, preds))
        precision = tp / (tp + fp) if tp + fp else math.nan
        recall = tp / (tp + fn) if tp + fn else math.nan
        f1 = 2 * precision * recall / (precision + recall) if tp else (0.0 if tp + fp + fn else math.nan)
        scores[str(cls)] = {'precision': precision, 'recall': recall, 'f1': f1, 'support': tp + fn}
    return scores


def macro_f1(scores: dict[str, dict]) -> float:
    """Mean F1 over the classes that have labelled jobs."""
    values = [s['f1'] for s in scores.values() if s['support'] and not math.isnan(s['f1'])]
    return sum(values) / len(values) if values else math.nan


def confusion(labels: list, preds: list) -> dict[str, dict[str, int]]:
    table: dict[str, Counter] = {}
    for a, b in zip(labels, preds):
        table.setdefault(str(a), Counter())[str(b)] += 1
    return {a: dict(row) for a, row in sorted(table.items())}


def kappa(labels: list, preds: list) -> float:
    """Agreement beyond chance (Cohen); 0 is a coin toss, 1 is perfect."""
    n = len(labels)
    if not n:
        return math.nan
    observed = accuracy(labels, preds)
    a, b = Counter(labels), Counter(preds)
    expected = sum(a[c] * b[c] for c in a) / (n * n)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def mcnemar(correct_a: list[bool], correct_b: list[bool]) -> float:
    """Exact two-sided p value that two runs are equally good on the same jobs."""
    only_a = sum(a and not b for a, b in zip(correct_a, correct_b))
    only_b = sum(b and not a for a, b in zip(correct_a, correct_b))
    n = only_a + only_b
    if not n:
        return 1.0
    tail = sum(comb(n, k) for k in range(min(only_a, only_b) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def paired_bootstrap(correct_a: list[bool], correct_b: list[bool], rounds: int = 2000, seed: int = 7) -> tuple[float, float, float]:
    """Accuracy of b minus accuracy of a with a 95 % interval, resampling the same jobs for both."""
    n = len(correct_a)
    if not n:
        return math.nan, math.nan, math.nan
    diffs = [int(b) - int(a) for a, b in zip(correct_a, correct_b)]
    rng = random.Random(seed)
    means = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(rounds))
    return sum(diffs) / n, means[int(0.025 * rounds)], means[int(0.975 * rounds) - 1]


def calibration(confidences: list[float], correct: list[bool], bins: int = 5) -> tuple[float, list[dict]]:
    """Expected calibration error and the table behind it: does 'confidence 0.9' mean right in 9 of 10 cases?"""
    rows, error, n = [], 0.0, len(confidences)
    for i in range(bins):
        low, high = i / bins, (i + 1) / bins
        members = [ok for c, ok in zip(confidences, correct) if low <= c < high or (i == bins - 1 and c == 1)]
        if members:
            mean_conf = sum(c for c in confidences if low <= c < high or (i == bins - 1 and c == 1)) / len(members)
            hit = sum(members) / len(members)
            error += len(members) / n * abs(mean_conf - hit)
            rows.append({'from': low, 'to': high, 'n': len(members), 'confidence': mean_conf, 'accuracy': hit})
    return (error if n else math.nan), rows


def set_scores(truth: list[set], found: list[set]) -> dict[str, float]:
    """Micro precision, recall and F1 over jobs, each with a set of skills."""
    tp = sum(len(a & b) for a, b in zip(truth, found))
    fp = sum(len(b - a) for a, b in zip(truth, found))
    fn = sum(len(a - b) for a, b in zip(truth, found))
    precision = tp / (tp + fp) if tp + fp else math.nan
    recall = tp / (tp + fn) if tp + fn else math.nan
    f1 = 2 * precision * recall / (precision + recall) if tp else (0.0 if tp + fp + fn else math.nan)
    return {'precision': precision, 'recall': recall, 'f1': f1}


def flip_rate(runs: list[dict]) -> float:
    """Share of items that did not get the same answer in every run."""
    keys = set.intersection(*(set(r) for r in runs)) if runs else set()
    return sum(len({r[k] for r in runs}) > 1 for k in keys) / len(keys) if keys else math.nan
