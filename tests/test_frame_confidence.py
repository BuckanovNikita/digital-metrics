"""Scientific confidence decisions and source occurrence identity at the frame boundary."""

from decimal import Decimal
from fractions import Fraction

import numpy as np
import pandas as pd
import pytest

import digital_metrics as dm
from digital_metrics.preprocess import apply_nms, filter_by_confidence

LOW = "0.499999999999999999"
HIGH = "0.500000000000000001"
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


@pytest.mark.parametrize(
    ("scores", "threshold", "kept", "tp", "fp", "fitted"),
    [
        pytest.param(
            [Decimal(LOW), Decimal(HIGH)], 0.5, ["high"], [1, 1], [0, 1], 0.5, id="decimal"
        ),
        pytest.param(
            [Fraction(LOW), Fraction(HIGH)], 0.5, ["high"], [1, 1], [0, 1], 0.5, id="fraction"
        ),
        pytest.param(
            [Decimal(LOW), Fraction(HIGH), "1e-1"],
            0.5,
            ["high"],
            [1, 1, 1],
            [0, 1, 2],
            0.5,
            id="mixed",
        ),
        pytest.param(["8e-1", "0.95"], 0.85, ["high"], [1, 1], [0, 1], 0.95, id="strings"),
        pytest.param(["8e-1", "0.9_5"], 0.85, ["high"], [1, 1], [0, 1], 0.95, id="underscore"),
        pytest.param([0.8, 0.95], 0.85, ["high"], [1, 1], [0, 1], 0.95, id="float"),
        pytest.param([0.5, 0.5], 0.5, ["low", "high"], [0, 1], [1, 1], 0.5, id="equal"),
    ],
)
def test_prepared_filter_ap_calibration_and_lineage(scores, threshold, kept, tp, fp, fitted):
    truth, preds = populations(scores)
    original = preds.copy()
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"], conf_threshold=threshold)
    fixed = score(prepared, threshold)
    (curve,) = fixed.pr_curves
    assert (curve.tp, curve.fp) == (tp, fp)
    assert curve.ap50 == fixed.metrics["target"].ap50 == (1.0 if tp[0] else 0.5)
    assert curve.confidence == sorted(map(float, scores), reverse=True)
    assert prepared.predictions.source_row_id.tolist() == kept
    assert dm.calibrate_frames(prepared, classes=["target"], matching_strategy="iou_prior") == {
        "target": fitted
    }
    rows = dm.project_evidence(prepared, fixed, thresholds={"target": threshold}).rows
    rows = rows[rows.row_type == "predict"]
    pd.testing.assert_frame_equal(
        rows[original.columns].reset_index(drop=True), original, check_dtype=False
    )
    assert rows[rows.prepared_index.notna()].source_row_id.tolist() == kept
    assert rows.evaluation_status.tolist() == [
        ("TP" if key == "high" else "FP") if key in kept else "excluded"
        for key in preds.source_row_id
    ]
    pd.testing.assert_frame_equal(preds, original)


@pytest.mark.parametrize(
    ("scores", "winner"),
    [
        ([Decimal(LOW), Decimal(HIGH)], "high"),
        ([Fraction(LOW), Fraction(HIGH)], "high"),
        ([Decimal(LOW), Fraction(HIGH), "5e-1"], "high"),
        ([Decimal("0." + "4" * 36 + "1"), Decimal("0." + "4" * 36 + "2")], "high"),
        (["8e-1", "0.9_5"], "high"),
        ([0.8, 0.95], "high"),
        ([Fraction(1, 2), "0.5", Decimal("0.50")], "low"),
    ],
)
def test_identical_box_nms_selects_source_occurrence(scores, winner):
    truth, preds = populations(scores)
    preds.loc[:, BOX] = [10, 10, 20, 20]
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"], nms_containment_threshold=0.9)
    assert prepared.predictions.source_row_id.tolist() == [winner]
    assert prepared.excluded_predictions == {
        key: "prediction_preprocessing" for key in preds.source_row_id if key != winner
    }
    assert prepared.ap_predictions.source_row_id.tolist() == preds.source_row_id.tolist()
    evidence = dm.project_evidence(prepared, score(prepared, 0.0), thresholds={"target": 0.0})
    assert [row["pred_source_row_id"] for row in evidence.after] == [winner]


@pytest.mark.skipif(np.finfo(np.longdouble).nmant <= 52, reason="platform has binary64 long double")
def test_extended_float_preparation_keeps_distinct_scores():
    low = np.nextafter(np.longdouble(0.5), 0)
    high = np.nextafter(np.longdouble(0.5), 1)
    truth, preds = populations(np.array([low, high], dtype=np.longdouble))
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"], conf_threshold=0.5)
    assert prepared.predictions.source_row_id.tolist() == ["high"]
    assert score(prepared, 0.5).pr_curves[0].tp == [1, 1]


