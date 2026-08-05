"""
pNoteMaker - Offline encryption and PrivateBin v2 format utilities
"""

from __future__ import annotations

import json as json_module
import pathlib
from datetime import datetime
from typing import List

from pbincli.format import Paste

EXTENSION_TO_FORMAT = {
    ".py": "syntaxhighlighting",
    ".pyw": "syntaxhighlighting",
    ".pyi": "syntaxhighlighting",
    ".js": "syntaxhighlighting",
    ".jsx": "syntaxhighlighting",
    ".ts": "syntaxhighlighting",
    ".tsx": "syntaxhighlighting",
    ".java": "syntaxhighlighting",
    ".class": "syntaxhighlighting",
    ".jar": "syntaxhighlighting",
    ".go": "syntaxhighlighting",
    ".rs": "syntaxhighlighting",
    ".rlib": "syntaxhighlighting",
    ".c": "syntaxhighlighting",
    ".h": "syntaxhighlighting",
    ".cpp": "syntaxhighlighting",
    ".cc": "syntaxhighlighting",
    ".cxx": "syntaxhighlighting",
    ".rb": "syntaxhighlighting",
    ".rbw": "syntaxhighlighting",
    ".php": "syntaxhighlighting",
    ".sh": "syntaxhighlighting",
    ".bash": "syntaxhighlighting",
    ".zsh": "syntaxhighlighting",
    ".md": "markdown",
    ".markdown": "markdown",
}


def _detect_format(file_path: str) -> str:
    ext = pathlib.Path(file_path).suffix.lower()
    return EXTENSION_TO_FORMAT.get(ext, "plaintext")


def encrypt_offline(text: str, password: str = "", key: str = "") -> dict:
    paste = Paste()
    paste.setVersion(2)
    paste.setCompression("zlib")
    if key:
        paste.setHash(key)
    paste.setText(text)
    if password:
        paste.setPassword(password)
    paste.encrypt(
        formatter="plaintext",
        burnafterreading=False,
        discussion=False,
        expiration="never",
    )
    return {"key": paste.getHash(), "json": paste.getJSON()}


def decrypt_offline(file_path: str, key: str = "", password: str = "") -> str:
    path = pathlib.Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    if not key:
        key = path.stem

    data = json_module.loads(path.read_text(encoding="utf-8"))

    paste = Paste()
    paste.setVersion(2)
    paste.setHash(key)
    if password:
        paste.setPassword(password)
    paste.loadJSON(data)
    paste.decrypt()

    return paste.getText().decode()


def decrypt_to_files(parsed: list, output_dir: str) -> list[str]:
    if not parsed:
        return []

    if not isinstance(parsed[0], list):
        raise ValueError("Invalid decrypted structure: expected [records, metadata] or [records]")

    records = parsed[0]
    metadata = parsed[1] if len(parsed) > 1 and isinstance(parsed[1], dict) else {}
    title = (metadata.get("name") or "").strip().replace("/", "_").replace("\\", "_")

    target = pathlib.Path(output_dir)
    if title:
        target = target / title
    target.mkdir(parents=True, exist_ok=True)

    written: list[str] = []
    seen: dict[str, int] = {}
    # Keep lexicographic filename order aligned with record order.  Two digits
    # are used for short collections, while larger collections widen the
    # prefix so that (for example) record 100 sorts after record 99.
    index_width = max(2, len(str(len(records))))

    for index, record in enumerate(records, start=1):
        name = record.get("name", "")
        content = record.get("content", "")

        # Unwrap code block if present
        ext = ".md"
        unwrapped = content
        lines = content.split("\n")
        if lines and lines[0].startswith("```") and lines[-1].strip() == "```":
            lang = lines[0][3:].strip()
            ext = f".{lang}" if lang else ".txt"
            unwrapped = "\n".join(lines[1:-1])

        # Reverse name transform: spaces → underscores
        safe_name = name.replace("/", "_").replace("\\", "_").replace(" ", "_").strip()
        if not safe_name:
            safe_name = "file"
        base = safe_name + ext

        # Handle duplicates
        if base in seen:
            seen[base] += 1
            stem = safe_name + f"-{seen[base]}"
            safe_name = stem
        else:
            seen[base] = 0

        prefix = f"{index:0{index_width}d}_"
        filename = prefix + safe_name + ext
        filepath = target / filename
        filepath.write_text(unwrapped, encoding="utf-8")
        written.append(str(filepath))

    return written


def combine_files_to_json(
    file_paths: List[str],
    title: str = "",
    description: str = "",
    names: List[str] | None = None,
    contents: List[str] | None = None,
) -> list:
    if not file_paths:
        return []

    records = []

    for i, file_path in enumerate(file_paths):
        path = pathlib.Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        is_fd = file_path.startswith("/dev/fd/")
        if not is_fd and not path.is_file():
            raise IOError(f"Not a file: {file_path}")

        if contents and i < len(contents):
            content = contents[i]
        else:
            content = path.read_text(encoding="utf-8")
        mtime = path.stat().st_mtime
        date_str = datetime.fromtimestamp(mtime).isoformat() + "Z"

        if names and i < len(names):
            record_name = names[i]
        else:
            record_name = path.stem

        # Transform name: replace underscores with spaces and trim
        record_name = record_name.replace("_", " ").strip()

        records.append({"name": record_name, "content": content, "date": date_str})

    if records:
        metadata = {"name": title, "description": description}
        return [records, metadata]

    return [records] if records else []
