"""Counts, rate summaries and plot data over an explicitly selected population."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from math import isnan
from numbers import Integral
from typing import Literal

import pandas as pd

from .protocol import ClassCounts
from .scoring import PRObservation
from .types import PredictMatch


def mean_available_ap(values: Iterable[float | None]) -> float | None:
    """Average selected AP values in order with Python's sum, skipping None and NaN."""
    available = [value for value in values if value is not None and not isnan(value)]
    return sum(available) / len(available) if available else None


@dataclass(frozen=True)
class DetectionRates:
    precision: float
    recall: float
    fscore: float
    support: int


@dataclass(frozen=True)
class MatchSummary:
    counts: dict[str, ClassCounts]
    total: ClassCounts
    by_class: dict[str, DetectionRates]
    micro: DetectionRates
    macro: DetectionRates
    weighted: DetectionRates
    accuracy: float


def _rates(counts: ClassCounts, beta: float) -> DetectionRates:
    tp, fp, fn = counts.tp, counts.fp, counts.fn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    fscore = (1 + beta**2) * precision * recall / max(beta**2 * precision + recall, 1e-6)
    return DetectionRates(precision, recall, fscore, tp + fn)


def summarize_matches(
    matches: Iterable[PredictMatch], classes: Sequence[str], *, beta: float = 1.0
) -> MatchSummary:
    """Summarize selected detections; zero denominators on this surface produce zero."""
    tallies = {name: [0, 0, 0] for name in classes}
    for match in matches:
        status = match.type
        label = match.gt_label if status == "FN" else match.pred_label
        if label in tallies:
            tallies[label][{"TP": 0, "FP": 1, "FN": 2}[status]] += 1
    counts = {name: ClassCounts(*values) for name, values in tallies.items()}
    total = ClassCounts(*(sum(values[i] for values in tallies.values()) for i in range(3)))
    by_class = {name: _rates(row, beta) for name, row in counts.items()}
    micro = _rates(total, beta)

    def average(weights: list[int]) -> DetectionRates:
        denominator = sum(weights)
        rows = list(by_class.values())

        def mean(values: Iterable[float]) -> float:
            return (
                sum(value * w for value, w in zip(values, weights, strict=True)) / denominator
                if denominator
                else 0.0
            )

        return DetectionRates(
            mean(row.precision for row in rows),
            mean(row.recall for row in rows),
            mean(row.fscore for row in rows),
            micro.support,
        )

    observed = total.tp + total.fp + total.fn
    return MatchSummary(
        counts,
        total,
        by_class,
        micro,
        average([1] * len(counts)),
        average([row.support for row in by_class.values()]),
        total.tp / observed if observed else 0.0,
    )


@dataclass(frozen=True)
class ConfusionValues:
    counts: list[list[int]]
    denominators: list[list[int]]
    values: list[list[float | int]]


def normalize_confusion(
    matrix: Iterable[Iterable[int]], normalization: Literal["raw", "row", "column", "global"]
) -> ConfusionValues:
    """Preserve integer counts and expose per-cell denominators and percentages."""
    if normalization not in ("raw", "row", "column", "global"):
        raise ValueError(f"Unknown normalization: {normalization!r}")
    rows = [list(row) for row in matrix]
    if any(len(row) != len(rows) for row in rows):
        raise ValueError("Confusion matrix must be square")
    if any(
        not isinstance(n, Integral) or isinstance(n, bool) or n < 0 for row in rows for n in row
    ):
        raise ValueError("Confusion counts must be nonnegative integers")
    counts = [[int(n) for n in row] for row in rows]
    row_sums = [sum(row) for row in counts]
    column_sums = [sum(column) for column in zip(*counts, strict=True)]
    total = sum(row_sums)
    denominators = [
        [
            row_sums[i]
            if normalization == "row"
            else column_sums[j]
            if normalization == "column"
            else total
            for j in range(len(rows))
        ]
        for i in range(len(rows))
    ]
    values = [
        [
            n if normalization == "raw" else 100 * n / d if d else 0
            for n, d in zip(row, ds, strict=True)
        ]
        for row, ds in zip(counts, denominators, strict=True)
    ]
    return ConfusionValues(counts, denominators, values)


@dataclass(frozen=True)
class PRTrace:
    class_name: str
    integration_method: str
    ap50: float | None
    gt_count: int
    samples: list[tuple[float, float, float, int, int]]


def pr_trace(curve: PRObservation) -> PRTrace:
    """Ordered (recall, precision, confidence, cumulative TP, cumulative FP) samples."""
    samples = (
        list(zip(curve.recall, curve.precision, curve.confidence, curve.tp, curve.fp, strict=True))
        if curve.gt_count
        else []
    )
    ap = (curve.ap50 if curve.recall else 0.0) if curve.gt_count else None
    return PRTrace(curve.class_name, curve.integration_method, ap, curve.gt_count, samples)


@dataclass(frozen=True)
class ComparisonSummary:
    headline: dict[str, float]
    degraded: pd.DataFrame


def summarize_comparison(rows: pd.DataFrame) -> ComparisonSummary:
    """Count class hypotheses and significant changes and retain available pooled deltas."""
    per_class = rows.loc[~rows["is_pooled"]]
    pooled = rows.loc[rows["is_pooled"]]
    headline: dict[str, float] = {}
    tested = pd.Series(data=False, index=per_class.index)
    degraded = pd.Series(data=False, index=per_class.index)
    for metric in ("precision", "recall"):
        verdict = per_class[f"{metric}_verdict"]
        degraded |= verdict.eq("degraded")
        tested |= per_class[f"{metric}_p_bh"].notna()
        for direction in ("degraded", "improved"):
            headline[f"{direction}_{metric}"] = float(verdict.eq(direction).sum())
        if not pooled.empty and pd.notna(delta := pooled[f"{metric}_delta"].iloc[0]):
            headline[f"pooled_delta_{metric}"] = float(delta)
    headline["classes_tested"] = float(tested.sum())
    headline["classes_excluded"] = float((~tested).sum())
    return ComparisonSummary(headline, per_class[degraded].copy())