def test_direct_scoring_and_preprocessing_use_numeric_keys_and_return_source_rows():
    truth, preds = populations(["8e-1", "0.9_5"])
    original = preds.copy()
    (curve,) = dm.build_pr_observations(
        truth,
        preds,
        classes=["target"],
        image_names=["sample"],
        matching_strategy="iou_prior",
        ap_method="continuous",
    )
    assert (curve.ap50, curve.tp, curve.fp) == (1.0, [1, 1], [0, 1])
    filtered = filter_by_confidence(preds, 0.85)
    pd.testing.assert_frame_equal(filtered, original.iloc[[1]])
    overlapping = preds.copy()
    overlapping.loc[:, BOX] = [10, 10, 20, 20]
    pd.testing.assert_frame_equal(apply_nms(overlapping, 0.9, 1.01), overlapping.iloc[[1]])
    pd.testing.assert_frame_equal(preds, original)


@pytest.mark.parametrize("invalid", [Decimal("1.00000000000000000001"), Fraction(-1, 10**400)])
def test_exact_confidence_outside_probability_range_fails_on_source_row(invalid):
    truth, preds = populations([0.5, invalid])
    preds.loc[1, BOX] = [10, 10, 7, 7]
    with pytest.raises(ValueError, match="confidence"):
        dm.prepare_evaluation(truth, preds, images=["sample"])


def test_direct_object_scores_preserve_documented_pandas_ap_tie_order():
    scores = pd.Series(([0.5, 0.75, 1.0, 1.0, 0.5] * 8), dtype=object)
    truth, pair = populations([0.0, 1.0])
    preds = pd.concat([pair.iloc[[0]]] * len(scores), ignore_index=True)
    preds["confidence"] = scores
    preds.loc[2, BOX] = [10, 10, 20, 20]
    (curve,) = dm.build_pr_observations(truth, preds, classes=["target"], image_names=["sample"])
    expected = scores.sort_values(ascending=False).index.tolist().index(2)
    assert curve.tp.index(1) == expected


def test_prepared_mixed_numpy_integer_scores_keep_direct_ap_tie_order():
    scores = pd.Series(["0.5", 0.75, np.int64(1), 1.0, 0.5] * 8, dtype=object)
    truth, pair = populations([0.0, 1.0])
    preds = pd.concat([pair.iloc[[0]]] * len(scores), ignore_index=True)
    preds["source_row_id"] = [f"pred-{i}" for i in preds.index]
    preds["confidence"] = scores
    preds.loc[2, BOX] = [10, 10, 20, 20]
    (direct,) = dm.build_pr_observations(
        truth, preds, classes=["target"], image_names=["sample"], ap_method="continuous"
    )
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"])
    (actual,) = score(prepared, 0.0).pr_curves
    # Match the historical object-column sort on the installed pandas/NumPy pair.
    keys = pd.Series([float(value) for value in scores], dtype=object)
    rank = keys.sort_values(ascending=False).index.tolist().index(2) + 1
    assert actual.tp == direct.tp
    assert actual.tp.index(1) + 1 == rank
    assert actual.ap50 == direct.ap50 == float(np.float32(1 / rank))


def _tied_text_population(dtype, *, identical_spellings=True):
    truth, pair = populations([0.0, 1.0])
    scores = ["0.5", "0.75", "1", "1" if identical_spellings else "1.0", "0.5"] * 8
    preds = pd.concat([pair.iloc[[0]]] * len(scores), ignore_index=True)
    preds["source_row_id"] = [f"pred-{i}" for i in preds.index]
    preds["confidence"] = pd.Series(scores, dtype=dtype)
    preds.loc[2, BOX] = [10, 10, 20, 20]
    return truth, preds


@pytest.mark.parametrize("dtype", [object, "string[python]", "string[pyarrow]"])
@pytest.mark.parametrize("identical_spellings", [True, False])
def test_compute_map_retains_released_text_ties(dtype, identical_spellings):
    from digital_metrics.scoring import compute_map

    if dtype == "string[pyarrow]":
        pytest.importorskip("pyarrow")
    truth, preds = _tied_text_population(dtype, identical_spellings=identical_spellings)
    metrics = {"target": dm.Metrics()}
    compute_map(truth, preds, metrics, split_image_names=["sample"], strategy="iou_prior")
    rank = preds.confidence.sort_values(ascending=False).index.tolist().index(2) + 1
    assert metrics["target"].ap50 == float(np.float32(1 / rank))
    (curve,) = dm.build_pr_observations(
        truth, preds, classes=["target"], image_names=["sample"], ap_method="continuous"
    )
    assert curve.tp.index(1) + 1 == rank


