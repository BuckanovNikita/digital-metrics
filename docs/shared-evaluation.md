# Shared evaluation and comparison

The legacy `compute_map` continues to mutate supplied `Metrics`
in place and return `None`, defaulting to continuous integration. `Evaluation`
continues to default to interpolated AP.

## Fixed scoring

```python
from digital_metrics import evaluate_fixed

result = evaluate_fixed(
    ground_truth, prepared_predictions, unfiltered_predictions,
    classes=["defect"], thresholds={"defect": 0.7},
    split_image_names=["image-1", "empty-image"],
    iou_threshold=0.5, matching_strategy="greedy", ap_method="interp",
)
```

The caller supplies scoped, validated ground truth; fixed scoring predictions may
already have confidence filtering or NMS. AP predictions must retain the full
geometry-valid population before that preprocessing. Neither population is
modified. This API applies no calibration, class restoration, source lineage,
model vocabulary eligibility, publication policy or data loading.

`FixedEvaluationResult` exposes `metrics`, thresholded `matches`,
`unfiltered_matches`, `cm`, `class_labels`, `gt_status`, `pred_status`, and
`pr_curves`. Status frames use the original hashable input indices as `gt_index`
and `pred_index`, with `image_name`, `instance_label`, and boolean `detected` or
`is_tp` columns. Empty-image placeholders remain in the image scope and contribute
no ground-truth boxes. Predictions on those images contribute false positives.
Classes outside the supplied vocabulary have no status records. Missing confidence
thresholds retain the existing `slice_by_conf` default of zero. Thresholds must be
finite probabilities. Currently `skip_cohen_kappa=False` raises `ValueError`; the
skipped fixed result retains `compute_metrics_from_matches`'s zero kappa default.
Legacy `NativeEngine` retains its separate skipped-kappa sentinel.

`PRObservation` fields are `class_name`, `recall`, `precision`, `confidence`,
cumulative integer `tp`/`fp`, `gt_count`, `ap50`, and `integration_method`.
`build_pr_observations` exposes the same observations independently. Observations
and `compute_map` share the authoritative assignment and AP computation, including
float32 boxes/count arithmetic, default pandas descending confidence sort and
integration sentinels. The AP loop does not rematch at fixed thresholds. Classes
without scoped ground truth receive empty observations and `ap50=None`, while
legacy metric AP fields remain NaN. Explicit image scope filters both populations
for additive fixed and curve APIs. Legacy compute_map scope behavior is preserved.

## Paired statistics

```python
from digital_metrics import compare_paired

paired = compare_paired(
    baseline.gt_status, baseline.pred_status,
    candidate.gt_status, candidate.pred_status,
    images=["image-1", "empty-image"], classes=["defect"],
    iterations=10_000, seed=0, q=0.05,
)
```

Every delta is candidate minus baseline. The exact two-sided McNemar test pairs
ground-truth indices; image bootstrap resamples shared image positions for both
models and estimates pooled-rate differences. Zero-denominator draws are skipped.
Precision contributes both the bootstrap interval and two-sided centred p-value
(with the requested iteration resolution floor); recall contributes an exact
McNemar p-value and a bootstrap interval with an intentionally unavailable p-value.
These are the unchanged arithmetic and failure behaviors extracted from the
consumer's significance implementation.

`PairedComparisonResult.by_class` maps caller-selected classes to
`PairedClassResult(precision, recall_interval, recall)`. `adjusted` is `BHResult`:
one family ordered by every class's precision, then every class's recall.
Nonfinite p-values are excluded and retain their positions as NaN. `pooled`
contains statistics restricted to the same supplied classes and stays outside
BH. `classes=None` computes only one pooled pair over every supplied observation,
with no per-class results and an empty BH family. An explicit empty class list
returns unavailable pooled tests. Duplicate class entries raise `ValueError`.
The caller owns eligibility, display ordering, exclusions and verdicts. Individual
`mcnemar_recall`, `bootstrap_precision_delta`, `bootstrap_recall_delta`, and
`adjust_benjamini_hochberg` functions are also public. Diagnostic callbacks receive
existing empty-population, out-of-scope-row and degenerate-bootstrap messages.

