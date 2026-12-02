"""Public standalone detection protocol at the consumer handoff."""

import json
import math

import numpy as np
import pandas as pd
import pytest

import digital_metrics as dm


def populations():
    columns = ["image_name", "instance_label", "bbox_x_tl", "bbox_y_tl", "bbox_x_br", "bbox_y_br"]
    truth = pd.DataFrame(
        [
            ["a", "001", 0, 0, 4, 4],
            ["a", "001", 0, 0, 4, 4],
            ["empty", None, None, None, None, None],
        ],
        columns=columns,
    )
    preds = pd.DataFrame(
        [
            ["a", "001", 0, 0, 4, 4, 0.8],
            ["a", "001", 0, 0, 4, 4, 0.8],
            ["empty", "001", 0, 0, 4, 4, 0.7],
            ["a", "001", 1, 0, 0, 1, 0.7],
        ],
        columns=[*columns, "confidence"],
    )
    return truth, preds


def test_comparison_population_and_progress() -> None:
    assert hasattr(dm, "compare_outcomes")
    truth, preds = populations()
    gt = truth.iloc[[0, 2]]
    baseline = dm.evaluate_fixed(
        gt, preds.iloc[[0]], preds.iloc[[0]], classes=["001", "left"], thresholds={}
    )
    candidate = dm.evaluate_fixed(
        gt, preds.iloc[[2]], preds.iloc[[2]], classes=["001", "right"], thresholds={}
    )
    events = []
    result = dm.compare_outcomes(
        baseline,
        candidate,
        images=["a", "empty"],
        thresholds_baseline={"001": 0.75},
        thresholds_candidate={"001": 0.67},
        observe_class=events.append,
        iterations=10,
    )
    assert events == ["001", "left", "right", None]
    assert result.rows.class_name.tolist() == ["001", "left", "right", "pooled"]
    assert result.excluded.reason.tolist() == ["unknown_to_candidate", "unknown_to_baseline"]
    assert (
        result.methodology["pooled_classes"] == ["001"] and result.methodology["family_size"] == 2
    )
    assert (
        result.rows.iloc[0].threshold_baseline == 0.75 and result.rows.iloc[0].precision_delta == -1
    )
    assert result.rows.iloc[-1].recall_delta == -1 and math.isnan(result.rows.iloc[-1].recall_p_bh)
    empty = dm.compare_outcomes(
        baseline,
        candidate,
        images=["a", "empty"],
        thresholds_baseline={},
        thresholds_candidate={},
        baseline_classes=set(),
        candidate_classes=set(),
    )
    assert empty.methodology["pooled_classes"] == []
    assert math.isnan(empty.rows.iloc[-1].tp_baseline)
    assert set(empty.excluded.reason) == {"unknown_to_both"}


def test_preparation_lineage_and_calibration() -> None:
    assert hasattr(dm, "prepare_evaluation")
    truth, preds = populations()
    originals = [frame.copy() for frame in (truth, preds)]
    prepared = dm.prepare_evaluation(
        truth, preds, images=["a", "empty"], deduplicate=True, nms_containment_threshold=0.9
    )
    assert prepared.reason_counts == {
        "duplicate_ground_truth": 1,
        "invalid_geometry:reversed_corners": 1,
        "prediction_preprocessing": 1,
    }
    assert len(prepared.ap_predictions) == 3 and len(prepared.predictions) == 2
    thresholds = dm.calibrate_frames(prepared, classes=["001"])
    assert thresholds["001"] == pytest.approx(0.8)
    fixed = dm.evaluate_fixed(
        prepared.ground_truth,
        prepared.predictions,
        prepared.ap_predictions,
        classes=["001"],
        thresholds={"001": 0.75},
        split_image_names=prepared.images,
    )
    evidence = dm.project_evidence(prepared, fixed, thresholds={"001": 0.75})
    rows = evidence.rows.set_index("source_row_id")
    assert rows.at["gt:2", "evaluation_status"] == "background"
    assert rows.at["pred:2", "evaluation_status"] == "filtered"
    assert rows.at["pred:3", "exclusion_reason"] == "invalid_geometry:reversed_corners"
    assert json.loads(json.dumps(evidence.after)) == evidence.after
    assert evidence.after[0]["gt_source_row_id"] in {"gt:0", "gt:1"}
    assert evidence.after[0]["pred_source_row_id"] in {"pred:0", "pred:1"}
    assert fixed.pr_curves[0].gt_count == 1 and fixed.pr_curves[0].ap50 == fixed.metrics["001"].ap50
    for actual, expected in zip((truth, preds), originals, strict=True):
        pd.testing.assert_frame_equal(actual, expected)


