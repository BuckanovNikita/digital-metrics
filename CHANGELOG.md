# Changelog

Generated from Conventional Commits. Curated notes through 0.5.3 are preserved
in `docs/changelog-history.md`.

## v0.12.1 (2026-12-05)

### Bug Fixes

- correct a stale module path in a docstring

  Bypass proof for the deploy-key release. (`dedce5e`)


### Continuous Integration

- push the release with the deploy key and add dependabot

  Deploy-key release, Dependabot. (`90dd05e`)


### Documentation

- describe the tag push that starts pypi.yml

  Documentation only. (`e1fe421`)

## v0.12.0 (2026-12-04)

### Build System

- check the built wheel before upload

  scripts/check_wheel.sh builds the sdist and the wheel built from it (or takes a single wheel from a directory), installs the wheel without extras on the lowest and the highest supported Python, runs uv pip check, imports every module, runs one evaluation with a hand-computed result and an Excel dashboard, and asserts the PyPI metadata: name, licence file, no e-mail, no relative link, mermaid fence or GitHub-page image in the description, no direct reference.

  Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com> (`28671a1`)


### Continuous Integration

- set GH_REPO for the PyPI dispatch step

  Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com> (`434d63b`)

- upload each release to PyPI

  pypi.yml builds the tag, accepts only a release commit on main, checks the files with twine and scripts/check_wheel.sh, and uploads them in a separate job that holds only id-token: write and uses Trusted Publishing. The release job starts it with workflow_dispatch for a tag that appeared at HEAD during the run and exists on the remote, because a tag pushed with GITHUB_TOKEN starts no workflow.

  Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com> (`e31d61c`)

- **release**: trigger the release on push to main

  GitHub blocks pull_request_target on public repositories unless an Actions policy allows it, so the release starts on a push to main, the way a merged pull request arrives. The job no longer needs the merged condition and uses one constant concurrency group. The documentation says that any push to main starts the release.

  Refs #41

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com> (`3f3ef6a`)


### Documentation

- say a re-run uses the workflow file of the original run

  Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com> (`0320e92`)

- record how a release reaches PyPI

  Describe the upload workflow, that no PyPI token is stored, how the release job finds the tag to upload, and the recovery steps. Add the contributor rule to run scripts/check_wheel.sh after changing the README, the packaging tables or the script.

  Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com> (`668a627`)

- point repository references at sv-vibe/digital-metrics

  The repository moved from Wasilkas to the sv-vibe organization on 2026-12-04. Install commands, clone commands, the agent delivery rules and the package metadata URLs still named the old location, which now works only through GitHub's transfer redirects.

  The generated CHANGELOG.md, the curated release history and the authors field are left unchanged.

  Refs #43

  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com> (`26889ac`)


### Features

- make digital-metrics installable from PyPI

  Add the MIT LICENSE and declare it with a PEP 639 expression, drop the licence classifier and the author e-mail, add project URLs and classifiers, build the PyPI description from README.md with hatch-fancy-pypi-readme so relative links point at the release tag, and limit the sdist to the package, README, changelog and pyproject.toml. Install instructions name the PyPI package instead of a Git URL.

  Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com> (`cb93e0e`)

## v0.11.0 (2026-12-02)

### Build System

- require Python 3.12

  Raise requires-python to >=3.12, list Python 3.12, 3.13 and 3.14, and make the local gate run on the minimum with .python-version and mypy python_version. Raise the numpy, pandas, scipy, scikit-learn, matplotlib and pydantic floors to the lowest versions that ship wheels for Python 3.12.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com> (`036ef7d`)
  **Breaking change:** Python 3.11 is no longer supported; the minimum versions of numpy (1.26.0), pandas (2.1.1), scipy (1.11.2), scikit-learn (1.3.1), matplotlib (3.7.3) and pydantic (2.0.2) are higher.


### Chores

- **hooks**: scope checks and make releases explicit

  (cherry picked from commit de3b1e56f25e182de83dbbe931b237bd5d374dac)

  Only the hook scoping and the contributor verification notes are applied here. This repository keeps its automatic release workflow, so the changes that made releases an explicit local command are left out. (`61a4ec3`)

- **tooling**: configure prek and portable verification policies

  (cherry picked from commit 0b394c33fc2d5635f8d981808ab03cdfb3bb2022) (`55274e4`)


### Code Style

- apply Ruff formatting

  (cherry picked from commit cc4c46ff6d5b383c2c3858bd1e6667fe63fadc59)

  Reproduced by running `ruff format .` on this repository's tree, which also covers the modules added after v0.7.0. (`37d7489`)


### Documentation

- align agent instructions with this repository's contracts and workflow

  The cherry-picked AGENTS.md and DOCS.md described the fork at 0.7.0. Name the canonical repository, document the automatic release on merge, add the modules and exports from 0.8.0-0.10.0 and the float32 confidence contract, and point the history note at the commit that still holds the uncompressed documents.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com> (`e759a6a`)

