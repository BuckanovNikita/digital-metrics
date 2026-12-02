import pytest

from digital_metrics import Metrics, mean_available_ap, summarize_metrics


def test_selected_classes_keep_repetitions_and_exclude_missing_ap() -> None:
    ap = {"a": 0.75, "b": 0.0, "no_gt": None, "outside": 1.0}
    selected = ["b", "unknown", "a", "no_gt", "b"]

    assert mean_available_ap(ap.get(name) for name in selected) == 0.25


@pytest.mark.parametrize("values", [[], [None], [float("nan"), None]])
def test_no_available_ap(values: list[float | None]) -> None:
    assert mean_available_ap(values) is None


def test_available_ap_uses_native_python_sum_in_selection_order() -> None:
    small = 2.0**-54
    values = [1.0, small, small, small]
    assert mean_available_ap(values) == 0.25000000000000006
    assert mean_available_ap(reversed(values)) == 0.25000000000000006
    # Compensated summation still depends on order for these observations.
    ordered = [1.0, 2.0**-53, 2.0**-106, 0.75 * 2.0**-106]
    assert mean_available_ap(ordered) == 0.25
    assert mean_available_ap(reversed(ordered)) == 0.25000000000000006


def test_tracking_ap_retains_its_class_table_and_mean() -> None:
    values = [1.0, 2.0**-54, 2.0**-54, 2.0**-54]
    metrics = {str(i): Metrics(tp=1, fp=0, fn=0, confidence=0.5, ap50_95=value) for i, value in enumerate(values)}
    frame, means = summarize_metrics(metrics)
    assert frame["ap50_95"].to_dict() == dict(zip(metrics, values, strict=True))
    assert means["mean_ap50_95"] == 0.25
