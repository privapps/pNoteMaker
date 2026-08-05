#!/usr/bin/env python3
"""Verify the files and contents of a pNoteMaker release asset directory.

This checker deliberately uses only the Python standard library so it can run
on a release runner before the GitHub Release is created.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import stat
import sys
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

TARGETS = (
    "x86_64-unknown-linux-gnu",
    "aarch64-unknown-linux-gnu",
    "x86_64-apple-darwin",
    "aarch64-apple-darwin",
    "x86_64-pc-windows-msvc",
)

SHA256SUMS_NAME = "SHA256SUMS"
SHA256_LINE = re.compile(r"^(?P<digest>[0-9a-fA-F]{64})  (?P<filename>\*?[^\n]+)$")
VERSION = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")


class VerificationError(Exception):
    """A user-facing release verification failure."""


def expected_assets(version: str) -> tuple[str, ...]:
    """Return the exact seven assets published for *version*."""
    if VERSION.fullmatch(version) is None:
        raise VerificationError(
            f"release version {version!r} is not MAJOR.MINOR.PATCH"
        )

    return (
        f"pnotemaker-{version}-py3-none-any.whl",
        f"pnotemaker-{version}.tar.gz",
        *(f"pNoteMaker-{target}.tar.gz" for target in TARGETS[:4]),
        f"pNoteMaker-{TARGETS[4]}.zip",
    )


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise VerificationError(f"cannot read {path.name}: {exc}") from exc
    return digest.hexdigest()


def parse_checksums(path: Path, assets: set[str]) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise VerificationError(f"cannot read {path.name}: {exc}") from exc

    if len(lines) != len(assets):
        raise VerificationError(
            f"{path.name} must contain exactly {len(assets)} checksum lines; "
            f"found {len(lines)}"
        )

    checksums: dict[str, str] = {}
    for line_number, line in enumerate(lines, 1):
        match = SHA256_LINE.fullmatch(line)
        if match is None:
            raise VerificationError(
                f"{path.name}:{line_number}: expected '<64 hex digits>  <filename>'"
            )
        filename = match.group("filename").lstrip("*")
        if filename not in assets:
            raise VerificationError(
                f"{path.name}:{line_number}: unexpected asset {filename!r}"
            )
        if filename in checksums:
            raise VerificationError(
                f"{path.name}:{line_number}: duplicate checksum for {filename!r}"
            )
        checksums[filename] = match.group("digest").lower()

    missing = sorted(assets - checksums.keys())
    if missing:
        raise VerificationError(
            "SHA256SUMS is missing checksums for: " + ", ".join(missing)
        )
    return checksums


def verify_checksums(assets_dir: Path, assets: tuple[str, ...]) -> None:
    checksums = parse_checksums(assets_dir / SHA256SUMS_NAME, set(assets))
    failures: list[str] = []
    for filename in assets:
        actual = hash_file(assets_dir / filename)
        expected = checksums[filename]
        if actual != expected:
            failures.append(
                f"{filename}: checksum mismatch (expected {expected}, got {actual})"
            )
    if failures:
        raise VerificationError("; ".join(failures))
    print(f"ok: verified SHA-256 checksums for {len(assets)} assets")


@dataclass(frozen=True)
class ArchiveMember:
    """Metadata needed to validate an expected archive member."""

    name: str
    size: int
    regular: bool
    executable: bool


def archive_entries(path: Path) -> list[ArchiveMember]:
    try:
        if path.name.endswith(".tar.gz"):
            with tarfile.open(path, mode="r:gz") as archive:
                return [
                    ArchiveMember(
                        name=member.name,
                        size=member.size,
                        regular=member.isreg(),
                        executable=member.isreg() and bool(member.mode & 0o111),
                    )
                    for member in archive.getmembers()
                ]
        if path.name.endswith(".zip"):
            with zipfile.ZipFile(path) as archive:
                entries: list[ArchiveMember] = []
                for member in archive.infolist():
                    mode = (member.external_attr >> 16) & 0xFFFF
                    file_type = stat.S_IFMT(mode)
                    is_dos_directory = bool(member.external_attr & 0x10)
                    regular = (
                        not member.is_dir()
                        and not is_dos_directory
                        and file_type in (0, stat.S_IFREG)
                    )
                    entries.append(
                        ArchiveMember(
                            name=member.filename,
                            size=member.file_size,
                            regular=regular,
                            executable=regular and bool(mode & 0o111),
                        )
                    )
                return entries
    except (OSError, EOFError, tarfile.TarError, zipfile.BadZipFile) as exc:
        raise VerificationError(f"cannot open archive {path.name}: {exc}") from exc
    return []


def archive_members(path: Path) -> list[str]:
    """Return archive member names for compatibility with the original helper."""
    return [member.name for member in archive_entries(path)]


def _require_archive_file(
    archive_path: Path,
    members: list[ArchiveMember],
    expected_path: str,
    *,
    executable: bool = False,
) -> None:
    matches = [member for member in members if member.name == expected_path]
    if len(matches) != 1:
        raise VerificationError(
            f"archive {archive_path.name} must contain exactly one "
            f"{expected_path!r}; found {[member.name for member in matches] or 'none'}"
        )

    member = matches[0]
    if not member.regular or member.size <= 0:
        raise VerificationError(
            f"archive {archive_path.name} member {expected_path!r} must be "
            "a regular non-empty file (not a directory or symlink)"
        )
    if executable and not member.executable:
        raise VerificationError(
            f"archive {archive_path.name} member {expected_path!r} "
            "must have an executable Unix mode"
        )


def verify_archive_contents(assets_dir: Path, assets: tuple[str, ...]) -> None:
    archives = [
        assets_dir / filename
        for filename in assets
        if filename.endswith((".tar.gz", ".zip"))
    ]
    python_assets = assets[:2]
    for archive_path in archives:
        members = archive_entries(archive_path)
        if not members:
            raise VerificationError(f"archive {archive_path.name} is empty")

        if archive_path.name.startswith("pNoteMaker-"):
            target = archive_path.name.removeprefix("pNoteMaker-")
            target = target.removesuffix(".tar.gz").removesuffix(".zip")
            if target == TARGETS[4]:
                root = ""
                executable_path = "pNoteMaker.exe"
                executable_is_unix = False
            else:
                root = f"pNoteMaker-{target}/"
                executable_path = f"{root}pNoteMaker"
                executable_is_unix = True

            _require_archive_file(
                archive_path,
                members,
                executable_path,
                executable=executable_is_unix,
            )
            for python_asset in python_assets:
                _require_archive_file(
                    archive_path,
                    members,
                    f"{root}python/{python_asset}",
                )
        print(f"ok: opened archive {archive_path.name}")


def verify(assets_dir: Path, version: str) -> None:
    if not assets_dir.is_dir():
        raise VerificationError(f"assets directory does not exist: {assets_dir}")

    assets = expected_assets(version)
    expected = set(assets)
    try:
        entries = list(assets_dir.iterdir())
    except OSError as exc:
        raise VerificationError(f"cannot list assets directory {assets_dir}: {exc}") from exc
    entry_names = {entry.name for entry in entries}
    missing = sorted((expected | {SHA256SUMS_NAME}) - entry_names)
    unexpected = sorted(entry_names - expected - {SHA256SUMS_NAME})
    if missing:
        raise VerificationError("missing required assets: " + ", ".join(missing))
    if unexpected:
        raise VerificationError(
            "unexpected entries in assets directory: " + ", ".join(unexpected)
        )
    non_files = sorted(
        entry.name
        for entry in entries
        if entry.name in expected or entry.name == SHA256SUMS_NAME
        if entry.is_symlink() or not entry.is_file()
    )
    if non_files:
        raise VerificationError(
            "required asset entries are not regular files: " + ", ".join(non_files)
        )

    verify_checksums(assets_dir, assets)
    verify_archive_contents(assets_dir, assets)
    print(f"success: verified release {version} ({len(assets)} assets)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="verify pNoteMaker release assets, checksums, and archive executables"
    )
    parser.add_argument("assets_dir", type=Path, help="directory containing release assets")
    parser.add_argument("release_version", help="release version, for example 0.0.1")
    args = parser.parse_args(argv)

    try:
        verify(args.assets_dir, args.release_version)
    except VerificationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
