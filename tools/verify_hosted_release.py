#!/usr/bin/env python3
"""Verify a hosted GitHub release without mutating the remote repository.

The GitHub CLI is used only for API reads and release-asset downloads.  The
local download is then checked by ``verify_release_assets.py``.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

TARGETS = (
    "x86_64-unknown-linux-gnu",
    "aarch64-unknown-linux-gnu",
    "x86_64-apple-darwin",
    "aarch64-apple-darwin",
    "x86_64-pc-windows-msvc",
)

SHA256SUMS_NAME = "SHA256SUMS"
TAG_PATTERN = re.compile(r"^v([0-9]+)\.([0-9]+)\.([0-9]+)$")


class VerificationError(Exception):
    """A user-facing hosted-release verification failure."""


def expected_assets(version: str) -> tuple[str, ...]:
    """Return the exact seven release assets expected for *version*."""
    return (
        f"pnotemaker-{version}-py3-none-any.whl",
        f"pnotemaker-{version}.tar.gz",
        *(f"pNoteMaker-{target}.tar.gz" for target in TARGETS[:4]),
        f"pNoteMaker-{TARGETS[4]}.zip",
    )


def parse_tag(tag: str) -> str:
    """Validate a release tag and return its version without ``v``."""
    match = TAG_PATTERN.fullmatch(tag)
    if match is None:
        raise VerificationError(
            f"release tag {tag!r} is not vMAJOR.MINOR.PATCH"
        )
    return tag[1:]


def run_gh(arguments: list[str]) -> str:
    """Run an authenticated, read-only gh command and return stdout."""
    try:
        completed = subprocess.run(
            ["gh", *arguments],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise VerificationError(
            "the authenticated gh CLI is required but was not found on PATH"
        ) from exc
    except OSError as exc:
        raise VerificationError(f"could not run gh: {exc}") from exc

    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        message = f"gh {' '.join(arguments)} failed"
        if detail:
            message += f": {detail}"
        raise VerificationError(message)
    return completed.stdout


def repo_arguments(repo: str | None) -> list[str]:
    return ["--repo", repo] if repo is not None else []


def verify_annotated_tag(tag: str, repo: str | None) -> None:
    """Confirm that the Git ref resolves directly to an annotated tag object."""
    endpoint = f"repos/{{owner}}/{{repo}}/git/ref/tags/{tag}"
    output = run_gh(["api", *repo_arguments(repo), endpoint])
    try:
        payload: Any = json.loads(output)
    except json.JSONDecodeError as exc:
        raise VerificationError("gh api returned invalid JSON for the tag ref") from exc

    if not isinstance(payload, dict):
        raise VerificationError("gh api returned an invalid tag-ref response")
    if payload.get("ref") != f"refs/tags/{tag}":
        raise VerificationError(
            f"tag ref response does not identify refs/tags/{tag}"
        )
    tag_object = payload.get("object")
    if not isinstance(tag_object, dict) or tag_object.get("type") != "tag":
        object_type = tag_object.get("type") if isinstance(tag_object, dict) else None
        raise VerificationError(
            f"tag {tag} is not an annotated tag object (object type: {object_type!r})"
        )
    if not isinstance(tag_object.get("sha"), str) or not tag_object["sha"]:
        raise VerificationError(f"tag {tag} has no annotated tag object SHA")
    print(f"ok: {tag} points to an annotated tag object")


def verify_release(tag: str, repo: str | None) -> None:
    """Confirm that the named GitHub Release exists and is published."""
    output = run_gh(
        [
            "release",
            "view",
            tag,
            *repo_arguments(repo),
            "--json",
            "isDraft,tagName",
        ]
    )
    try:
        payload: Any = json.loads(output)
    except json.JSONDecodeError as exc:
        raise VerificationError(
            "gh release view returned invalid JSON for the release"
        ) from exc

    if not isinstance(payload, dict):
        raise VerificationError("gh release view returned an invalid release response")
    if payload.get("tagName") != tag:
        raise VerificationError(
            f"release response is for {payload.get('tagName')!r}, not {tag!r}"
        )
    if payload.get("isDraft") is not False:
        raise VerificationError(f"release {tag} is missing or is a draft")
    print(f"ok: release {tag} exists and is not a draft")


def prepare_output_directory(path: Path) -> None:
    """Create *path*, or accept it only when it is an empty directory."""
    try:
        if path.exists() or path.is_symlink():
            if not path.is_dir():
                raise VerificationError(f"output path is not a directory: {path}")
            if next(path.iterdir(), None) is not None:
                raise VerificationError(
                    f"refusing to overwrite non-empty output directory: {path}"
                )
            return
        path.mkdir(parents=True)
    except VerificationError:
        raise
    except OSError as exc:
        raise VerificationError(f"cannot prepare output directory {path}: {exc}") from exc


def require_expected_assets(output: Path, version: str) -> None:
    """Require exactly the assets published by the release workflow."""
    expected = set(expected_assets(version)) | {SHA256SUMS_NAME}
    try:
        entries = list(output.iterdir())
    except OSError as exc:
        raise VerificationError(f"cannot list downloaded assets: {exc}") from exc

    names = {entry.name for entry in entries}
    missing = sorted(expected - names)
    unexpected = sorted(names - expected)
    if missing:
        raise VerificationError("missing required release assets: " + ", ".join(missing))
    if unexpected:
        raise VerificationError("unexpected downloaded entries: " + ", ".join(unexpected))
    non_files = sorted(
        entry.name for entry in entries if entry.is_symlink() or not entry.is_file()
    )
    if non_files:
        raise VerificationError(
            "downloaded release assets are not regular files: " + ", ".join(non_files)
        )
    print(f"ok: downloaded exactly {len(expected)} release assets")


def download_assets(tag: str, output: Path, repo: str | None) -> None:
    """Download all assets for *tag* into the already-checked directory."""
    run_gh(
        [
            "release",
            "download",
            tag,
            *repo_arguments(repo),
            "--dir",
            str(output),
        ]
    )


def verify_local_assets(output: Path, version: str) -> None:
    """Run the repository's checksum and archive-payload verifier."""
    verifier = Path(__file__).resolve().with_name("verify_release_assets.py")
    try:
        completed = subprocess.run(
            [sys.executable, str(verifier), str(output), version],
            check=False,
        )
    except OSError as exc:
        raise VerificationError(f"could not run local release verifier: {exc}") from exc
    if completed.returncode != 0:
        raise VerificationError(
            f"local release asset verification failed (exit status {completed.returncode})"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "verify a hosted GitHub release using read-only gh API/view/download "
            "operations"
        )
    )
    parser.add_argument("tag", help="release tag, for example v1.2.3")
    parser.add_argument(
        "--repo",
        help="GitHub repository in OWNER/REPO form (defaults to gh's current repository)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("release-assets"),
        help="empty directory for downloaded assets (default: release-assets)",
    )
    args = parser.parse_args(argv)

    try:
        version = parse_tag(args.tag)
        prepare_output_directory(args.output)
        verify_annotated_tag(args.tag, args.repo)
        verify_release(args.tag, args.repo)
        download_assets(args.tag, args.output, args.repo)
        require_expected_assets(args.output, version)
        verify_local_assets(args.output, version)
    except VerificationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"success: verified hosted release {args.tag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
