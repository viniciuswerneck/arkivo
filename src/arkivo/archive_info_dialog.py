"""Diálogo "Informações do arquivo" (``Alt+I`` do WinRAR)."""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk, Pango  # noqa: E402

from . import backend  # noqa: E402
from .i18n import _  # noqa: E402


def _yes_no(value: bool | None) -> str | None:
    """``None`` (não se aplica ao formato) some do diálogo."""
    if value is None:
        return None
    return _("Sim") if value else _("Não")


def info_rows(info: backend.ArchiveInfo) -> list[tuple[str, str]]:
    """Pares (rótulo, valor) na ordem do diálogo; separado para testar sem GTK."""
    rows: list[tuple[str, str | None]] = [
        (_("Arquivo"), info.path.name),
        # Num arquivo aninhado o caminho é o interno, sem pasta real.
        (_("Pasta"), str(info.path.parent) if info.path.parent != Path(".") else None),
        (_("Formato"), info.format),
        (_("Método"), info.method),
        (
            _("Volumes"),
            str(len(info.volumes)) if len(info.volumes) > 1 else None,
        ),
        (_("Sólido"), _yes_no(info.solid)),
        (_("Registro de recuperação"), _yes_no(info.recovery)),
        (_("Bloqueado"), _yes_no(info.locked)),
        (_("Nomes criptografados"), _yes_no(info.encrypted_names)),
        (_("Itens protegidos por senha"), _yes_no(info.encrypted_items)),
        (
            _("Conteúdo"),
            _("{files} arquivo(s), {folders} pasta(s)").format(
                files=info.files, folders=info.folders
            ),
        ),
        (_("Tamanho original"), backend.format_size(info.size)),
        (_("Tamanho compactado"), backend.format_size(info.packed)),
        (
            _("Taxa"),
            _("{percent:.0%}").format(percent=info.ratio) if info.ratio is not None else None,
        ),
    ]
    return [(label, value) for label, value in rows if value]


class ArchiveInfoDialog(Adw.AlertDialog):
    """Formato, sólido, recuperação, bloqueio, contagens, tamanhos e taxa."""

    __gtype_name__ = "ArkivoArchiveInfoDialog"

    def __init__(self, info: backend.ArchiveInfo, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_heading(_("Informações do arquivo"))
        self.set_extra_child(self._build_body(info))
        self.add_response("close", _("Fechar"))
        self.set_close_response("close")
        self.set_default_response("close")

    def _build_body(self, info: backend.ArchiveInfo) -> Gtk.Widget:
        grid = Gtk.Grid(column_spacing=18, row_spacing=6)
        for row, (label, value) in enumerate(info_rows(info)):
            name = Gtk.Label(label=label, xalign=1.0)
            name.add_css_class("dim-label")
            text = Gtk.Label(
                label=value,
                xalign=0.0,
                selectable=True,
                wrap=True,
                wrap_mode=Pango.WrapMode.WORD_CHAR,
                max_width_chars=40,
            )
            text.update_relation([Gtk.AccessibleRelation.LABELLED_BY], [name])
            grid.attach(name, 0, row, 1, 1)
            grid.attach(text, 1, row, 1, 1)
        return grid
