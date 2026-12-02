from collections.abc import Hashable

import numpy as np
from pydantic import BaseModel, ConfigDict, computed_field, field_validator
from pydantic.fields import Field

from .ci import calculate_confidence_interval
from .validation import is_real_score_scalar


class PredictMatch(BaseModel):
    """A single pred→GT matching record produced by box matching."""

    model_config = ConfigDict(arbitrary_types_allowed=True, validate_assignment=True)

    pred_label: str
    gt_label: str
    pred_index: Hashable
    gt_index: Hashable
    confidence: float
    iou: float | None = None
    """IoU between the prediction and the ground-truth box it is associated with
    (``gt_index``).  ``None`` when there is no associated box: a ``background``
    false positive (``gt_index == -1``) or a false negative (``pred_index == -1``)."""

    @field_validator("confidence", mode="before")
    @classmethod
    def _float32_confidence(cls, value: object) -> float:
        if not is_real_score_scalar(value):
            raise ValueError("Prediction confidence must be a real scalar.")
        try:
            with np.errstate(over="ignore", under="ignore"):
                score = float(np.asarray(value).astype(np.float32))
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Prediction confidence must convert to float32.") from exc
        if not 0 <= score <= 1:
            raise ValueError("Prediction confidence must be finite and in [0, 1].")
        return score

    @computed_field  # type: ignore[prop-decorator]
    @property
    def type(self) -> str:
        if self.pred_label == self.gt_label:
            return "TP"
        elif self.pred_label == "background":
            return "FN"
        else:
            return "FP"


class DetectionMetrics(BaseModel):
    """Per-class detection metrics produced by an external backend.

    Returned by :func:`metrics.compute_detection_metrics` for either backend
    (``ultralytics`` or ``torchmetrics``).

    ``precision``/``recall``/``f1`` are read at IoU 0.50 at the operating point
    that maximises F1 (the way YOLO reads its headline numbers); the exact curve
    and operating point are backend-specific (Ultralytics' 1000-point smoothed
    curve at a single global threshold vs. torchmetrics' 101-point COCO curve per
    class). ``ap50``/``ap75`` are AP at IoU 0.50/0.75 and ``ap50_95`` is the mean
    AP over the ten COCO IoU thresholds (0.50…0.95).
    """

    tp: int | None = None
    fp: int | None = None
    fn: int | None = None

    precision: float
    recall: float
    f1: float
    ap50: float
    ap75: float
    ap50_95: float


class Metrics(BaseModel):
    """Per-class detection metrics."""

    model_config = ConfigDict(frozen=False)

    counts_observed: bool = True
    tp: float = Field(default=0)
    fp: float = Field(default=0)
    fn: float = Field(default=0)
    confidence: float = Field(default=0)
    ap50: float = Field(default=0)
    ap75: float = Field(default=0)
    ap50_95: float = Field(default=0)
    cohen_kappa: float = Field(default=0)

    def _wilson_interval(self, errors: float, confidence_level: float = 0.95) -> tuple[float, float]:
        """Wilson bounds of TP against ``errors`` (FP or FN); NaN when counts are not observed."""
        if not self.counts_observed:
            return float("nan"), float("nan")
        return calculate_confidence_interval(self.tp, self.tp + errors, confidence_level=confidence_level)

    # Read current mutable counts every time, including during serialization.
    @property
    def _precision_ci(self) -> tuple[float, float]:
        return self._wilson_interval(self.fp)

    @property
    def _recall_ci(self) -> tuple[float, float]:
        return self._wilson_interval(self.fn)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def precision(self) -> float:
        return self.tp / max(self.tp + self.fp, 1e-6)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def recall(self) -> float:
        return self.tp / max(self.tp + self.fn, 1e-6)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def f1_score(self) -> float:
        return 2.0 * self.precision * self.recall / max(self.precision + self.recall, 1e-6)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def perebrak(self) -> float:
        return 1.0 - self.precision

    @computed_field  # type: ignore[prop-decorator]
    @property
    def nedobrak(self) -> float:
        return 1.0 - self.recall

    @computed_field  # type: ignore[prop-decorator]
    @property
    def precision_ci_lower(self) -> float:
        return self._precision_ci[0]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def precision_ci_upper(self) -> float:
        return self._precision_ci[1]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def recall_ci_lower(self) -> float:
        return self._recall_ci[0]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def recall_ci_upper(self) -> float:
        return self._recall_ci[1]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def perebrak_ci_lower(self) -> float:
        return 1.0 - self.precision_ci_upper

    @computed_field  # type: ignore[prop-decorator]
    @property
    def perebrak_ci_upper(self) -> float:
        return 1.0 - self.precision_ci_lower

    @computed_field  # type: ignore[prop-decorator]
    @property
    def nedobrak_ci_lower(self) -> float:
        return 1.0 - self.recall_ci_upper

    @computed_field  # type: ignore[prop-decorator]
    @property
    def nedobrak_ci_upper(self) -> float:
        return 1.0 - self.recall_ci_lower
