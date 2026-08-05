"""pNoteMaker public Python API."""

from __future__ import annotations

try:
    from ._version import __version__
except ImportError:
    # Source checkouts without generated hatch-vcs metadata remain usable.
    __version__ = "0.0.1"

from .util import (
    combine_files_to_json,
    decrypt_offline,
    decrypt_to_files,
    encrypt_offline,
)

__all__ = [
    "__version__",
    "combine_files_to_json",
    "encrypt_offline",
    "decrypt_offline",
    "decrypt_to_files",
]