@pytest.mark.parametrize(
    "dtype", [object, "string[python]", "string[pyarrow]", "float64[pyarrow]", "int64[pyarrow]"]
)
def test_prepared_ap_representation_preserves_default_and_allows_source_keys(dtype):
    if "pyarrow" in str(dtype):
        pytest.importorskip("pyarrow")
    truth, preds = _tied_text_population(object, identical_spellings=False)
    text = dtype is object or str(dtype).startswith("string")
    if text:
        preds["confidence"] = preds.confidence.astype(dtype)
        keys = preds.confidence.astype(float).astype(object)
    else:
        values = [0, 0, 1, 1, 0] if dtype == "int64[pyarrow]" else [0.5, 0.75, 1, 1, 0.5]
        keys = preds["confidence"] = pd.Series(values * 8, dtype=dtype)
    for options, expected in (
        ({}, keys.astype(float)),
        ({"confidence_representation": "source"}, keys),
    ):
        prepared = dm.prepare_evaluation(truth, preds, images=["sample"], **options)
        (curve,) = score(prepared, 0).pr_curves
        rank = expected.sort_values(ascending=False).index.tolist().index(2) + 1
        assert curve.tp.index(1) + 1 == rank
        assert curve.ap50 == float(np.float32(1 / rank))
        pd.testing.assert_series_equal(prepared.source_predictions.confidence, preds.confidence)


def test_categorical_exact_scores_rank_by_value():
    truth, preds = populations(pd.Categorical([Decimal(LOW), Decimal(HIGH)]))
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"], conf_threshold=0.5)
    assert prepared.predictions.source_row_id.tolist() == ["high"]
    assert score(prepared, 0.5).pr_curves[0].tp == [1, 1]


@pytest.mark.skipif(np.finfo(np.longdouble).nmant <= 52, reason="platform has binary64 long double")
def test_mixed_extended_float_compares_with_exact_python_scores():
    high = np.nextafter(np.longdouble(0.5), 1)
    scores = pd.Series([Decimal("0.5"), high, Fraction(1, 2)], dtype=object)
    truth, preds = populations(scores)
    preds.loc[:, BOX] = [10, 10, 20, 20]
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"], nms_containment_threshold=0.9)
    assert prepared.predictions.source_row_id.tolist() == ["high"]


@pytest.mark.parametrize(
    ("dtype", "threshold"),
    [
        ("float16", 0.9),
        ("float32", 0.7),
        ("Float32", 0.7),
        ("Float64", 0.7),
    ],
)
def test_preparation_compares_float_threshold_in_source_dtype(dtype, threshold):
    scalar = np.dtype(dtype.lower()).type
    nominal = scalar(threshold)
    scores = pd.Series(
        [np.nextafter(nominal, scalar(0)), nominal, np.nextafter(nominal, scalar(1))],
        dtype=dtype,
    )
    truth, preds = populations(scores)
    preds["source_row_id"] = ["below", "nominal", "above"]
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"], conf_threshold=threshold)
    assert prepared.predictions.source_row_id.tolist() == ["nominal", "above"]
    assert prepared.excluded_predictions == {"below": "prediction_preprocessing"}
    pd.testing.assert_series_equal(prepared.source_predictions.confidence, preds.confidence)
    pd.testing.assert_series_equal(prepared.ap_predictions.confidence, preds.confidence)
    fixed = score(prepared, 0)
    (curve,) = fixed.pr_curves
    assert (curve.tp, curve.fp) == ([0, 1, 1], [1, 1, 2])
    evidence = dm.project_evidence(prepared, fixed, thresholds={"target": 0.0})
    assert [(row["pred_source_row_id"], row["status"]) for row in evidence.after] == [
        ("nominal", "TP"),
        ("above", "FP"),
    ]
    # Fixed scoring slices float-valued match records after preprocessing.
    fixed_at_nominal = score(prepared, threshold)
    evidence = dm.project_evidence(prepared, fixed_at_nominal, thresholds={"target": threshold})
    fixed_ids = [
        record["pred_source_row_id"] for record in evidence.after if record["pred_source_row_id"]
    ]
    assert fixed_ids == (["nominal", "above"] if float(nominal) >= threshold else ["above"])
    assert dm.calibrate_frames(prepared, classes=["target"], matching_strategy="iou_prior") == {
        "target": float(nominal)
    }


