"""Partes da janela usadas por mais de um mixin (F12-1)."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from pathlib import Path

from . import backend

ARCHIVE_PATTERNS = (
    "*.rar",
    "*.zip",
    "*.7z",
    "*.tar",
    "*.tar.gz",
    "*.tgz",
    "*.tar.bz2",
    "*.tar.xz",
)


@dataclass
class _NestedLevel:
    """Arquivo externo guardado ao abrir um arquivo que está dentro dele."""

    archive: Path
    entries: list[backend.Entry]
    folder: str
    member: str
    display: str


def _is_archive_name(name: str) -> bool:
    """Nome de item que deve abrir na própria janela (arquivo aninhado)."""
    lowered = name.lower().rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(lowered, pattern) for pattern in ARCHIVE_PATTERNS)


def _looks_like_archive(path: Path) -> bool:
    """Arquivo compactado pela assinatura RAR ou pela extensão conhecida."""
    name = path.name.lower()
    return path.is_file() and (
        backend.is_rar(path) or any(fnmatch.fnmatch(name, pattern) for pattern in ARCHIVE_PATTERNS)
    )