- move issue tracking to GitHub (BuckanovNikita/digital-metrics#6)

  (cherry picked from commit f15d3f9caa6544054e0371ca779c91031e692d90) (`2beca3a`)

- compress agent instructions and docs into AGENTS.md and DOCS.md (SIP-159) (BuckanovNikita/digital-metrics#2) (`4af7500`)

- compress agent instructions and docs into AGENTS.md and DOCS.md

  Fold fork-only agent, tracker, development and infrastructure docs into AGENTS.md and DOCS.md, drop the fork-added hook verification section of docs/local-release.md and repoint one code comment (SIP-159).

  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_016WEx4mbyqn8ycwqe5z2khR (`4af7500`)

- restore the upstream-owned local release guide

  docs/local-release.md exists in the upstream tree, so the fork rule for this task leaves it untouched. Refs SIP-159.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_016WEx4mbyqn8ycwqe5z2khR

  ---------

  Co-authored-by: Claude Opus 5.5 <noreply@anthropic.com> (cherry picked from commit d6d43fbdbfd4d34e56442e3f3fe24cd60d3098c1) (`4af7500`)

- **workflow**: adopt Linear and human-merged GitHub PRs (SIP-106) (BuckanovNikita/digital-metrics#1) (`df6b1e1`)

- **workflow**: adopt Linear and human-merged GitHub PRs (SIP-106)

  Add the base tracker guidance: Linear team SIP, project digital-metrics, owns planning and status; GitHub PRs own review and delivery; agents push task branches and open PRs, humans merge. Point AGENTS.md at the guidance.

  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_016WEx4jmsMbXU7kn5iQCfD7 (`df6b1e1`)

- **workflow**: close the independent review's findings (SIP-106)

  Restore the rule that lets dependent tickets share a branch, let work that changes no files complete, name who moves a merged issue to Done, list the Triage state, map the category roles to the team's existing labels, and use the heading the setup skill looks for.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_016WEx4jmsMbXU7kn5iQCfD7 (`df6b1e1`)

- **workflow**: close the second review's findings (SIP-106)

  Name the release procedure as the exception to the rule about main, and require a Conventional Commit PR title because releases are computed from commit subjects.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_016WEx4jmsMbXU7kn5iQCfD7

  ---------

  Co-authored-by: Claude Opus 5.5 <noreply@anthropic.com> (cherry picked from commit 2a3bd545bd69095c5cc9c63adb55176c1a0fab51) (`df6b1e1`)

- update host access rule in infrastructure migration notice

  Wildcard name lookup was probed and dropped. A project reaches its own services with kubectl port-forward; only the dedicated services have host names.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_016WEx4i97z2TUYhvraSHe4J (cherry picked from commit 25691bddfe78a94609502ec332fc296196888188) (`e11952c`)

- add infrastructure migration notice

  The shared k8s-infra development stands are being removed. This file records what stops working here and the one-time migration this repository must do; it is deleted once the migration is complete.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_016WEx4i97z2TUYhvraSHe4J (cherry picked from commit 59db294d3beb357b40a91d337b2d9f0db64658d7) (`29b6cbe`)

- **agents**: drop trailing blank line in metric internals

  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_016WEx4itbtKDne2BEZLVEAw (cherry picked from commit 676c4d6166356499bac0f1a66557ca0319888cab) (`9b77696`)

- **agents**: refactor agent instructions and skills to current best practices

  Restructure AGENTS.md/CLAUDE.md and authored project skills per the agent-instructions-20261104 rollout: third-person what+when skill descriptions, key instructions first, progressive disclosure, no duplicated personal-host policy, dated facts labelled as history. Every normative rule is traced in agent-skills docs/plans/agent-instructions-refactor-20261104/units/.

  Staged only; applied later by the hash-locked rollout.

  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_016WEx4itbtKDne2BEZLVEAw (cherry picked from commit 3f33c3f0fd43187d2d2170ff050099ac7ba359e0) (`3c831ec`)

- **agents**: refactor agent instructions and skills to current best practices

  Restructure AGENTS.md/CLAUDE.md and authored project skills per the agent-instructions-20261104 rollout: third-person what+when skill descriptions, key instructions first, progressive disclosure, no duplicated personal-host policy, dated facts labelled as history. Every normative rule is traced in agent-skills docs/plans/agent-instructions-refactor-20261104/units/.

  Staged only; applied later by the hash-locked rollout.

  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_016WEx4itbtKDne2BEZLVEAw (cherry picked from commit 09447d075cc15e25cf8ce40d8681f57377950103) (`48e7049`)


### Refactoring

- use Python 3.12 type statements and drop postponed annotations

  Private aliases become type statements; public Literal aliases stay plain assignments so typing.get_args keeps working on them. Remove the remaining from __future__ import annotations lines.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com> (`0b28a7c`)

- drop duplicated code, no-op casts and tooling tests from 0.6.0–0.7.0 (BuckanovNikita/digital-metrics#7) (BuckanovNikita/digital-metrics#8) (`c7d07d2`)

- drop duplicated backend counting passes and validation boilerplate

  - compute_*_metrics matched thresholded predictions three times (raw_prf1,
  raw_counts, complete_counts); complete_counts alone now attaches counts.
- calibrate_raw reuses _DictionaryCounts instead of a copy of its bookkeeping.
- Remove curve-reading helpers left unreferenced since 0.6.1 and their tests.
- validate_predictions replaces the dummy ground-truth frame; one helper
  normalizes frames with an optional image scope; AP kernel no longer
  re-validates inputs its public entry points already checked.
- Shared option/unit-interval validators replace repeated literals; drop
  no-op numeric casts.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com> (`c7d07d2`)

- share reporting names, Wilson interval and mask helpers

  - One artifact-name table and CI metric tuple serve get_dashboards and
  render_evaluation; Metrics.wilson_interval replaces three copies of the
  counts_observed/NaN interval branch; validate_confidence_level replaces a
  throwaway interval call used only for its argument check.
- Evaluation validates its inputs once instead of copying them first, looks
  up inference image paths with one groupby instead of a scan per path, and
  no longer repeats split/frame validation already done by its caller.
- compute_kappa rasterizes both box sets through one helper; drop index and
  count casts that were no-ops.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com> (`c7d07d2`)

- keep threshold and artifact-key checks byte-compatible

  Restore the numpy finiteness predicate for backend thresholds and check unknown artifact keys before building paths, so out-of-contract inputs fail exactly as before; make the shared Wilson helper private.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>

  ---------

  Co-authored-by: Claude Fable 5.2 <noreply@anthropic.com> (cherry picked from commit f6d19c2cc0d278db3566be6e96a0f8796c9fb736)

  Re-derived on this repository's code, which validates and converts confidence to float32 in one step: the prediction-only validator returns those scores, and the AP kernel keeps validating its inputs, so that part of the original change is left out. (`c7d07d2`)


### Testing

- drop cases that check type-guaranteed inputs or test helpers

  Remove cases passing strings outside Literal aliases, assertions on annotated return types, the test of the boundary test's own helper and the Markdown link check; the runtime guards and the library-boundary test stay.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com> (`c7d07d2`)

- remove the release-helper suite that exercised external tools

  tests/test_local_release.py drove git, uv, Python Semantic Release and prek through scripts/local_release.py and covered no product code. Drop it with its only-used dev dependency (pyyaml) and update the agent instructions; prek stays because local_release.py calls it at runtime.

  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com> (`c7d07d2`)

## v0.10.0 (2026-12-02)

### Bug Fixes

- **scoring**: validate confidence dtype before checking for missing values (`855954a`)

- **scoring**: reject record-valued confidences (`9ac917d`)

- **scoring**: validate boxed and masked confidence before casting (`705e8e5`)

- **scoring**: validate observed float32 scores and match updates (`72f4e79`)


### Features

- score prediction confidence as float32 (`6f9ef2c`)

## v0.9.1 (2026-12-02)

### Bug Fixes

- compare compact confidence scores at exact precision (`e6b3b67`)

- preserve multiprecision real confidence decisions (`a355666`)


### Continuous Integration

- isolate skipped pull requests from release concurrency

  Refs #26 (`a19aa8e`)

- publish digital-metrics releases after merged pull requests

  Refs #26 (`d27c7c6`)

## v0.9.0 (2026-12-02)

### Features

- average selected available AP observations (`251a10c`)

## v0.8.1 (2026-12-02)

### Bug Fixes

- scope mixed confidence tie ordering to the scored population (`1d99ceb`)

- preserve exact scores and normalized AP tie order (`d68f6d8`)

- preserve sparse confidence ordering in AP (`6df937d`)

- preserve source score decisions across splits and classes (`fb114b1`)

- retain declared category order for confidence decisions (`d526dd6`)

- preserve Arrow confidence ordering through evaluation (`6870b30`)

- preserve public AP ties and expose source score representation (`002d910`)

- preserve mixed NumPy integer AP tie order (`d17eb86`)

- preserve confidence precision for preprocessing and AP ranking (`79da893`)

## v0.8.0 (2026-12-01)

### Continuous Integration

- release digital-metrics from main (`d38d7ac`)


### Features

- expose source-level detection evidence and scored comparisons (`ce83f47`)

## v0.7.0 (2026-10-12)

### Features

- expose fixed evaluation paired statistics and explicit rendering (`cb330a8`)

## v0.6.1 (2026-10-05)

### Bug Fixes

- correct evaluation contracts backend counts and reporting (`659cf14`)

## v0.6.0 (2026-10-01)

### Bug Fixes

- preserve valid class-aware box assignments (`8136eca`)

- count unmatched detections in YOLO confusion matrix (`c2cdca3`)

- accumulate auto predictions across splits (`15e223d`)

- release GPU memory after YOLO inference

  Ultralytics' predictor keeps the last batch's tensors (results/batch/im/im0s) and the model weights on the device, and PyTorch's caching allocator keeps the blocks it freed reserved for the process. Together they left a run's peak VRAM (tens of GB on large image sets) occupied for the rest of the process's life, long after predict_to_dataframe had returned its DataFrame.

  predict_on_images now runs the chunk loop under try/finally and calls _release_gpu_memory on the way out: it clears the predictor's tensor attributes, moves the model back to CPU, collects, and empties the CUDA allocator cache. Detections are already numpy by that point, so nothing needed from the GPU survives. Putting it in finally also frees the device on the error/OOM path, where holding on is worst.

  Torch is imported lazily and a CPU-only or torch-free install is a no-op, so the core install stays torch-free.

  Bumps the version to 0.5.3 and records the change (plus the docs split) in the changelog.

  Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_013fV16vTEe1KXS36uUShXV9 (`c571ec0`)

- keep NA GT labels out of kappa and backends

  Empty images carry a placeholder GT row with a NA instance_label. That label still reached two paths the earlier fix missed: the Cohen's kappa loop indexed metrics[nan] (KeyError), and both external backends sorted it against the string labels (TypeError) before mapping it to a class index (NaN -> int64 cast).

  Add validation.drop_na_labels and call it in the backends after the image set is scoped, so an empty image stays in scope (its predictions still count as FPs) while its placeholder row is dropped; drop NA labels in the kappa loop too.

  Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_014Kj2FFUaJPgYFYyFuBEdb2 (`8fb404c`)

- ignore NA GT labels from empty-image rows

  Empty images carry a placeholder GT row with a NA instance_label. That label leaked into the GT class vocabulary, so label restoration crashed with AttributeError ('float' object has no attribute 'replace') and compute_map failed sorting None against str.

  Drop NA labels when building Evaluation.classes and compute_map's class list, and skip non-string entries in the translit helpers.

  Co-Authored-By: Claude Opus 5 <noreply@anthropic.com> (`1914aad`)

- manage ClearML task lifecycle for both entry points

  Two ClearML behaviours broke ClearMLTracker:

  - Task.init allows only one main task per process, so a second tracker
  with a different task_name raised "task name does not match". Close any
  live current task before Task.init so repeated ClearMLTracker(
  project_name=..., task_name=...) calls in one process just work.
- Task.close() only completes the *main* task; an injected Task.create
  task (non-main) is left in its "created"/draft status and is never
  started. Move an injected draft task to running on construction and mark
  it completed on close(), so its status reflects the run.

  Add status-transition tests via the fake Task and document the context7 rule (consult up-to-date external-library docs) in CLAUDE.md. PATCH bump 0.3.1 -> 0.3.2.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`f02dc41`)

- bound YOLO predict VRAM by chunking inference

  predict_on_images streamed the whole image list through one model.predict call, but Ultralytics' predictor retains per-image GPU tensors for the call's lifetime, so peak VRAM grew ~linearly with image count (~94MB/img @imgsz=1280) and OOM'd on large sets. del/empty_cache don't help — the memory is live inside the predictor.

  Run inference in chunks of `batch` images (default 16); each predict call releases its tensors on completion, so peak VRAM stays bounded to `batch` images regardless of dataset size (12GB -> 1.5GB at n=128 on an RTX 3070). `batch` is now the real GPU-memory lever (the Ultralytics `batch` predict kwarg is a no-op in streaming mode) and threads through predict_to_dataframe and predict_kwargs.

  Also add scripts/quickstart_from_weights.py onboarding example, document the memory levers, and add the missing ClearML section to both READMEs.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`9bc0b6c`)

- increase version (`611a63e`)


### Chores

- clean all ruff + mypy errors (incl. pre-existing)

  - mypy: ultralytics ships no usable types; once the extra is installed mypy
  read its source and flagged the YOLO re-export + loosely-typed tensor attrs
  in inference/yolo_predict.py. Add a follow_imports="skip" override so it is
  treated as untyped (4 errors → 0).
- ruff lint: wrap over-length lines (test_ap.py via shared _GT_COLS/_PRED_COLS
  constants, eval_identity.py, sanity_corrupt_labels.py); exclude the vendored
  Claude skill dirs (.agents/, agent/, .claude/) from linting.
- ruff format: reformat pre-existing drift (compare_backends, compare_ultralytics,
  plot_prf1_vs_map, test_nms).

  Now clean: `ruff check .`, `ruff format --check`, `mypy src/`. Suite: 166 passed, 5 skipped.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`689570f`)

- **profiling**: add --gt/--preds/--only to profile_backends

  Let the profiler point at arbitrary GT/preds CSVs and run a subset of engines (e.g. --only ours) — used to profile the native backend on the larger 200k-row fixture. Defaults unchanged.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`7cf1cc5`)