@pytest.mark.parametrize(("scalar", "threshold"), [(np.float16, 0.9), (np.float32, 0.7)])
def test_numeric_text_beside_narrow_float_preserves_preprocessing_comparison(scalar, threshold):
    values = pd.Series([scalar(threshold), "1e-1"], dtype=object)
    truth, preds = populations(values)
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"], conf_threshold=threshold)
    kept = ["low"] if scalar(threshold) >= threshold else []
    assert prepared.predictions.source_row_id.tolist() == kept
    assert prepared.source_predictions.confidence.tolist() == values.tolist()
    # A parsed binary64 score can outrank the stored narrow score even when
    # their difference disappears if the peer is cast down for comparison.
    preds["confidence"] = pd.Series([scalar(threshold), str(threshold)], dtype=object)
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"])
    assert score(prepared, 0).pr_curves[0].tp == [1, 1]


@pytest.mark.parametrize(
    "storage",
    ["decimal128", "decimal256", "binary", "large_binary", "fixed_binary", "object_bytes"],
)
def test_direct_and_prepared_confidence_preserve_released_tie_order(storage):
    pa = pytest.importorskip("pyarrow")
    truth, preds = _tied_text_population(object, identical_spellings=False)
    if storage.startswith("decimal"):
        dtype = pa.decimal128(8, 3) if storage == "decimal128" else pa.decimal256(40, 25)
        scores = preds.confidence.map(Decimal).astype(pd.ArrowDtype(dtype))
    else:
        dtype = {
            "binary": pd.ArrowDtype(pa.binary()),
            "large_binary": pd.ArrowDtype(pa.large_binary()),
            "fixed_binary": pd.ArrowDtype(pa.binary(4)),
            "object_bytes": object,
        }[storage]
        raw = [
            v.encode().ljust(4) if storage == "fixed_binary" else v.encode()
            for v in preds.confidence
        ]
        scores = pd.Series(raw, dtype=dtype)
    preds["confidence"] = scores
    for mode in ("direct", "normalized", "source"):
        if mode == "direct":
            (curve,) = dm.build_pr_observations(
                truth, preds, classes=["target"], image_names=["sample"], ap_method="continuous"
            )
        else:
            prepared = dm.prepare_evaluation(
                truth, preds, images=["sample"], confidence_representation=mode
            )
            (curve,) = score(prepared, 0).pr_curves
            pd.testing.assert_series_equal(
                prepared.source_predictions.confidence, scores.rename("confidence")
            )
        expected = scores.astype(float) if mode == "normalized" else scores
        tp_index = expected.sort_values(ascending=False).index.tolist().index(2)
        assert curve.tp == [0] * tp_index + [1] * (len(scores) - tp_index)
        assert curve.fp == [i + 1 - tp for i, tp in enumerate(curve.tp)]
        assert curve.ap50 == float(np.float32(1 / (tp_index + 1)))


@pytest.mark.parametrize("mode", ["normalized", "source"])
def test_arrow_decimals_straddling_half_retain_exact_ranking_and_nms(mode):
    pa = pytest.importorskip("pyarrow")
    scores = pd.Series([Decimal(LOW), Decimal(HIGH)], dtype=pd.ArrowDtype(pa.decimal256(40, 25)))
    truth, preds = populations(scores)
    prepared = dm.prepare_evaluation(
        truth, preds, images=["sample"], confidence_representation=mode
    )
    assert score(prepared, 0).pr_curves[0].tp == [1, 1]
    thresholded = dm.prepare_evaluation(
        truth, preds, images=["sample"], confidence_representation=mode, conf_threshold=0.5
    )
    expected_rows = ["low", "high"] if mode == "source" else ["high"]
    assert thresholded.predictions.source_row_id.tolist() == expected_rows
    preds.loc[:, BOX] = [10, 10, 20, 20]
    prepared = dm.prepare_evaluation(
        truth,
        preds,
        images=["sample"],
        confidence_representation=mode,
        nms_containment_threshold=0.9,
    )
    assert prepared.predictions.source_row_id.tolist() == ["high"]
    pd.testing.assert_series_equal(
        prepared.source_predictions.confidence, scores.rename("confidence")
    )


@pytest.mark.parametrize("mode", ["direct", "normalized", "source"])
def test_arrow_binary_direct_and_prepared_order_for_nonlexical_spellings(mode):
    pa = pytest.importorskip("pyarrow")
    scores = pd.Series([b"8e-1", b"0.9_5"], dtype=pd.ArrowDtype(pa.binary()))
    truth, preds = populations(scores)
    if mode == "direct":
        (curve,) = dm.build_pr_observations(
            truth, preds, classes=["target"], image_names=["sample"]
        )
    else:
        prepared = dm.prepare_evaluation(
            truth, preds, images=["sample"], conf_threshold=0.85, confidence_representation=mode
        )
        assert prepared.predictions.source_row_id.tolist() == ["high"]
        (curve,) = score(prepared, 0.85).pr_curves
    if mode == "normalized":
        assert (curve.confidence, curve.tp, curve.fp) == ([0.95, 0.8], [1, 1], [0, 1])
    else:
        assert (curve.confidence, curve.tp, curve.fp) == ([0.8, 0.95], [0, 1], [1, 1])