## Explicit rendering

```python
from pathlib import Path
from digital_metrics import render_evaluation

rendered = render_evaluation(
    result.metrics, ground_truth, result.cm, result.class_labels,
    suffix="test", path="metrics/",
    artifact_paths={"precision": Path("plots/precision-test.png")},
    caption="Model: detector\nTraining task: example",
)
```

Artifact destination keys are `dashboard`, `dtrk_dashboard`, `confusion_matrix`,
`recall`, `precision`, `perebrak`, and `nedobrak`; unknown keys raise `ValueError`.
Unspecified destinations use the existing suffixed filenames. Excel writes obey
`save_to_excel` and `save_confusion_matrix`, and an unavailable confusion matrix
has no written matrix artifact. `RenderedEvaluation` returns dashboard DataFrames,
optional `dashboard_path`, `dtrk_dashboard_path`, `confusion_matrix_path`, and
`plots`. Each `RenderedPlot` returns its actual `path`, original `caption`,
`figure`, and `axes`. Figures are closed after saving and remain inspectable.
Captions wrap at 100 characters, render as literal text above the figure and are
stored in PNG metadata under `Model identity`. Each plot saves exactly once after
annotation, including cleanup on save failure, and no interactive display occurs.
Callers own workbook identity annotation and external artifact publication.

The old `get_dashboards` still returns its two-DataFrame tuple, writes the same
filenames and CI plots, and retains its existing save flags. The old
`plot_confidence_intervals` retains `plt.show()` when no save path is supplied and
its existing saved-figure behavior. Both paths share only table/figure construction.

See the [extraction plan](plans/shared-extraction/plan.md) and
[dated validation evidence](plans/shared-extraction/evidence-2026-10-12.md).

## Preparing frames and projecting source evidence

```python
from digital_metrics import calibrate_frames, evaluate_fixed, prepare_evaluation, project_evidence

validation = prepare_evaluation(truth, predictions, images=val_images, split="val", deduplicate=True)
thresholds = calibrate_frames(validation, classes=classes, confidence_optimization="per_class")
population = prepare_evaluation(truth, predictions, images=test_images, split="test", deduplicate=True)
fixed = evaluate_fixed(
    population.ground_truth, population.predictions, population.ap_predictions,
    classes=classes, thresholds=thresholds, split_image_names=population.images,
)
evidence = project_evidence(population, fixed, thresholds=thresholds)
```

Supply the validation population itself to `evaluate_fixed` to score it at the
frozen thresholds. Global calibration is also available. Calibration requires
source ground-truth membership for every requested image, including a placeholder
row for each empty image. The optional split selects ground-truth records within the image scope.
Unknown split names and images outside the selected split raise an error.
An image assigned to both `val` and `test` raises an error. Other named splits can
be selected independently. The caller owns split selection, image provenance,
model vocabulary and required-threshold validation.

Preparation copies the source frames and preserves supplied `source_row_id`
values as unique, nonmissing strings per role. Otherwise it numbers occurrences
`gt:0`, `pred:0`, etc. across the original frames before selecting images or
filtering. Source IDs in each prepared frame identify exactly the kept occurrences.
Prediction preprocessing covers the supplied frame before image selection, so
prepared prediction indices remain stable across replays of different splits.
Ground truth deduplication considers each image across the original frame,
then assigns prepared indices within the selected split.
`ground_truth` optionally deduplicates boxes per image. `ap_predictions` retains
valid geometry before confidence filtering and NMS. `predictions` applies
`conf_threshold`, `nms_containment_threshold` and `nms_iou_threshold` through the
native preprocessor.