def test_scientific_summaries_and_plot_alias(tmp_path) -> None:
    assert hasattr(dm, "normalize_confusion")
    values = dm.normalize_confusion([[0, 0], [1, 3]], "row")
    assert values.values == [[0, 0], [25, 75]] and values.denominators == [[0, 0], [4, 4]]
    truth, preds = populations()
    fixed = dm.evaluate_fixed(
        truth.iloc[[0, 2]],
        preds.iloc[[0, 2]],
        preds.iloc[[0, 2]],
        classes=["001", "other"],
        thresholds={},
    )
    report = dm.summarize_matches(
        [m for matches in fixed.matches.values() for m in matches], ["001", "other"]
    )
    assert report.by_class["001"].precision == 0.5 and report.micro.recall == 1
    assert report.macro.precision == 0.25 and report.weighted.precision == 0.5
    assert dm.pr_trace(fixed.pr_curves[1]).ap50 is None
    rendered = dm.render_evaluation(
        fixed.metrics,
        truth,
        fixed.cm,
        fixed.class_labels,
        display_labels={"001": "Valve"},
        path=str(tmp_path),
        save_to_excel=False,
    )
    assert [t.get_text() for t in rendered.plots["precision"].axes.get_xticklabels()] == [
        "Valve",
        "other",
    ]


def test_malformed_geometry_priority_and_strict_labels() -> None:
    truth, preds = populations()
    malformed = pd.concat([preds.iloc[[0]]] * 5, ignore_index=True)
    malformed["bbox_x_tl"] = pd.Series([None, "bad", float("inf"), 12.0, 1.0], dtype=object)
    malformed["bbox_x_br"] = [0.0, 0.0, 0.0, 0.0, 1.0]
    malformed["source_row_id"] = list("abcde")
    prepared = dm.prepare_evaluation(truth, malformed, images=["a"])
    assert prepared.excluded_predictions == dict(
        zip(
            "abcde",
            [
                "invalid_geometry:missing",
                "invalid_geometry:nonnumeric",
                "invalid_geometry:nonfinite",
                "invalid_geometry:reversed_corners",
                "invalid_geometry:zero_area",
            ],
            strict=True,
        )
    )
    for column, value, message in (
        ("confidence", 2.0, "confidence"),
        ("instance_label", None, "instance_label"),
        ("instance_label", "background", "reserved"),
    ):
        bad = malformed.copy()
        bad.loc[0, column] = value
        with pytest.raises(ValueError, match=message):
            dm.prepare_evaluation(truth, bad, images=["a"])


def test_scopes_and_reindexed_occurrences() -> None:
    from dataclasses import replace

    truth, preds = populations()
    truth["split"] = ["val", "test", "val"]
    with pytest.raises(ValueError, match="overlap"):
        dm.prepare_evaluation(truth, preds, images=["a", "empty"], split="val")
    truth.loc[1, "split"] = "night"
    truth["source_row_id"] = ["first", "second", "sky"]
    truth = pd.concat(
        [truth, truth.iloc[[2]].assign(split="night", source_row_id="night-sky")], ignore_index=True
    )
    preds["source_row_id"] = ["high", "tied", "false", "invalid"]
    for split, expected in (("val", "first"), ("night", "second")):
        prepared = dm.prepare_evaluation(truth, preds, images=["a", "empty"], split=split)
        gt = prepared.ground_truth.set_axis(range(10, 10 + len(prepared.ground_truth)))
        pred = prepared.predictions.set_axis([35, 29, 55])
        prepared = replace(prepared, ground_truth=gt, predictions=pred)
        fixed = dm.evaluate_fixed(
            gt,
            pred,
            prepared.ap_predictions,
            classes=["001"],
            thresholds={"001": 0.0},
            split_image_names=prepared.images,
        )
        evidence = dm.project_evidence(prepared, fixed, thresholds={"001": 0.0})
        rows = evidence.rows.set_index("source_row_id")
        assert rows.at[expected, "prepared_index"] == 10
        assert rows.at["false", "evaluation_status"] == "FP"
        assert rows.at["false", "matches_post_threshold"][0]["gt_source_row_id"] is None
        assert rows.at["false", "matches_post_threshold"][0]["pred_index"] == 55
        assert sorted(rows.loc[["high", "tied"], "evaluation_status"]) == ["FP", "TP"]
        assert rows.at[expected, "matches_post_threshold"][0]["gt_source_row_id"] == expected