def test_exact_decimal_collision_in_another_class_preserves_normalized_ap_ties():
    pa = pytest.importorskip("pyarrow")
    dtype = pd.ArrowDtype(pa.decimal256(40, 25))
    truth, preds = _tied_text_population(object, identical_spellings=False)
    preds["confidence"] = preds.confidence.map(Decimal).astype(dtype)
    other_truth, others = populations(pd.Series([Decimal(LOW), Decimal(HIGH)], dtype=dtype))
    both_truth = pd.concat([truth, other_truth.assign(instance_label="other")], ignore_index=True)
    both_preds = pd.concat([preds, others.assign(instance_label="other")], ignore_index=True)
    prepared = dm.prepare_evaluation(both_truth, both_preds, images=["sample"])
    curves = dm.build_pr_observations(
        prepared.ground_truth,
        prepared.ap_predictions,
        classes=["target", "other"],
        image_names=["sample"],
        ap_method="continuous",
    )
    by_class = {c.class_name: c for c in curves}
    tp_index = preds.confidence.astype(float).sort_values(ascending=False).index.tolist().index(2)
    assert by_class["target"].tp == [0] * tp_index + [1] * (len(preds) - tp_index)
    assert by_class["other"].tp == [1, 1]


@pytest.mark.parametrize("ordered", [False, True])
@pytest.mark.parametrize(
    "storage",
    ["decimal", "float", "fraction", "arrow_decimal", "arrow_int", "arrow_binary", "text", "mixed"],
)
def test_categorical_confidence_honors_each_public_ordering(ordered, storage):
    truth, preds = _tied_text_population(object, identical_spellings=False)
    text = preds.confidence
    if storage.startswith("arrow_"):
        pa = pytest.importorskip("pyarrow")
        if storage == "arrow_decimal":
            values = text.map(Decimal).astype(pd.ArrowDtype(pa.decimal128(8, 3)))
        elif storage == "arrow_int":
            values = (text.astype(float) == 1).astype(pd.ArrowDtype(pa.int64()))
        else:
            values = text.map(str.encode).astype(pd.ArrowDtype(pa.binary()))
    elif storage == "mixed":
        values = text.map(lambda x: x if x == "1.0" else Decimal(x))
    else:
        convert = {"decimal": Decimal, "float": float, "fraction": Fraction, "text": str}[storage]
        values = text.map(convert)
    categories = values.drop_duplicates().iloc[::-1]
    scores = pd.Series(pd.Categorical(values, categories=categories, ordered=ordered))
    preds["confidence"] = scores
    for mode in ("direct", "normalized", "source"):
        if mode == "direct":
            ap = preds
            expected = scores
        else:
            prepared = dm.prepare_evaluation(
                truth, preds, images=["sample"], confidence_representation=mode
            )
            ap = prepared.ap_predictions
            pd.testing.assert_series_equal(
                prepared.source_predictions.confidence, scores.rename("confidence")
            )
            if mode == "normalized":
                expected = values.astype(float)
            elif storage in ("text", "mixed"):
                expected = pd.Series(
                    [float(x) if isinstance(x, str) else x for x in scores], dtype=object
                )
            else:
                expected = scores
        (curve,) = dm.build_pr_observations(
            truth, ap, classes=["target"], image_names=["sample"], ap_method="continuous"
        )
        order = expected.sort_values(ascending=False)
        tp_index = order.index.tolist().index(2)
        assert curve.confidence == [float(x) for x in order]
        assert curve.tp == [0] * tp_index + [1] * (len(preds) - tp_index)
        assert curve.ap50 == float(np.float32(1 / (tp_index + 1)))


def test_ordered_categorical_preprocessing_preserves_source_comparison():
    scores = pd.Categorical([0.25, 0.75], categories=[0.75, 0.25], ordered=True)
    truth, preds = populations(scores)
    for threshold, source_ids, numeric_ids in (
        (0.25, ["low"], ["low", "high"]),
        (0.75, ["low", "high"], ["high"]),
    ):
        assert filter_by_confidence(preds, threshold).source_row_id.tolist() == source_ids
        for mode, expected in (("source", source_ids), ("normalized", numeric_ids)):
            prepared = dm.prepare_evaluation(
                truth,
                preds,
                images=["sample"],
                conf_threshold=threshold,
                confidence_representation=mode,
            )
            assert prepared.predictions.source_row_id.tolist() == expected