- **profiling**: add --calibrated mode to profile_backends

  Routes all three engines through Evaluation(backend=...) with calibration_split="val" (per-class) so the "calibrate on val, report on test" flow can be compared apples-to-apples. Default self-select mode is unchanged.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`c923441`)


### Documentation

- split READMEs into docs/ and add CHANGELOG

  Both READMEs had grown past 700 lines and mixed getting-started material with deep reference sections. Move each section verbatim into docs/ as paired EN/`.ru.md` topic files (getting-started, calibration, matching, preprocessing, transliteration, yolo-parity, backends, inference, outputs, tracking, api-reference, metrics-definitions), add docs index pages, and reduce the READMEs to intro, install, one quick-start snippet, a link list and the dev commands.

  Intra-README anchor links are rewritten to the new file targets. The English metric-definitions page is built from CLAUDE.md, which was the only English source for that content.

  CHANGELOG.md reconstructs the release history from the pyproject version recorded at each commit, from 0.1.0 through 0.5.2.

  Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>

  Claude-Session: https://claude.ai/code/session_013fV16vTEe1KXS36uUShXV9 (`af2cdcf`)

- sync CLAUDE.md with actual modules, tests, scripts

  Audit fixes after the refactor/feature series:
- add grouping.py to the module tree (was undocumented)
- add test_dashboard.py and test_evaluation_backend.py to the test list
- add profile_backends.py to the scripts list
- complete two re-export summaries (matching: find_duplicates_bboxes;
  scoring: slice_by_conf)

  READMEs verified accurate: config objects + torchmetrics calibration documented, no stale "not supported" claims; CLAUDE.md "exported from metrics" claims all match the real __all__.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`7f56d4b`)

