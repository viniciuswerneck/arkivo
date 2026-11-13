"""Diálogo de reparação de arquivo RAR."""

from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from . import backend  # noqa: E402
from .i18n import _  # noqa: E402


class RepairArchiveDialog(Adw.AlertDialog):
    """Diálogo modal para reparar um arquivo RAR."""

    __gtype_name__ = "RepairArchiveDialog"

    def __init__(self, parent: Gtk.Window, archive: Path, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_heading(_("Reparar arquivo RAR"))
        self.set_body(_("Arquivo: {name}").format(name=archive.name))

        self._parent = parent
        self._archive = archive
        self._tools = backend.detect_tools()

        self._build_ui()
        self._build_responses()

    def _build_ui(self) -> None:
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(12)
        content.set_margin_end(12)

        # Volumes de recuperação
        label = Gtk.Label(
            label=_("Volumes de recuperação (.rev) — opcional:"),
            xalign=0.0,
            wrap=True,
        )
        label.add_css_class("dim-label")
        content.append(label)

        self._rev_store = Gtk.StringList()
        self._rev_list = Gtk.ListBox()
        self._rev_list.bind_model(
            self._rev_store,
            lambda item: self._make_rev_row(item),
        )
        scroller = Gtk.ScrolledWindow()
        scroller.set_child(self._rev_list)
        scroller.set_vexpand(True)
        scroller.set_size_request(-1, 120)
        content.append(scroller)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_halign(Gtk.Align.END)

        add_rev_btn = Gtk.Button(label=_("Adicionar .rev…"))
        add_rev_btn.connect("clicked", lambda *_: self._add_rev())
        btn_box.append(add_rev_btn)

        remove_rev_btn = Gtk.Button(label=_("Remover selecionado"))
        remove_rev_btn.connect("clicked", self._remove_rev)
        btn_box.append(remove_rev_btn)

        content.append(btn_box)

        # Status
        self._status = Gtk.Label(label="", xalign=0.0)
        self._status.add_css_class("dim-label")
        content.append(self._status)

        self.set_extra_child(content)

    def _build_responses(self) -> None:
        self.add_response("cancel", _("Cancelar"))
        self.add_response("repair", _("Reparar"))
        self.set_response_enabled("repair", self._tools.rar is not None)
        self.set_default_response("repair")
        self.set_response_appearance("repair", Adw.ResponseAppearance.SUGGESTED)
        self.set_close_response("cancel")

    def _make_rev_row(self, path: str) -> Gtk.Widget:
        row = Adw.ActionRow()
        row.set_title(Path(path).name)
        row.set_subtitle(path)
        row.add_prefix(Gtk.Image.new_from_icon_name("package-x-generic-symbolic"))

        check = Gtk.CheckButton()
        check.set_valign(Gtk.Align.CENTER)
        row.add_prefix(check)
        row.set_activatable_widget(check)
        return row

    def _add_rev(self) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title(_("Escolher volumes de recuperação (.rev)"))
        dialog.set_modal(True)
        dialog.set_select_multiple(True)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        rev_filter = Gtk.FileFilter()
        rev_filter.set_name(_("Volumes de recuperação"))
        rev_filter.add_pattern("*.rev")
        rev_filter.add_pattern("*.rev*")
        filters.append(rev_filter)
        dialog.set_filters(filters)
        dialog.open(self._parent, None, self._on_rev_chosen)

    def _on_rev_chosen(self, dialog: Gtk.FileDialog, result) -> None:
        try:
            files = dialog.open_finish(result)
        except GLib.Error:
            return
        if files:
            for i in range(files.get_n_items()):
                f = files.get_item(i)
                if f.get_path():
                    p = Path(f.get_path()).resolve()
                    if str(p) not in self._rev_store:
                        self._rev_store.append(str(p))

    def _remove_rev(self, _btn) -> None:
        selected_indices = []
        for i in range(self._rev_store.get_n_items()):
            row = self._rev_list.get_row_at_index(i)
            if row is not None:
                check = row.get_first_child()
                if isinstance(check, Gtk.CheckButton) and check.get_active():
                    selected_indices.append(i)
        for idx in reversed(selected_indices):
            self._rev_store.remove(idx)

    def get_recovery_volumes(self) -> list[Path]:
        return [Path(self._rev_store.get_string(i)) for i in range(self._rev_store.get_n_items())]

    def do_response(self, response: str) -> None:
        if response != "repair":
            return

        self.set_response_enabled("repair", False)
        self._status.set_text(_("Reparando…"))
        self._status.remove_css_class("error")

        cancel_evt = threading.Event()

        def worker() -> None:
            try:
                backend.repair_archive(
                    self._archive,
                    recovery_volumes=[str(p) for p in self.get_recovery_volumes()],
                    on_progress=lambda frac, msg: GLib.idle_add(self._on_progress, frac, msg),
                    cancel=cancel_evt,
                )
            except backend.ArchiveError as exc:
                GLib.idle_add(self._finish, str(exc))
            else:
                GLib.idle_add(self._finish, None)

        threading.Thread(target=worker, daemon=True).start()

    def _on_progress(self, fraction: float | None, message: str) -> bool:
        if fraction is None:
            self._status.set_text(_("Reparando… {message}").format(message=message))
        else:
            self._status.set_text(
                _("Reparando… {percent:.0%} {message}").format(percent=fraction, message=message)
            )
        return GLib.SOURCE_REMOVE

    def _finish(self, error: str | None) -> bool:
        self.set_response_enabled("repair", True)
        if error:
            self._status.set_text(_("Erro: {error}").format(error=error))
            self._status.add_css_class("error")
        else:
            self._status.set_text(_("Reparação concluída"))
            self._status.remove_css_class("error")
            GLib.timeout_add(800, self._close_after_success)
        return GLib.SOURCE_REMOVE

    def _close_after_success(self) -> bool:
        self.close()
        return GLib.SOURCE_REMOVE
