"""End-to-end torchmetrics-backend calibration; needs the ``torchmetrics`` extra."""

import importlib.util

import pandas as pd
import pytest

from digital_metrics import Evaluation


@pytest.mark.skipif(
    importlib.util.find_spec("torchmetrics") is None,
    reason="torchmetrics not installed",
)
def test_torchmetrics_backend_calibration_when_installed(
    split_dataset: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    gt_df, preds_df = split_dataset
    base = Evaluation(preds_df, gt_df, backend="torchmetrics")
    base(split="test")  # self-selected operating point

    cal = Evaluation(preds_df, gt_df, backend="torchmetrics")
    cal(split="test", calibration_split="val")  # operating point from val

    assert cal.detection_metrics  # populated
    assert cal.cm is None  # torchmetrics has no confusion matrix
    assert set(cal.best_confidences) >= set(cal.detection_metrics)  # thresholds recorded
    # AP is read over the full curve, so calibration must not change it.
    for cls, dm in base.detection_metrics.items():
        assert cal.detection_metrics[cls].ap50 == pytest.approx(dm.ap50)
        assert cal.detection_metrics[cls].ap50_95 == pytest.approx(dm.ap50_95)