- note calibration.py in CLAUDE.md project structure

  Reflect the ConfidenceCalibrator extraction in the module tree, the top-level-foundation description, and the test list.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`a533a3a`)

- README.md, README.ru.md, CLAUDE.md updated for the new defaults, (`399d671`)


### Features

- **release**: automate local semantic versions and changelog (`2377cd9`)

- restore transliterated model labels from GT

  Dataset converters often transliterate class names before training ("Грязь на основе" -> "Gryaz_na_osnove"), so the model predicts Latin labels while the ground truth stays Cyrillic. Every prediction then counts as an unknown class and all metrics come out zero.

  Reverse transliteration is ambiguous (kh/h, ya/ia/ja all map back to one Cyrillic letter), so matching runs forward off the ground truth instead: each GT label is transliterated with three common schemes, normalised and indexed; prediction labels are resolved against that index by exact key, then by fuzzy match. Labels with no close enough match are reported in a warning and left unchanged.

  Enabled per evaluation via transliterated_labels=True; it rewrites both preds_df and _raw_preds_df before scoring, so the native path and both external backends benefit.

  Co-Authored-By: Claude Opus 5 <noreply@anthropic.com> (`e8cb398`)

- add apply_thresholds option to get_dfs_visualization

  Fold the per-class best_confidences into the visualization annotation (mirroring slice_by_conf): predictions below their class threshold are typed "filtered", and a GT box detected only by such a filtered prediction turns "FN". Opt-in via apply_thresholds=False (default keeps the raw pre-threshold match types, so existing behavior is unchanged).

  Bump 0.3.2 -> 0.4.0 (MINOR, new feature); update CLAUDE.md and both READMEs.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`3f85a4a`)

