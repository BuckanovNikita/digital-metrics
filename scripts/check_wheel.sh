#!/usr/bin/env bash
# Exercise the sdist-built wheel as a downstream library user, without the optional extras.
# Usage: check_wheel.sh [DIST_DIR]
# With DIST_DIR, check the single wheel already there and build nothing.
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
dist=
if [ "$#" -gt 0 ]; then
    dist=$(cd "$1" && pwd)
    wheels=("$dist"/*.whl)
    if [ "${#wheels[@]}" -ne 1 ] || [ ! -f "${wheels[0]}" ]; then
        echo "check_wheel.sh: $dist must contain exactly one *.whl" >&2
        exit 1
    fi
fi
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
unset PYTHONPATH MYPYPATH
export MPLBACKEND=Agg MPLCONFIGDIR="$scratch/matplotlib"

# By default uv build creates the sdist first, then builds the wheel from it.
if [ -z "$dist" ]; then
    dist="$scratch/dist"
    uv build "$project" --out-dir "$dist"
fi
# The lowest and the highest Python version the package declares.
for version in 3.12 3.14; do
    mkdir "$scratch/$version"
    cd "$scratch/$version"
    uv venv --python "$version" venv
    python="$PWD/venv/bin/python"
    # No extras: ultralytics, torchmetrics and clearml pull in heavy frameworks.
    uv pip install --python "$python" "$dist"/*.whl
    uv pip check --python "$python"
    "$python" -I - <<'PY'
import importlib
import pkgutil
import re
from importlib.metadata import metadata, requires, version
from pathlib import Path

import pandas as pd

import digital_metrics

package = metadata("digital-metrics")
assert package["Name"] == "digital-metrics", package["Name"]
assert package.get_all("License-File") == ["LICENSE"], package.get_all("License-File")
assert package.get_all("Author-email") is None and package.get_all("Maintainer-email") is None
description = package["Description"]
# PyPI serves the description from pypi.org, so a relative target is a dead link there,
# and it shows a mermaid fence as source text.
assert not re.search(r"\]\((?!https?://|mailto:|#)", description), "relative link in the PyPI description"
assert "```mermaid" not in description
# The link rewrite also turns a relative image into a GitHub page URL, which PyPI cannot show.
assert not re.search(r"!\[[^\]]*\]\([^)]*/blob/", description), "image in the PyPI description points at a GitHub page"
assert f"/blob/v{version('digital-metrics')}/" in description
assert not [line for line in requires("digital-metrics") or [] if " @ " in line], "direct reference in Requires-Dist"

# Every module of the wheel imports without the optional extras.
for module in pkgutil.walk_packages(digital_metrics.__path__, "digital_metrics."):
    importlib.import_module(module.name)

# Hand-computed counts of a two-image case: class_a has 3 TP, 2 FP and 0 FN.
columns = ["image_name", "instance_label", "bbox_x_tl", "bbox_y_tl", "bbox_x_br", "bbox_y_br"]
truth = pd.DataFrame(
    [
        ("img1", "class_a", 0, 0, 100, 100, "test"),
        ("img1", "class_b", 200, 200, 300, 300, "test"),
        ("img2", "class_a", 0, 0, 100, 100, "test"),
        ("img2", "class_a", 200, 200, 300, 300, "test"),
    ],
    columns=[*columns, "split"],
)
predictions = pd.DataFrame(
    [
        ("img1", "class_a", 0, 0, 100, 100, 0.90),
        ("img1", "class_b", 200, 200, 300, 300, 0.80),
        ("img1", "class_a", 150, 150, 250, 250, 0.30),
        ("img2", "class_a", 0, 0, 100, 100, 0.95),
        ("img2", "class_a", 200, 200, 300, 300, 0.85),
        ("img2", "class_a", 250, 250, 350, 350, 0.20),
    ],
    columns=[*columns, "confidence"],
)
evaluation = digital_metrics.Evaluation(predictions, truth, iou_threshold=0.5)
evaluation(split="all", find_best_confs=False)
assert set(evaluation.metrics) == {"class_a", "class_b"}, set(evaluation.metrics)
class_a = evaluation.metrics["class_a"]
assert abs(class_a.precision - 0.6) < 1e-9 and abs(class_a.recall - 1.0) < 1e-9, (class_a.precision, class_a.recall)
# Confidences are float32, so the interpolated AP of a perfect ranking is 1.0 up to rounding.
assert abs(class_a.ap50 - 1.0) < 0.01, class_a.ap50
assert abs(evaluation.metrics["class_b"].precision - 1.0) < 1e-9
# The Excel dashboard needs openpyxl, a runtime dependency of the wheel.
evaluation.get_dashboards(save_to_excel=True, path="dashboards")
assert any(Path("dashboards").rglob("*.xlsx")), "no dashboard written"
PY
done
