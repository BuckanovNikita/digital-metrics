"""Scientific rows, eligible population and hypothesis family for a scored split."""

import math
from collections.abc import Callable, Mapping, Sequence, Set
from dataclasses import dataclass

import pandas as pd

from .comparison import TestResult, compare_paired, validate_q
from .fixed import FixedEvaluationResult


@dataclass(frozen=True)
class ClassCounts:
    tp: int = 0
    fp: int = 0
    fn: int = 0


@dataclass(frozen=True)
class ScoredOutcome:
    """Counts and status observations over the same shared image population."""

    counts: Mapping[str, ClassCounts]
    gt_status: pd.DataFrame
    pred_status: pd.DataFrame


def _outcome(value: ScoredOutcome | FixedEvaluationResult) -> ScoredOutcome:
    if isinstance(value, ScoredOutcome):
        return value
    return ScoredOutcome(
        {
            name: ClassCounts(int(metric.tp), int(metric.fp), int(metric.fn))
            for name, metric in value.metrics.items()
        },
        value.gt_status,
        value.pred_status,
    )


POOLED_FLAG = "is_pooled"
IMPROVED = "improved"
DEGRADED = "degraded"
NOT_SIGNIFICANT = "not_significant"
UNAVAILABLE = "unavailable"

NO_GROUND_TRUTH = "no_ground_truth"
NO_PREDICTIONS = "no_predictions"
UNKNOWN_TO_BASELINE = "unknown_to_baseline"
UNKNOWN_TO_CANDIDATE = "unknown_to_candidate"
UNKNOWN_TO_BOTH = "unknown_to_both"


@dataclass(frozen=True)
class ComparisonTables:
    """Everything one split's comparison produces, ready for both report writers."""

    rows: pd.DataFrame
    excluded: pd.DataFrame
    methodology: dict[str, object]


def _rate(numerator: int, denominator: int) -> float:
    """A rate whose denominator can legitimately be zero, e.g. precision with no predictions."""
    return numerator / denominator if denominator else math.nan


def _precision(counts: ClassCounts) -> float:
    return _rate(counts.tp, counts.tp + counts.fp)


def _recall(counts: ClassCounts) -> float:
    return _rate(counts.tp, counts.tp + counts.fn)


def _verdict(delta: float, adjusted_p: float, q: float) -> str:
    """A change counts only once Benjamini-Hochberg has cleared it at the family level."""
    if math.isnan(adjusted_p) or math.isnan(delta):
        return UNAVAILABLE
    if adjusted_p > q or delta == 0:
        return NOT_SIGNIFICANT
    return IMPROVED if delta > 0 else DEGRADED


def _exclusion_reason(
    class_name: str,
    baseline_counts: ClassCounts,
    candidate_counts: ClassCounts,
    baseline_classes: Set[str],
    candidate_classes: Set[str],
) -> str | None:
    """Why a class carries no usable comparison, or None when it does."""
    in_baseline = class_name in baseline_classes
    in_candidate = class_name in candidate_classes
    if not in_baseline and not in_candidate:
        # Neither model knows the class, which is a labelling gap rather than a
        # difference between the two — calling it "only in the new model" would send a
        # reader looking for a change that no model made.
        return UNKNOWN_TO_BOTH
    if not in_baseline:
        return UNKNOWN_TO_BASELINE
    if not in_candidate:
        return UNKNOWN_TO_CANDIDATE
    if not (baseline_counts.tp + baseline_counts.fn or candidate_counts.tp + candidate_counts.fn):
        return NO_GROUND_TRUTH
    if not (baseline_counts.tp + baseline_counts.fp or candidate_counts.tp + candidate_counts.fp):
        return NO_PREDICTIONS
    return None


