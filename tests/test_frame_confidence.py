"""Scientific confidence decisions and source occurrence identity at the frame boundary."""

import numpy as np
import pandas as pd
import pytest

import digital_metrics as dm
from digital_metrics.preprocess import apply_nms, filter_by_confidence

BOX = ["bbox_x_tl", "bbox_y_tl", "bbox_x_br", "bbox_y_br"]


def populations(scores):
    truth = pd.DataFrame(
        [["sample", "target", 10, 10, 20, 20]], columns=["image_name", "instance_label", *BOX]
    )
    preds = pd.concat([truth] * len(scores), ignore_index=True)
    preds.loc[0, BOX] = [0, 0, 5, 5]
    if len(scores) == 3:
        preds.loc[2, BOX] = [25, 25, 30, 30]
    preds["confidence"] = scores
    preds["source_row_id"] = ["low", "high", "text"][: len(scores)]
    preds["aux"] = ["first", "second", "third"][: len(scores)]
    return truth, preds


def score(prepared, threshold):
    return dm.evaluate_fixed(
        prepared.ground_truth,
        prepared.predictions,
        prepared.ap_predictions,
        classes=["target"],
        thresholds={"target": threshold},
        iou_threshold=0.5,
        matching_strategy="iou_prior",
        ap_method="continuous",
    )


@pytest.mark.parametrize("representation", ["source", "normalized"])
@pytest.mark.parametrize(
    ("scores", "threshold", "expected", "fitted", "ap"),
    [
        (["0.7", 0.70000005], 0.7, ["high"], float(np.float32(0.70000005)), 1.0),
        ([0, 1e-45], 5e-324, ["high"], float(np.float32(1e-45)), 1.0),
        ([0.5, 0.500000001], 0.5, ["low", "high"], 0.5, 0.5),
    ],
)
def test_threshold_ap_calibration_and_evidence(
    representation, scores, threshold, expected, fitted, ap
):
    truth, preds = populations(scores)
    prepared = dm.prepare_evaluation(
        truth, preds, images=["sample"], confidence_representation=representation
    )
    for frame in (prepared.predictions, prepared.ap_predictions):
        assert frame.confidence.dtype == np.dtype("float32")
        assert frame.confidence.tolist() == np.asarray(scores, dtype=np.float32).tolist()
    pd.testing.assert_series_equal(prepared.source_predictions.confidence, preds.confidence)
    assert filter_by_confidence(preds, threshold).source_row_id.tolist() == expected
    filtered = dm.prepare_evaluation(truth, preds, images=["sample"], conf_threshold=threshold)
    assert filtered.predictions.source_row_id.tolist() == expected
    fixed = score(prepared, threshold)
    evidence = dm.project_evidence(prepared, fixed, thresholds={"target": threshold})
    rows = evidence.rows.query("row_type == 'predict'")
    assert rows.is_below_threshold.tolist() == [key not in expected for key in preds.source_row_id]
    assert rows.evaluation_status.tolist() == ["FP" if "low" in expected else "filtered", "TP"]
    assert dm.calibrate_frames(prepared, classes=["target"]) == {"target": fitted}
    (curve,) = fixed.pr_curves
    direct = dm.build_pr_observations(
        truth, preds, classes=["target"], image_names=["sample"], ap_method="continuous"
    )
    assert direct == [curve]
    assert curve.confidence == sorted(np.asarray(scores, dtype=np.float32).tolist(), reverse=True)
    assert curve.ap50 == fixed.metrics["target"].ap50 == ap


def test_tied_nms_and_greedy_matching_keep_first_occurrence():
    from digital_metrics.matching import match_boxes

    truth, preds = populations([0.5, "0.500000001"])
    preds.loc[:, BOX] = [10, 10, 20, 20]
    assert apply_nms(preds, 0.9, 0.9).source_row_id.tolist() == ["low"]
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"], nms_containment_threshold=0.9)
    assert prepared.predictions.source_row_id.tolist() == ["low"]
    assert prepared.excluded_predictions == {"high": "prediction_preprocessing"}
    assert prepared.ap_predictions.source_row_id.tolist() == ["low", "high"]
    (tp,) = [m for m in match_boxes(truth, preds, 0.5)["target"] if m.type == "TP"]
    assert tp.pred_index == 0
    assert tp.confidence == 0.5


@pytest.mark.parametrize(
    "invalid",
    [
        [None, 0.5],
        [np.inf, 0.5],
        ["nan", "0.5"],
        ["bad", "0.5"],
        [2, 0.5],
        [1j, 0.5],
        pd.Series([np.complex64(0.5j), "0.5"], dtype=object),
        [-0.1, 0.5],
        pd.to_datetime([0, 1]),
        pd.to_timedelta([0, 1]),
    ],
)
def test_invalid_scores_fail_even_when_geometry_would_exclude_the_source_row(invalid):
    truth, preds = populations(invalid)
    preds.loc[0, BOX] = 0
    with pytest.raises(ValueError, match="confidence"):
        dm.prepare_evaluation(truth, preds, images=["sample"])


