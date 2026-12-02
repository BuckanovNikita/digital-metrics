"""Input validation shared by the orchestrator and the scoring engines.

A tiny foundation module (depends only on pandas) so both
:class:`~metrics.evaluation.Evaluation` and the engines in ``engines/`` can
validate ground-truth / prediction DataFrames without importing each other.
"""

import math
from collections.abc import Sequence

import numpy as np
import numpy.typing as npt
import pandas as pd

REQUIRED_COLS_GT = {
    "image_name",
    "instance_label",
    "bbox_x_tl",
    "bbox_y_tl",
    "bbox_x_br",
    "bbox_y_br",
}
REQUIRED_COLS_PREDS = {
    "image_name",
    "instance_label",
    "bbox_x_tl",
    "bbox_y_tl",
    "bbox_x_br",
    "bbox_y_br",
    "confidence",
}

BBOX_COLS = ["bbox_x_tl", "bbox_y_tl", "bbox_x_br", "bbox_y_br"]


def validate_option(name: str, value: str, allowed: Sequence[str]) -> None:
    if value not in allowed:
        raise ValueError(f"{name} must be one of {tuple(allowed)}, got {value!r}.")


def validate_matching_strategy(value: str) -> None:
    validate_option("matching_strategy", value, ("greedy", "iou_prior", "hungarian"))


def validate_ap_method(value: str) -> None:
    validate_option("ap_method", value, ("interp", "continuous"))


def in_unit_interval(value: float) -> bool:
    return math.isfinite(value) and 0 <= value <= 1


def validate_iou(value: float) -> None:
    if not in_unit_interval(value):
        raise ValueError("iou_threshold must be finite and in [0, 1].")


def normalize_image_ids(*frames: pd.DataFrame) -> tuple[pd.DataFrame, ...]:
    """Copy frames and normalize image IDs; reject lossy collisions across inputs."""
    originals: dict[str, object] = {}
    result: list[pd.DataFrame] = []
    for frame in frames:
        for value in frame["image_name"].unique():
            if pd.isna(value):
                raise ValueError("image_name must not contain missing values.")
            key = str(value)
            if key in originals and value != originals[key]:
                raise ValueError(f"image_name normalization collision for {key!r}.")
            originals[key] = value
        copy = frame.copy()
        copy["image_name"] = copy["image_name"].map(str)
        result.append(copy)
    return tuple(result)


def normalize_scoped_image_ids(
    gt_df: pd.DataFrame, preds_df: pd.DataFrame, image_names: Sequence[object] | None
) -> tuple[pd.DataFrame, pd.DataFrame, list[str] | None]:
    """Normalize both frames together with an optional explicit image scope."""
    if image_names is None:
        gt_df, preds_df = normalize_image_ids(gt_df, preds_df)
        return gt_df, preds_df, None
    gt_df, preds_df, scope = normalize_image_ids(gt_df, preds_df, pd.DataFrame({"image_name": image_names}))
    return gt_df, preds_df, scope["image_name"].tolist()


def validate_split(frame: pd.DataFrame, split: str) -> None:
    if split == "all":
        return
    if "split" not in frame:
        raise ValueError(f"split={split!r} requires a 'split' column.")
    if split not in set(frame["split"].dropna()):
        raise ValueError(f"Requested split {split!r} is unavailable.")


def validate_split_ownership(frame: pd.DataFrame) -> None:
    if "split" in frame:
        sizes = frame.groupby("image_name")["split"].nunique(dropna=False)
        shared = sizes[sizes > 1].index.tolist()
        if shared:
            raise ValueError(f"Each image_name must belong to one split; shared images: {shared}.")


def drop_na_labels(df: pd.DataFrame) -> pd.DataFrame:
    """Drop rows whose ``instance_label`` is ``NA``.

    Empty images carry a placeholder ground-truth row with a ``NA`` label purely
    to keep the image in scope. It names no class, so it must not reach code that
    sorts, indexes or maps labels. Scope the image set *before* calling this.

    Args:
        df: Ground-truth or predictions DataFrame.

    Returns:
        The DataFrame without the ``NA``-label rows (the original object when
        there are none).
    """
    mask = df["instance_label"].notna()
    return df if bool(mask.all()) else df[mask]


def _missing_index_part(key: object) -> bool:
    if isinstance(key, tuple):
        return any(_missing_index_part(part) for part in key)
    return bool(pd.isna(np.asarray(key, dtype=object)).any())


