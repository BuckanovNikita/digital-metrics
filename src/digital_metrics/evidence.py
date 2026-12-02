"""Pure projections from matching indices to source detection occurrences."""

from collections import defaultdict
from collections.abc import Hashable, Mapping
from dataclasses import dataclass
from typing import TypedDict

import numpy as np
import pandas as pd

from .fixed import FixedEvaluationResult
from .preparation import PreparedEvaluation
from .types import PredictMatch
from .validation import prediction_confidence, validate_row_index


class Relationship(TypedDict):
    match_id: str
    phase: str
    status: str
    gt_source_row_id: str | None
    pred_source_row_id: str | None
    gt_index: Hashable | None
    pred_index: Hashable | None
    gt_label: str
    pred_label: str
    confidence: float
    iou: float | None


@dataclass(frozen=True)
class DetectionEvidence:
    """Scoped source rows, with their ordered pre- and post-threshold associations."""

    rows: pd.DataFrame
    before: list[Relationship]
    after: list[Relationship]


def _mapping(prepared: pd.DataFrame, source: pd.DataFrame) -> dict[Hashable, str]:
    validate_row_index(prepared.index, "Prepared")
    ids = prepared["source_row_id"]
    if ids.isna().any() or ids.duplicated().any() or not ids.isin(source["source_row_id"]).all():
        raise ValueError("Prepared source_row_id must identify distinct source occurrences")
    return ids.to_dict()


def _source_index(key: Hashable) -> Hashable | None:
    if key == -1:
        return None
    if isinstance(key, np.generic):
        scalar: Hashable = key.item()
        return scalar
    return key


def _relationships(
    matches: Mapping[str, list[PredictMatch]],
    phase: str,
    gt: Mapping[Hashable, str],
    preds: Mapping[Hashable, str],
) -> list[Relationship]:
    result: list[Relationship] = []
    for records in matches.values():
        for match in records:
            g = _source_index(match.gt_index)
            p = _source_index(match.pred_index)
            result.append(
                Relationship(
                    match_id=f"{phase}:{len(result)}",
                    phase=phase,
                    status=match.type,
                    gt_source_row_id=gt[g] if g is not None else None,
                    pred_source_row_id=preds[p] if p is not None else None,
                    gt_index=g,
                    pred_index=p,
                    gt_label=match.gt_label,
                    pred_label=match.pred_label,
                    confidence=match.confidence,
                    iou=match.iou,
                )
            )
    return result


def _by_source(
    relationships: list[Relationship], *, prediction: bool
) -> dict[str, list[Relationship]]:
    result: dict[str, list[Relationship]] = defaultdict(list)
    for record in relationships:
        source_id = record["pred_source_row_id"] if prediction else record["gt_source_row_id"]
        if source_id is not None:
            result[source_id].append(record)
    return result


def _rows(
    source: pd.DataFrame,
    mapping: Mapping[Hashable, str],
    excluded: Mapping[str, str],
    before: list[Relationship],
    after: list[Relationship],
    thresholds: Mapping[str, float],
    *,
    prediction: bool,
) -> pd.DataFrame:
    rows = source.copy()
    indices = {value: key for key, value in mapping.items()}
    pre = _by_source(before, prediction=prediction)
    post = _by_source(after, prediction=prediction)
    statuses: list[str] = []
    reasons: list[str | None] = []
    limits: list[float | None] = []
    below: list[bool | None] = []
    scores = prediction_confidence(rows["confidence"]).tolist() if prediction else []
    for position, row in enumerate(rows.to_dict(orient="records")):
        source_id = str(row["source_row_id"])
        label = str(row["instance_label"])
        reason = excluded.get(source_id)
        limit = thresholds.get(label) if prediction else None
        limits.append(limit)
        below.append(scores[position] < limit if limit is not None else None)
        associations = post.get(source_id, [])
        if reason is not None:
            status = "excluded"
        elif not prediction and pd.isna(row["instance_label"]):
            status = "background"
        elif any(item["status"] == "TP" for item in associations):
            status = "TP"
        elif not prediction:
            status = "FN"
        elif associations:
            status = "FP"
        elif limit is None:
            status, reason = "excluded", "class_not_evaluated"
        else:
            status, reason = "filtered", "confidence_threshold"
        statuses.append(status)
        reasons.append(reason)
    ids = rows["source_row_id"].tolist()
    rows["row_type"] = "predict" if prediction else "gt"
    rows["evaluation_status"] = statuses
    rows["exclusion_reason"] = reasons
    rows["confidence_threshold"] = limits
    rows["is_below_threshold"] = below
    rows["prepared_index"] = pd.Series(
        [indices.get(key) for key in ids], index=rows.index, dtype=object
    )
    rows["matches_pre_threshold"] = pd.Series(
        [pre.get(key, []) for key in ids], index=rows.index, dtype=object
    )
    rows["matches_post_threshold"] = pd.Series(
        [post.get(key, []) for key in ids], index=rows.index, dtype=object
    )
    return rows


def project_evidence(
    prepared: PreparedEvaluation, fixed: FixedEvaluationResult, *, thresholds: Mapping[str, float]
) -> DetectionEvidence:
    """Resolve both match phases using the exact prepared indices given to evaluate_fixed."""
    gt = _mapping(prepared.ground_truth, prepared.source_ground_truth)
    preds = _mapping(prepared.predictions, prepared.source_predictions)
    pre = _relationships(fixed.unfiltered_matches, "pre_threshold", gt, preds)
    post = _relationships(fixed.matches, "post_threshold", gt, preds)
    frames = [
        _rows(
            prepared.source_ground_truth,
            gt,
            prepared.excluded_ground_truth,
            pre,
            post,
            thresholds,
            prediction=False,
        ),
        _rows(
            prepared.source_predictions,
            preds,
            prepared.excluded_predictions,
            pre,
            post,
            thresholds,
            prediction=True,
        ),
    ]
    return DetectionEvidence(pd.concat(frames, ignore_index=True), pre, post)