- add optional ClearML experiment tracking layer

  Standalone ClearMLTracker that mirrors a finished Evaluation into a ClearML Task: per-class + mean scalars, dashboard/CM/threshold artifacts, CI + confusion-matrix plots, and a loguru sink for run logs. Core evaluation code is untouched; clearml is a lazy optional extra imported only when the tracker creates its own task, so an injected task needs nothing installed.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`b28e2cf`)

- warn and drop predictions of classes absent from GT

  Previously a prediction labelled with a class not present in the ground-truth vocabulary raised a ValueError, aborting evaluation. Metrics are only defined for ground-truth classes, so instead warn once (listing each unknown label and its prediction count) and drop those rows from both preds_df and _raw_preds_df before scoring.

  Centralised in Evaluation._drop_unknown_pred_classes so it applies uniformly to the native and both external backend paths; for the backends this also avoids feeding an out-of-vocabulary label into the label->index map (which silently produced a garbage index). validate_dataframes is now purely structural (columns + NA confidence).

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`190955e`)

- torchmetrics backend calibration (calibrate on val, report on test)

  torchmetrics previously declined a calibration_split (warned + self-selected). It now supports the same val-calibration flow as ultralytics, using the extended_summary 'scores' array (confidence at each recall point) to map a confidence threshold to an operating point on the IoU-0.50 P-R curve.

  - torchmetrics_metrics.py: add conf_threshold to compute_torchmetrics_metrics
  and a new find_torchmetrics_confidence (global/per_class). Factor the metric
  run into _torchmetrics_eval; add torch-free curve helpers (_read_prf1_at_conf,
  _conf_at_max_f1, _global_conf_at_max_mean_f1). Raise ValueError if calibration
  is requested but no 'scores' array is returned.
- BackendEngine: resolve_calibration_split is now a no-op (both backends honour
  it); _calibrate dispatches find_/compute_ by backend.
- Export find_torchmetrics_confidence from metrics.

  Tests: torch-free helper tests (synthetic pycocotools-shaped curves) + when-installed end-to-end calibration test; resolve-split test now parametrized over both backends. Docs updated in CLAUDE.md, README.md, README.ru.md.

  Note: torchmetrics is not installed in this env, so the end-to-end path is covered by the (skipped) when-installed test; the numeric helpers it relies on are fully unit-tested. Full suite: 166 passed, 5 skipped.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`a20aa80`)

