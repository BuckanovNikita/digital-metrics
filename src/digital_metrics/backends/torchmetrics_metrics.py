"""General-purpose detection metrics via torchmetrics' ``MeanAveragePrecision``.

This is the "open-API" backend: P/R/AP are produced by torchmetrics' real
``torchmetrics.detection.MeanAveragePrecision`` (a pycocotools-backed COCO mAP),
not re-implemented here. We only assemble the per-image ``preds``/``target``
dicts it expects and read its output.

The dependency is heavy (``torchmetrics[detection]`` pulls in ``torch``,
``torchvision`` and ``pycocotools``) so it is not part of the core install.
Enable it with::

    pip install digital-metrics[torchmetrics]

and ``torch`` / ``torchmetrics`` are imported lazily inside
:func:`compute_torchmetrics_metrics`.

AP vs. P/R/F1
-------------
torchmetrics is AP-native: it reports COCO mAP and per-class AP but exposes no
single operating-point precision/recall/f1. We derive those the way YOLO reads
its headline numbers — off the IoU 0.50 precision-recall curve at the recall
point that maximises F1, per class (see :func:`_prf1_at_iou50`). The curve and
the 101 recall thresholds come from torchmetrics' ``extended_summary`` precision
tensor, so the AP values equal ``MeanAveragePrecision`` 's own
``map_50``/``map_75``/``map`` per class.

Calibration
-----------
Calibration searches complete observed-confidence tie groups using retained
COCO detections, including empty-image FPs. Explicit thresholds report exact
TP/FP/FN and realizable P/R/F1 independently of the AP envelope. Cached IoUs and
per-image updates avoid re-evaluating every image at every global score.

"""

from typing import Any, Literal

import numpy as np
import numpy.typing as npt
import pandas as pd

from ..grouping import image_row_indices
from ..types import DetectionMetrics
from ..validation import BBOX_COLS, drop_na_labels
from .operating_points import calibrate_raw, complete_counts, prepare_inputs

# Ten IoU thresholds, exactly as COCO / Ultralytics val (linspace(0.5, 0.95, 10)).
_IOU50_IDX = 0  # iou_thresholds[0] == 0.50
_IOU75_IDX = 5  # iou_thresholds[5] == 0.75
# COCO recall thresholds: linspace(0, 1, 101). The precision tensor's R axis is
# indexed by these recall values, so they *are* the recall for each curve point.
_REC_THRESHOLDS: npt.NDArray[np.float64] = np.linspace(0.0, 1.0, 101)
_AREA_ALL = 0  # area range index: 0 == 'all'
_MAXDET_100 = 2  # max-detections index: 2 == 100

_INSTALL_HINT = (
    "compute_torchmetrics_metrics requires the optional 'torchmetrics' dependency "
    "(which pulls in torch, torchvision and pycocotools). Install it with:\n"
    "    pip install digital-metrics[torchmetrics]\n"
    "or, with uv:\n"
    "    uv pip install 'torchmetrics[detection]'"
)


def _ap(prec_slice: npt.NDArray[np.float64]) -> float:
    """COCO AP for one (IoU, class): mean precision over valid recall points.

    ``prec_slice`` is the length-101 precision curve. pycocotools marks
    unreachable recall points with ``-1``; the standard COCO summarise averages
    only the valid (``> -1``) entries. An all-``-1`` slice (the class had no
    scored detections) yields ``0.0``, matching the Ultralytics backend.
    """
    valid = prec_slice[prec_slice > -1.0]
    return float(valid.mean()) if valid.size else 0.0


def _prf1_at_iou50(prec_curve: npt.NDArray[np.float64]) -> tuple[float, float, float]:
    """Read precision/recall/f1 off the IoU-0.50 P-R curve at the max-F1 point.

    ``prec_curve`` is the length-101 precision curve at IoU 0.50; its index is the
    recall threshold (``_REC_THRESHOLDS``). Unreachable points (``-1``) are
    treated as zero precision. Returns ``(precision, recall, f1)`` at the recall
    threshold that maximises F1, or ``(0, 0, 0)`` when no point is positive.
    """
    prec = np.where(prec_curve > -1.0, prec_curve, 0.0)
    rec = _REC_THRESHOLDS
    denom = prec + rec
    f1 = np.divide(2.0 * prec * rec, denom, out=np.zeros_like(prec), where=denom > 0.0)
    best = int(np.argmax(f1))
    return float(prec[best]), float(rec[best]), float(f1[best])


