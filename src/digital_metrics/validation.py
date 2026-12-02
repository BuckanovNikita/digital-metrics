"""Input validation shared by the orchestrator and the scoring engines.

A tiny foundation module (depends only on pandas) so both
:class:`~metrics.evaluation.Evaluation` and the engines in ``engines/`` can
validate ground-truth / prediction DataFrames without importing each other.
"""

import math
from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction
from functools import total_ordering
from numbers import Rational, Real
from typing import SupportsFloat, SupportsIndex

import numpy as np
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


def validate_iou(value: float) -> None:
    if not math.isfinite(value) or not 0 <= value <= 1:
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


@total_ordering
class _TinyBinaryConfidence:
    """Compare a nonzero binary real below float64 range without expanding its exponent."""

    def __init__(self, value: Real, signed_mantissa: int, exponent: int) -> None:
        self.value = value
        self.mantissa = signed_mantissa
        self.exponent = exponent

    def __float__(self) -> float:
        return float(self.value)

    def _compare(self, other: object) -> int | None:
        shift = self.exponent
        left = self.mantissa
        if isinstance(other, _TinyBinaryConfidence):
            right = other.mantissa
            shift -= other.exponent
        elif isinstance(other, (int, float, Real, Decimal)):
            rounded = float(other)
            if rounded:
                return -1 if rounded > 0 else 1
            if not other:
                return 1 if left > 0 else -1
            if not isinstance(other, (Fraction, Decimal)):
                return None
            right, denominator = other.as_integer_ratio()
            left *= denominator
        else:
            return None
        if (left < 0) != (right < 0):
            return -1 if left < 0 else 1
        bits = abs(left).bit_length() + shift - abs(right).bit_length()
        if bits:
            return 1 if (bits > 0) == (left > 0) else -1
        # Equal leading bits bound the shift by the operands' existing sizes.
        left <<= max(shift, 0)
        right <<= max(-shift, 0)
        return (left > right) - (left < right)

    def __lt__(self, other: object) -> bool:
        comparison = self._compare(other)
        return NotImplemented if comparison is None else comparison < 0

    def __eq__(self, other: object) -> bool:
        comparison = self._compare(other)
        return NotImplemented if comparison is None else comparison == 0


def _object_confidence(
    value: str | bytes | SupportsFloat | SupportsIndex,
) -> Decimal | Fraction | float | Real | _TinyBinaryConfidence:
    if isinstance(value, (Decimal, Fraction, _TinyBinaryConfidence)):
        return value
    if isinstance(value, np.longdouble) and np.isfinite(value):
        # Extended NumPy floats do not compare directly with Decimal/Fraction.
        return Fraction(*value.as_integer_ratio())
    if isinstance(value, (str, bytes, int, float, np.generic)):
        return float(value)
    if isinstance(value, Rational):
        return Fraction(int(value.numerator), int(value.denominator))
    if isinstance(value, Real):
        # SymPy Float and mpmath mpf share the libmp binary representation.
        # Fraction keys also compare exactly with Decimal and native floats.
        binary = getattr(value, "_mpf_", None)
        if binary is not None:
            sign, mantissa, exponent, _ = binary
            rounded = float(value)
            if not mantissa or not math.isfinite(rounded):
                return rounded
            signed = -int(mantissa) if sign else int(mantissa)
            if rounded == 0:
                # The exponent can be arbitrarily negative. Keep its compact
                # native representation instead of allocating a huge denominator.
                return _TinyBinaryConfidence(value, signed, exponent)
            if exponent >= 0:
                return Fraction(signed << exponent)
            return Fraction(signed, 1 << -exponent)
        return value
    return float(value)


# Ranking policy on prepared AP frames that retain typed confidence values.
AP_CONFIDENCE_ORDER = "digital_metrics.ap_confidence_order"


def arrow_decimal_confidence(scores: pd.Series) -> bool:
    """Arrow decimal values, including categoricals backed by an Arrow decimal index."""
    dtype = scores.dtype
    if isinstance(dtype, pd.CategoricalDtype):
        dtype = scores.cat.categories.dtype
    return isinstance(dtype, pd.ArrowDtype) and dtype.type is Decimal


def confidence_spellings(scores: pd.Series) -> str:
    """Identify text or byte spellings without changing the array used to sort rows."""
    dtype = scores.dtype
    if isinstance(dtype, pd.ArrowDtype):
        if dtype.type is bytes:
            return "bytes"
    elif dtype.kind in "OS":
        # infer_dtype on a sparse Series describes its container. Inspect the
        # actual values, including any fill values present in this population.
        return pd.api.types.infer_dtype(scores.to_numpy(dtype=object))
    return "string" if pd.api.types.is_string_dtype(scores) else "numeric"


def numeric_confidence(
    scores: pd.Series, *, prepare: bool = False, preserve_dtype: bool = False
) -> pd.Series:
    """Parse decision keys, retaining the score dtype used for legacy AP ties."""
    dtype = scores.dtype
    if isinstance(dtype, pd.ArrowDtype) and dtype.type is Decimal:
        return scores
    if dtype.kind == "f" or (dtype.kind in "biu" and (not prepare or preserve_dtype)):
        return scores
    if dtype.kind == "O" and not isinstance(dtype, pd.StringDtype) and not scores.empty:
        # NumPy narrow scalars also use their precision for threshold
        # comparisons inside a mixed object column. Between scores, compare
        # their represented values without rounding a higher-precision peer.
        keys = [
            value
            if prepare and isinstance(value, (np.float16, np.float32))
            else _object_confidence(value)
            for value in scores
        ]
        # Prepared built-in scores historically use float64. Inspect the source scalars
        # before parsing: typed numeric objects need the object-column AP tie order.
        as_float = (
            prepare
            and not preserve_dtype
            and all(isinstance(value, (str, bytes, int, float)) for value in scores)
        )
        return pd.Series(
            keys, index=scores.index, dtype=float if as_float else object, name=scores.name
        )
    numeric = scores.astype(float)
    if preserve_dtype and pd.api.types.is_string_dtype(scores):
        return numeric.astype(object)
    return numeric


def validate_dataframes(preds_df: pd.DataFrame, gt_df: pd.DataFrame) -> None:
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
    missing_preds = REQUIRED_COLS_PREDS - set(preds_df.columns)
    if missing_preds:
        raise ValueError(f"Predictions DataFrame is missing columns: {sorted(missing_preds)}")

    na_conf = int(preds_df["confidence"].isna().sum())
    if na_conf:
        raise ValueError(
            f"Predictions 'confidence' column contains {na_conf} NA value(s); "
            "every prediction must have a numeric confidence."
        )
    for name, frame in [("Ground-truth", gt_df), ("Predictions", preds_df)]:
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
    try:
        confidences = numeric_confidence(preds_df["confidence"])
    except (TypeError, ValueError) as exc:
        raise ValueError("Predictions confidence must be numeric and finite.") from exc
    if not confidences.between(0, 1).all():
        raise ValueError("Predictions confidence must be numeric and finite.")
