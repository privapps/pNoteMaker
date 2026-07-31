"""
pNoteMaker - Offline encryption and PrivateBin paste utilities
"""

from __future__ import annotations

import json as json_module
import os
import pathlib
import sys
from datetime import datetime
from typing import List
from urllib.parse import urlparse

from pbincli.api import PrivateBin
from pbincli.format import Paste


DEFAULT_SERVER = "https://paste.i2pd.xyz/"

DEBUG_MODE = os.getenv("PNOTEMAKER_DEBUG", "").lower() in ("1", "true", "yes")


def _debug_log(message: str) -> None:
    if DEBUG_MODE:
        print(f"[pNoteMaker DEBUG] {message}", file=sys.stderr)


def _validate_notebook_lite_url(url: str) -> bool:
    if not url:
        return False
    if "@https://" not in url:
        return False
    return True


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


def _validate_server_url(url: str) -> str:
    if not url:
        return DEFAULT_SERVER
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid server URL: {url}. Must be http:// or https://")
    return url if url.endswith("/") else url + "/"


def _detect_format(file_path: str) -> str:
    ext = pathlib.Path(file_path).suffix.lower()
    return EXTENSION_TO_FORMAT.get(ext, "plaintext")


def _transform_to_notebook_lite_url(privatebin_url: str, decryption_key: str) -> str:
    parsed = urlparse(privatebin_url)
    paste_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{parsed.query}"
    result = f"https://privapps.github.io/Notebook-lite/index.html#{decryption_key}@{paste_url}"
    if not _validate_notebook_lite_url(result):
        _debug_log(f"WARNING: Generated URL may not work properly: {result}")
    return result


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


def publish_encrypted(
    file_path: str,
    *,
    expiry: str = "1day",
    burn_after_read: bool = False,
    discussions: bool = False,
    server: str | None = None,
) -> dict:
    path = pathlib.Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    key = path.stem
    data = json_module.loads(path.read_text(encoding="utf-8"))

    server_url = _validate_server_url(server or DEFAULT_SERVER)
    _debug_log(f"Using server: {server_url}")

    api = PrivateBin(settings={"server": server_url})
    version = api.getVersion()
    _debug_log(f"PrivateBin API version: {version}")

    paste = Paste()
    paste.setVersion(version)
    paste.setHash(key)
    paste.loadJSON(data)

    result = api.post(paste.getJSON())
    if result.get("status") != 0:
        error_msg = result.get("message", "Unknown error from server")
        return {"success": False, "url": None, "error": f"Error: {error_msg}"}

    privatebin_url = f"{server_url}?{result['id']}#{key}"
    _debug_log(f"Paste ID: {result['id']}")
    _debug_log(f"PrivateBin URL: {privatebin_url}")

    transformed_url = _transform_to_notebook_lite_url(privatebin_url, key)
    _debug_log(f"Transformed URL: {transformed_url}")

    return {"success": True, "url": transformed_url, "error": None}