def test_all_exclusions_and_one_sided_precision_have_observable_boundaries() -> None:
    truth, preds = populations()
    extra = truth.iloc[[0]].assign(instance_label="nopreds")
    gt = pd.concat([truth.iloc[[0, 2]], extra], ignore_index=True)
    classes = ["001", "neither", "nopreds", "nothing", "left", "right"]
    baseline = dm.evaluate_fixed(gt, preds.iloc[:0], preds.iloc[:0], classes=classes, thresholds={})
    candidate = dm.evaluate_fixed(
        gt, preds.iloc[[0]], preds.iloc[[0]], classes=classes, thresholds={}
    )
    events = []
    compared = dm.compare_outcomes(
        baseline,
        candidate,
        images=["a", "empty"],
        thresholds_candidate={},
        thresholds_baseline={},
        baseline_classes=set(classes) - {"neither", "right"},
        candidate_classes=set(classes) - {"neither", "left"},
        iterations=8,
        observe_class=events.append,
        diagnostic=events.append,
        summary=events.append,
    )
    warning = "The precision bootstrap needs rows from both models, got 0 and 1"
    assert events == [
        "001",
        warning,
        "left",
        "neither",
        "nopreds",
        "nothing",
        "right",
        None,
        warning,
        "Comparison assembled: 1 classes compared, 5 excluded, BH family of 1",
    ]
    assert compared.excluded.reason.tolist() == [
        "unknown_to_candidate",
        "unknown_to_both",
        "no_predictions",
        "no_ground_truth",
        "unknown_to_baseline",
    ]
    summary = dm.summarize_comparison(compared.rows)
    assert summary.headline["classes_tested"] == 1 and summary.headline["classes_excluded"] == 5
    assert "pooled_delta_precision" not in summary.headline
    assert math.isnan(compared.rows.iloc[0].precision_baseline)
    assert baseline.metrics["001"].precision == 0.0
    assert dm.summarize_matches([], ["001"]).by_class["001"].precision == 0.0


def test_normalized_counts_and_authoritative_tied_pr_observations() -> None:
    for mode, expected in (
        ("raw", [[0, 0], [1, 3]]),
        ("column", [[0, 0], [100.0, 100.0]]),
        ("global", [[0, 0], [25.0, 75.0]]),
    ):
        result = dm.normalize_confusion([[0, 0], [1, 3]], mode)
        assert result.values == expected
        assert result.counts == [[0, 0], [1, 3]]
    truth, preds = populations()
    fixed = dm.evaluate_fixed(
        truth.iloc[[0, 2]],
        preds.iloc[[0, 1]],
        preds.iloc[[0, 1]],
        classes=["001", "absent"],
        thresholds={},
    )
    curve = dm.pr_trace(fixed.pr_curves[0])
    assert curve.ap50 == fixed.metrics["001"].ap50
    score = float(np.float32(0.8))
    assert curve.samples == [(1.0, 1.0, score, 1, 0), (1.0, 0.5, score, 1, 1)]
    assert dm.pr_trace(fixed.pr_curves[1]).samples == []


