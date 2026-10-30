"""Diálogo de criação de novo arquivo compactado."""

from __future__ import annotations

import os
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from . import backend  # noqa: E402


class CreateArchiveDialog(Adw.Dialog):
    """Diálogo modal para criar um novo arquivo compactado."""

    __gtype_name__ = "CreateArchiveDialog"

    def __init__(self, parent: Gtk.Window, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_can_close(True)

        self._parent = parent
        self._sources: list[Path] = []
        self._tools = backend.detect_tools()

        self._build_ui()

    def _build_ui(self) -> None:
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(12)
        content.set_margin_end(12)

        # Linha: arquivo de destino
        dest_row = Adw.EntryRow(title="Arquivo")
        dest_row.set_text("/home/vinicius/novo_arquivo.rar")
        dest_row.add_suffix(self._folder_button(dest_row))
        content.append(dest_row)
        self._dest_row = dest_row

        # Formato
        fmt_row = Adw.ComboRow(title="Formato", subtitle="Escolha o formato do arquivo")
        fmt_model = Gio.ListStore.new(str)
        for name in ("RAR", "ZIP", "7z", "tar.gz", "tar.bz2", "tar.xz"):
            fmt_model.append(name)
        fmt_row.set_model(fmt_model)
        fmt_row.set_selected(0)
        fmt_row.connect("notify::selected", self._on_format_changed)
        content.append(fmt_row)
        self._fmt_row = fmt_row

        # Nível de compressão
        level_row = Adw.SpinRow(title="Nível de compressão", subtitle="0 = armazenar, 5 = máximo")
        level_row.set_adjustment(Gtk.Adjustment(lower=0, upper=5, step_increment=1))
        level_row.set_value(3)
        level_row.set_numeric(True)
        content.append(level_row)
        self._level_row = level_row

        # Senha
        pwd_row = Adw.PasswordEntryRow(title="Senha (opcional)")
        pwd_row.set_show_peek_icon(True)
        content.append(pwd_row)
        self._pwd_row = pwd_row

        confirm_row = Adw.PasswordEntryRow(title="Confirmar senha")
        confirm_row.set_show_peek_icon(True)
        content.append(confirm_row)
        self._confirm_row = confirm_row

        # Separador
        content.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        # Título "Arquivos a adicionar"
        label = Gtk.Label(label="Arquivos a adicionar", xalign=0.0)
        label.add_css_class("heading")
        content.append(label)

        # Lista de origens
        self._store = Gio.ListStore.new(str)
        self._list = Gtk.ListBox()
        self._list.bind_model(
            self._store,
            lambda item: self._make_source_row(item),
        )
        self._list.set_selection_mode(Gtk.SelectionMode.NONE)
        scroller = Gtk.ScrolledWindow()
        scroller.set_child(self._list)
        scroller.set_vexpand(True)
        scroller.set_size_request(-1, 180)
        content.append(scroller)

        # Botões add/remove
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_halign(Gtk.Align.END)

        add_file_btn = Gtk.Button(label="Adicionar arquivo…")
        add_file_btn.connect("clicked", lambda *_: self._add_files())
        btn_box.append(add_file_btn)

        add_folder_btn = Gtk.Button(label="Adicionar pasta…")
        add_folder_btn.connect("clicked", lambda *_: self._add_folders())
        btn_box.append(add_folder_btn)

        remove_btn = Gtk.Button(label="Remover selecionado")
        remove_btn.connect("clicked", self._remove_selected)
        btn_box.append(remove_btn)

        content.append(btn_box)

        # Status/mensagem
        self._status = Gtk.Label(label="", xalign=0.0)
        self._status.add_css_class("dim-label")
        content.append(self._status)

        self.set_child(content)

        # Respostas
        self.add_response("cancel", "Cancelar")
        self.add_response("create", "Criar")
        self.set_response_enabled("create", False)
        self.set_default_response("create")
        self.set_response_appearance("create", Adw.ResponseAppearance.SUGGESTED)

        self.connect("response", self._on_response)

    def _folder_button(self, entry_row: Adw.EntryRow) -> Gtk.Button:
        btn = Gtk.Button.new_from_icon_name("folder-open-symbolic")
        btn.set_tooltip_text("Escolher pasta de destino")
        btn.connect("clicked", lambda *_: self._choose_dest(entry_row))
        return btn

    def _choose_dest(self, entry_row: Adw.EntryRow) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("Salvar arquivo compactado como")
        dialog.set_modal(True)
        dialog.set_initial_name("novo_arquivo.rar")
        dialog.save(self._parent, None, lambda d, r: self._on_dest_chosen(d, r, entry_row))

    def _on_dest_chosen(
        self, dialog: Gtk.FileDialog, result, entry_row: Adw.EntryRow
    ) -> None:
        try:
            file = dialog.save_finish(result)
        except GLib.Error:
            return
        if file and file.get_path():
            entry_row.set_text(file.get_path())
            self._validate()

    def _on_format_changed(self, row: Adw.ComboRow, _pspec) -> None:
        fmt = row.get_selected_item().get_string()
        ext_map = {
            "RAR": ".rar",
            "ZIP": ".zip",
            "7z": ".7z",
            "tar.gz": ".tar.gz",
            "tar.bz2": ".tar.bz2",
            "tar.xz": ".tar.xz",
        }
        current = Path(entry_row.get_text()) if (entry_row := self._dest_row).get_text() else Path()
        new_ext = ext_map.get(fmt, ".rar")
        if current.suffix != new_ext:
            self._dest_row.set_text(current.with_suffix(new_ext).as_posix())
        self._validate()

    def _make_source_row(self, path: str) -> Gtk.Widget:
        row = Adw.ActionRow()
        row.set_title(os.path.basename(path))
        row.set_subtitle(path)
        row.set_icon_name("folder-symbolic" if Path(path).is_dir() else "text-x-generic-symbolic")
        return row

    def _add_files(self) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("Escolher arquivos")
        dialog.set_modal(True)
        dialog.set_select_multiple(True)
        dialog.open(self._parent, None, self._on_files_chosen)

    def _on_files_chosen(self, dialog: Gtk.FileDialog, result) -> None:
        try:
            files = dialog.open_finish(result)
        except GLib.Error:
            return
        if files:
            for i in range(files.get_n_items()):
                f = files.get_item(i)
                if f.get_path():
                    p = Path(f.get_path()).resolve()
                    if p not in self._sources:
                        self._sources.append(p)
                        self._store.append(str(p))
        self._validate()

    def _add_folders(self) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("Escolher pastas")
        dialog.set_modal(True)
        dialog.set_select_multiple(True)
        dialog.select_folder(self._parent, None, self._on_folders_chosen)

    def _on_folders_chosen(self, dialog: Gtk.FileDialog, result) -> None:
        try:
            files = dialog.select_folder_finish(result)
        except GLib.Error:
            return
        if files:
            for i in range(files.get_n_items()):
                f = files.get_item(i)
                if f.get_path():
                    p = Path(f.get_path()).resolve()
                    if p not in self._sources:
                        self._sources.append(p)
                        self._store.append(str(p))
        self._validate()

    def _remove_selected(self, _btn) -> None:
        # Gtk.ListBox não tem seleção nativa com bind_model simples.
        # Usamos um workaround: iteramos e removemos itens marcados visualmente.
        # Para simplificar, removemos o último adicionado (ou poderíamos usar checkboxes).
        if self._store.get_n_items() > 0:
            self._store.remove(self._store.get_n_items() - 1)
            self._sources.pop()
        self._validate()

    def _validate(self) -> bool:
        dest = self._dest_row.get_text().strip()
        fmt = self._fmt_row.get_selected_item().get_string()
        has_sources = len(self._sources) > 0
        pwd = self._pwd_row.get_text()
        confirm = self._confirm_row.get_text()

        ok = bool(dest and has_sources)
        if pwd or confirm:
            ok = ok and pwd == confirm
            if pwd and pwd != confirm:
                self._status.set_text("Senhas não coincidem")
                self._status.add_css_class("error")
            else:
                self._status.remove_css_class("error")
                self._status.set_text("")

        if fmt == "RAR" and not self._tools.rar:
            ok = False
            self._status.set_text("Formato RAR requer binário 'rar' instalado")
            self._status.add_css_class("error")

        self.set_response_enabled("create", ok)
        return ok

    def _on_response(self, _dialog, response: str) -> None:
        if response != "create":
            return
        if not self._validate():
            return

        dest = Path(self._dest_row.get_text().strip()).expanduser()
        fmt = self._fmt_row.get_selected_item().get_string()
        level = int(self._level_row.get_value())
        pwd = self._pwd_row.get_text() or None

        # Mapeia formato para backend
        fmt_map = {
            "RAR": "rar",
            "ZIP": "zip",
            "7z": "7z",
            "tar.gz": "tar.gz",
            "tar.bz2": "tar.bz2",
            "tar.xz": "tar.xz",
        }
        backend_fmt = fmt_map.get(fmt, "rar")

        self.set_response_enabled("create", False)
        self._status.set_text("Criando arquivo…")
        self._status.remove_css_class("error")

        cancel = GLib.MainContext.default()
        self._cancel_event = backend.threading.Event() if hasattr(backend, 'threading') else None
        # Usamos threading.Event do módulo padrão
        import threading
        cancel_evt = threading.Event()

        def worker() -> None:
            try:
                backend.create_archive(
                    dest,
                    self._sources,
                    fmt=backend_fmt,
                    level=level,
                    password=pwd,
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
            self._status.set_text(f"Criando… {message}")
        else:
            self._status.set_text(f"Criando… {fraction:.0%} {message}")
        return GLib.SOURCE_REMOVE

    def _finish(self, error: str | None) -> bool:
        self.set_response_enabled("create", True)
        if error:
            self._status.set_text(f"Erro: {error}")
            self._status.add_css_class("error")
        else:
            self._status.set_text("Concluído")
            self._status.remove_css_class("error")
            # Fecha o diálogo após breve delay
            GLib.timeout_add(800, lambda: self.response("create") or False)
        return GLib.SOURCE_REMOVE