@pytest.mark.parametrize("ordered", [False, True])
@pytest.mark.parametrize("peer", ["validation", "invalid_geometry", "outside", "requested_empty"])
def test_source_category_decision_uses_geometry_valid_evaluation_population(ordered, peer):
    truth, preds = populations([0.75, 0.25, "0.5"])
    truth["split"] = "test"
    preds.loc[2, "image_name"] = "peer"
    if peer in ("validation", "invalid_geometry"):
        truth = pd.concat([truth, truth.assign(image_name="peer", split="val")], ignore_index=True)
    if peer == "invalid_geometry":
        preds.loc[2, BOX] = [4, 4, 4, 4]
    preds["confidence"] = pd.Categorical(
        preds.confidence, categories=[0.75, 0.25, "0.5"], ordered=ordered
    )
    expected = [0, 1] if peer in ("validation", "requested_empty") else [1, 1]
    scopes = [(["sample"], "test")]
    if peer == "validation":
        scopes.append((["sample", "peer"], None))
    if peer == "requested_empty":
        scopes = [(["sample", "peer"], None)]
    for images, split in scopes:
        prepared = dm.prepare_evaluation(
            truth, preds, images=images, split=split, confidence_representation="source"
        )
        (curve,) = dm.build_pr_observations(
            prepared.ground_truth,
            prepared.ap_predictions,
            classes=["target"],
            image_names=["sample"],
            ap_method="continuous",
        )
        assert curve.tp == expected
        assert curve.ap50 == (1.0 if expected[0] else 0.5)
        if ordered and peer == "outside":
            filtered = dm.prepare_evaluation(
                truth,
                preds,
                images=images,
                split=split,
                confidence_representation="source",
                conf_threshold=0.25,
            )
            assert filtered.predictions.source_row_id.tolist() == ["high"]


@pytest.mark.parametrize("storage", ["ordered", "unordered", "object"])
def test_source_ap_parses_strings_without_changing_byte_peers(storage):
    truth, preds = populations([b"0.95", b"8e-1", "0.5"])
    truth = pd.concat([truth, truth.assign(instance_label="other")], ignore_index=True)
    preds.loc[2, "instance_label"] = "other"
    values = preds.confidence.tolist()
    preds["confidence"] = (
        pd.Series(values, dtype=object)
        if storage == "object"
        else pd.Categorical(values, categories=values, ordered=storage == "ordered")
    )
    original = preds.copy(deep=True)
    for mode, expected in (("source", [1, 1]), ("normalized", [0, 1])):
        prepared = dm.prepare_evaluation(
            truth, preds, images=["sample"], confidence_representation=mode
        )
        result = score(prepared, 0.0)
        curve = next(curve for curve in result.pr_curves if curve.class_name == "target")
        assert curve.tp == expected
        assert curve.ap50 == (1.0 if expected[0] else 0.5)
        if mode == "source":
            assert prepared.ap_predictions.confidence.tolist() == [b"0.95", b"8e-1", 0.5]
        pd.testing.assert_frame_equal(prepared.source_predictions[original.columns], original)


@pytest.mark.parametrize("fill", [np.nan, b"8e-1"])
@pytest.mark.parametrize("peer", ["absent", "valid", "invalid"])
def test_sparse_byte_confidence_preserves_the_public_ap_order(fill, peer):
    truth, preds = populations([b"0.95", b"8e-1", "0.5"])
    truth["split"] = "test"
    if peer == "absent":
        preds = preds.iloc[:2].copy()
    else:
        truth = pd.concat([truth, truth.assign(image_name="peer", split="val")], ignore_index=True)
        preds.loc[2, "image_name"] = "peer"
        if peer == "invalid":
            preds.loc[2, BOX] = [4, 4, 4, 4]
    preds["confidence"] = pd.Series(preds.confidence, dtype=pd.SparseDtype(object, fill))
    for mode in ("direct", "normalized", "source"):
        if mode == "direct":
            ap = preds[preds.image_name == "sample"]
        else:
            prepared = dm.prepare_evaluation(
                truth, preds, images=["sample"], split="test", confidence_representation=mode
            )
            ap = prepared.ap_predictions
        (curve,) = dm.build_pr_observations(
            truth, ap, classes=["target"], image_names=["sample"], ap_method="continuous"
        )
        if mode == "normalized":
            assert (curve.confidence, curve.tp, curve.ap50) == ([0.95, 0.8], [0, 1], 0.5)
        else:
            assert (curve.confidence, curve.tp, curve.ap50) == ([0.8, 0.95], [1, 1], 1.0)