def _row(
    class_name: str,
    baseline_counts: ClassCounts | None,
    candidate_counts: ClassCounts | None,
    thresholds_baseline: Mapping[str, float],
    thresholds_candidate: Mapping[str, float],
    precision: TestResult,
    recall_interval: TestResult,
    recall_test: TestResult,
    *,
    is_pooled: bool,
    adjusted: tuple[float, float],
    q: float,
) -> dict[str, object]:
    return {
        "class_name": class_name,
        POOLED_FLAG: is_pooled,
        "threshold_baseline": thresholds_baseline.get(class_name, math.nan)
        if baseline_counts is not None
        else math.nan,
        "threshold_candidate": thresholds_candidate.get(class_name, math.nan)
        if candidate_counts is not None
        else math.nan,
        "tp_baseline": baseline_counts.tp if baseline_counts is not None else math.nan,
        "fp_baseline": baseline_counts.fp if baseline_counts is not None else math.nan,
        "fn_baseline": baseline_counts.fn if baseline_counts is not None else math.nan,
        "tp_candidate": candidate_counts.tp if candidate_counts is not None else math.nan,
        "fp_candidate": candidate_counts.fp if candidate_counts is not None else math.nan,
        "fn_candidate": candidate_counts.fn if candidate_counts is not None else math.nan,
        "precision_baseline": _precision(baseline_counts)
        if baseline_counts is not None
        else math.nan,
        "precision_candidate": _precision(candidate_counts)
        if candidate_counts is not None
        else math.nan,
        "precision_delta": precision.delta,
        "precision_ci_lower": precision.ci_lower,
        "precision_ci_upper": precision.ci_upper,
        "precision_p_value": precision.p_value,
        "precision_p_bh": adjusted[0],
        "precision_verdict": _verdict(
            precision.delta, precision.p_value if is_pooled else adjusted[0], q
        ),
        "recall_baseline": _recall(baseline_counts) if baseline_counts is not None else math.nan,
        "recall_candidate": _recall(candidate_counts) if candidate_counts is not None else math.nan,
        # The delta comes from McNemar's paired means, which is the test that decides the
        # verdict; the bootstrap supplies the interval around it.
        "recall_delta": recall_test.delta,
        "recall_ci_lower": recall_interval.ci_lower,
        "recall_ci_upper": recall_interval.ci_upper,
        "recall_p_value": recall_test.p_value,
        "recall_p_bh": adjusted[1],
        "recall_verdict": _verdict(
            recall_test.delta, recall_test.p_value if is_pooled else adjusted[1], q
        ),
    }


def _pooled_counts(counts: Mapping[str, ClassCounts], compared: Sequence[str]) -> ClassCounts:
    return ClassCounts(
        tp=sum(counts.get(name, ClassCounts()).tp for name in compared),
        fp=sum(counts.get(name, ClassCounts()).fp for name in compared),
        fn=sum(counts.get(name, ClassCounts()).fn for name in compared),
    )


