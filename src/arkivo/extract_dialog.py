"""Diálogo "Caminho e opções de extração" (equivalente ao Alt+E do WinRAR)."""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from . import backend  # noqa: E402
from .i18n import _  # noqa: E402

# Ordem exibida no combo → valor entregue à janela. "ask" é resolvido pela
# janela (pergunta só se houver conflito); os demais vão direto ao backend.
OVERWRITE_CHOICES: tuple[tuple[str, str], ...] = (
    ("ask", _("Perguntar")),
    ("overwrite", _("Sobrescrever")),
    ("skip", _("Pular")),
    ("rename", _("Renomear")),
)


class ExtractDialog(Adw.AlertDialog):
    """Coleta destino e política de sobrescrita; a extração roda na fila."""

    __gtype_name__ = "ArkivoExtractDialog"

    def __init__(
        self,
        parent: Gtk.Window,
        archive: Path,
        selected: int = 0,
        default_dest: Path | None = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self._parent = parent
        self.set_heading(_("Caminho e opções de extração"))
        if selected:
            self.set_body(
                _("Extrair {count} item(ns) selecionado(s) de {name}").format(
                    count=selected, name=archive.name
                )
            )
        else:
            self.set_body(_("Extrair todo o conteúdo de {name}").format(name=archive.name))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        group = Adw.PreferencesGroup()

        self._dest_row = Adw.EntryRow(title=_("Pasta de destino"))
        self._dest_row.set_text(str(default_dest or backend.default_extract_dir(archive)))
        folder_btn = Gtk.Button.new_from_icon_name("folder-open-symbolic")
        folder_btn.set_valign(Gtk.Align.CENTER)
        folder_btn.add_css_class("flat")
        folder_btn.set_tooltip_text(_("Escolher pasta"))
        folder_btn.update_property([Gtk.AccessibleProperty.LABEL], [_("Escolher pasta")])
        folder_btn.connect("clicked", self._choose_folder)
        self._dest_row.add_suffix(folder_btn)
        self._dest_row.connect("changed", lambda *_a: self._validate())
        group.add(self._dest_row)

        self._mode_row = Adw.ComboRow(title=_("Arquivos existentes"))
        self._mode_row.set_model(Gtk.StringList.new([label for _v, label in OVERWRITE_CHOICES]))
        self._mode_row.set_selected(0)
        group.add(self._mode_row)

        box.append(group)
        self.set_extra_child(box)

        self.add_response("cancel", _("Cancelar"))
        self.add_response("extract", _("Extrair"))
        self.set_response_appearance("extract", Adw.ResponseAppearance.SUGGESTED)
        self.set_default_response("extract")
        self.set_close_response("cancel")
        self._validate()

    def _validate(self) -> bool:
        ok = bool(self._dest_row.get_text().strip())
        self.set_response_enabled("extract", ok)
        return ok

    def _choose_folder(self, *_args) -> None:
        chooser = Gtk.FileDialog()
        chooser.set_title(_("Escolha a pasta de destino"))
        chooser.set_modal(True)
        chooser.select_folder(self._parent, None, self._on_folder_chosen)

    def _on_folder_chosen(self, chooser: Gtk.FileDialog, result) -> None:
        try:
            folder = chooser.select_folder_finish(result)
        except GLib.Error:
            return
        if folder is not None and folder.get_path():
            self._dest_row.set_text(folder.get_path())

    def get_config(self) -> dict | None:
        """``{"dest": Path, "overwrite": modo}`` ou ``None`` se inválido."""
        if not self._validate():
            return None
        index = self._mode_row.get_selected()
        mode = OVERWRITE_CHOICES[index][0] if index < len(OVERWRITE_CHOICES) else "ask"
        return {"dest": Path(self._dest_row.get_text().strip()).expanduser(), "overwrite": mode}