- optional grouped config objects for Evaluation (additive)

  Add ScoringConfig / PreprocessConfig / InferenceConfig (config.py, exported from metrics) as a tidier alternative to the ~14 flat constructor kwargs. Purely additive: every flat kwarg still works with identical defaults; when a group is passed it supplies that whole group and takes precedence over its corresponding flat kwargs. `backend` stays a flat top-level arg.

  The constructor merges grouped-or-flat into the three configs and reads its instance state from them, so behaviour is unchanged for existing callers.

  Adds tests/test_config.py (defaults mirror flat, grouped==flat behaviour, grouped precedence, config→instance-state mapping). Documents the option in CLAUDE.md, README.md and README.ru.md. Full suite: 159 passed, 5 skipped.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`4a1f00e`)

- unify Evaluation entry point (backends + confusion matrix + predict kwargs) and group modules into subpackages

  Make Evaluation cover the full pipeline and expose the external metric backends, and reorganise src/metrics by role.

  - Weights flow: auto-predict now runs only the splits it will use (eval
  split + calibration_split, or every image for "all"); predict_to_dataframe
  accepts a single split, a list of splits, or None.
- backend= ("ultralytics" / "torchmetrics") on Evaluation scores the split
  via that external library over the raw predictions, exposing the raw
  result on detection_metrics and a native-adapted metrics so the dashboards
  and CI plots keep working. The "ultralytics" backend also fills the
  confusion matrix via a numpy port of Ultralytics' ConfusionMatrix
  (conf 0.25 / IoU 0.45, transposed to row=GT/col=pred); standalone
  compute_ultralytics_confusion_matrix added and exported.
- predict_kwargs (Evaluation) and **model_kwargs (predict_to_dataframe /
  predict_on_images) forward arbitrary kwargs to Ultralytics model.predict.
- Restructure src/metrics into matching/, scoring/, preprocess/, reporting/,
  backends/, inference/ subpackages; types.py, ci.py and evaluation.py stay
  top-level. Each subpackage re-exports its public names; the public
  `from metrics import ...` API is unchanged.
- Docs updated: CLAUDE.md project structure + preserved API, README.md and
  README.ru.md (backend section, predict splits, predict_kwargs).

  Tests: 117 passed, 6 skipped (optional ultralytics/torchmetrics extras).

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`985bd1b`)


### Performance Improvements

- cache per-image IoU across thresholds in compute_map (~2.1x faster)

  compute_map recomputed each image's pred↔GT IoU matrix once per IoU threshold (49 classes × 10 thresholds → ~88k compute_iou_matrix calls on the fixture). The IoU is threshold-independent, so _precompute_image_matches now builds each image's matrix once per class (~8.8k calls) and _assign_tp_fp reuses it, running only the assignment kernel per threshold.

  Behaviour-preserving: per-class mAP50/mAP50-95 are bit-identical on the fixture test split for both iou_prior and greedy (verified to 10 decimals via git-stash before/after). Native Evaluation on the fixture test split drops ~2.04s → ~0.97s wall (2.8x → 1.3x relative to the ultralytics backend), while still doing strictly more (matching + calibration + confusion matrix).

  Full suite: 166 passed, 5 skipped.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`c2bfe05`)

- per-image numpy grouping + correctness fixes

  Speed up the detection pipelines by extracting DataFrame columns to numpy once and slicing each image's rows by positional index, instead of materialising a sub-DataFrame per image and re-indexing columns inside the loop. New shared helper metrics/grouping.image_row_indices backs this in match_boxes and both external backends.

  Measured on the fixture test split (warmup-excluded, min of 3 runs):
  native 6.22s -> 1.95s (3.2x)
  ultralytics 7.41s -> 0.70s (10.5x)
  torchmetrics 17.31s -> 10.31s (1.7x) Native (all strategies) and torchmetrics outputs are bit-identical; the ultralytics ap_per_class inputs were verified byte-identical.

  Also iterate sorted(images) in the ultralytics backend so its result no longer wobbles (~1e-3) with the process hash seed.

  Bug fixes:
- Cohen's kappa: the path never ran (positional index on a name-indexed
  Series -> KeyError) and used the first image's pixel dimensions for every
  image; mask axes were transposed (width,height) vs [y,x] indexing. Now
  builds (height,width) masks, uses each image's own dimensions, passes
  (n,4) numpy boxes, guards the optional image_width/image_height columns
  with a clear error, and sets the -1 sentinel for every class when skipped.
- apply_nms: replace index-label selection (assumed a unique index, reordered
  rows) with a positional boolean mask.
- dashboard: close figures after saving (was leaking one per CI plot).
- get_dfs_visualization: annotate predict_type from the match records
  (TP/FP/FN) instead of stamping everything "TP"; return copies (no in-place
  mutation of gt_df/preds_df).
- get_topk_confusions: raise a clear error under the torchmetrics backend
  (no confusion matrix) instead of AssertionError; drop the background bucket
  from the confusion candidates.

  Docs: document image_width/image_height as optional GT columns (required only when skip_cohen_kappa=False) in the READMEs and CLAUDE.md. Add scripts/profile_backends.py (timing + cProfile across the three backends).

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`e907279`)

- replace per-image O(images*rows) pandas masking with single-pass groupby (`399d671`)


### Refactoring