def compare_outcomes(
    baseline: ScoredOutcome | FixedEvaluationResult,
    candidate: ScoredOutcome | FixedEvaluationResult,
    *,
    thresholds_baseline: Mapping[str, float],
    thresholds_candidate: Mapping[str, float],
    images: Sequence[str],
    baseline_classes: Set[str] | None = None,
    candidate_classes: Set[str] | None = None,
    q: float = 0.05,
    iterations: int = 10_000,
    seed: int = 0,
    observe_class: Callable[[str | None], None] | None = None,
    diagnostic: Callable[[str], None] | None = None,
    summary: Callable[[str], None] | None = None,
) -> ComparisonTables:
    """Compare two scored outcomes of one split, class by class and then pooled.

    ``baseline_classes``/``candidate_classes`` are the checkpoints' own vocabularies. A
    class one model cannot predict retains the supporting model's metrics and missing
    values for the other model. Statistical tests and pooled statistics use only shared
    eligible classes; exclusions explain noncomparability rather than hide metrics.
    ``observe_class`` receives each class before computation and None after the
    class loop; diagnostics are warnings and the final summary is informational.
    """
    validate_q(q)
    baseline, candidate = _outcome(baseline), _outcome(candidate)
    scope = set(images)
    if len(scope) != len(images):
        raise ValueError("Comparison image scope must contain distinct image names")
    for role, outcome in (("baseline", baseline), ("candidate", candidate)):
        for status in (outcome.gt_status, outcome.pred_status):
            if not status["image_name"].isin(scope).all():
                raise ValueError(f"{role} status rows lie outside the comparison image scope")
    compared: list[str] = []
    excluded_rows: list[dict[str, str]] = []
    known_to_baseline = baseline_classes if baseline_classes is not None else set(baseline.counts)
    known_to_candidate = (
        candidate_classes if candidate_classes is not None else set(candidate.counts)
    )

    display_classes = sorted(
        set(baseline.counts) | set(candidate.counts) | known_to_baseline | known_to_candidate
    )
    for class_name in display_classes:
        reason = _exclusion_reason(
            class_name,
            baseline.counts.get(class_name, ClassCounts()),
            candidate.counts.get(class_name, ClassCounts()),
            known_to_baseline,
            known_to_candidate,
        )
        if reason is None:
            compared.append(class_name)
        else:
            excluded_rows.append({"class_name": class_name, "reason": reason})

    remaining = iter(display_classes)

    def announce(next_class: str | None) -> None:
        if observe_class is not None:
            for name in remaining:
                observe_class(name)
                if name == next_class:
                    return
            if next_class is None:
                observe_class(None)

    tests = compare_paired(
        baseline.gt_status,
        baseline.pred_status,
        candidate.gt_status,
        candidate.pred_status,
        images,
        classes=compared,
        iterations=iterations,
        seed=seed,
        q=q,
        diagnostic=diagnostic,
        observe_class=announce if observe_class is not None else None,
    )
    unavailable = TestResult(delta=math.nan, p_value=math.nan, n_baseline=0, n_candidate=0)
    adjusted = tests.adjusted.adjusted_p_values
    half = len(compared)
    adjusted_pairs = {name: (adjusted[i], adjusted[i + half]) for i, name in enumerate(compared)}
    rows: list[dict[str, object]] = []
    for class_name in display_classes:
        tests_for_class = tests.by_class.get(class_name)
        precision = tests_for_class.precision if tests_for_class else unavailable
        recall_interval = tests_for_class.recall_interval if tests_for_class else unavailable
        recall_test = tests_for_class.recall if tests_for_class else unavailable
        rows.append(
            _row(
                class_name,
                baseline.counts.get(class_name, ClassCounts())
                if class_name in known_to_baseline
                else None,
                candidate.counts.get(class_name, ClassCounts())
                if class_name in known_to_candidate
                else None,
                thresholds_baseline,
                thresholds_candidate,
                precision,
                recall_interval,
                recall_test,
                is_pooled=False,
                adjusted=adjusted_pairs.get(class_name, (math.nan, math.nan)),
                q=q,
            )
        )

    family_size = sum(math.isfinite(p) for p in adjusted)
    pooled = _row(
        "pooled",
        _pooled_counts(baseline.counts, compared) if compared else None,
        _pooled_counts(candidate.counts, compared) if compared else None,
        {},
        {},
        tests.pooled.precision,
        tests.pooled.recall_interval,
        tests.pooled.recall,
        is_pooled=True,
        adjusted=(math.nan, math.nan),
        q=q,
    )
    frame = pd.DataFrame([*rows, pooled])

    methodology: dict[str, object] = {
        "precision_test": "image_bootstrap",
        "recall_test": "exact_mcnemar_image_bootstrap_interval",
        "multiple_testing": "benjamini_hochberg",
        "family_size": family_size,
        "q": q,
        "bootstrap_iterations": iterations,
        "seed": seed,
        "images": len(images),
        "classes_compared": len(compared),
        "pooled_classes": list(compared),
        "display_population": "Union of model vocabularies and scored classes",
        "pooled_population": "Shared statistically eligible classes",
        "classes_excluded": len(excluded_rows),
    }
    if summary is not None:
        summary(
            f"Comparison assembled: {len(compared)} classes compared, "
            f"{len(excluded_rows)} excluded, BH family of {family_size}"
        )
    return ComparisonTables(
        rows=frame,
        excluded=pd.DataFrame(excluded_rows, columns=["class_name", "reason"]),
        methodology=methodology,
    )