def _torchmetrics_eval(
    gt_df: pd.DataFrame,
    preds_df: pd.DataFrame,
    classes: list[str] | None,
    split_image_names: list[str] | None,
) -> dict[str, npt.NDArray[np.float64]]:
    """Run torchmetrics and return per-class IoU-curve data.

    Returns an insertion-ordered ``{class_name: cls_prec}`` where ``cls_prec`` is
    the ``(T iou, R recall)`` precision rows. Only classes with at least one GT
    box appear; an empty dict means no GT class was present.

    Raises:
        ImportError: If the optional ``torchmetrics`` dependency is not installed.
    """
    try:
        import torch
        from torchmetrics.detection import MeanAveragePrecision
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise ImportError(_INSTALL_HINT) from exc

    gt_df, preds_df, classes = prepare_inputs(gt_df, preds_df, classes, split_image_names)
    # Scope the images first, then drop the NA-label placeholder rows empty
    # images carry: the image stays in scope, but the row names no class.
    images: set[str] = set(gt_df["image_name"].unique())
    if split_image_names is not None:
        images |= {str(name) for name in split_image_names}
    gt_df = drop_na_labels(gt_df)

    class_to_idx = {c: i for i, c in enumerate(classes)}
    idx_to_class = {i: c for c, i in class_to_idx.items()}

    scoped_preds = preds_df[preds_df["image_name"].isin(images)]

    # Map labels and extract boxes/conf to numpy once over the whole frame,
    # then slice each image's rows by positional index (avoids per-image
    # groupby chopping and Series.map).
    gt_cls_all = gt_df["instance_label"].map(class_to_idx).to_numpy(np.int64)
    gt_bbox_all = gt_df[BBOX_COLS].to_numpy(np.float32)
    pred_cls_arr = scoped_preds["instance_label"].map(class_to_idx).to_numpy(np.int64)
    pred_conf_arr = scoped_preds["confidence"].to_numpy(np.float32)
    pred_bbox_all = scoped_preds[BBOX_COLS].to_numpy(np.float32)
    gt_rows = image_row_indices(gt_df)
    pred_rows = image_row_indices(scoped_preds)

    empty_boxes = torch.zeros((0, 4), dtype=torch.float32)
    empty_labels = torch.zeros((0,), dtype=torch.int64)

    gt_class_idxs: set[int] = set()
    preds_list: list[dict[str, Any]] = []
    target_list: list[dict[str, Any]] = []

    # preds_list[i] and target_list[i] must describe the same image, in order.
    for image_name in sorted(images):
        gi = gt_rows.get(image_name)
        if gi is not None and len(gi):
            gt_cls = gt_cls_all[gi]
            gt_class_idxs.update(int(c) for c in gt_cls)
            target_list.append(
                {
                    "boxes": torch.tensor(gt_bbox_all[gi]),
                    "labels": torch.tensor(gt_cls),
                }
            )
        else:
            target_list.append({"boxes": empty_boxes, "labels": empty_labels})

        pi = pred_rows.get(image_name)
        if pi is not None and len(pi):
            preds_list.append(
                {
                    "boxes": torch.tensor(pred_bbox_all[pi]),
                    "scores": torch.tensor(pred_conf_arr[pi]),
                    "labels": torch.tensor(pred_cls_arr[pi]),
                }
            )
        else:
            preds_list.append({"boxes": empty_boxes, "scores": empty_labels.float(), "labels": empty_labels})

    if not gt_class_idxs:
        return {}

    metric = MeanAveragePrecision(
        box_format="xyxy",
        iou_type="bbox",
        class_metrics=True,
        extended_summary=True,
    )
    metric.update(preds_list, target_list)
    result = metric.compute()

    # precision: (T iou, R recall, K class, A area, M max-det). The K axis is
    # aligned with result["classes"] (sorted unique label ids present).
    precision: npt.NDArray[np.float64] = result["precision"].cpu().numpy()
    # With a single class present, ``result["classes"]`` is a 0-d tensor whose
    # .tolist() is a bare int; atleast_1d keeps the comprehension iterable.
    res_classes = [int(c) for c in np.atleast_1d(result["classes"].cpu().numpy()).tolist()]

    return {
        idx_to_class[cls_idx]: precision[:, :, k, _AREA_ALL, _MAXDET_100]  # (T iou, R recall)
        for k, cls_idx in enumerate(res_classes)
        if cls_idx in gt_class_idxs
    }


