"""Diálogo de criação de novo arquivo compactado."""

from __future__ import annotations

import os
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from . import backend  # noqa: E402
from .i18n import _  # noqa: E402

FORMAT_EXTENSIONS = {
    "RAR": ".rar",
    "ZIP": ".zip",
    "7z": ".7z",
    "tar.gz": ".tar.gz",
    "tar.bz2": ".tar.bz2",
    "tar.xz": ".tar.xz",
}

# Extensões compostas precisam ser removidas por inteiro ao trocar o formato.
_KNOWN_SUFFIXES = (
    ".tar.gz",
    ".tar.bz2",
    ".tar.xz",
    ".tar.zst",
    ".tar",
    ".rar",
    ".zip",
    ".7z",
    ".gz",
    ".bz2",
    ".xz",
)


MB = 1_000_000

# Tamanhos de volume como na lista do WinRAR; ``None`` = não dividir, 0 = personalizado.
VOLUME_PRESETS: tuple[tuple[str, int | None], ...] = (
    (_("Não dividir"), None),
    (_("100 MB"), 100 * MB),
    (_("700 MB (CD)"), 700 * MB),
    (_("4095 MB (FAT32)"), 4095 * MB),
    (_("4481 MB (DVD)"), 4481 * MB),
    (_("Personalizado…"), 0),
)

RECOVERY_PERCENT = 3  # padrão do WinRAR

# Opções disponíveis em cada formato (o backend recusa as demais).
_SUPPORTS: dict[str, set[str]] = {
    "RAR": {"volumes", "solid", "recovery", "encrypt_names"},
    "ZIP": {"volumes"},
    "7z": {"volumes", "encrypt_names"},
}


def _selected_format(row: Adw.ComboRow) -> str:
    """Retorna o texto selecionado, tolerando ``Gtk.StringObject``."""
    item = row.get_selected_item()
    if item is None:
        return ""
    if hasattr(item, "get_string"):
        return item.get_string()
    return str(item)


def _with_archive_extension(path: Path, extension: str) -> Path:
    """Troca a extensão de arquivo compactado, inclusive as compostas."""
    name = path.name
    lowered = name.lower()
    for suffix in _KNOWN_SUFFIXES:
        if lowered.endswith(suffix):
            name = name[: -len(suffix)]
            break
    return path.with_name(name + extension)