@pytest.mark.parametrize("kind", ["bytes", "text", "decimal"])
def test_sparse_ap_retains_the_released_permutation_within_numeric_ties(kind):
    truth, preds = _tied_text_population(object, identical_spellings=False)
    convert = {"bytes": str.encode, "text": str, "decimal": Decimal}[kind]
    values = preds.confidence.map(convert)
    scores = pd.Series(values, dtype=pd.SparseDtype(object, values.iloc[0]))
    preds["confidence"] = scores
    for mode in ("direct", "normalized", "source"):
        if mode == "direct":
            ap = preds
            expected = scores
        else:
            ap = dm.prepare_evaluation(
                truth, preds, images=["sample"], confidence_representation=mode
            ).ap_predictions
            if mode == "normalized":
                expected = scores.astype(float)
            elif kind == "text":
                expected = pd.Series(list(map(float, scores)), dtype=object)
            else:
                expected = scores
        (curve,) = dm.build_pr_observations(
            truth, ap, classes=["target"], image_names=["sample"], ap_method="continuous"
        )
        rank = expected.sort_values(ascending=False).index.tolist().index(2) + 1
        assert curve.tp.index(1) + 1 == rank
        assert curve.ap50 == float(np.float32(1 / rank))


@pytest.mark.skipif(np.finfo(np.longdouble).nmant <= 52, reason="platform has binary64 long double")
@pytest.mark.parametrize("fill", ["missing", "low", "high"])
def test_normalized_sparse_extended_scores_rank_before_rounding(fill):
    low = np.longdouble(0.5)
    high = np.nextafter(low, np.longdouble(1))
    values = np.array([low, high], dtype=np.longdouble)
    fill_value = {"missing": np.nan, "low": low, "high": high}[fill]
    scores = pd.Series(values, dtype=pd.SparseDtype(np.longdouble, fill_value))
    truth, preds = populations(scores)
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"])
    (curve,) = score(prepared, 0).pr_curves
    assert (curve.confidence, curve.tp, curve.fp, curve.ap50) == ([0.5, 0.5], [1, 1], [0, 1], 1.0)


@pytest.mark.parametrize("exact", [Decimal, Fraction])
def test_default_preparation_retains_float64_ap_order_for_exact_ties(exact):
    truth, pair = populations([0.5, 0.75])
    preds = pair.iloc[[0, 0, 0, 1]].reset_index(drop=True).drop(columns="source_row_id")
    preds["confidence"] = [exact(v) for v in ("0.5", "0.5", "0.75", "0.75")]
    prepared = dm.prepare_evaluation(truth, preds, images=["sample"])
    (curve,) = score(prepared, 0).pr_curves
    assert prepared.ap_predictions.confidence.dtype == np.dtype("float64")
    rounded = preds.assign(confidence=preds.confidence.astype(float))
    (released_order,) = dm.build_pr_observations(
        truth,
        rounded,
        classes=["target"],
        image_names=["sample"],
        matching_strategy="iou_prior",
        ap_method="continuous",
    )
    assert curve == released_order


@pytest.mark.parametrize(
    ("peer_image", "peer_class"), [("val", "target"), ("val", "other"), ("sample", "other")]
)
@pytest.mark.parametrize(
    ("test_value", "validation_value", "order_dtype"),
    [
        (np.int64(1), Decimal("0.25"), object),
        (np.int64(1), Fraction(1, 4), object),
        (Decimal(1), np.int64(0), float),
        (1.0, Decimal("0.25"), float),
        (1.0, np.int64(0), float),
    ],
)
def test_normalized_ap_chooses_tie_order_in_scored_population(
    peer_image, peer_class, test_value, validation_value, order_dtype
):
    truth, preds = _tied_text_population(object)
    values = ["0.5", 0.75, test_value, 1.0, 0.5] * 8
    preds["confidence"] = pd.Series(values, dtype=object)
    peer = preds.iloc[[0]].assign(
        image_name=peer_image, instance_label=peer_class, source_row_id="peer"
    )
    peer["confidence"] = pd.Series([validation_value], index=peer.index, dtype=object)
    full_truth = pd.concat(
        [truth, truth.assign(image_name=peer_image, instance_label=peer_class)], ignore_index=True
    )
    full_preds = pd.concat([preds, peer], ignore_index=True)
    reference = preds.assign(confidence=pd.Series(list(map(float, values)), dtype=order_dtype))
    options = dict(classes=["target"], image_names=["sample"], ap_method="continuous")
    (expected,) = dm.build_pr_observations(truth, reference, **options)
    for inputs, images in (
        (preds, ["sample"]),
        (full_preds, ["sample"]),
        (full_preds, ["sample", "val"]),
    ):
        prepared = dm.prepare_evaluation(full_truth, inputs, images=images)
        (curve,) = dm.build_pr_observations(truth, prepared.ap_predictions, **options)
        assert curve == expected