@pytest.mark.parametrize(
    "invalid", [None, np.inf, "bad", 1.1, np.complex64(0.5j), np.datetime64(0, "ns")]
)
def test_direct_match_record_rejects_invalid_confidence(invalid):
    with pytest.raises(ValueError, match="confidence"):
        dm.PredictMatch(
            pred_label="target", gt_label="target", pred_index=0, gt_index=0, confidence=invalid
        )


def test_direct_and_prepared_ap_rank_numeric_float32_within_class():
    truth, pair = populations([0.5, 0.75])
    preds = pd.concat([pair] * 16, ignore_index=True)
    values = ["8e-1", "0.95", "0.800000001", "0.7"] * 8
    # Deliberately declare categories in an order unrelated to their numeric values.
    preds["confidence"] = pd.Categorical(values, categories=sorted(set(values)), ordered=True)
    preds["source_row_id"] = [f"pred:{i}" for i in range(len(values))]
    preds.loc[:, BOX] = [0, 0, 5, 5]
    preds.loc[13, BOX] = [10, 10, 20, 20]
    ranked = preds.assign(confidence=np.asarray(values, np.float32)).sort_values(
        "confidence", ascending=False
    )
    expected_tp = (ranked.bbox_x_tl == 10).cumsum().clip(upper=1).tolist()
    for frame in (preds, dm.prepare_evaluation(truth, preds, images=["sample"]).ap_predictions):
        (curve,) = dm.build_pr_observations(
            truth, frame, classes=["target"], image_names=["sample"], matching_strategy="greedy"
        )
        assert curve.confidence == ranked.confidence.tolist()
        assert curve.tp == expected_tp
        assert curve.fp == [i - tp for i, tp in enumerate(expected_tp, start=1)]


def test_unused_category_does_not_change_scoring():
    truth, preds = populations(pd.Categorical([".5", ".7"], categories=[".7", "unknown", ".5"]))
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"])
    assert prepared.predictions.confidence.tolist() == np.array([0.5, 0.7], np.float32).tolist()
    assert score(prepared, 0.6).metrics["target"].tp == 1


def test_complex_array_confidence_rejected():
    truth, preds = populations(pd.Series([np.array(0.75 + 0.5j), 1.0], dtype=object))
    with pytest.raises(ValueError, match="confidence"):
        dm.prepare_evaluation(truth, preds, images=["sample"])


def test_arrow_timestamp_confidence_rejected():
    pa = pytest.importorskip("pyarrow")
    truth, preds = populations(pd.Series([0, 1], dtype=pd.ArrowDtype(pa.timestamp("ns", tz="UTC"))))
    with pytest.raises(ValueError, match="confidence"):
        dm.prepare_evaluation(truth, preds, images=["sample"])


def test_assigning_match_confidence_preserves_float32_at_cutoff_and_calibration():
    from digital_metrics.scoring import (
        find_best_confidences,
        find_best_global_confidence,
        slice_by_conf,
    )

    match = dm.PredictMatch(
        pred_label="target", gt_label="target", pred_index=0, gt_index=0, confidence=1.0
    )
    match.confidence = 0.7
    matches = {"target": [match]}
    rounded = float(np.float32(0.7))
    assert find_best_confidences(matches, ["target"]) == {"target": rounded}
    assert find_best_global_confidence(matches, ["target"]) == rounded
    assert [r.type for r in slice_by_conf(matches, ["target"], {"target": 0.7})["target"]] == ["FN"]
    with pytest.raises(ValueError, match="confidence"):
        match.confidence = np.inf
    assert match.confidence == rounded


@pytest.mark.parametrize(
    "invalid",
    [
        np.ma.array(0.8, mask=True),
        np.array(np.complex64(0.75 + 0.5j), dtype=object),
        np.array(np.datetime64(1, "ns"), dtype=object),
        np.array((0.75 + 0.5j,), dtype=[("score", "c8")])[()],
        np.array((1,), dtype=[("score", "M8[ns]")]),
    ],
)
def test_boxed_invalid_score_is_rejected_by_match_and_frame(invalid):
    match = dm.PredictMatch(
        pred_label="target", gt_label="target", pred_index=0, gt_index=0, confidence=0.5
    )
    with pytest.raises(ValueError, match="confidence"):
        match.confidence = invalid
    assert match.confidence == 0.5
    truth, preds = populations(pd.Series([invalid, 0.75], dtype=object))
    with pytest.raises(ValueError, match="confidence"):
        dm.prepare_evaluation(truth, preds, images=["sample"])


def test_native_structured_column_rejected_before_missing_value_check():
    truth, preds = populations(np.array([(0.75 + 0.5j,), (1j,)], dtype=[("score", "c8")]))
    assert preds.confidence.dtype.kind == "V"
    with pytest.raises(ValueError, match="confidence"):
        filter_by_confidence(preds, 0.6)
    with pytest.raises(ValueError, match="confidence"):
        dm.prepare_evaluation(truth, preds, images=["sample"])
    with pytest.raises(ValueError, match="confidence"):
        dm.evaluate_fixed(truth, preds, preds, classes=["target"], thresholds={"target": 0.6})
