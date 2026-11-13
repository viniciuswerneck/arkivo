"""Diálogo de propriedades de arquivo/entrada com layout em 2 colunas."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk  # noqa: E402

from . import items  # noqa: E402
from .i18n import _  # noqa: E402


class PropertiesDialog(Adw.AlertDialog):
    """Diálogo modal mostrando propriedades do item selecionado em 2 colunas."""

    __gtype_name__ = "ArkivoPropertiesDialog"

    def __init__(self, parent: Gtk.Window, entry: items.EntryItem, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_heading(_("Propriedades do arquivo"))
        self.set_extra_child(self._build_body(entry))
        self.add_response("close", _("Fechar"))
        self.set_close_response("close")

    def _build_body(self, entry: items.EntryItem) -> Gtk.Widget:
        """Build the 2-column properties layout."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)

        # --- Linha 1: Nome ---
        name_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        image = Gtk.Image()
        image.set_pixel_size(32)
        icon_name = "folder-symbolic" if entry.is_dir else "text-x-generic-symbolic"
        image.set_from_icon_name(icon_name)
        name_label = Gtk.Label(label=entry.name)
        name_label.add_css_class("heading")
        name_box.append(image)
        name_box.append(name_label)
        box.append(name_box)

        # --- Linha 2: Tamanho | Compactado (2 colunas) ---
        sizes_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        sizes_box.set_halign(Gtk.Align.START)

        # Coluna esquerda: Tamanho
        left_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        left_label = Gtk.Label(label=_("Tamanho"))
        left_label.add_css_class("dim-label")
        left_value = Gtk.Label(label=entry.size_text)
        left_value.add_css_class("numeric")
        left_box.append(left_label)
        left_box.append(left_value)

        # Coluna direita: Compactado
        right_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        right_label = Gtk.Label(label=_("Compactado"))
        right_label.add_css_class("dim-label")
        right_value = Gtk.Label(label=entry.packed_text)
        right_value.add_css_class("numeric")
        right_box.append(right_label)
        right_box.append(right_value)

        sizes_box.append(left_box)
        sizes_box.append(right_box)
        box.append(sizes_box)

        # --- Linha 3: Método | CRC32 (2 colunas) ---
        meta_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24)
        meta_box.set_halign(Gtk.Align.START)

        # Coluna esquerda: Método
        method_left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        method_label = Gtk.Label(label=_("Método"))
        method_label.add_css_class("dim-label")
        method_value = Gtk.Label(label=entry.method or _("—"))
        method_left.append(method_label)
        method_left.append(method_value)

        # Coluna direita: CRC32
        crc_right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        crc_label = Gtk.Label(label=_("CRC32"))
        crc_label.add_css_class("dim-label")
        crc_value = Gtk.Label(label=entry.crc or _("—"))
        crc_right.append(crc_label)
        crc_right.append(crc_value)

        meta_box.append(method_left)
        meta_box.append(crc_right)
        box.append(meta_box)

        # --- Linha 4: Data ---
        mtime_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        mtime_box.set_halign(Gtk.Align.START)

        mtime_label = Gtk.Label(label=_("Modificado"))
        mtime_label.add_css_class("dim-label")
        mtime_box.append(mtime_label)

        mtime_value = Gtk.Label(label=entry.mtime or _("—"))
        mtime_box.append(mtime_value)

        box.append(mtime_box)

        return box
