# Semantic releases

A push to `main` triggers the GitHub Actions release workflow. A merged pull
request reaches `main` as a push, and so does any other commit sent there.
The job checks out the current `main` with its full history and tags. It runs
Python Semantic Release 10.7.0 in an isolated uv environment. Conventional
Commits since the last reachable release tag determine the next version.
When a bump is due, the job regenerates `CHANGELOG.md` and updates the package
version in `pyproject.toml` and the root record in `uv.lock`.

The workflow uses the repository's `GITHUB_TOKEN` with `contents: write`.
It publishes the release commit and annotated tag atomically, then confirms
both remote object IDs. Branch and tag rules must permit the release identity
to update both refs. If `main` moves or the tag already exists, inspect the
remote refs and rerun the job from Actions. Each rerun starts from the current
tip. After a successful publication, rerunning prints the no-version result
when no further bump is due. The tag `vX.Y.Z` is also the version on PyPI.

## Upload to PyPI

The release job starts `.github/workflows/pypi.yml` with `workflow_dispatch` for the tag it just
pushed, because a tag pushed with `GITHUB_TOKEN` starts no workflow. The job finds the tag by
comparing the tags at `HEAD` before and after the release step and dispatches only for a new
`vX.Y.Z` tag that the remote has. A run that releases nothing dispatches nothing.
The `build` job checks out the tag and accepts it only if it is `chore(release): X.Y.Z` on `main`
and `pyproject.toml` has `version = "X.Y.Z"`. It builds the sdist and the wheel, runs
`twine check --strict` and `scripts/check_wheel.sh`, then hands the files to the `upload` job. That job
runs no repository code, holds only `id-token: write` in the `pypi` environment and uploads
through PyPI Trusted Publishing, so no token is stored. The publisher on PyPI pins the file name
`pypi.yml` and the environment name `pypi`; change the publisher before renaming either, the
repository or the organization.

Recovery:

- A failed `upload` job: "Re-run failed jobs" in Actions uploads the same files while the 7-day
  artifact exists.
- No PyPI run appeared for a new tag, or `pypi.yml` had a defect fixed on `main` (a re-run uses
  the workflow file of the original run, so it does not pick up the fix):
  `gh workflow run pypi.yml --ref main -f tag=vX.Y.Z`.
- PyPI never accepts other bytes under an uploaded file name, nor the name of a deleted file. Yank a
  bad upload and fix it in the next release.
- The build uses the tagged commit's package, README and `scripts/check_wheel.sh`. If a check fails
  there, that version stays off PyPI and the fix ships in the next release. Run
  `bash scripts/check_wheel.sh` after changing `README.md`, the packaging tables of `pyproject.toml`
  or the script itself.

## Optional local rehearsal

```bash
uv sync --locked --dev
uv run --locked --no-sync python scripts/local_release.py --install-hooks
```

In a disposable clone, installation enables `pre-commit` checks and a
`post-commit` release hook. It refuses to overwrite a foreign `post-commit` hook.
Hooks are local to the clone and must be installed in each checkout.

```bash
# Create a release manually, including after a fast-forward merge.
uv run --locked --no-sync python scripts/local_release.py
# Refresh the changelog without making a commit or tag.
uv run --locked --no-sync python scripts/local_release.py --changelog
```

`fix:` and `perf:` bump PATCH; `feat:` bumps MINOR. Breaking changes (`!` or
`BREAKING CHANGE:`) bump MINOR in the `0.x` series (`major_on_zero = false`).
Other categories, including `docs:`, `chore:` and `test:`, do not trigger a
version bump alone. All commits since the last reachable `vX.Y.Z` tag contribute
to the next release. A reachable baseline tag and complete history are required;
the helper never fetches missing history. The migration baseline `v0.5.3`
identifies the existing 0.5.3 version commit, not the new tooling commit.

The helper updates only `pyproject.toml`, the root package version in `uv.lock`,
and `CHANGELOG.md`. It edits the root version without resolving dependencies,
checks lockfile freshness and verifies that dependency versions and sources are
unchanged. It then creates `chore(release): X.Y.Z` and an annotated `vX.Y.Z`
tag. Installed local hooks run on the release commit and prevent recursion.
Keep rehearsal commits and tags in the disposable clone.

Releases skip other branches, detached HEAD, and active Git history operations.
Automatic local hooks also skip amend, cherry-pick, revert and rebase commits.
Dirty tracked files or staged changes defer the release without discarding them.
Unrelated untracked files are retained and excluded from the release commit.

## Automatic changelog

The release job owns the tracked `CHANGELOG.md`. It generates the file from
committed history using [the template](../templates/CHANGELOG.md.j2). The
template shows pending commits under `Unreleased`, groups released commits by
version and category, and excludes generated release commits. The curated notes
through 0.5.3 come from [changelog history](changelog-history.md).

For a preview in a disposable clone, use the local `--changelog` command above
or run `uv run --locked --no-sync prek run changelog --hook-stage manual --all-files`.
The command returns 1 when it updates the file or encounters an error, and 0
when unchanged. Refresh works on named feature branches and
skips detached HEAD. During an unfinished release it preserves the prepared
notes for recovery.

## Local recovery

A post-commit failure retains the original commit; Git may still report that
commit as successful. Read the hook's output. If release checks fail, inspect
and repair the retained metadata changes, then complete the exact release commit:

```bash
git diff HEAD -- pyproject.toml uv.lock CHANGELOG.md
# Replace X.Y.Z with the version reported by the failed attempt.
git add -- pyproject.toml uv.lock CHANGELOG.md
git commit -m "chore(release): X.Y.Z"
uv run --locked --no-sync python scripts/local_release.py
```

If the release commit already exists but tag creation failed, rerunning the
helper validates that commit, reruns checks and adds the missing tag without
another commit. It refuses conflicting tags, unrelated follow-up commits,
dependency drift and changes to the prepared changelog's recorded SHA-256.

Attempt state is stored at `git rev-parse --git-path digital-metrics-release.json`.
A shared `digital-metrics-release.lock` directory under
`git rev-parse --git-common-dir` prevents concurrent releases across worktrees.
After a crash, inspect its `owner.json` and confirm that the recorded process
has stopped before manually removing a stale lock. Do not remove attempt state
until its changes have been inspected and completed or canceled manually.

## Contributor verification

Hooks select checks from relevant source, fixture, dependency and tool-config paths.
Split changes into coherent task-owned commits; targeted `SKIP=<hook IDs>` is allowed
for expensive intermediate checks, while final verification remains outstanding.
Keep mechanical formatting fixes separate. Inspect hook auto-fixes and restage only
owned hunks. Never use `--no-verify` or blanket skips to hide failures.

After the final task commit, unset `SKIP` and run
`uv run --locked --no-sync prek run --all-files`. Whole-project hooks also select relevant
deleted inputs. Reuse successful evidence while its inputs remain unchanged; rerun
affected checks after relevant changes.