def validate_row_index(index: pd.Index, name: str) -> None:
    """Match keys must be distinct from the unmatched sentinel and fully observed."""
    if not index.is_unique or any(_missing_index_part(key) or key == -1 for key in index):
        raise ValueError(f"{name} row labels must be unique, nonmissing and distinct from -1.")


def is_real_score_scalar(value: object) -> bool:
    """Check the observed scalar before a NumPy cast can drop a mask or type."""
    if isinstance(value, np.ndarray):
        if value.ndim != 0 or np.ma.is_masked(value):
            return False
        value = value[()]
        if isinstance(value, np.ndarray):
            return False
    scalar = np.asarray(value)
    return scalar.ndim == 0 and scalar.dtype.kind not in "cmMV"


def prediction_confidence(scores: pd.Series) -> npt.NDArray[np.float32]:
    """Convert observed rows to float32 probabilities in their original order."""
    message = "Predictions confidence must be numeric and finite in [0, 1] after float32 conversion."
    values = scores.to_numpy()
    if scores.dtype.kind in "cmMV" or values.dtype.kind in "cmMV":
        raise ValueError(message)
    if values.dtype.kind == "O" and not all(is_real_score_scalar(value) for value in values):
        raise ValueError(message)
    na_conf = int(scores.isna().sum())
    if na_conf:
        raise ValueError(
            f"Predictions 'confidence' column contains {na_conf} NA value(s); "
            "every prediction must have a numeric confidence."
        )
    try:
        with np.errstate(over="ignore", under="ignore"):
            result = values.astype(np.float32, copy=False)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(message) from exc
    if not np.isfinite(result).all() or ((result < 0) | (result > 1)).any():
        raise ValueError(message)
    return result


def validate_dataframes(preds_df: pd.DataFrame, gt_df: pd.DataFrame) -> None:
    """Validate prediction and ground-truth inputs for scoring."""
    validated_prediction_scores(preds_df, gt_df)


def validated_prediction_scores(preds_df: pd.DataFrame, gt_df: pd.DataFrame) -> npt.NDArray[np.float32]:
    """Validate the prediction and ground-truth DataFrames before scoring.

    Args:
        preds_df: Predictions DataFrame.
        gt_df: Ground-truth DataFrame for the evaluated split.

    Predictions whose label is absent from the ground-truth vocabulary are not
        checked here: :class:`~metrics.evaluation.Evaluation` warns about and
        drops them before scoring (see ``_drop_unknown_pred_classes``).

    Raises:
        ValueError: If a required column is missing or the predictions
            ``confidence`` column has ``NA`` values.
    """
    missing_gt = REQUIRED_COLS_GT - set(gt_df.columns)
    if missing_gt:
        raise ValueError(f"Ground-truth DataFrame is missing columns: {sorted(missing_gt)}")
    scores = _prediction_column_scores(preds_df)
    _validate_rows("Ground-truth", gt_df)
    _validate_rows("Predictions", preds_df)
    return scores


def validated_predictions(preds_df: pd.DataFrame) -> npt.NDArray[np.float32]:
    """Apply the prediction-side checks of :func:`validated_prediction_scores`."""
    scores = _prediction_column_scores(preds_df)
    _validate_rows("Predictions", preds_df)
    return scores


def _prediction_column_scores(preds_df: pd.DataFrame) -> npt.NDArray[np.float32]:
    missing_preds = REQUIRED_COLS_PREDS - set(preds_df.columns)
    if missing_preds:
        raise ValueError(f"Predictions DataFrame is missing columns: {sorted(missing_preds)}")
    return prediction_confidence(preds_df["confidence"])


def _validate_rows(name: str, frame: pd.DataFrame) -> None:
    validate_row_index(frame.index, name)
    labels = frame["instance_label"]
    if (labels == "background").any():
        raise ValueError("'background' is a reserved class label for unmatched detections.")
    boxes = frame[BBOX_COLS]
    placeholders = labels.isna() & boxes.isna().all(axis=1)
    if name == "Predictions" and labels.isna().any():
        raise ValueError("Predictions instance_label must not be missing.")
    valid = frame.loc[~placeholders]
    if valid["instance_label"].isna().any():
        raise ValueError(f"{name} unlabeled rows must have fully empty boxes.")
    try:
        coordinates = valid[BBOX_COLS].to_numpy(dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} boxes must have numeric coordinates.") from exc
    if (coordinates[:, 2:] <= coordinates[:, :2]).any():
        raise ValueError(f"{name} boxes must have ordered corners and positive area.")
    if not np.isfinite(coordinates).all():
        raise ValueError(f"{name} boxes must have complete finite coordinates.")