Prediction confidence is converted to NumPy float32 before preprocessing,
matching, calibration and AP in both the direct and prepared frame APIs.
Missing values, conversion failures, complex values and float32 results outside
the finite interval [0, 1] raise `ValueError`. Configured thresholds keep their
precision. For example, the score `0.7` rounds to `0.699999988079071` and falls
below a Python threshold of `0.7`. NMS keeps the first input occurrence among
tied overlapping predictions. Native AP uses the default pandas descending
sort on the float32 column for every input dtype.

Both `confidence_representation="normalized"` and `"source"` prepare float32
operating and AP frames. The source prediction table and evidence rows retain
the supplied scores, spellings and occurrence IDs. In evidence,
`is_below_threshold` uses the scoring value.

`reason_counts` counts excluded source occurrences. Geometry
reasons, in priority order, are `invalid_geometry:missing`,
`invalid_geometry:nonnumeric`, `invalid_geometry:nonfinite`,
`invalid_geometry:reversed_corners` and `invalid_geometry:zero_area`.
Other reasons are `duplicate_ground_truth` and `prediction_preprocessing`.
Label and confidence errors still fail validation when geometry is invalid.

`project_evidence` joins by prepared index and source occurrence. It accepts a
`PreparedEvaluation` carrying the exact frames used for fixed scoring, including
reindexed frames. Its `rows` preserve source columns and order (truth first),
and add `source_row_id`, `object_id` (defaults to the source ID), `row_type`
(`gt` or `predict`), `evaluation_status`, `exclusion_reason`,
`confidence_threshold`, `is_below_threshold`, `prepared_index`,
`matches_pre_threshold` and `matches_post_threshold`. Statuses are `TP`, `FP`,
`FN`, `background`, `filtered` and `excluded`. Post-scoring reasons also include
`confidence_threshold` and `class_not_evaluated`. Both match columns contain
lists of records ready for caller-side serialization. The standalone `before`
and `after` lists contain each relationship once in the fixed result's order.
Each record has a phase-local `match_id`, `phase`, `status`, both source IDs,
both prepared indices, both class labels, confidence and IoU. Missing sides
use None. NumPy scalar indices are boxed as Python values. Callers with custom
hashable keys supply serialization for those key types. Model identity, file
columns and persistence are caller-owned.

## Comparing scored populations

```python
from digital_metrics import compare_outcomes

tables = compare_outcomes(
    baseline, candidate, images=test_images,
    baseline_classes=set(baseline_vocabulary), candidate_classes=set(candidate_vocabulary),
    thresholds_baseline=baseline_thresholds, thresholds_candidate=candidate_thresholds,
    iterations=10_000, seed=0, q=0.05,
)
```

Pass two `FixedEvaluationResult` objects or `ScoredOutcome(counts, gt_status,
pred_status)` values with `ClassCounts(tp, fp, fn)`. Both outcomes must already
describe the supplied images, including shared GT occurrence indices. Duplicate
image names and out-of-scope observations raise an error. Images with no
observations may be included in the sampling population. The optional
`observe_class` callback receives each display class immediately before its class
work, and None before pooling. `diagnostic` receives numerical warnings. `summary`
receives the final informational message.

`ComparisonTables.rows` contains the lexically sorted union of scored classes
and both vocabularies, followed by one pooled row. The columns follow the order below.

| Column group | Ordered columns and values |
| --- | --- |
| Identity | `class_name` (literal string), `is_pooled` (bool). The last row has name `pooled`; use the flag to distinguish a literal class of that name. |
| Operating points | `threshold_baseline`, `threshold_candidate` (probabilities) |
| Counts | `tp_baseline`, `fp_baseline`, `fn_baseline`, `tp_candidate`, `fp_candidate`, `fn_candidate` (nonnegative integers or missing) |
| Precision, then recall | For each metric, its prefix followed in order by `_baseline`, `_candidate`, `_delta`, `_ci_lower`, `_ci_upper`, `_p_value`, `_p_bh` (numeric), then `_verdict` (code) |