class CreateArchiveDialog(Adw.AlertDialog):
    """Diálogo modal para criar um novo arquivo compactado.

    Apenas coleta a configuração; a criação real ocorre na fila de tarefas da janela.
    """

    __gtype_name__ = "CreateArchiveDialog"

    def __init__(self, parent: Gtk.Window, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_heading(_("Novo arquivo compactado"))
        self.set_body(_("Configure o arquivo a ser criado"))

        self._parent = parent
        self._sources: list[Path] = []
        self._tools = backend.detect_tools()

        # Define tamanho máximo da janela para caber em telas menores
        # Ajustado para telas de altura a partir de 400px

        self._build_ui()
        self._build_responses()

    def _build_ui(self) -> None:
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(12)
        content.set_margin_end(12)

        # Linha: arquivo de destino
        dest_row = Adw.EntryRow(title=_("Arquivo"))
        dest_row.set_text(str(Path.home() / "novo_arquivo.rar"))
        dest_row.add_suffix(self._folder_button(dest_row))
        content.append(dest_row)
        self._dest_row = dest_row

        # Formato
        fmt_row = Adw.ComboRow(title=_("Formato"), subtitle=_("Escolha o formato do arquivo"))
        fmt_model = Gtk.StringList()
        for name in ("RAR", "ZIP", "7z", "tar.gz", "tar.bz2", "tar.xz"):
            fmt_model.append(name)
        fmt_row.set_model(fmt_model)
        fmt_row.set_selected(0)
        fmt_row.connect("notify::selected", self._on_format_changed)
        content.append(fmt_row)
        self._fmt_row = fmt_row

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
        for row in (pwd_row, confirm_row):
            row.connect("changed", lambda *_: self._on_password_changed())

        content.append(self._build_options())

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

    def _build_options(self) -> Gtk.Widget:
        """Opções de arquivamento da aba "Geral" do WinRAR, recolhidas."""
        expander = Adw.ExpanderRow(
            title=_("Opções"), subtitle=_("Volumes, sólido, recuperação, testar, excluir")
        )
        self._options_row = expander

        volume_row = Adw.ComboRow(title=_("Dividir em volumes"))
        volume_row.set_model(Gtk.StringList.new([label for label, _size in VOLUME_PRESETS]))
        volume_row.connect("notify::selected", lambda *_: self._update_options())
        expander.add_row(volume_row)
        self._volume_row = volume_row

        custom_row = Adw.SpinRow(title=_("Tamanho do volume (MB)"))
        custom_row.set_adjustment(
            Gtk.Adjustment(lower=1, upper=1_000_000, step_increment=1, page_increment=100)
        )
        custom_row.set_value(100)
        custom_row.set_numeric(True)
        expander.add_row(custom_row)
        self._volume_custom_row = custom_row

        def switch(title: str, subtitle: str) -> Adw.SwitchRow:
            row = Adw.SwitchRow(title=title, subtitle=subtitle)
            row.connect("notify::active", lambda *_: self._update_options())
            expander.add_row(row)
            return row

        self._solid_row = switch(
            _("Criar arquivo sólido"), _("Compacta melhor muitos arquivos pequenos")
        )
        self._recovery_row = switch(
            _("Adicionar registro de recuperação"),
            _("{percent}% a mais, para reparar o arquivo se ele for danificado").format(
                percent=RECOVERY_PERCENT
            ),
        )
        self._encrypt_names_row = switch(
            _("Criptografar nomes de arquivos"), _("Sem a senha, nem a lista aparece")
        )
        self._test_row = switch(_("Testar arquivos compactados"), _("Verifica o arquivo criado"))
        self._delete_row = switch(
            _("Excluir arquivos após compactar"),
            _("Apaga as origens só se o teste do arquivo passar"),
        )

        box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        box.add_css_class("boxed-list")
        box.append(expander)
        self._update_options()
        return box

    def _update_options(self) -> None:
        """Habilita só o que o formato suporta e mostra o tamanho personalizado."""
        supports = _SUPPORTS.get(_selected_format(self._fmt_row), set())
        self._volume_row.set_sensitive("volumes" in supports)
        size = VOLUME_PRESETS[self._volume_row.get_selected()][1]
        self._volume_custom_row.set_visible("volumes" in supports and size == 0)
        self._solid_row.set_sensitive("solid" in supports)
        self._recovery_row.set_sensitive("recovery" in supports)
        has_password = bool(self._pwd_row.get_text())
        self._encrypt_names_row.set_sensitive("encrypt_names" in supports and has_password)

    def _options(self) -> dict:
        """Argumentos extras de ``backend.create_archive``."""
        supports = _SUPPORTS.get(_selected_format(self._fmt_row), set())
        options: dict = {
            "test_after": self._test_row.get_active(),
            "delete_sources": self._delete_row.get_active(),
        }
        if "volumes" in supports:
            size = VOLUME_PRESETS[self._volume_row.get_selected()][1]
            if size == 0:
                size = int(self._volume_custom_row.get_value()) * MB
            if size:
                options["volume_size"] = size
        if "solid" in supports and self._solid_row.get_active():
            options["solid"] = True
        if "recovery" in supports and self._recovery_row.get_active():
            options["recovery_percent"] = RECOVERY_PERCENT
        if (
            "encrypt_names" in supports
            and self._pwd_row.get_text()
            and self._encrypt_names_row.get_active()
        ):
            options["encrypt_names"] = True
        return options

    def _build_responses(self) -> None:
        self.add_response("cancel", _("Cancelar"))
        self.add_response("create", _("Criar"))
        self.set_response_enabled("create", False)
        self.set_default_response("create")
        self.set_response_appearance("create", Adw.ResponseAppearance.SUGGESTED)
        self.set_close_response("cancel")

    def set_initial(self, destination: str | None = None, sources: list[str] | None = None) -> None:
        """Prefill the dialog from a CLI/extension invocation."""
        if destination:
            self._dest_row.set_text(destination)
        for src in sources or []:
            path = Path(src).expanduser().resolve()
            if path not in self._sources:
                self._sources.append(path)
                self._store.append(str(path))
        self._validate()

    def _folder_button(self, entry_row: Adw.EntryRow) -> Gtk.Button:
        btn = Gtk.Button.new_from_icon_name("folder-open-symbolic")
        btn.set_tooltip_text(_("Escolher pasta de destino"))
        btn.connect("clicked", lambda *_: self._choose_dest(entry_row))
        return btn

    def _choose_dest(self, entry_row: Adw.EntryRow) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title(_("Salvar arquivo compactado como"))
        dialog.set_modal(True)
        dialog.set_initial_name("novo_arquivo.rar")
        dialog.save(self._parent, None, lambda d, r: self._on_dest_chosen(d, r, entry_row))

    def _on_dest_chosen(self, dialog: Gtk.FileDialog, result, entry_row: Adw.EntryRow) -> None:
        try:
            file = dialog.save_finish(result)
        except GLib.Error:
            return
        if file and file.get_path():
            entry_row.set_text(file.get_path())
            self._validate()

    def _on_password_changed(self) -> None:
        # O diálogo pode estar no meio da construção (opções ainda não criadas).
        if hasattr(self, "_encrypt_names_row"):
            self._update_options()
            self._validate()

    def _on_format_changed(self, row: Adw.ComboRow, _pspec) -> None:
        fmt = _selected_format(row)
        new_ext = FORMAT_EXTENSIONS.get(fmt, ".rar")
        current = Path(self._dest_row.get_text())
        self._dest_row.set_text(_with_archive_extension(current, new_ext).as_posix())
        self._update_options()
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

        # Checkbox for selection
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

    def _selected_source_indices(self) -> list[int]:
        """Índices das origens cujo checkbox está marcado."""
        indices: list[int] = []
        for i in range(self._store.get_n_items()):
            row = self._list.get_row_at_index(i)
            if row is None:
                continue
            check = row.get_activatable_widget()
            if isinstance(check, Gtk.CheckButton) and check.get_active():
                indices.append(i)
        return indices

    def _remove_selected(self, _btn) -> None:
        indices = self._selected_source_indices()
        if not indices:
            self._status.set_text(_("Marque os itens que deseja remover"))
            self._status.remove_css_class("warning")
            return

        # Remove de trás para frente para não deslocar os índices.
        for idx in reversed(indices):
            self._store.remove(idx)
            self._sources.pop(idx)

        self._status.set_text("")
        self._validate()

    def _validate(self) -> bool:
        dest = self._dest_row.get_text().strip()
        fmt = _selected_format(self._fmt_row)
        has_sources = len(self._sources) > 0
        pwd = self._pwd_row.get_text()
        confirm = self._confirm_row.get_text()

        ok = bool(dest and has_sources)

        # Verifica se arquivo já existe
        if ok and Path(dest).expanduser().exists():
            self._status.set_text(_("Arquivo já existe — será sobrescrito"))
            self._status.add_css_class("warning")
        else:
            self._status.remove_css_class("warning")

        if pwd or confirm:
            ok = ok and pwd == confirm
            if pwd and pwd != confirm:
                self._status.set_text(_("Senhas não coincidem"))
                self._status.add_css_class("error")
            else:
                self._status.remove_css_class("error")
                if not self._status.get_text().startswith(_("Arquivo já existe")):
                    self._status.set_text("")

        if fmt == "RAR" and not self._tools.rar:
            ok = False
            self._status.set_text(_("Formato RAR requer binário 'rar' instalado"))
            self._status.add_css_class("error")

        # Verifica permissão de escrita no destino
        if ok:
            dest_path = Path(dest).expanduser()
            try:
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                # Testa escrita criando arquivo temporário
                test_file = dest_path.parent / ".arkivo_write_test"
                test_file.touch()
                test_file.unlink()
            except (OSError, PermissionError):
                ok = False
                self._status.set_text(_("Sem permissão para escrever no destino"))
                self._status.add_css_class("error")

        self.set_response_enabled("create", ok)
        return ok

    def get_config(self) -> dict | None:
        """Retorna a configuração se válida, senão None."""
        if not self._validate():
            return None

        dest = Path(self._dest_row.get_text().strip()).expanduser()
        fmt = _selected_format(self._fmt_row)
        level = int(self._level_row.get_value())
        pwd = self._pwd_row.get_text() or None

        fmt_map = {
            "RAR": "rar",
            "ZIP": "zip",
            "7z": "7z",
            "tar.gz": "tar.gz",
            "tar.bz2": "tar.bz2",
            "tar.xz": "tar.xz",
        }
        backend_fmt = fmt_map.get(fmt, "rar")

        return {
            "dest": dest,
            "sources": self._sources,
            "fmt": backend_fmt,
            "level": level,
            "password": pwd,
            "options": self._options(),
        }

    def do_response(self, response: str) -> None:
        # A criação real é feita pela janela via task queue
        pass