- rename import package metrics -> digital_metrics

  Rename the source package directory src/metrics -> src/digital_metrics so the public import is `import digital_metrics` (the distribution was already named digital-metrics). Internal imports are relative and unchanged; updated all absolute imports in tests/ and scripts/, the hatch wheel package path, and docs (README, README.ru, CLAUDE.md). Bump version 0.1.0 -> 0.2.0.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`ce03ea7`)

- split scoring into Native/Backend engines behind Evaluation

  Dissolve Evaluation's dual-mode branching by extracting the two scoring pipelines into pluggable engines under a ScoringEngine protocol:

  - NativeEngine: match -> calibrate -> slice -> metrics/mAP/kappa/CM
- BackendEngine: external-library scoring + adapt onto native Metrics

  Evaluation now owns only data/IO (load, predict, split selection) and dispatches to self._engine, copying the EvaluationResult bundle onto its public attributes. The engine resolves its own calibration split first (BackendEngine declines it for non-ultralytics with the prior warning), so auto-prediction still covers exactly the splits used. Shared input checks move to validation.validate_dataframes. Public API unchanged; evaluation.py drops 968 -> 560 lines across the three refactor phases.

  Adds tests/test_engines.py (engine run result, resolve_calibration_split, Evaluation engine selection); test_evaluation_backend.py now exercises the adapter via BackendEngine. Full suite: 152 passed, 5 skipped.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`be08e32`)

- extract PredictionPreprocessor from Evaluation

  Move the confidence-filter + custom-NMS step (_preprocess_preds and its three threshold attributes) into a pure PredictionPreprocessor in the preprocess subpackage. Evaluation builds one from its constructor thresholds and applies it (guarded by `.enabled`) in __init__ and predict_to_dataframe; public API and log messages are unchanged. evaluation.py drops to 820 lines.

  Adds tests/test_preprocessor.py (enabled flag, conf/NMS suppression, no-op pass-through, input not mutated). Evaluation-level coverage in test_nms.py exercises the delegation as a safety net.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`799df08`)

- extract ConfidenceCalibrator from Evaluation

  Move the confidence-calibration cluster (_calibrate, _find_confidences, _warn_if_thresholds_unoptimized, _calibration_gt) out of the 968-line Evaluation god object into a focused, config-only collaborator. Evaluation builds one at construction and delegates from _call and _calibrate_backend; public API is unchanged. evaluation.py drops to 853 lines.

  Adds tests/test_confidence_calibrator.py with direct unit coverage of the leak check, per_class/global dispatch, the unoptimized-threshold warning, and calibrate_native == find_from_matches parity.

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> (`602a586`)

## [0.5.3] — 2026-08-24

### Fixed

- GPU memory is released once YOLO inference finishes. Ultralytics' predictor
  held the last batch's tensors and the weights on the device, and PyTorch's
  caching allocator kept the freed blocks reserved for the process, so a run's
  peak VRAM (tens of GB on large sets) stayed occupied long after
  `predict_to_dataframe` returned. `predict_on_images` now drops the predictor,
  moves the model back to CPU and empties the allocator cache in a `finally`
  block, so the memory is returned on the error/OOM path too.

### Changed

- Documentation split out of the two READMEs into `docs/` (EN + RU), with the
  READMEs reduced to install, quick start and links.
- Added this changelog.

## [0.5.2] — 2026-08-21

### Fixed

- `NA` ground-truth labels (rows describing empty images) are kept out of Cohen's
  kappa and out of both external metrics backends, so they no longer leak into the
  class vocabulary or the pixel-mask kappa computation.

## [0.5.1] — 2026-08-11

### Fixed

- `NA` ground-truth labels from empty-image rows are ignored when building the
  class list, instead of producing a spurious class.

## [0.5.0] — 2026-08-11

### Added

- Transliterated model labels: `Evaluation(transliterated_labels=True,
  translit_match_cutoff=0.8)` maps a model vocabulary such as `"Gryaz_na_osnove"`
  back onto the Cyrillic ground-truth labels, which would otherwise score all
  zeros. Matching runs forward off the ground truth over three schemes
  (`common` / `gost` / `icao` plus a `ё`→`е` fold), by exact normalised key and
  then by `difflib` fuzzy match; unmatched labels are warned about and left as is.
- New module `translit.py` with public helpers `transliterate(text, scheme)`,
  `restore_labels(labels, gt_labels, cutoff)` and `TRANSLIT_SCHEMES`.
- Label restoration runs before unknown-class dropping on the native path and on
  both backend paths, rewriting `preds_df` and `_raw_preds_df`.

## [0.4.0] — 2026-07-22

### Added

- `get_dfs_visualization(apply_thresholds=True)` folds the per-class
  `best_confidences` into the returned frames (mirroring `slice_by_conf`):
  predictions below their class threshold become `filtered`, and a ground-truth
  box detected only by such a filtered prediction turns `FN`.

## [0.3.2] — 2026-07-02

### Fixed

- ClearML task lifecycle is managed for both entry points (an injected task and a
  tracker-created one), so tasks are closed correctly in either case.

## [0.3.1] — 2026-07-02

### Fixed