Verdict codes are `improved`, `degraded`, `not_significant` and `unavailable`.
Thresholds and statistics use unrounded numeric values. Undefined rates, tests
and absent model evidence use pandas missing values (NaN/None). In particular,
precision is unavailable with zero predictions in comparison rows. The native
fixed `Metrics` and match-rate summaries retain their zero for that surface.
Class verdicts compare the adjusted p-value to q; pooled verdicts use the raw
p-value. Pooled thresholds and adjusted p-values are missing. With no eligible
classes all pooled counts and tests are missing.

`excluded` has the ordered string columns `class_name` and `reason`, in display
order. First identify vocabulary exclusions (`unknown_to_both`,
`unknown_to_baseline`, `unknown_to_candidate`), then `no_ground_truth`, then
`no_predictions`. A supported class with GT and predictions on only one side
can still have an exact recall test and unavailable precision test.

`methodology` contains strings `precision_test=image_bootstrap`,
`recall_test=exact_mcnemar_image_bootstrap_interval`,
`multiple_testing=benjamini_hochberg`, the float `q`, integer `family_size`
(number of finite class hypotheses), `bootstrap_iterations`, `seed`, `images`,
`classes_compared`, `classes_excluded`, the ordered list `pooled_classes`,
and string descriptions `display_population` and `pooled_population`. These
three outputs can be passed directly to a writer accepting the scientific
tables and methodology.

## Scientific summaries and plot data

- `summarize_matches(matches, classes, beta=1)` counts TP/FP by predicted label
  and FN by true label on the supplied records. It returns counts, total counts,
  per-class, micro, macro and support-weighted precision, recall and F-score,
  plus accuracy (TP divided by TP+FP+FN). Empty denominators yield zero here.
- `summarize_comparison(rows)` returns degradation and improvement counts by
  metric, classes with any finite adjusted p-value, their complement, available
  pooled deltas and the rows with a significant degradation.
- `normalize_confusion(matrix, mode)` returns counts, per-cell denominators
  and values. Modes are `raw`, `row`, `column` and `global`. Normalized
  values are percentages, with zero for empty denominators. Raw mode uses
  global denominators and integer count values.
- `pr_trace(observation)` returns class name, integration method, GT count,
  AP50 and the ordered (recall, precision, confidence, cumulative TP, cumulative
  FP) tuples. No GT gives unavailable AP and no points. No predictions for
  observed GT gives AP zero and no points.
- `render_evaluation(..., display_labels={"001": "Valve"})` draws literal
  plot-axis labels before saving. Unmapped classes retain their scientific
  names. The returned dashboard frames retain their original class keys.

### Mean AP over selected observations

Pass one AP value per selected class occurrence, using the same AP definition for
every value. This example selects AP50–95 from a persisted report.

```python
from digital_metrics import mean_available_ap

ap50_95 = {"dent": 0.75, "crack": 0.0, "stain": None}
classes = ["crack", "dent", "unknown", "stain", "crack"]
assert mean_available_ap(ap50_95.get(name) for name in classes) == 0.25
assert mean_available_ap([None]) is None
```

The caller selects the classes in order and decides whether a view has a
persisted AP population. Each repeated observation counts again. Zero is an
observed AP. Missing keys in the example yield `None`. The reducer skips
`None` and the NaN used by legacy `Metrics`. An empty available population
returns `None`.

For exact replay the reducer uses the running Python's built-in `sum` divided
by the number of available values. For `[1.0, 2**-54, 2**-54, 2**-54]` this
gives `0.25` on CPython 3.11 and `0.25000000000000006` on CPython 3.12.
The tracking API `summarize_metrics` uses NumPy's `nanmean` for its AP headline
and returns `0.25` for these four observations on both versions.
