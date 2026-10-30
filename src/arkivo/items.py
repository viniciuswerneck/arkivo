"""Modelo de item exibido na lista (GObject, para uso em ColumnView)."""

from __future__ import annotations

import gi

gi.require_version("GObject", "2.0")

from gi.repository import GObject  # noqa: E402

from .backend import Entry, format_size  # noqa: E402


class EntryItem(GObject.Object):
    """Um item de arquivo compactado exposto à UI."""

    __gtype_name__ = "ArkivoEntryItem"

    name = GObject.Property(type=str, default="")
    size = GObject.Property(type=int, default=0)
    packed_size = GObject.Property(type=int, default=0)
    size_text = GObject.Property(type=str, default="")
    packed_text = GObject.Property(type=str, default="")
    mtime = GObject.Property(type=str, default="")
    crc = GObject.Property(type=str, default="")
    method = GObject.Property(type=str, default="")
    is_dir = GObject.Property(type=bool, default=False)
    icon_name = GObject.Property(type=str, default="text-x-generic-symbolic")

    @classmethod
    def from_entry(cls, entry: Entry) -> "EntryItem":
        item = cls()
        item.name = entry.name
        item.size = entry.size
        item.packed_size = entry.packed_size or 0
        item.size_text = "" if entry.is_dir else format_size(entry.size)
        item.packed_text = "" if entry.is_dir else format_size(entry.packed_size or 0)
        item.mtime = entry.mtime or ""
        item.crc = entry.crc or ""
        item.method = entry.method or ""
        item.is_dir = entry.is_dir
        item.icon_name = "folder-symbolic" if entry.is_dir else "text-x-generic-symbolic"
        return item


def _key(item: EntryItem, value) -> tuple:
    # Pastas primeiro, depois ordem natural e nome como desempate.
    return (0 if item.is_dir else 1, value, item.name.casefold())


def compare_names(a: EntryItem, b: EntryItem) -> int:
    ka = (0 if a.is_dir else 1, a.name.casefold())
    kb = (0 if b.is_dir else 1, b.name.casefold())
    return (ka > kb) - (ka < kb)


def compare_sizes(a: EntryItem, b: EntryItem) -> int:
    ka = _key(a, a.size)
    kb = _key(b, b.size)
    return (ka > kb) - (ka < kb)


def compare_packed(a: EntryItem, b: EntryItem) -> int:
    ka = _key(a, a.packed_size)
    kb = _key(b, b.packed_size)
    return (ka > kb) - (ka < kb)


def compare_mtime(a: EntryItem, b: EntryItem) -> int:
    ka = _key(a, a.mtime)
    kb = _key(b, b.mtime)
    return (ka > kb) - (ka < kb)


def compare_crc(a: EntryItem, b: EntryItem) -> int:
    ka = _key(a, a.crc)
    kb = _key(b, b.crc)
    return (ka > kb) - (ka < kb)


def compare_method(a: EntryItem, b: EntryItem) -> int:
    ka = _key(a, a.method)
    kb = _key(b, b.method)
    return (ka > kb) - (ka < kb)
