"""Diálogo de criação de arquivo SFX (auto-extraível)."""

from __future__ import annotations

import os
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from . import backend  # noqa: E402
from .i18n import _  # noqa: E402


class CreateSFXDialog(Adw.AlertDialog):
    """Diálogo modal para criar um arquivo auto-extraível (SFX)."""

    __gtype_name__ = "CreateSFXDialog"

    def __init__(self, parent: Gtk.Window, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_heading(_("Criar arquivo auto-extraível (SFX)"))
        self.set_body(_("Configure o arquivo SFX a ser criado"))

        # Define tamanho máximo da janela para caber em telas menores
        self.set_size_request(600, 500)

        self._parent = parent
        self._sources: list[Path] = []
        self._tools = backend.detect_tools()

        self._build_ui()
        self._build_responses()

    def _build_ui(self) -> None:
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(12)
        content.set_margin_end(12)

        # Linha: arquivo de destino
        dest_row = Adw.EntryRow(title=_("Arquivo SFX"))
        dest_row.set_text(str(Path.home() / "arquivo_sfx.exe"))
        dest_row.add_suffix(self._folder_button(dest_row))
        content.append(dest_row)
        self._dest_row = dest_row

        # Módulo SFX
        sfx_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        sfx_row = Adw.EntryRow(title=_("Módulo SFX"))
        sfx_row.set_text("default.sfx")
        sfx_box.append(sfx_row)
        sfx_subtitle = Gtk.Label(
            label=_("default.sfx ou caminho para módulo personalizado"), xalign=0.0
        )
        sfx_subtitle.add_css_class("dim-label")
        sfx_subtitle.set_margin_start(16)
        sfx_box.append(sfx_subtitle)
        content.append(sfx_box)
        self._sfx_row = sfx_row

        # Nível de compressão
        level_row = Adw.SpinRow(
            title=_("Nível de compressão"), subtitle=_("0 = armazenar, 5 = máximo")
        )
        level_row.set_adjustment(Gtk.Adjustment(lower=0, upper=5, step_increment=1))
        level_row.set_value(3)
        level_row.set_numeric(True)
        content.append(level_row)
        self._level_row = level_row

        # Senha
        pwd_row = Adw.PasswordEntryRow(title=_("Senha (opcional)"))
        content.append(pwd_row)
        self._pwd_row = pwd_row

        confirm_row = Adw.PasswordEntryRow(title=_("Confirmar senha"))
        content.append(confirm_row)
        self._confirm_row = confirm_row

        # Separador
        content.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        # Título "Arquivos a adicionar"
        label = Gtk.Label(label=_("Arquivos a adicionar"), xalign=0.0)
        label.add_css_class("heading")
        content.append(label)

        # Lista de origens
        self._store = Gtk.StringList()
        self._list = Gtk.ListBox()
        self._list.bind_model(
            self._store,
            lambda item: self._make_source_row(item),
        )
        self._list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        scroller = Gtk.ScrolledWindow()
        scroller.set_child(self._list)
        # Removido vexpand para evitar que a scroller ultrapasse o tamanho máximo do diálogo
        scroller.set_vexpand(False)
        scroller.set_hexpand(False)
        scroller.set_size_request(-1, 180)
        content.append(scroller)

        # Impede que o conteúdo do diálogo expanda além do tamanho limite
        content.set_hexpand(False)
        content.set_vexpand(False)

        # Botões add/remove
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_halign(Gtk.Align.END)

        add_file_btn = Gtk.Button(label=_("Adicionar arquivo…"))
        add_file_btn.connect("clicked", lambda *_: self._add_files())
        btn_box.append(add_file_btn)

        add_folder_btn = Gtk.Button(label=_("Adicionar pasta…"))
        add_folder_btn.connect("clicked", lambda *_: self._add_folders())
        btn_box.append(add_folder_btn)

        remove_btn = Gtk.Button(label=_("Remover selecionado"))
        remove_btn.connect("clicked", self._remove_selected)
        btn_box.append(remove_btn)

        content.append(btn_box)

        # Status/mensagem
        self._status = Gtk.Label(label="", xalign=0.0)
        self._status.add_css_class("dim-label")
        content.append(self._status)

        self.set_extra_child(content)

    def _build_responses(self) -> None:
        self.add_response("cancel", _("Cancelar"))
        self.add_response("create", _("Criar SFX"))
        self.set_response_enabled("create", False)
        self.set_default_response("create")
        self.set_response_appearance("create", Adw.ResponseAppearance.SUGGESTED)
        self.set_close_response("cancel")

    def _folder_button(self, entry_row: Adw.EntryRow) -> Gtk.Button:
        btn = Gtk.Button.new_from_icon_name("folder-open-symbolic")
        btn.set_tooltip_text(_("Escolher pasta de destino"))
        btn.connect("clicked", lambda *_: self._choose_dest(entry_row))
        return btn

    def _choose_dest(self, entry_row: Adw.EntryRow) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title(_("Salvar arquivo SFX como"))
        dialog.set_modal(True)
        dialog.set_initial_name("arquivo_sfx.exe")
        dialog.save(self._parent, None, lambda d, r: self._on_dest_chosen(d, r, entry_row))

    def _on_dest_chosen(self, dialog: Gtk.FileDialog, result, entry_row: Adw.EntryRow) -> None:
        try:
            file = dialog.save_finish(result)
        except GLib.Error:
            return
        if file and file.get_path():
            entry_row.set_text(file.get_path())
            self._validate()

    def _make_source_row(self, item) -> Gtk.Widget:
        path = item.get_string() if hasattr(item, "get_string") else str(item)
        row = Adw.ActionRow()
        row.set_title(os.path.basename(path))
        row.set_subtitle(path)
        icon = Gtk.Image.new_from_icon_name(
            "folder-symbolic" if Path(path).is_dir() else "text-x-generic-symbolic"
        )
        row.add_prefix(icon)

        check = Gtk.CheckButton()
        check.set_valign(Gtk.Align.CENTER)
        row.add_prefix(check)
        row.set_activatable_widget(check)
        return row

    def _add_files(self) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title(_("Escolher arquivos"))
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
        dialog.set_title(_("Escolher pastas"))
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
        selected_indices = []
        for i in range(self._store.get_n_items()):
            row = self._list.get_row_at_index(i)
            if row is not None:
                check = row.get_first_child()
                if isinstance(check, Gtk.CheckButton) and check.get_active():
                    selected_indices.append(i)

        for idx in reversed(selected_indices):
            self._store.remove(idx)
            self._sources.pop(idx)

        if not selected_indices and self._store.get_n_items() > 0:
            self._store.remove(self._store.get_n_items() - 1)
            self._sources.pop()

        self._validate()

    def _validate(self) -> bool:
        dest = self._dest_row.get_text().strip()
        has_sources = len(self._sources) > 0
        pwd = self._pwd_row.get_text()
        confirm = self._confirm_row.get_text()

        ok = bool(dest and has_sources)

        if pwd or confirm:
            ok = ok and pwd == confirm
            if pwd and pwd != confirm:
                self._status.set_text(_("Senhas não coincidem"))
                self._status.add_css_class("error")
            else:
                self._status.remove_css_class("error")

        if not self._tools.rar:
            ok = False
            self._status.set_text(_("Criação de SFX requer binário 'rar' instalado"))
            self._status.add_css_class("error")

        if ok:
            dest_path = Path(dest).expanduser()
            try:
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                test_file = dest_path.parent / ".arkivo_write_test"
                test_file.touch()
                test_file.unlink()
            except (OSError, PermissionError):
                ok = False
                self._status.set_text(_("Sem permissão para escrever no destino"))
                self._status.add_css_class("error")

        self.set_response_enabled("create", ok)
        return ok

    def do_response(self, response: str) -> None:
        if response != "create":
            return
        if not self._validate():
            return

        dest = Path(self._dest_row.get_text().strip()).expanduser()
        sfx_module = self._sfx_row.get_text().strip() or "default.sfx"
        level = int(self._level_row.get_value())
        pwd = self._pwd_row.get_text() or None

        self.set_response_enabled("create", False)
        self._status.set_text(_("Criando SFX…"))
        self._status.remove_css_class("error")

        cancel_evt = threading.Event()

        def worker() -> None:
            try:
                backend.create_sfx(
                    dest,
                    self._sources,
                    sfx_module=sfx_module,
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
            self._status.set_text(_("Criando… {message}").format(message=message))
        else:
            self._status.set_text(
                _("Criando… {percent:.0%} {message}").format(percent=fraction, message=message)
            )
        return GLib.SOURCE_REMOVE

    def _finish(self, error: str | None) -> bool:
        self.set_response_enabled("create", True)
        if error:
            self._status.set_text(_("Erro: {error}").format(error=error))
            self._status.add_css_class("error")
        else:
            self._status.set_text(_("SFX criado com sucesso"))
            self._status.remove_css_class("error")
            GLib.timeout_add(800, self._close_after_success)
        return GLib.SOURCE_REMOVE

    def _close_after_success(self) -> bool:
        self.close()
        return GLib.SOURCE_REMOVE