def test_scoped_replay_preserves_global_prepared_prediction_indices() -> None:
    truth, preds = populations()
    truth = pd.concat(
        [truth.assign(image_name="val", split="val"), truth.assign(split="test")], ignore_index=True
    )
    preds = pd.concat([preds.iloc[[0]].assign(image_name="val"), preds], ignore_index=True)
    prepared = dm.prepare_evaluation(
        truth, preds, images=["a", "empty"], split="test", nms_containment_threshold=0.9
    )
    assert prepared.predictions.index.tolist() == [1, 2]
    assert prepared.predictions.source_row_id.tolist() == ["pred:1", "pred:3"]
    assert prepared.source_predictions.source_row_id.tolist() == [
        "pred:1",
        "pred:2",
        "pred:3",
        "pred:4",
    ]


def test_named_population_deduplicates_before_split() -> None:
    truth, preds = populations()
    gt = truth.iloc[[0, 0, 0]].assign(image_name=["a", "a", "b"], split=["train", "night", "night"])
    prepared = dm.prepare_evaluation(
        gt, preds.iloc[:0], images=["a", "b"], split="night", deduplicate=True
    )
    assert prepared.ground_truth.source_row_id.tolist() == ["gt:2"]
    assert prepared.excluded_ground_truth == {"gt:1": "duplicate_ground_truth"}


def test_named_calibration_rejects_an_unknown_split_or_mismatched_images() -> None:
    truth, preds = populations()
    gt = truth.assign(split=["val", "val", "night"])
    with pytest.raises(ValueError, match="split"):
        dm.prepare_evaluation(gt, preds, images=["a"], split="vla")
    with pytest.raises(ValueError, match="scope"):
        dm.prepare_evaluation(gt, preds, images=["a", "empty"], split="val")
    from dataclasses import replace

    scoped = dm.prepare_evaluation(gt, preds, images=["a"], split="val")
    with pytest.raises(ValueError, match="scope"):
        dm.calibrate_frames(replace(scoped, images=["empty"]), classes=["001"])
    background = dm.prepare_evaluation(gt, preds, images=["empty"], split="night")
    assert set(dm.calibrate_frames(background, classes=["001"])) == {"001"}


def test_multiindex_source_mapping_accepts_complete_tuples_and_rejects_missing_components() -> None:
    from dataclasses import replace

    truth, preds = populations()
    prep = dm.prepare_evaluation(truth.iloc[[0, 2]], preds.iloc[[0]], images=["a", "empty"])
    indexed = replace(
        prep,
        ground_truth=prep.ground_truth.set_axis(pd.MultiIndex.from_tuples([("a", 1), ("b", 2)])),
        predictions=prep.predictions.set_axis(pd.MultiIndex.from_tuples([("a", 3)])),
    )
    result = dm.evaluate_fixed(
        indexed.ground_truth,
        indexed.predictions,
        indexed.ap_predictions,
        classes=["001"],
        thresholds={},
    )
    evidence = dm.project_evidence(indexed, result, thresholds={})
    assert evidence.after[0]["gt_index"] == ("a", 1) and evidence.after[0]["pred_index"] == ("a", 3)
    broken = replace(
        indexed, predictions=prep.predictions.set_axis(pd.MultiIndex.from_tuples([("a", None)]))
    )
    with pytest.raises(ValueError, match="nonmissing"):
        dm.project_evidence(broken, result, thresholds={})


def test_scored_outcomes_must_share_the_requested_image_scope() -> None:
    truth, preds = populations()
    gt = truth.iloc[[0, 2]]
    baseline = dm.evaluate_fixed(
        gt, preds.iloc[[0, 2]], preds.iloc[[0, 2]], classes=["001"], thresholds={}
    )
    candidate = dm.evaluate_fixed(
        gt, preds.iloc[[0]], preds.iloc[[0]], classes=["001"], thresholds={}
    )
    for images in (["a"], ["a", "empty", "a"]):
        with pytest.raises(ValueError, match="scope"):
            dm.compare_outcomes(
                baseline,
                candidate,
                images=images,
                thresholds_candidate={},
                thresholds_baseline={},
                iterations=8,
            )
    compared = dm.compare_outcomes(
        baseline,
        candidate,
        images=["a", "empty", "true-negative"],
        thresholds_candidate={},
        thresholds_baseline={},
        iterations=8,
    )
    assert compared.methodology["images"] == 3
