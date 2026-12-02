"""Frame preparation for native calibration, fixed scoring and unfiltered AP."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Literal

import numpy as np
import pandas as pd

from .calibration import ConfidenceCalibrator
from .matching import MatchingStrategy, compute_iou_matrix, find_duplicates_bboxes, match_boxes
from .preprocess import PredictionPreprocessor
from .scoring import ConfidenceOptimization
from .validation import (
    AP_CONFIDENCE_ORDER,
    BBOX_COLS,
    arrow_decimal_confidence,
    normalize_image_ids,
    numeric_confidence,
    validate_dataframes,
    validate_iou,
    validate_option,
)


@dataclass(frozen=True)
class PreparedEvaluation:
    """Scoped source copies and their identified prepared and AP populations."""

    images: list[str]
    source_ground_truth: pd.DataFrame
    source_predictions: pd.DataFrame
    ground_truth: pd.DataFrame
    predictions: pd.DataFrame
    ap_predictions: pd.DataFrame
    excluded_ground_truth: dict[str, str]
    excluded_predictions: dict[str, str]

    @property
    def reason_counts(self) -> dict[str, int]:
        return dict(
            Counter((*self.excluded_ground_truth.values(), *self.excluded_predictions.values()))
        )


def assign_source_ids(
    frame: pd.DataFrame, *, row_type: Literal["ground_truth", "prediction"]
) -> pd.DataFrame:
    """Keep supplied occurrence IDs or assign stable positional IDs before scoping."""
    result = frame.copy()
    if "source_row_id" in result:
        ids = result["source_row_id"]
        if ids.isna().any() or ids.astype(str).duplicated().any():
            raise ValueError("source_row_id must be unique and nonmissing")
        result["source_row_id"] = ids.astype(str)
    else:
        prefix = "gt" if row_type == "ground_truth" else "pred"
        result["source_row_id"] = [f"{prefix}:{n}" for n in range(len(result))]
    if "object_id" not in result:
        result["object_id"] = result["source_row_id"]
    return result


def _prediction_geometry(predictions: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    boxes = predictions[BBOX_COLS]
    # Classify a literal 'nan' or infinity as nonfinite. Invalid text gets a
    # separate reason even when another coordinate on that row is nonfinite.
    nonnumeric = np.zeros(len(boxes), dtype=bool)
    try:
        values = boxes.to_numpy(dtype=float, na_value=np.nan)
    except (ValueError, TypeError):
        values = np.full(boxes.shape, np.nan)
        for i, row in enumerate(boxes.itertuples(index=False, name=None)):
            for j, value in enumerate(row):
                try:
                    values[i, j] = float(value)
                except (ValueError, TypeError):
                    nonnumeric[i] = True
    reasons = np.select(
        [
            boxes.isna().any(axis=1).to_numpy(),
            nonnumeric,
            ~np.isfinite(values).all(axis=1),
            (values[:, 2:] < values[:, :2]).any(axis=1),
            (values[:, 2:] == values[:, :2]).any(axis=1),
        ],
        ["missing", "nonnumeric", "nonfinite", "reversed_corners", "zero_area"],
        default="",
    )
    invalid = reasons != ""
    # Mask recoverable geometry while checking labels and confidences on every
    # source row. An invalid box must never conceal a hard validation failure.
    values = values.copy()
    values[invalid] = (0, 0, 1, 1)
    numeric = predictions.assign(**{col: values[:, i] for i, col in enumerate(BBOX_COLS)})
    excluded = {
        str(key): f"invalid_geometry:{reason}"
        for key, reason in zip(predictions["source_row_id"][invalid], reasons[invalid], strict=True)
    }
    return numeric, excluded


def _source_ap_scores(
    scores: pd.Series,
    image_names: pd.Series,
    ground_truth_images: pd.Series,
    requested_images: pd.Series,
) -> pd.Series:
    """Parse only string scores, preserving the original representation of peer values."""
    if pd.api.types.is_numeric_dtype(scores.dtype):
        return scores
    observed = scores
    if isinstance(scores.dtype, pd.CategoricalDtype):
        # Decide once across geometry-valid evaluation rows. A split is a view
        # of this population; an unrelated prediction cannot change its order.
        observed = scores[
            image_names.isin(ground_truth_images) | image_names.isin(requested_images)
        ]
    if not any(isinstance(value, str) for value in observed):
        return scores
    return pd.Series(
        [float(value) if isinstance(value, str) else value for value in scores],
        index=scores.index,
        name=scores.name,
        dtype=object,
    )


def _normalize_ap_confidence(ap_preds: pd.DataFrame, source: pd.Series) -> None:
    """Apply the historical float64 AP order while retaining distinct exact scores."""
    keys = ap_preds["confidence"]
    if source.dtype == object and keys.dtype == object:
        scoped = source.loc[keys.index]
        float_order_types = (int, float, str, bytes, Decimal, Fraction, np.longdouble)
        if not all(isinstance(v, float_order_types) for v in scoped):
            # Parse text now, but retain typed numeric scalars until AP selects
            # the class and image population that will actually be ranked.
            ap_preds["confidence"] = pd.Series(
                [float(v) if isinstance(v, (str, bytes)) else v for v in scoped],
                index=keys.index,
                dtype=object,
            )
            ap_preds.attrs[AP_CONFIDENCE_ORDER] = "normalized_object"
            return
    elif isinstance(keys.dtype, pd.ArrowDtype) and keys.dtype.kind == "f":
        # Normalize AP after preprocessing so narrow filters keep source precision.
        ap_preds["confidence"] = keys.astype(float)
        return
    elif not (
        isinstance(source.dtype, (pd.CategoricalDtype, pd.SparseDtype))
        or arrow_decimal_confidence(source)
        or (isinstance(keys.dtype, np.dtype) and keys.dtype.kind == "f" and keys.dtype.itemsize > 8)
    ):
        return

    rounded = keys.astype(float)
    # pandas uniqueness can narrow extended floats. Compare the original
    # numeric scalars, including sparse fill values, at their own precision.
    if rounded.nunique() != len(set(keys)):
        ap_preds.attrs[AP_CONFIDENCE_ORDER] = "normalized"
    else:
        ap_preds["confidence"] = rounded


def prepare_evaluation(
    ground_truth: pd.DataFrame,
    predictions: pd.DataFrame,
    *,
    images: Sequence[str],
    split: str | None = None,
    deduplicate: bool = False,
    conf_threshold: float | None = None,
    nms_containment_threshold: float | None = None,
    nms_iou_threshold: float | None = None,
    confidence_representation: Literal["normalized", "source"] = "normalized",
) -> PreparedEvaluation:
    """Prepare an explicit image population and preserve each source occurrence.

    When supplied, 'split' selects GT rows within the scope (e.g. validation
    replay). Training and other named splits may reuse images; validation and
    test ownership must be disjoint when the input supplies both split labels.
    Use confidence_representation="source" to keep the source numeric dtype for
    ranking. Text is parsed into numeric scalars. AP retains raw byte spellings
    for the historical byte ordering.
    """
    validate_option(
        "confidence_representation", confidence_representation, ("normalized", "source")
    )
    preserve_dtype = confidence_representation == "source"
    src_gt = assign_source_ids(ground_truth, row_type="ground_truth")
    src_preds = assign_source_ids(predictions, row_type="prediction")
    src_gt, src_preds, scope = normalize_image_ids(
        src_gt, src_preds, pd.DataFrame({"image_name": list(images)})
    )
    if scope["image_name"].duplicated().any():
        raise ValueError("Image scope must contain distinct image names")
    if "split" in src_gt:
        val = set(src_gt.loc[src_gt["split"] == "val", "image_name"])
        test = set(src_gt.loc[src_gt["split"] == "test", "image_name"])
        if val & test:
            raise ValueError(f"Validation and test images overlap: {sorted(val & test)}")
    src_gt = src_gt.reset_index(drop=True)
    src_preds = src_preds.reset_index(drop=True)
    numeric, excluded_preds = _prediction_geometry(src_preds)
    validate_dataframes(numeric, src_gt)
    numeric["confidence"] = numeric_confidence(
        numeric["confidence"], prepare=True, preserve_dtype=preserve_dtype
    )
    ap_preds = numeric[~numeric["source_row_id"].isin(excluded_preds)].copy()
    processor = PredictionPreprocessor(
        conf_threshold=conf_threshold,
        nms_containment_threshold=nms_containment_threshold,
        nms_iou_threshold=nms_iou_threshold,
    )
    operating = ap_preds
    source_ap_scores = None
    if preserve_dtype:
        source_ap_scores = _source_ap_scores(
            src_preds.loc[ap_preds.index, "confidence"],
            ap_preds["image_name"],
            src_gt["image_name"],
            scope["image_name"],
        )
        if conf_threshold is not None and isinstance(source_ap_scores.dtype, pd.CategoricalDtype):
            operating = ap_preds.assign(confidence=source_ap_scores)
    elif conf_threshold is not None and arrow_decimal_confidence(ap_preds["confidence"]):
        # Python Decimal compares to the exact float threshold. Arrow's native
        # comparison promotes both operands to double in source mode.
        operating = ap_preds.assign(confidence=ap_preds["confidence"].astype(object))
    kept = processor.process(operating)
    if isinstance(kept["confidence"].dtype, pd.CategoricalDtype):
        # Return the numeric operating scores after applying the categorical filter.
        kept = ap_preds.loc[kept.index]
    prepared_preds = kept.reset_index(drop=True)
    for source_id in ap_preds.loc[
        ~ap_preds["source_row_id"].isin(prepared_preds["source_row_id"]), "source_row_id"
    ]:
        excluded_preds[source_id] = "prediction_preprocessing"

    # Matching indices identify rows of the full prepared prediction table.
    # Select a split after preprocessing so replaying a split can join those IDs.
    src_preds = src_preds[src_preds["image_name"].isin(scope["image_name"])].copy()
    scoped_ids = set(src_preds["source_row_id"])
    excluded_preds = {key: value for key, value in excluded_preds.items() if key in scoped_ids}
    prepared_preds = prepared_preds[prepared_preds["source_row_id"].isin(scoped_ids)].copy()
    ap_preds = ap_preds[ap_preds["source_row_id"].isin(scoped_ids)].copy()

    ap_preds.attrs.pop(AP_CONFIDENCE_ORDER, None)
    if source_ap_scores is not None:
        ap_preds["confidence"] = source_ap_scores.loc[ap_preds.index]
    else:
        _normalize_ap_confidence(ap_preds, src_preds["confidence"])

    duplicates: list[int] = []
    if deduplicate:
        for _, group in src_gt.dropna(subset=BBOX_COLS).groupby("image_name", sort=False):
            boxes = group[BBOX_COLS].to_numpy(dtype=float)
            positions, _ = find_duplicates_bboxes(compute_iou_matrix(boxes, boxes))
            duplicates.extend(group.iloc[positions].index)
    if split is not None:
        if "split" not in src_gt or split not in set(src_gt["split"].dropna()):
            raise ValueError(f"Unknown ground-truth split {split!r}")
        src_gt = src_gt[src_gt["split"] == split]
        unknown = set(scope["image_name"]) - set(src_gt["image_name"])
        if unknown:
            raise ValueError(
                f"Image scope contains images outside split {split!r}: {sorted(unknown)}"
            )
    src_gt = src_gt[src_gt["image_name"].isin(scope["image_name"])].copy()
    removed = src_gt.index.isin(duplicates)
    excluded_gt = dict.fromkeys(src_gt.loc[removed, "source_row_id"], "duplicate_ground_truth")
    prepared_gt = src_gt.loc[~removed].reset_index(drop=True)
    return PreparedEvaluation(
        scope["image_name"].tolist(),
        src_gt,
        src_preds,
        prepared_gt,
        prepared_preds,
        ap_preds,
        excluded_gt,
        excluded_preds,
    )


def calibrate_frames(
    prepared: PreparedEvaluation,
    *,
    classes: Sequence[str],
    iou_threshold: float = 0.5,
    matching_strategy: MatchingStrategy = "greedy",
    confidence_optimization: ConfidenceOptimization = "per_class",
) -> dict[str, float]:
    """Fit thresholds once using only the supplied calibration population."""
    validate_iou(iou_threshold)
    validate_option("matching_strategy", matching_strategy, ("greedy", "iou_prior", "hungarian"))
    validate_option("confidence_optimization", confidence_optimization, ("per_class", "global"))
    scope = set(prepared.images)
    if (
        not scope
        or len(scope) != len(prepared.images)
        or scope != set(prepared.source_ground_truth["image_name"])
    ):
        raise ValueError("Calibration image scope must match its source ground-truth population")
    if prepared.ground_truth.empty or any(
        not frame["image_name"].isin(scope).all()
        for frame in (prepared.ground_truth, prepared.predictions)
    ):
        raise ValueError(
            "Calibration requires prepared ground truth and predictions in its image scope"
        )
    matches = match_boxes(
        prepared.ground_truth,
        prepared.predictions,
        iou_threshold,
        strategy=matching_strategy,
        split_image_names=prepared.images,
    )
    return ConfidenceCalibrator(
        classes=list(classes),
        iou_threshold=iou_threshold,
        matching_strategy=matching_strategy,
        confidence_optimization=confidence_optimization,
    ).find_from_matches(matches)