@pytest.mark.parametrize("kind", ["sympy-rational", "sympy-float", "mpmath"])
@pytest.mark.parametrize("representation", ["source", "normalized"])
def test_multiprecision_real_confidence(kind, representation):
    if kind == "mpmath":
        mp = pytest.importorskip("mpmath").mp.clone()
        mp.dps = 50
        values = [mp.mpf(s) for s in (LOW, HIGH)]
    else:
        sympy = pytest.importorskip("sympy")
        values = [
            sympy.Rational(s) if kind == "sympy-rational" else sympy.Float(s, 50)
            for s in (LOW, HIGH)
        ]
    truth, preds = populations(pd.Series(values, dtype=object))
    options = dict(images=["sample"], confidence_representation=representation)
    prepared = dm.prepare_evaluation(truth, preds, conf_threshold=0.5, **options)
    (curve,) = score(prepared, 0.5).pr_curves
    assert (curve.ap50, curve.tp, curve.fp) == (1.0, [1, 1], [0, 1])
    assert prepared.predictions.source_row_id.tolist() == ["high"]
    assert prepared.source_predictions.confidence.tolist() == values
    preds.loc[:, BOX] = [10, 10, 20, 20]
    nms = dm.prepare_evaluation(truth, preds, nms_containment_threshold=0.9, **options)
    assert nms.predictions.source_row_id.tolist() == ["high"]


def test_underflowed_binary_scores_rank_with_rational_peers():
    mp = pytest.importorskip("mpmath").mp
    tiny = mp.ldexp(mp.mpf(1), -(10**12))
    truth, preds = populations(
        pd.Series([tiny, Fraction(1, 2**2000), Decimal("1e-2000")], dtype=object)
    )
    prepared = dm.prepare_evaluation(
        truth, preds, images=["sample"], confidence_representation="source"
    )
    (curve,) = score(prepared, 0).pr_curves
    assert (curve.ap50, curve.tp, curve.fp) == (1.0, [1, 1, 1], [0, 1, 2])
    preds.loc[:, BOX] = [10, 10, 20, 20]
    assert apply_nms(preds, 0.9, 1.01).source_row_id.tolist() == ["high"]


def test_multiprecision_real_true_ties_keep_object_order():
    sympy = pytest.importorskip("sympy")
    values = [sympy.Float(v, 50) for v in ("0.5", "0.75", "1", "1", "0.5")] * 8
    scores = pd.Series(values, dtype=object)
    truth, pair = populations([0.0, 1.0])
    preds = pd.concat([pair.iloc[[0]]] * len(scores), ignore_index=True)
    preds["confidence"] = scores
    preds["source_row_id"] = [f"pred-{i}" for i in preds.index]
    preds.loc[2, BOX] = [10, 10, 20, 20]
    expected = (
        pd.Series(list(map(float, scores)), dtype=object)
        .sort_values(ascending=False)
        .index.tolist()
        .index(2)
    )
    for representation in ("source", "normalized"):
        prepared = dm.prepare_evaluation(
            truth, preds, images=["sample"], confidence_representation=representation
        )
        assert score(prepared, 0).pr_curves[0].tp.index(1) == expected


def test_mixed_scores_near_smallest_binary64_compare_exactly():
    mp = pytest.importorskip("mpmath").mp.clone()
    mp.prec = 200
    high = mp.ldexp(1 + mp.ldexp(1, -70), -1075)
    equal = Fraction(2**70 + 1, 2**1145)
    low = Fraction(2**72 + 1, 2**1147)
    truth, preds = populations(pd.Series([low, high], dtype=object))
    for representation in ("source", "normalized"):
        prepared = dm.prepare_evaluation(
            truth, preds, images=["sample"], confidence_representation=representation
        )
        assert score(prepared, 0).pr_curves[0].ap50 == 1
    preds.loc[:, BOX] = [10, 10, 20, 20]
    assert apply_nms(preds, 0.9, 1.01).source_row_id.tolist() == ["high"]
    preds["confidence"] = pd.Series([high, equal], dtype=object)
    assert apply_nms(preds, 0.9, 1.01).source_row_id.tolist() == ["low"]


def test_compact_decimal_confidence_does_not_expand_its_exponent():
    class CompactDecimal(Decimal):
        def as_integer_ratio(self):
            raise AssertionError("Expanded the compact decimal exponent")

    mp = pytest.importorskip("mpmath").mp
    binary = mp.ldexp(1, -(10**12))
    truth, preds = populations(
        pd.Series(
            [binary, CompactDecimal("1e-301029995663"), CompactDecimal("1e-301029995665")],
            dtype=object,
        )
    )
    prepared = dm.prepare_evaluation(
        truth, preds, images=["sample"], confidence_representation="source"
    )
    assert score(prepared, 0).pr_curves[0].tp == [1, 1, 1]
    preds.loc[:, BOX] = [10, 10, 20, 20]
    assert apply_nms(preds, 0.9, 1.01).source_row_id.tolist() == ["high"]
