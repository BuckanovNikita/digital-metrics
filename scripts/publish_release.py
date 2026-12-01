"""Publish the merged main branch's release commit and annotated tag as one update."""

import sys
from pathlib import Path

from local_release import ReleaseError, git, release

MAIN = "refs/heads/main"


def remote_ref(root: Path, ref: str) -> str:
    # Git patterns also match suffixes, e.g. refs/heads/work/refs/heads/main.
    for row in git(root, "ls-remote", "--refs", "origin", ref).splitlines():
        object_id, name = row.split("\t")
        if name == ref:
            return object_id
    return ""


def require_clean_main(root: Path) -> None:
    if git(root, "symbolic-ref", "HEAD") != MAIN:
        raise ReleaseError("Publication requires a checkout of main.")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ReleaseError("Publication requires a clean checkout.")


def publish(root: Path) -> None:
    require_clean_main(root)
    destination = git(root, "remote", "get-url", "origin")
    if git(root, "remote", "get-url", "--push", "--all", "origin").splitlines() != [destination]:
        raise ReleaseError("Origin must have one identical fetch and push destination.")
    git(root, "fetch", "--tags", "origin", f"{MAIN}:refs/remotes/origin/main")
    source = git(root, "rev-parse", "HEAD")
    if remote_ref(root, MAIN) != source:
        raise ReleaseError("Checkout differs from origin/main. Rerun with a fresh checkout.")

    attempt = release(root)
    require_clean_main(root)
    if remote_ref(root, MAIN) != source:
        raise ReleaseError("Remote main moved during preparation. Rerun with a fresh checkout.")
    head = git(root, "rev-parse", "HEAD")
    if attempt is None:
        if head != source:
            raise ReleaseError("HEAD moved while checking the next version.")
        print(f"No new version at {source}")
        return
    if git(root, "rev-list", "--parents", "-n", "1", head) != f"{head} {source}":
        raise ReleaseError("Release must be the direct child of the selected source.")
    ref = f"refs/tags/{attempt.tag}"
    if git(root, "cat-file", "-t", ref) != "tag" or git(root, "rev-parse", f"{ref}^{{}}") != head:
        raise ReleaseError(f"Expected an annotated {attempt.tag} on the release commit.")
    tag_id = git(root, "rev-parse", ref)
    if remote_ref(root, ref):
        raise ReleaseError(f"Remote tag {attempt.tag} already exists.")
    git(root, "push", "--atomic", "--no-follow-tags", "origin", f"{head}:{MAIN}", f"{tag_id}:{ref}")
    if remote_ref(root, MAIN) != head or remote_ref(root, ref) != tag_id:
        raise ReleaseError("Published identities could not be confirmed. Inspect remote refs.")
    print(f"Published {attempt.tag}: source {source}, commit {head}, annotated tag {tag_id}")


if __name__ == "__main__":
    try:
        publish(Path.cwd())
    except (OSError, ValueError, ReleaseError) as exc:
        sys.exit(f"release: {exc}")