def compute_torchmetrics_metrics(
    gt_df: pd.DataFrame,
    preds_df: pd.DataFrame,
    classes: list[str] | None = None,
    split_image_names: list[str] | None = None,
    conf_threshold: float | dict[str, float] | None = None,
) -> dict[str, DetectionMetrics]:
    """Compute per-class detection metrics using torchmetrics' COCO mAP.

    Args:
        gt_df: Ground-truth DataFrame (standard schema), already scoped to the
            split you want to score.
        preds_df: Predictions DataFrame (standard schema). Predictions on images
            outside the split are dropped.
        classes: Class vocabulary fixing the label→index mapping. Defaults to the
            sorted union of GT and prediction labels.
        split_image_names: Complete list of image names in the split, including
            empty images (no GT). Predictions on those images are counted as
            false positives. Defaults to the images present in ``gt_df``.
        conf_threshold: ``None`` uses the backend's unthresholded summary.
            A float or per-class dict retains float32 confidence >= threshold
            and reports exact IoU-0.50 counts and P/R/F1 using torchmetrics matching.
            AP always uses the full prediction set.

    Returns:
        Per-class DetectionMetrics. Unthresholded output includes GT classes;
        explicit thresholds also include vocabulary classes absent from GT,
        with observed counts and NaN AP.

    Raises:
        ImportError: If the optional ``torchmetrics`` dependency is not installed.
        ValueError: If inputs or thresholds are invalid.
    """
    per_class = _torchmetrics_eval(gt_df, preds_df, classes, split_image_names)

    out: dict[str, DetectionMetrics] = {}
    for name, cls_prec in per_class.items():
        p_val, r_val, f1_val = _prf1_at_iou50(cls_prec[_IOU50_IDX])
        out[name] = DetectionMetrics(
            precision=p_val,
            recall=r_val,
            f1=f1_val,
            ap50=_ap(cls_prec[_IOU50_IDX]),
            ap75=_ap(cls_prec[_IOU75_IDX]),
            ap50_95=float(np.mean([_ap(row) for row in cls_prec])),
        )
    return complete_counts(out, gt_df, preds_df, classes, split_image_names, conf_threshold, "torchmetrics")


def find_torchmetrics_confidence(
    gt_df: pd.DataFrame,
    preds_df: pd.DataFrame,
    classes: list[str] | None = None,
    split_image_names: list[str] | None = None,
    mode: Literal["global", "per_class"] = "global",
) -> float | dict[str, float]:
    """Confidence threshold(s) maximising F1 on this split (calibration helper).

    Searches complete observed-confidence tie groups using COCO matching: ``"global"`` returns
    one threshold (max mean per-class F1, YOLO-style); ``"per_class"`` returns
    ``{class_name: threshold}``. Feed the result to
    :func:`compute_torchmetrics_metrics` as ``conf_threshold=`` on another split to
    read P/R/F1 at the calibrated operating point ("calibrate on val, report on
    test"). With no predictions, returns zero thresholds for present GT classes;
    with no GT classes, returns ``0.0`` / ``{}``.

    Raises:
        ImportError: If the optional ``torchmetrics`` dependency is not installed.
        ValueError: If inputs or calibration mode are invalid.
    """
    try:
        from torchmetrics.detection import MeanAveragePrecision  # noqa: F401
    except ImportError as exc:
        raise ImportError(_INSTALL_HINT) from exc
    return calibrate_raw(gt_df, preds_df, classes, split_image_names, mode, "torchmetrics")