- YOLO inference VRAM is bounded by chunking: `predict_on_images` runs
  `model.predict` in chunks of `batch` (default 16) images instead of streaming
  the whole list, whose retained per-image GPU tensors made peak VRAM grow with
  the image count and OOM on large sets. `batch` is the memory lever and also
  flows through `predict_kwargs`.

## [0.3.0] — 2026-07-02

### Added

- Optional ClearML experiment-tracking layer (`digital-metrics[clearml]`,
  `torch`-free, lazily imported): `ClearMLTracker` mirrors a finished
  `Evaluation` into a task — per-class scalars, a metrics table and `mean_*`
  values, dashboard/threshold/confusion-matrix artifacts and the written `.xlsx`
  files, the CI plots plus the confusion-matrix plot, and run logs through a
  `loguru` sink. `summarize_metrics(metrics)` is the torch/ClearML-free helper
  behind it. The core evaluation code has no ClearML dependency.

## [0.2.0] — 2026-06-25

### Changed

- **Breaking**: the import package was renamed `metrics` → `digital_metrics`.
  Update imports to `from digital_metrics import ...`.

## [0.1.0] — 2026-06-05 … 2026-06-24

Initial release and the development that followed on it.

### Added

- `Evaluation` orchestrator computing per-class precision, recall, F1,
  mAP50 / mAP75 / mAP50-95, Cohen's kappa, Wilson confidence intervals, a
  confusion matrix, Excel dashboards and CI plots from ground-truth and
  prediction DataFrames.
- Matching strategies `greedy` (YOLO confidence-sorted), `iou_prior`
  (Ultralytics non-scipy style, now the `Evaluation` default) and `hungarian`
  (globally optimal); shared box-assignment kernels let `compute_map` use all
  three.
- AP integration methods `interp` (101-point COCO, the `Evaluation` default) and
  `continuous` (VOC 2010+ rectangle areas), selected with `ap_method`.
- YOLO-style global confidence optimization (`confidence_optimization="global"`,
  one threshold maximising mean per-class F1) alongside the per-class default.
- Predictions preprocessing before scoring: confidence filtering and custom NMS
  (same-class containment + cross-class IoU); mAP still scores the raw
  predictions, mirroring Ultralytics.
- External metrics backends behind one entry point,
  `compute_detection_metrics(backend=...)`: `ultralytics` (its own `ap_per_class`
  plus a ported confusion matrix) and `torchmetrics` (COCO mAP via
  `MeanAveragePrecision`). Both are optional `torch` extras imported lazily.
  `Evaluation(backend=...)` scores a split with either and adapts the result onto
  native `Metrics` so dashboards and CI plots keep working.
- Calibration for both backends: `find_ultralytics_confidence` /
  `find_torchmetrics_confidence` pick the F1-optimal confidence on a calibration
  split, and `conf_threshold=` reads the eval split's P/R/F1 at that point off the
  per-class curves while AP stays over the full curve — enabling "calibrate on
  val, report on test" outside the native path.
- YOLO adapter: `Evaluation.predict_to_dataframe(...)` runs Ultralytics weights
  over `split_df["image_path"]` and stores predictions in the standard schema;
  `Evaluation(preds_df=None, weights_path=...)` auto-predicts the splits it needs,
  with `predict_kwargs` forwarded to `model.predict`.
- Optional grouped config objects `ScoringConfig` / `PreprocessConfig` /
  `InferenceConfig` as an additive alternative to the flat constructor kwargs.
- Input validation raising `ValueError` on missing columns, `NA` prediction
  confidence and calibration splits sharing an `image_name`; predictions whose
  class is absent from the ground truth are warned about and dropped instead.
- Repository documentation: Russian README, a guide to reproducing YOLO
  (Ultralytics) metrics, comparison/profiling scripts and the fixture evaluation
  script `scripts/eval.py`.

### Changed

- Defaults moved to the YOLO-like combination (`iou_prior` matching, `interp` AP).
- `split_image_names` was removed from the public `Evaluation` API; it is derived
  internally from the split's ground truth.
- Modules regrouped into role subpackages (`matching/`, `scoring/`,
  `preprocess/`, `reporting/`, `backends/`, `inference/`, `engines/`) with a flat
  public API; scoring split into `NativeEngine` / `BackendEngine`, and
  `ConfidenceCalibrator` / `PredictionPreprocessor` extracted from `Evaluation`.

### Fixed

- Classes absent from the evaluated split report `NaN` for `ap50` / `ap75` /
  `ap50_95` instead of `0.0`, so `nanmean` excludes them.
- `compute_map` scores only the current split's images.
- False positives on images with no ground truth are no longer silently dropped
  from mAP and P/R/F1.
- Confidence-tie bug: thresholds are chosen only at realizable operating points
  (tie-group boundaries), so the optimised F1 equals the F1 obtained when the
  threshold is applied.
- Match desync on `NaN` / empty-image rows, and dashboard output directories are
  created when missing.
- `pyproject.toml` dependencies were nested under `[project.urls]`.

### Performance

- Per-image numpy row grouping shared across the pipeline.
- Per-image IoU cached across the ten mAP thresholds (~2.1x faster `compute_map`).
