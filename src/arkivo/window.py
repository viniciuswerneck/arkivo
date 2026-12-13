"""Janela principal do Arkivo — layout inspirado no WinRAR."""

from __future__ import annotations

import fnmatch
import logging
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")
gi.require_version("Adw", "1")
gi.require_version("Notify", "0.7")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Notify, Pango  # noqa: E402

from . import __version__, backend, items, prefs  # noqa: E402
from .archive_info_dialog import ArchiveInfoDialog  # noqa: E402
from .comment_dialog import CommentDialog  # noqa: E402
from .create_dialog import CreateArchiveDialog  # noqa: E402
from .extract_dialog import ExtractDialog  # noqa: E402
from .i18n import _  # noqa: E402
from .preferences_dialog import PreferencesDialog  # noqa: E402
from .prefs import DEFAULTS  # noqa: E402
from .properties_dialog import PropertiesDialog  # noqa: E402
from .repair_dialog import RepairArchiveDialog  # noqa: E402
from .sfx_dialog import CreateSFXDialog  # noqa: E402
from .task_queue import Task, TaskQueue  # noqa: E402
from .viewer import OpenedItem, ViewSession  # noqa: E402

log = logging.getLogger(__name__)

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


def _launch_default_app(path: Path) -> None:
    """Abre ``path`` no aplicativo padrão (via GIO, sem ``subprocess``)."""
    Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(str(path)).get_uri(), None)


@dataclass
class _NestedLevel:
    """Arquivo externo guardado ao abrir um arquivo que está dentro dele."""

    archive: Path
    entries: list[backend.Entry]
    folder: str
    member: str
    display: str


class _ExtractOnDrop(Gdk.ContentProvider):
    """Conteúdo de um arraste da lista (F16-6): uma lista de arquivos que só é
    extraída quando o destino (Nautilus, área de trabalho…) pede os dados.

    Assim, começar a arrastar não trava nada nem extrai à toa: a extração
    roda numa thread no momento em que o usuário solta. O resultado fica em
    cache, para um segundo pedido do mesmo arraste não extrair de novo.
    """

    __gtype_name__ = "ArkivoExtractOnDrop"
    MIME = "text/uri-list"

    def __init__(
        self,
        stage: Callable[[], list[Path]],
        on_start: Callable[[], None] | None = None,
        on_done: Callable[[str | None], None] | None = None,
    ) -> None:
        super().__init__()
        self._stage = stage
        self._on_start = on_start
        self._on_done = on_done
        self._paths: list[Path] | None = None
        self._lock = threading.Lock()

    def do_ref_formats(self) -> Gdk.ContentFormats:
        builder = Gdk.ContentFormatsBuilder()
        builder.add_mime_type(self.MIME)
        return builder.to_formats()

    def _staged_paths(self) -> list[Path]:
        with self._lock:
            if self._paths is None:
                self._paths = self._stage()
            return self._paths

    def do_write_mime_type_async(
        self, mime_type, stream, _priority, cancellable, callback, data=None
    ) -> None:
        task = Gio.Task.new(self, cancellable, callback, data)
        if mime_type != self.MIME:
            task.return_error(
                GLib.Error.new_literal(
                    Gio.io_error_quark(),
                    f"Formato não suportado: {mime_type}",
                    int(Gio.IOErrorEnum.NOT_SUPPORTED),
                )
            )
            return
        if self._on_start is not None and self._paths is None:
            self._on_start()

        def finish(paths: list[Path] | None, error: str | None) -> bool:
            if paths is None:
                task.return_error(
                    GLib.Error.new_literal(
                        Gio.io_error_quark(), error or "", int(Gio.IOErrorEnum.FAILED)
                    )
                )
            else:
                uris = "".join(Gio.File.new_for_path(str(p)).get_uri() + "\r\n" for p in paths)
                try:
                    stream.write_all(uris.encode("utf-8"), cancellable)
                except GLib.Error as exc:
                    task.return_error(exc)
                    error = exc.message
                else:
                    task.return_boolean(True)
            if self._on_done is not None:
                self._on_done(error)
            return False

        def worker() -> None:
            try:
                paths = self._staged_paths()
            except Exception as exc:  # erro de extração chega ao usuário
                log.warning("Falha ao extrair itens arrastados: %s", exc)
                GLib.idle_add(finish, None, str(exc) or repr(exc))
            else:
                GLib.idle_add(finish, paths, None)

        threading.Thread(target=worker, daemon=True).start()

    def do_write_mime_type_finish(self, result: Gio.AsyncResult) -> bool:
        return result.propagate_boolean()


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


CSS = b"""
.toolbar-button { padding: 5px 10px; border-radius: 6px; }
.toolbar-button label { font-size: 11px; }
.toolbar-bar { padding: 3px 6px; }
.toolbar-bar separator { margin: 4px 2px; }
.statusbar { padding: 4px 10px; }
.address-entry { min-height: 30px; }
.data-table row { padding-top: 1px; padding-bottom: 1px; }
.task-pending { background-color: alpha(@theme_bg_color, 0.5); }
.task-running { background-color: alpha(@accent_bg_color, 0.1); }
.task-done { background-color: alpha(@success_color, 0.1); }
.task-error { background-color: alpha(@error_color, 0.1); }
.task-cancelled { background-color: alpha(@theme_bg_color, 0.3); }
"""

# Ações que só existem a partir de fases futuras ficam registradas e desabilitadas,
# para que menus e toolbar mostrem o item (cinza) em vez de sumir.
FUTURE_ACTIONS = {
    "wizard": _("Assistente"),
    "compare": _("Comparar arquivos"),
    "favorites": _("Favoritos"),
}


# Rótulos dos formatos no "Converter" (Alt+Q).
_FORMAT_LABELS = {
    "rar": "RAR",
    "zip": "ZIP",
    "7z": "7z",
    "tar.gz": "tar.gz",
    "tar.bz2": "tar.bz2",
    "tar.xz": "tar.xz",
}


class ArkivoWindow(Adw.ApplicationWindow):
    __gtype_name__ = "ArkivoWindow"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_default_icon_name("io.github.arkivo")
        self._prefs = prefs.load()
        self._large_icons = self._prefs.get("large_icons", True)
        # Set reasonable default size with maximum constraints
        width = self._prefs.get("window_width", 1000)
        height = self._prefs.get("window_height", 660)
        # Apply maximum size constraints for compatibility with various screen sizes
        max_width = min(width, 1200)
        max_height = min(height, 800)
        self.set_default_size(max(600, max_width // 2), max(400, max_height // 2))
        # Remove set_window_position - Gtk 4 handles positioning differently
        self._archive: Path | None = None
        # Itens "Extrair para “nome/”" dos menus, atualizados a cada arquivo.
        self._folder_items: list[tuple[Gio.Menu, int]] = []
        self._folder_label = ""
        # Cópias abertas com "Ver" (F16-4).
        self._views = ViewSession()
        # Arquivos externos, do mais de fora para o mais de dentro (F16-5), e o
        # caminho exibido do arquivo atual ("externo.zip › sub/interno.zip").
        self._nested: list[_NestedLevel] = []
        self._display = ""
        self._asking_views = False
        self._closing_confirmed = False
        self._entries: list[backend.Entry] = []
        # Senhas digitadas nesta sessão, por arquivo (o externo e um aninhado
        # podem ter senhas diferentes). Nunca vão para disco.
        self._passwords: dict[Path, str] = {}
        # Abertura em andamento (F11-5): a listagem roda numa thread; um
        # resultado cujo marcador não é mais este foi superado e é descartado.
        self._loading: object | None = None
        self._archive_root: list[backend.Entry] = []  # all entries from archive
        self._current_archive_path: str = ""  # current folder within archive
        self._busy = False
        self._tools = backend.detect_tools()
        # Modo navegador (F16-12): sem arquivo aberto, a lista mostra esta
        # pasta do disco, como no WinRAR. A listagem roda numa thread; um
        # resultado cujo marcador não é mais este é descartado.
        self._browse_dir = Path.home()
        self._show_hidden = bool(self._prefs.get("show_hidden", False))
        self._browse_token: object | None = None
        self._browse_listed = False

        # Initialize notifications
        Notify.init("Arkivo")

        # Task queue
        self._task_queue = TaskQueue()
        self._task_store = Gio.ListStore(item_type=Task)
        self._task_queue.on("task_added", self._on_task_added)
        self._task_queue.on("task_changed", self._on_task_changed)
        self._task_queue.on("queue_finished", self._on_queue_finished)

        self._build_actions()
        self._build_ui()
        self._install_accels()
        self._refresh_state()
        self._browse(self._browse_dir)
        self.connect("close-request", self._on_close_request)
        # Ao voltar para a janela (ex.: depois de salvar no editor), oferece
        # gravar as edições no arquivo, como o WinRAR.
        self.connect("notify::is-active", self._on_active_changed)
        # Ao destruir a janela (o sinal "destroy" não chega ao Python no GTK4,
        # mas "unrealize" sim; esconder a janela não o dispara).
        self.connect("unrealize", lambda *_a: self._views.cleanup())

    # ------------------------------------------------------------- ações
    def _build_actions(self) -> None:
        self._add_action("open", self._choose_archive)
        self._add_action("new", self._new_archive)
        self._add_action("add", self._add_items)
        self._add_action("extract", self._choose_destination)
        self._add_action("extract-here", self._extract_here)
        self._add_action("extract-to-folder", self._extract_to_folder)
        self._add_action("test", self._test_archive)
        self._add_action("repair", self._repair_archive)
        self._add_action("comment", self._show_comment)
        self._add_action("delete", self._delete_selected)
        self._add_action("rename", self._rename_selected)
        self._add_action("sfx", self._create_sfx)
        self._add_action("close", self._close_archive)
        # Sair fecha a janela (único ponto que pergunta sobre edições em itens
        # vistos); com a última janela fechada, o app encerra sozinho.
        self._add_action("quit", self.close)
        self._add_action("select-all", self._select_all)
        self._add_action("refresh", self._reload)
        self._add_action("shortcuts", self._show_shortcuts)
        self._add_action("about", self._show_about)
        self._add_action("toggle-icons", self._toggle_icons)
        self._add_action("prefs", self._show_preferences)
        # Recebe o id da coluna ("win.show-column::crc"); sem o tipo do
        # parâmetro, o GTK desativava os itens "Coluna: …" do menu.
        show_column = Gio.SimpleAction.new("show-column", GLib.VariantType.new("s"))
        show_column.connect("activate", self._on_show_column)
        self.add_action(show_column)
        self._add_action("find", self._show_find)
        self._add_action("view", self._view_selected)
        self._add_action("info", self._show_info)
        self._add_action("archive-info", self._show_archive_info)
        self._add_action("protect", self._protect_archive)
        self._add_action("lock", self._lock_archive)
        self._add_action("convert", self._convert_archive)

        for name in FUTURE_ACTIONS:
            # Nunca substituir uma ação real por um placeholder desabilitado.
            if self.lookup_action(name) is None:
                self._add_action(name, None)

    def _add_action(self, name: str, callback) -> None:
        action = Gio.SimpleAction.new(name, None)
        if callback is None:
            action.set_enabled(False)
        else:
            action.connect("activate", lambda *_args: callback())
        self.add_action(action)

    def _install_accels(self) -> None:
        app = self.get_application()
        if app is None:
            return
        accels = {
            "win.open": ["<Control>o"],
            "win.new": ["<Control>n"],
            "win.close": ["<Control>w"],
            "win.quit": ["<Control>q"],
            "win.extract": ["<Alt>e", "<Control>e"],
            "win.add": ["<Alt>a"],
            "win.test": ["<Alt>t"],
            "win.view": ["<Alt>v"],
            "win.delete": ["Delete"],
            "win.rename": ["F2"],
            "win.archive-info": ["<Alt>i"],
            "win.find": ["<Control>f", "<Alt>f"],
            "win.prefs": ["<Control>comma"],
            "win.protect": ["<Alt>p"],
            "win.lock": ["<Alt>l"],
            "win.convert": ["<Alt>q"],
            "win.wizard": ["<Alt>w"],
            "win.select-all": ["<Control>a"],
            "win.refresh": ["F5"],
            "win.shortcuts": ["F1"],
            "win.repair": ["<Alt>r"],
            "win.comment": ["<Alt>c"],
            "win.sfx": ["<Alt>s"],
        }
        for action, values in accels.items():
            app.set_accels_for_action(action, values)

    # ---------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        self._install_css()

        self._title = Adw.WindowTitle()
        header = Adw.HeaderBar()
        header.set_title_widget(self._title)

        # Main content area
        main_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        main_content.append(self._build_menubar())
        main_content.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        main_content.append(self._build_toolbar())
        main_content.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        main_content.append(self._build_addressbar())
        main_content.append(self._build_list_area())
        main_content.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        main_content.append(self._build_statusbar())

        # Task panel (initially hidden)
        self._task_panel = self._build_task_panel()
        self._task_revealer = Gtk.Revealer()
        self._task_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_UP)
        self._task_revealer.set_transition_duration(250)
        self._task_revealer.set_reveal_child(False)
        self._task_revealer.set_child(self._task_panel)

        # Combine main content + task panel
        content_with_tasks = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        content_with_tasks.append(main_content)
        content_with_tasks.append(self._task_revealer)

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(header)
        toolbar_view.set_content(content_with_tasks)

        self._toasts = Adw.ToastOverlay()
        self._toasts.set_child(toolbar_view)
        self.set_content(self._toasts)

        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("accept", self._on_drop_accept)
        drop.connect("drop", self._on_drop)
        self.add_controller(drop)

    def _install_css(self) -> None:
        display = Gdk.Display.get_default()
        if display is None:
            return
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS.decode("utf-8"))
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    # -------------------------------------------------------------- menu
    def _build_menubar(self) -> Gtk.Widget:
        menu = Gio.Menu()
        self._menu_model = menu

        file_menu = Gio.Menu()
        file_menu.append(_("Abrir…"), "win.open")
        file_menu.append(_("Novo arquivo…"), "win.new")
        file_menu.append(_("Fechar arquivo"), "win.close")
        file_menu.append(_("Sair"), "win.quit")
        menu.append_submenu(_("Arquivo"), file_menu)

        commands = Gio.Menu()
        commands.append(_("Adicionar…"), "win.add")
        commands.append(_("Extrair para…"), "win.extract")
        self._track_folder_item(commands)
        commands.append(_("Testar"), "win.test")
        commands.append(_("Reparar"), "win.repair")
        commands.append(_("Proteger…"), "win.protect")
        commands.append(_("Bloquear…"), "win.lock")
        commands.append(_("Ver"), "win.view")
        commands.append(_("Excluir"), "win.delete")
        commands.append(_("Renomear…"), "win.rename")
        commands.append(_("Localizar…"), "win.find")
        commands.append(_("Assistente"), "win.wizard")
        menu.append_submenu(_("Comandos"), commands)

        tools = Gio.Menu()
        tools.append(_("Comentário…"), "win.comment")
        tools.append(_("Gerar SFX…"), "win.sfx")
        tools.append(_("Informações do arquivo"), "win.archive-info")
        tools.append(_("Converter arquivo…"), "win.convert")
        tools.append(_("Comparar arquivos"), "win.compare")
        menu.append_submenu(_("Ferramentas"), tools)

        favorites = Gio.Menu()
        favorites.append(_("Adicionar aos favoritos"), "win.favorites")
        menu.append_submenu(_("Favoritos"), favorites)

        options = Gio.Menu()
        options.append(_("Ícones grandes"), "win.toggle-icons")
        options.append(_("Coluna: Tamanho"), "win.show-column::size")
        options.append(_("Coluna: Compactado"), "win.show-column::packed")
        options.append(_("Coluna: Modificado"), "win.show-column::modified")
        options.append(_("Coluna: CRC32"), "win.show-column::crc")
        options.append(_("Coluna: Método"), "win.show-column::method")
        options.append(_("Preferências"), "win.prefs")
        menu.append_submenu(_("Opções"), options)

        help_menu = Gio.Menu()
        help_menu.append(_("Atalhos de teclado"), "win.shortcuts")
        help_menu.append(_("Sobre o Arkivo"), "win.about")
        menu.append_submenu(_("Ajuda"), help_menu)

        bar = Gtk.PopoverMenuBar.new_from_model(menu)
        bar.add_css_class("menubar")
        return bar

    # ----------------------------------------------------------- toolbar
    def _build_toolbar(self) -> Gtk.Widget:
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        bar.add_css_class("toolbar-bar")

        buttons = (
            ("list-add-symbolic", _("Adicionar"), "win.add", _("Adicionar ao arquivo (Alt+A)")),
            (
                "folder-download-symbolic",
                _("Extrair para"),
                "win.extract",
                _("Extrair para… (Alt+E)"),
            ),
            ("checkbox-checked-symbolic", _("Testar"), "win.test", _("Testar integridade (Alt+T)")),
            (
                "system-software-update-symbolic",
                _("Reparar"),
                "win.repair",
                _("Reparar arquivo (Alt+R)"),
            ),
            ("document-open-symbolic", _("Ver"), "win.view", _("Ver item (Alt+V)")),
            ("user-trash-symbolic", _("Excluir"), "win.delete", _("Excluir do arquivo (Del)")),
            ("edit-find-symbolic", _("Localizar"), "win.find", _("Localizar (Ctrl+F)")),
            ("starred-symbolic", _("Assistente"), "win.wizard", _("Assistente (Alt+W)")),
            (
                "dialog-information-symbolic",
                _("Informações"),
                "win.archive-info",
                _("Informações do arquivo (Alt+I)"),
            ),
            ("application-x-executable-symbolic", _("SFX"), "win.sfx", _("Criar SFX (Alt+S)")),
        )
        self._toolbar_buttons = []
        for index, (icon, label, action, tooltip) in enumerate(buttons):
            if index in (1, 3, 7):
                bar.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
            self._toolbar_buttons.append(self._tool_button(icon, label, action, tooltip))
            bar.append(self._toolbar_buttons[-1])
        self._apply_toolbar_icon_size()
        return bar

    def _tool_button(self, icon: str, label: str, action: str, tooltip: str) -> Gtk.Button:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        image = Gtk.Image.new_from_icon_name(icon)
        image.set_pixel_size(22)
        text = Gtk.Label(label=label)
        text.add_css_class("caption")
        box.append(image)
        box.append(text)

        button = Gtk.Button()
        button.set_child(box)
        button.set_action_name(action)
        button.set_tooltip_text(tooltip)
        button.add_css_class("flat")
        button.add_css_class("toolbar-button")
        self._set_accessible(button, label, tooltip)
        return button

    def _set_accessible(
        self, widget: Gtk.Widget, label: str, description: str | None = None
    ) -> None:
        """Define nome e descrição acessíveis (leitores de tela)."""
        widget.update_property([Gtk.AccessibleProperty.LABEL], [label])
        if description:
            widget.update_property([Gtk.AccessibleProperty.DESCRIPTION], [description])

    def _apply_toolbar_icon_size(self) -> None:
        size = 28 if self._large_icons else 18
        for btn in getattr(self, "_toolbar_buttons", []):
            child = btn.get_child()
            if child is not None:
                image = child.get_first_child()
                if image is not None:
                    image.set_pixel_size(size)

    # --------------------------------------------------------- endereço
    def _build_addressbar(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        box.set_margin_top(4)
        box.set_margin_bottom(4)
        box.set_margin_start(10)
        box.set_margin_end(10)

        icon = Gtk.Image.new_from_icon_name("package-x-generic-symbolic")
        box.append(icon)

        self._address = Gtk.Entry()
        self._address.set_editable(False)
        self._address.set_can_focus(False)
        self._address.set_hexpand(True)
        self._address.set_text(_("Nenhum arquivo aberto"))
        self._address.add_css_class("address-entry")
        self._address.set_tooltip_text(_("Caminho do arquivo aberto"))
        self._set_accessible(self._address, _("Caminho do arquivo aberto"))
        box.append(self._address)

        # Search entry
        self._search_entry = Gtk.SearchEntry()
        self._search_entry.set_placeholder_text(_("Buscar (Ctrl+F)"))
        self._search_entry.set_hexpand(False)
        self._search_entry.set_max_width_chars(30)
        self._search_entry.set_focusable(True)
        self._search_entry.connect("search-changed", self._on_search_changed)
        self._search_entry.set_visible(False)  # hidden by default
        self._set_accessible(
            self._search_entry,
            _("Buscar no arquivo compactado"),
            _("Filtra os itens pelo nome. Esc limpa e fecha a busca."),
        )
        box.append(self._search_entry)

        refresh = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        refresh.set_action_name("win.refresh")
        refresh.set_tooltip_text(_("Atualizar (F5)"))
        refresh.add_css_class("flat")
        self._set_accessible(refresh, _("Atualizar"), _("Recarrega o arquivo aberto (F5)"))
        box.append(refresh)

        # Up button for archive navigation
        self._up_button = Gtk.Button.new_from_icon_name("go-up-symbolic")
        self._up_button.set_tooltip_text(_("Subir um nível (Backspace)"))
        self._up_button.add_css_class("flat")
        self._up_button.set_visible(False)
        self._up_button.connect("clicked", lambda *_: self._go_up_directory())
        self._set_accessible(
            self._up_button,
            _("Subir um nível"),
            _("Volta para a pasta anterior dentro do arquivo (Backspace)"),
        )
        box.append(self._up_button)

        return box

    # ------------------------------------------------------------- lista
    def _build_list_area(self) -> Gtk.Widget:
        self._store = Gio.ListStore(item_type=items.EntryItem)

        self._view = Gtk.ColumnView()
        self._view.set_show_row_separators(False)
        self._view.set_show_column_separators(True)
        self._view.set_hexpand(True)
        self._view.set_vexpand(True)
        self._view.set_focusable(True)
        self._view.set_can_focus(True)
        self._set_accessible(
            self._view,
            _("Conteúdo do arquivo compactado"),
            _(
                "Use as setas para navegar, Enter para abrir, Backspace para subir "
                "de pasta e Ctrl+A para selecionar tudo."
            ),
        )
        self._column_keys: dict[Gtk.ColumnViewColumn, str] = {}

        self._name_column = self._add_column(
            _("Nome"), self._name_factory(), items.compare_names, expand=True, key="name"
        )
        self._add_column(
            _("Tamanho"),
            self._text_factory("size_text", numeric=True),
            items.compare_sizes,
            width=100,
            key="size",
        )
        self._add_column(
            _("Compactado"),
            self._text_factory("packed_text", numeric=True),
            items.compare_packed,
            width=100,
            key="packed",
        )
        self._add_column(
            _("Modificado"),
            self._text_factory("mtime"),
            items.compare_mtime,
            width=140,
            key="modified",
        )
        self._add_column(
            _("CRC32"), self._text_factory("crc"), items.compare_crc, width=95, key="crc"
        )
        self._add_column(
            _("Método"),
            self._text_factory("method"),
            items.compare_method,
            width=90,
            visible=False,
            key="method",
        )

        # A ColumnView não ordena o modelo sozinha: é preciso um SortListModel
        # usando o sorter da própria view (que agrega os sorters das colunas).
        self._sorted = Gtk.SortListModel(model=self._store, sorter=self._view.get_sorter())

        # Filter model for search and folder navigation
        self._filter = Gtk.FilterListModel(model=self._sorted, filter=None)
        self._selection = Gtk.MultiSelection(model=self._filter)
        self._selection.connect("selection-changed", self._on_selection_changed)
        self._view.set_model(self._selection)

        self._view.sort_by_column(self._name_column, Gtk.SortType.ASCENDING)
        self._apply_column_visibility()
        self._install_context_menu()

        # Arrastar itens para fora (F16-6): o gerenciador de arquivos recebe
        # os itens extraídos, como ao arrastar do WinRAR para o Explorer.
        self._dragging = False
        drag = Gtk.DragSource(actions=Gdk.DragAction.COPY)
        drag.connect("prepare", self._on_drag_prepare)
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-end", self._on_drag_end)
        self._view.add_controller(drag)

        # Row activation (double-click / Enter)
        self._view.connect("activate", self._on_row_activated)

        # Key controller for Backspace (go up in archive)
        key_controller = Gtk.EventControllerKey.new()
        key_controller.connect("key-pressed", self._on_key_pressed)
        self._view.add_controller(key_controller)

        scroller = Gtk.ScrolledWindow()
        scroller.set_child(self._view)
        scroller.set_vexpand(True)
        scroller.set_has_frame(True)

        self._empty = Adw.StatusPage()
        self._empty.set_icon_name("package-x-generic-symbolic")
        self._empty.set_title(_("Nenhum arquivo aberto"))
        self._empty.set_description(
            _("Arraste um arquivo compactado para esta janela ou use Arquivo → Abrir…")
        )
        self._set_accessible(self._empty, _("Nenhum arquivo aberto"))

        self._stack = Gtk.Stack()
        self._stack.set_vexpand(True)
        self._stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._stack.add_named(scroller, "list")
        self._stack.add_named(self._empty, "empty")
        return self._stack

    def _add_column(
        self,
        title: str,
        factory: Gtk.ListItemFactory,
        compare,
        *,
        width: int | None = None,
        expand: bool = False,
        visible: bool = True,
        key: str | None = None,
    ) -> Gtk.ColumnViewColumn:
        column = Gtk.ColumnViewColumn.new(title, factory)
        column.set_resizable(True)
        column.set_expand(expand)
        if width is not None:
            column.set_fixed_width(width)
        column.set_sorter(Gtk.CustomSorter.new(lambda a, b, _data: compare(a, b)))
        self._view.append_column(column)
        # A chave estável (não traduzida) é usada em preferências e ações.
        self._column_keys[column] = key or title
        if not visible:
            column.set_visible(False)
        return column

    def _name_factory(self) -> Gtk.ListItemFactory:
        factory = Gtk.SignalListItemFactory()

        def setup(_factory, list_item: Gtk.ListItem) -> None:
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            image = Gtk.Image()
            image.set_pixel_size(16)
            label = Gtk.Label(xalign=0.0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            box.append(image)
            box.append(label)
            list_item.set_child(box)
            self._attach_context_gesture(box, list_item)

        def bind(_factory, list_item: Gtk.ListItem) -> None:
            item: items.EntryItem = list_item.get_item()
            box = list_item.get_child()
            image = box.get_first_child()
            label = image.get_next_sibling()
            image.set_from_icon_name(item.icon_name)
            label.set_text(item.name)

        factory.connect("setup", setup)
        factory.connect("bind", bind)
        return factory

    def _text_factory(self, prop: str, *, numeric: bool = False) -> Gtk.ListItemFactory:
        factory = Gtk.SignalListItemFactory()

        def setup(_factory, list_item: Gtk.ListItem) -> None:
            label = Gtk.Label(xalign=1.0 if numeric else 0.0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            if numeric:
                label.add_css_class("numeric")
            list_item.set_child(label)
            self._attach_context_gesture(label, list_item)

        def bind(_factory, list_item: Gtk.ListItem) -> None:
            item: items.EntryItem = list_item.get_item()
            label = list_item.get_child()
            label.set_text(str(getattr(item, prop) or ""))

        factory.connect("setup", setup)
        factory.connect("bind", bind)
        return factory

    def _apply_column_visibility(self) -> None:
        visible_map = self._prefs.get("visible_columns", DEFAULTS["visible_columns"])
        for i in range(self._view.get_columns().get_n_items()):
            column = self._view.get_columns().get_item(i)
            key = self._column_keys.get(column, column.get_title())
            column.set_visible(visible_map.get(key, True))

    def _install_context_menu(self) -> None:
        menu = Gio.Menu()
        self._context_model = menu
        menu.append(_("Extrair para…"), "win.extract")
        menu.append(_("Extrair aqui"), "win.extract-here")
        self._track_folder_item(menu)
        menu.append(_("Ver"), "win.view")
        menu.append(_("Abrir com…"), "win.view")
        menu.append(_("Testar"), "win.test")
        menu.append(_("Reparar"), "win.repair")
        menu.append(_("Excluir"), "win.delete")
        menu.append(_("Renomear…"), "win.rename")
        menu.append(_("Comentário…"), "win.comment")
        menu.append(_("Propriedades"), "win.info")
        menu.append(_("Selecionar tudo"), "win.select-all")
        menu.append(_("Atualizar"), "win.refresh")

        self._context = Gtk.PopoverMenu.new_from_model(menu)
        self._context.set_has_arrow(False)
        self._context.set_parent(self._view)

        gesture = Gtk.GestureClick.new()
        gesture.set_button(Gdk.BUTTON_SECONDARY)
        gesture.connect("pressed", self._on_right_click)
        self._view.add_controller(gesture)

    def _attach_context_gesture(self, widget: Gtk.Widget, list_item: Gtk.ListItem) -> None:
        gesture = Gtk.GestureClick.new()
        gesture.set_button(Gdk.BUTTON_SECONDARY)
        gesture.connect("pressed", self._on_cell_right_click, list_item)
        widget.add_controller(gesture)

    def _on_cell_right_click(
        self, gesture: Gtk.GestureClick, _n_press: int, x: float, y: float, list_item: Gtk.ListItem
    ) -> None:
        position = list_item.get_position()
        if position != Gtk.INVALID_LIST_POSITION and not self._selection.is_selected(position):
            self._selection.unselect_all()
            self._selection.select_item(position, True)
        widget = gesture.get_widget()
        result = widget.translate_coordinates(self._view, x, y)
        if len(result) == 2:
            vx, vy = result
            ok = True
        else:
            ok, vx, vy = result
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        self._popup_context(vx if ok else x, vy if ok else y)

    def _on_right_click(
        self, _gesture: Gtk.GestureClick, _n_press: int, x: float, y: float
    ) -> None:
        self._popup_context(x, y)

    def _popup_context(self, x: float, y: float) -> None:
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        self._context.set_pointing_to(rect)
        self._context.popup()

    # -------------------------------------------------------- barra status
    def _build_statusbar(self) -> Gtk.Widget:
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        bar.add_css_class("statusbar")

        self._status_items = Gtk.Label(label=_("Nenhum arquivo aberto"))
        self._status_items.set_xalign(0.0)
        bar.append(self._status_items)

        self._status_selection = Gtk.Label(label="")
        self._status_selection.set_xalign(0.0)
        self._status_selection.add_css_class("dim-label")
        bar.append(self._status_selection)

        self._status_message = Gtk.Label(label="")
        self._status_message.set_xalign(1.0)
        self._status_message.set_hexpand(True)
        self._status_message.set_ellipsize(Pango.EllipsizeMode.END)
        self._status_message.add_css_class("dim-label")
        bar.append(self._status_message)

        self._progress = Gtk.ProgressBar()
        self._progress.set_size_request(150, -1)
        self._progress.set_valign(Gtk.Align.CENTER)
        self._progress.set_visible(False)
        self._set_accessible(self._progress, _("Progresso da tarefa atual"))
        bar.append(self._progress)
        return bar

    # -------------------------------------------------------- painel tarefas
    def _build_task_panel(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.add_css_class("task-panel")
        box.set_margin_top(6)
        box.set_margin_bottom(6)
        box.set_margin_start(12)
        box.set_margin_end(12)

        # Header with title and clear button
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        title = Gtk.Label(label=_("Fila de tarefas"), xalign=0.0)
        title.add_css_class("heading")
        header.append(title)

        clear_btn = Gtk.Button(label=_("Limpar concluídas"))
        clear_btn.add_css_class("flat")
        clear_btn.connect("clicked", lambda *_: self._clear_finished_tasks())
        header.append(clear_btn)

        cancel_all_btn = Gtk.Button(label=_("Cancelar todas"))
        cancel_all_btn.add_css_class("flat")
        cancel_all_btn.add_css_class("destructive-action")
        cancel_all_btn.connect("clicked", lambda *_: self._cancel_all_tasks())
        header.append(cancel_all_btn)

        box.append(header)

        # Task list
        self._task_list = Gtk.ListBox()
        self._task_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._task_list.bind_model(
            self._task_store,
            lambda task: self._make_task_row(task),
        )
        self._set_accessible(
            self._task_list,
            _("Fila de tarefas"),
            _("Tarefas de extração, criação, teste e manutenção em andamento."),
        )
        scroller = Gtk.ScrolledWindow()
        scroller.set_child(self._task_list)
        scroller.set_vexpand(True)
        scroller.set_size_request(-1, 200)
        box.append(scroller)

        return box

    def _make_task_row(self, task: Task) -> Gtk.Widget:
        row = Adw.ActionRow()
        row.set_title(f"{task.type.capitalize()}: {task.source or task.destination}")
        row.set_subtitle(task.message)

        # Progress bar
        progress = Gtk.ProgressBar()
        progress.set_fraction(task.progress)
        progress.set_show_text(True)
        progress.set_hexpand(True)
        self._set_accessible(progress, _("Progresso da tarefa"))
        row.add_suffix(progress)

        # Bind properties
        def on_notify(_obj, _pspec):
            row.set_subtitle(task.message)
            progress.set_fraction(task.progress)
            # Change style based on status
            row.remove_css_class("task-pending")
            row.remove_css_class("task-running")
            row.remove_css_class("task-done")
            row.remove_css_class("task-error")
            row.remove_css_class("task-cancelled")
            row.add_css_class(f"task-{task.status}")

        task.connect("notify::message", on_notify)
        task.connect("notify::progress", on_notify)
        task.connect("notify::status", on_notify)
        on_notify(None, None)

        # Cancel button for running/pending tasks
        if task.status in ("pending", "running"):
            cancel_btn = Gtk.Button.new_from_icon_name("process-stop-symbolic")
            cancel_btn.set_tooltip_text(_("Cancelar esta tarefa"))
            cancel_btn.add_css_class("flat")
            self._set_accessible(cancel_btn, _("Cancelar esta tarefa"))
            cancel_btn.connect("clicked", lambda *_: self._task_queue.cancel_task(task.id))
            row.add_suffix(cancel_btn)

        return row

    # ------------------------------------------------------------ estado
    def _refresh_state(self) -> None:
        archive = self._archive
        has_archive = archive is not None
        # Check if any task is running
        tasks = self._task_queue.get_tasks()
        has_active_task = any(t.status == "running" for t in tasks)
        can_work = has_archive and not has_active_task
        is_rar = archive is not None and backend.is_rar(archive)
        browsing = not has_archive
        selection = self._selection.get_selection()
        has_selection = has_archive and selection is not None and selection.get_size() > 0
        has_single_selection = has_archive and selection is not None and selection.get_size() == 1

        enabled = {
            "open": not has_active_task,
            "extract": can_work and self._tools.can_extract,
            "extract-here": can_work and self._tools.can_extract,
            "extract-to-folder": can_work and self._tools.can_extract,
            "test": can_work and self._tools.can_extract,
            "repair": can_work and is_rar and self._tools.rar is not None,
            "comment": can_work and is_rar and bool(self._tools.rar or self._tools.unrar),
            "delete": can_work
            and has_selection
            and archive is not None
            and not self._nested
            and backend.can_remove_from(archive, self._tools),
            "sfx": not has_active_task and self._tools.rar is not None,
            "close": can_work,
            "refresh": can_work or (browsing and not has_active_task),
            "select-all": can_work or browsing,
            "info": can_work and has_single_selection,
            "archive-info": has_archive and self._loading is None,
            "protect": can_work and is_rar and not self._nested and self._tools.rar is not None,
            "lock": can_work and is_rar and not self._nested and self._tools.rar is not None,
            "convert": can_work
            and not self._nested
            and bool(self._tools.can_extract)
            and bool(self._convert_formats()),
            "rename": can_work
            and has_single_selection
            and archive is not None
            and not self._nested
            and backend.can_remove_from(archive, self._tools),
            # Sem arquivo aberto, "Adicionar" cria um novo; com arquivo aberto,
            # adiciona a ele (se o formato e as ferramentas permitirem).
            "add": not has_active_task
            and (archive is None or backend.can_add_to(archive, self._tools)),
            "find": True,
            "view": can_work and has_single_selection,
            # Preferências de exibição valem com ou sem arquivo aberto.
            "toggle-icons": True,
            "show-column": True,
            "prefs": True,
            "quit": True,
            "about": True,
            "shortcuts": True,
        }
        for name in FUTURE_ACTIONS:
            enabled.setdefault(name, False)
        for name, value in enabled.items():
            action = self.lookup_action(name)
            if action is not None:
                action.set_enabled(bool(value))

        self._update_folder_items()
        self._stack.set_visible_child_name(
            "list" if has_archive or self._browse_listed else "empty"
        )
        if archive is not None:
            total = sum(e.size for e in self._entries if not e.is_dir)
            files = sum(1 for e in self._entries if not e.is_dir)
            packed = sum(e.packed_size or 0 for e in self._entries if not e.is_dir)
            self._title.set_title(archive.name)
            self._title.set_subtitle(
                f"{files} {_('arquivo') if files == 1 else _('arquivos')} · {backend.format_size(total)}"
            )
            self._address.set_text(self._display or str(archive))
            self._status_items.set_text(
                f"{len(self._entries)} {_('item') if len(self._entries) == 1 else _('itens')}, "
                f"{backend.format_size(total)}"
            )
            if total and packed:
                self._status_message.set_text(
                    _("Taxa: {percent:.0%}").format(percent=packed / total)
                )
            else:
                self._status_message.set_text("")
            self._update_selection_label()
        else:
            self._title.set_title("Arkivo")
            if self._browse_listed:
                count = self._filter.get_n_items()
                self._title.set_subtitle(str(self._browse_dir))
                self._address.set_text(str(self._browse_dir))
                self._status_items.set_text(f"{count} {_('item') if count == 1 else _('itens')}")
                self._update_selection_label()
            else:
                self._title.set_subtitle(_("Nenhum arquivo aberto"))
                self._address.set_text(_("Nenhum arquivo aberto"))
                self._status_items.set_text(_("Nenhum arquivo aberto"))
                self._status_selection.set_text("")

    def _update_selection_label(self) -> None:
        selection = self._selection.get_selection()
        count = selection.get_size() if selection is not None else 0
        if not count:
            self._status_selection.set_text("")
            return

        total = 0
        # As posições da seleção são as da lista filtrada (pasta/busca).
        for index in range(self._selection.get_n_items()):
            if not selection.contains(index):
                continue
            item = self._selection.get_item(index)
            if item is not None and not item.is_dir:
                total += item.size
        self._status_selection.set_text(
            _("{count} selecionado(s), {size}").format(count=count, size=backend.format_size(total))
        )

    def _on_selection_changed(self, *_args) -> None:
        # Ver, Excluir e Propriedades dependem da seleção.
        self._refresh_state()

    # ---------------------------------------------------------- task queue callbacks
    def _on_task_added(self, task: Task) -> None:
        self._task_store.append(task)
        self._show_task_panel()

    def _on_task_changed(self, task: Task) -> None:
        # Update task panel visibility based on queue state
        has_active = any(t.status in ("pending", "running") for t in self._task_queue.get_tasks())
        if has_active:
            self._show_task_panel()
        else:
            # Auto-hide after all tasks done (with delay)
            GLib.timeout_add_seconds(5, self._maybe_hide_task_panel)
            # Hide progress bar when no active tasks
            self._progress.set_visible(False)

        # Notify when task completes (if window not focused)
        if task.status in ("done", "error") and not self.get_focus():
            if task.status == "done":
                self._notify(
                    "Arkivo",
                    f"{task.type.capitalize()} concluído: {task.source or task.destination}",
                )
            else:
                self._notify("Arkivo", f"Erro em {task.type}: {task.error_message}")

    def _on_queue_finished(self) -> None:
        self._toast("Todas as tarefas concluídas")
        # Notify if window doesn't have focus
        if not self.get_focus():
            self._notify("Arkivo", _("Todas as tarefas concluídas"))
        self._maybe_hide_task_panel()

    def _show_task_panel(self) -> None:
        self._task_revealer.set_reveal_child(True)

    def _maybe_hide_task_panel(self) -> bool:
        has_active = any(t.status in ("pending", "running") for t in self._task_queue.get_tasks())
        if not has_active:
            self._task_revealer.set_reveal_child(False)
        return False  # don't repeat

    def _clear_finished_tasks(self) -> None:
        self._task_queue.clear_finished()
        # Rebuild store
        self._task_store.remove_all()
        for task in self._task_queue.get_tasks():
            self._task_store.append(task)

    def _cancel_all_tasks(self) -> None:
        self._task_queue.cancel_all()
        self._toast(_("Todas as tarefas canceladas"))

    def _on_task_status_change(self, task: Task, _pspec) -> None:
        """When task status changes to running, start the worker thread."""
        # Find the worker associated with this task
        # We store it as an attribute on the task
        if task.status == "running" and hasattr(task, "_worker"):
            threading.Thread(target=self._run_worker, args=(task,), daemon=True).start()

    def _run_worker(self, task: Task) -> None:
        """Executa o worker garantindo que a fila sempre seja liberada.

        A fila só avança quando ``finish_task`` é chamado; uma exceção
        inesperada no worker (fora de ``ArchiveError``) a deixaria parada.
        """
        try:
            task._worker(task)
        except Exception as exc:
            log.exception("Falha inesperada na tarefa %s", task.id)
            GLib.idle_add(self._task_queue.finish_task, task.id, str(exc) or repr(exc))

    def _safe_update_progress(self, task_id: str, fraction: float | None, message: str) -> None:
        """Safely update progress, handling None fraction."""
        if fraction is not None:
            self._task_queue.update_progress(task_id, fraction, message)
        else:
            # Just update message for pulse
            task = self._task_queue.get_task(task_id)
            if task:
                task.message = message

    # --------------------------------------------------------------- abrir
    def _choose_archive(self) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title(_("Abrir arquivo compactado"))
        dialog.set_modal(True)

        filters = Gio.ListStore.new(Gtk.FileFilter)
        archive_filter = Gtk.FileFilter()
        archive_filter.set_name(_("Arquivos compactados"))
        for pattern in ARCHIVE_PATTERNS:
            archive_filter.add_pattern(pattern)
        filters.append(archive_filter)

        all_filter = Gtk.FileFilter()
        all_filter.set_name(_("Todos os arquivos"))
        all_filter.add_pattern("*")
        filters.append(all_filter)

        dialog.set_filters(filters)
        dialog.set_default_filter(archive_filter)
        dialog.open(self, None, self._on_archive_chosen)

    def _on_archive_chosen(self, dialog: Gtk.FileDialog, result) -> None:
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return
        if file is None or file.get_path() is None:
            return
        self.load_archive(Path(file.get_path()))

    # --------------------------------------------------------------- criar
    def _new_archive(
        self, destination: str | None = None, sources: list[str] | None = None
    ) -> None:
        if self._busy:
            return
        dialog = CreateArchiveDialog(self)
        if destination or sources:
            dialog.set_initial(destination, sources)
        dialog.connect("response", self._on_create_dialog_response)
        dialog.present(self)

    def _on_create_dialog_response(self, dialog: CreateArchiveDialog, response: str) -> None:
        if response != "create":
            return

        config = dialog.get_config()
        if not config:
            return

        # Create task
        task_id = f"create-{uuid.uuid4().hex[:8]}"
        task = Task.new_create(task_id, str(config["dest"]), [str(s) for s in config["sources"]])

        # Add to queue with custom worker
        def worker(task: Task) -> None:
            cancel = threading.Event()
            task.set_cancel_event(cancel)
            try:
                backend.create_archive(
                    config["dest"],
                    config["sources"],
                    fmt=config["fmt"],
                    level=config["level"],
                    password=config["password"],
                    **config["options"],
                    on_progress=lambda fraction, message: GLib.idle_add(
                        self._safe_update_progress, task.id, fraction, message
                    ),
                    cancel=cancel,
                )
            except backend.ArchiveError as exc:
                GLib.idle_add(self._task_queue.finish_task, task.id, str(exc))
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._progress.set_visible(True)
        self._progress.set_fraction(0.0)
        self._progress.set_text("Criando…")
        self._status_message.set_text(_("Criando…"))
        self._refresh_state()

    def load_archive(
        self,
        path: Path,
        password: str | None = None,
        then: Callable[[], None] | None = None,
        on_fail: Callable[[], None] | None = None,
    ) -> None:
        """Abre ``path``. ``then`` roda depois de aberto (a senha pode ser
        pedida antes, de forma assíncrona); ``on_fail``, se não abrir (erro,
        senha cancelada ou abertura superada)."""
        previous = self._archive
        same = previous is not None and Path(path).resolve() == previous.resolve()
        if previous is not None and not same and self._nested:
            # Abrir outro arquivo: antes, sair dos aninhados (cada nível pode
            # ter edições a gravar no externo).
            self._leave_nested(lambda: self.load_archive(path, password, then, on_fail))
            return
        if previous is not None and not same and self._views.modified(previous):
            # Trocar de arquivo: antes, resolver edições pendentes do anterior.
            self._check_views(
                lambda: self.load_archive(path, password, then, on_fail), closing=True
            )
            return
        if password is None:
            password = self._password_for(path)

        # A listagem pode demorar (arquivo grande, disco lento, rede): roda
        # numa thread e a janela continua respondendo.
        token = object()
        self._loading = token
        self._status_message.set_text(_("Abrindo {name}…").format(name=Path(path).name))

        def worker() -> None:
            try:
                entries = backend.list_entries(path, password)
            except backend.ArchiveError as exc:
                GLib.idle_add(
                    self._on_archive_listed, token, path, password, then, on_fail, None, exc
                )
            else:
                GLib.idle_add(
                    self._on_archive_listed, token, path, password, then, on_fail, entries, None
                )

        threading.Thread(target=worker, daemon=True).start()

    def _on_archive_listed(
        self,
        token: object,
        path: Path,
        password: str | None,
        then: Callable[[], None] | None,
        on_fail: Callable[[], None] | None,
        entries: list[backend.Entry] | None,
        error: backend.ArchiveError | None,
    ) -> bool:
        if token is not self._loading:
            # Outra abertura (ou o fechamento) veio depois.
            if on_fail is not None:
                on_fail()
            return False
        self._loading = None
        self._status_message.set_text("")
        if isinstance(error, backend.PasswordError):
            # Nomes criptografados: sem a senha nem a lista aparece.
            self._ask_password(
                Path(path).name,
                lambda pw: self.load_archive(path, pw, then, on_fail),
                wrong=password is not None,
                on_cancel=on_fail,
            )
            return False
        if error is not None or entries is None:
            self._show_error(str(error))
            if on_fail is not None:
                on_fail()
            return False

        previous = self._archive
        same = previous is not None and Path(path).resolve() == previous.resolve()
        if previous is not None and not same:
            # Só agora, com o novo aberto, o anterior é esquecido: se a
            # abertura falhasse, ele continuaria na tela, usável.
            self._views.forget(previous)
            self._forget_password(previous)
        if password:
            self._passwords[Path(path).resolve()] = password

        # Recarregar o mesmo arquivo mantém o caminho exibido (e a pilha).
        display = self._display if same and self._display else str(path)
        self._show_archive(path, entries, display)
        self._toast(_("{name} aberto").format(name=path.name))
        if then is not None:
            then()
        return False

    # ------------------------------------------------------------- senhas
    def _password_for(self, archive: Path | None) -> str | None:
        if archive is None:
            return None
        return self._passwords.get(Path(archive).resolve())

    def _forget_password(self, archive: Path | None) -> bool:
        if archive is not None:
            self._passwords.pop(Path(archive).resolve(), None)
        return False

    def _ask_password(
        self,
        name: str,
        on_password: Callable[[str], None],
        *,
        wrong: bool = False,
        on_cancel: Callable[[], None] | None = None,
    ) -> None:
        """Pede a senha de ``name``; ``on_password`` só é chamado com texto,
        ``on_cancel`` quando o usuário desiste."""
        body = (
            _("Senha incorreta. Digite novamente a senha de {name}.")
            if wrong
            else _("Digite a senha de {name}.")
        ).format(name=name)
        dialog = Adw.AlertDialog(heading=_("Arquivo protegido por senha"), body=body)
        entry = Adw.PasswordEntryRow(title=_("Senha"))
        entry.connect("entry-activated", lambda *_: dialog.response("ok"))
        group = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        group.add_css_class("boxed-list")
        group.append(entry)
        dialog.set_extra_child(group)
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("ok", _("OK"))
        dialog.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("ok")
        dialog.set_close_response("cancel")

        def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
            text = entry.get_text()
            if response == "ok" and text:
                on_password(text)
            elif on_cancel is not None:
                on_cancel()

        dialog.connect("response", on_response)
        dialog.present(self)
        entry.grab_focus()

    def _with_password(
        self,
        archive: Path,
        entries: list[backend.Entry],
        members: list[str] | None,
        then: Callable[[str | None], None],
        *,
        on_abort: Callable[[], None] | None = None,
    ) -> None:
        """Chama ``then(senha)`` quando os itens podem ser lidos.

        Se algum item envolvido estiver criptografado e a senha ainda não for
        conhecida, pede e confere a senha (testando o menor item cifrado)
        antes; senha errada pergunta de novo. Cancelar ou erro ao conferir
        chamam ``on_abort``, se houver.
        """
        known = self._password_for(archive)
        if known is not None or not backend.needs_password(entries, members or None):
            then(known)
            return

        def ask(wrong: bool) -> None:
            self._ask_password(archive.name, check, wrong=wrong, on_cancel=on_abort)

        def check(password: str) -> None:
            self._status_message.set_text(_("Conferindo a senha…"))

            def worker() -> None:
                try:
                    backend.check_password(archive, password, entries)
                except backend.PasswordError:
                    GLib.idle_add(done, None, None)
                except backend.ArchiveError as exc:
                    GLib.idle_add(done, None, str(exc))
                else:
                    GLib.idle_add(done, password, None)

            threading.Thread(target=worker, daemon=True).start()

        def done(password: str | None, error: str | None) -> bool:
            self._status_message.set_text("")
            if error:
                self._show_error(error)
                if on_abort is not None:
                    on_abort()
            elif password is None:
                ask(True)
            else:
                self._passwords[Path(archive).resolve()] = password
                then(password)
            return False

        ask(False)

    def _show_archive(
        self, path: Path, entries: list[backend.Entry], display: str, folder: str = ""
    ) -> None:
        entries = backend.with_implied_dirs(entries)
        self._archive = path
        self._display = display
        self._entries = entries  # update entries for status bar
        self._archive_root = entries  # store all entries
        self._current_archive_path = folder
        self._fill_list(entries)
        self._apply_archive_filter()
        self._refresh_state()
        self._update_address_bar()

    # ------------------------------------------------- arquivos aninhados
    def _open_nested(self, member: str, inner_password: str | None = None) -> None:
        """Abre na janela um arquivo compactado que está dentro do atual.

        A cópia vem da sessão de "Ver" (F16-4): se o interno for alterado, ao
        voltar o Arkivo oferece gravá-lo de volta no externo.
        """
        assert self._archive is not None
        archive = self._archive
        outer_password = self._password_for(archive)
        self._status_message.set_text(_("Abrindo {name}…").format(name=member))

        def ask_inner(name: str) -> bool:
            self._status_message.set_text("")
            self._ask_password(
                name,
                lambda pw: self._open_nested(member, pw),
                wrong=inner_password is not None,
            )
            return False

        def worker() -> None:
            try:
                path = self._views.extract(archive, member, password=outer_password)
                entries = backend.list_entries(path, inner_password)
            except backend.PasswordError:
                if outer_password is None and backend.needs_password(self._entries, [member]):
                    GLib.idle_add(self._show_error, _("Senha incorreta ou ausente."))
                else:
                    GLib.idle_add(ask_inner, PurePosixPath(member).name)
            except backend.ArchiveError as exc:
                GLib.idle_add(self._show_error, _("Erro ao abrir: {error}").format(error=exc))
            else:
                if inner_password:
                    self._passwords[path.resolve()] = inner_password
                GLib.idle_add(self._enter_nested, archive, member, path, entries)

        threading.Thread(target=worker, daemon=True).start()

    def _enter_nested(
        self, outer: Path, member: str, path: Path, entries: list[backend.Entry]
    ) -> bool:
        if self._archive != outer:
            return False  # o usuário trocou de arquivo enquanto extraía
        self._nested.append(
            _NestedLevel(
                archive=outer,
                entries=self._entries,
                folder=self._current_archive_path,
                member=member,
                display=self._display or str(outer),
            )
        )
        self._show_archive(path, entries, f"{self._display or outer} › {member}")
        self._toast(_("{name} aberto").format(name=path.name))
        return False

    def _leave_nested(self, then=None) -> None:
        """Volta ao arquivo externo.

        Primeiro resolve edições em itens vistos *dentro* do interno; depois,
        já no externo, oferece gravar o interno se ele mudou.
        """
        if not self._nested:
            if then is not None:
                then()
            return
        inner = self._archive

        def back_to_outer() -> None:
            if inner is not None:
                self._views.forget(inner)
                self._forget_password(inner)
            level = self._nested.pop()
            self._show_archive(level.archive, level.entries, level.display, level.folder)
            self._check_views(then, closing=then is not None)

        self._check_views(back_to_outer, closing=True)

    def _fill_list(self, entries: list[backend.Entry]) -> None:
        new_items = [items.EntryItem.from_entry(entry) for entry in entries]
        self._store.splice(0, self._store.get_n_items(), new_items)
        self._selection.unselect_all()

    def _apply_archive_filter(self) -> None:
        """Apply folder navigation and search filter to the archive entries."""
        if self._archive is None:
            # Modo navegador: a lista já é a pasta; só a busca filtra.
            text = self._search_entry.get_text().lower()
            self._filter.set_filter(
                Gtk.CustomFilter.new(lambda item: text in item.name.lower()) if text else None
            )
            self._update_address_bar()
            return
        if not self._archive_root:
            return

        # Filter by current folder path
        def folder_filter(item: items.EntryItem) -> bool:
            if not self._current_archive_path:
                # At root: show only top-level items (no '/' in name before any subdir)
                if item.is_dir:
                    # For directories, show only if it's a top-level directory (no parent)
                    return "/" not in item.name.rstrip("/")
                else:
                    # For files, show only if no '/' in name (top-level file)
                    return "/" not in item.name
            else:
                # In subfolder: show items that start with the folder path
                prefix = self._current_archive_path
                if not item.name.startswith(prefix):
                    return False
                # Show only direct children of current folder
                rest = item.name[len(prefix) :]
                return "/" not in rest or (rest.endswith("/") and rest.count("/") == 1)

        # Combined filter: folder + search
        search_text = (
            self._search_entry.get_text().lower() if hasattr(self, "_search_entry") else ""
        )

        def combined_filter(item: items.EntryItem) -> bool:
            # A busca percorre o arquivo inteiro; navegação por pasta só vale
            # quando não há texto de busca.
            if search_text:
                return search_text in item.name.lower()
            return folder_filter(item)

        self._filter.set_filter(Gtk.CustomFilter.new(combined_filter))
        self._update_address_bar()

    def _update_address_bar(self) -> None:
        if self._archive:
            display = self._display or str(self._archive)
            if self._current_archive_path:
                self._address.set_text(f"{display} › {self._current_archive_path}")
            else:
                self._address.set_text(display)
            # Na raiz de um arquivo aninhado, "subir" volta ao externo.
            self._up_button.set_visible(bool(self._current_archive_path or self._nested))
        else:
            self._address.set_text(str(self._browse_dir))
            self._up_button.set_visible(self._browse_dir.parent != self._browse_dir)

    def _on_search_changed(self, _entry) -> None:
        self._apply_archive_filter()
        self._search_entry.set_visible(True)

    def _on_row_activated(self, _view, position: int) -> None:
        """Handle double-click / Enter on a row."""
        item = self._filter.get_item(position)
        if item is None:
            return
        if self._archive is None:
            self._open_from_browser(item)
            return
        if item.is_dir:
            # Enter directory
            self._enter_directory(item.name)
        else:
            # View file
            self._view_file(item.name)

    def _on_key_pressed(self, _controller, keyval: int, _keycode: int, _state) -> bool:
        if keyval == Gdk.KEY_Escape and self._search_entry.get_visible():
            self._search_entry.set_text("")
            self._search_entry.set_visible(False)
            self._apply_archive_filter()
            self._view.grab_focus()
            return True
        if keyval == Gdk.KEY_F6:
            self._search_entry.set_visible(True)
            self._search_entry.grab_focus()
            return True
        browsing = self._archive is None
        if keyval == Gdk.KEY_BackSpace and (self._current_archive_path or self._nested or browsing):
            self._go_up_directory()
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            selection = self._selection.get_selection()
            if selection and selection.get_size() == 1:
                for i in range(self._filter.get_n_items()):
                    if selection.contains(i):
                        item = self._filter.get_item(i)
                        if item is not None:
                            if browsing:
                                self._open_from_browser(item)
                            elif item.is_dir:
                                self._enter_directory(item.name)
                            else:
                                self._view_file(item.name)
                        break
            return True
        return False

    def _enter_directory(self, dir_name: str) -> None:
        """Navigate into a directory within the archive."""
        # Ensure directory name ends with /
        if not dir_name.endswith("/"):
            dir_name += "/"
        self._current_archive_path = dir_name
        self._apply_archive_filter()

    def _go_up_directory(self) -> None:
        """Sobe uma pasta; na raiz de um arquivo aninhado, volta ao externo."""
        if self._archive is None:
            parent = self._browse_dir.parent
            if parent != self._browse_dir:
                self._browse(parent, select=self._browse_dir.name)
            return
        if not self._current_archive_path:
            if self._nested:
                self._leave_nested()
            return
        # Remove trailing slash and find parent
        path = self._current_archive_path.rstrip("/")
        if "/" in path:
            self._current_archive_path = path.rsplit("/", 1)[0] + "/"
        else:
            self._current_archive_path = ""
        self._apply_archive_filter()

    # --------------------------------------------- modo navegador (F16-12)
    def _browse(self, folder: Path, select: str | None = None) -> None:
        """Mostra ``folder`` na lista (só quando não há arquivo aberto)."""
        token = object()
        self._browse_token = token
        show_hidden = self._show_hidden

        def worker() -> None:
            try:
                entries = backend.list_directory(folder, show_hidden=show_hidden)
            except backend.ArchiveError as exc:
                GLib.idle_add(self._on_folder_listed, token, folder, None, str(exc), select)
            else:
                GLib.idle_add(self._on_folder_listed, token, folder, entries, None, select)

        threading.Thread(target=worker, daemon=True).start()

    def _on_folder_listed(
        self,
        token: object,
        folder: Path,
        entries: list[backend.Entry] | None,
        error: str | None,
        select: str | None,
    ) -> bool:
        # Superada por outra navegação, ou um arquivo foi aberto (ou está
        # abrindo) nesse meio-tempo: a pasta não deve cobrir o arquivo.
        if token is not self._browse_token or self._archive is not None or self._loading:
            return False
        if error is not None or entries is None:
            self._toast(error or "")
            return False
        self._browse_dir = folder
        self._browse_listed = True
        self._fill_list(entries)
        self._apply_archive_filter()
        if select is not None:
            for index in range(self._filter.get_n_items()):
                item = self._filter.get_item(index)
                if item is not None and item.name == select:
                    self._selection.select_item(index, True)
                    self._view.scroll_to(index, None, Gtk.ListScrollFlags.FOCUS, None)
                    break
        self._refresh_state()
        return False

    def _browse_selection(self) -> list[Path]:
        """Itens selecionados no modo navegador, como caminhos do disco."""
        if self._archive is not None:
            return []
        selection = self._selection.get_selection()
        paths = []
        for index in range(self._filter.get_n_items()):
            if selection is not None and selection.contains(index):
                item = self._filter.get_item(index)
                if item is not None:
                    paths.append(self._browse_dir / item.name)
        return paths

    def _open_from_browser(self, item: items.EntryItem) -> None:
        """Duplo clique no navegador: entra na pasta, abre o arquivo compactado
        no Arkivo ou o resto no aplicativo padrão (como o WinRAR)."""
        path = self._browse_dir / item.name
        if item.is_dir:
            self._browse(path)
        elif backend.looks_like_archive(path):
            self.load_archive(path)
        else:
            Gtk.FileLauncher.new(Gio.File.new_for_path(str(path))).launch(self, None, None)

    def _view_file(self, file_name: str) -> None:
        """Extrai o item numa thread e o abre no aplicativo padrão.

        A cópia fica na sessão até o arquivo (ou o app) ser fechado, e edições
        salvas nela são oferecidas de volta ao arquivo compactado.
        """
        if self._archive is None:
            return
        archive = self._archive
        self._with_password(
            archive, self._entries, [file_name], lambda pw: self._view_now(archive, file_name, pw)
        )

    def _view_now(self, archive: Path, file_name: str, password: str | None) -> None:
        if archive != self._archive:
            return
        if _is_archive_name(file_name):
            self._open_nested(file_name)
            return
        self._status_message.set_text(_("Abrindo {name}…").format(name=file_name))

        def worker() -> None:
            try:
                path = self._views.extract(archive, file_name, password=password)
            except backend.PasswordError:
                GLib.idle_add(self._forget_password, archive)
                GLib.idle_add(self._show_error, _("Senha incorreta ou ausente."))
            except backend.ArchiveError as exc:
                GLib.idle_add(self._show_error, _("Erro ao abrir: {error}").format(error=exc))
            else:
                GLib.idle_add(self._on_view_ready, path)

        threading.Thread(target=worker, daemon=True).start()

    def _on_view_ready(self, path: Path) -> bool:
        self._status_message.set_text("")
        try:
            _launch_default_app(path)
        except GLib.Error as exc:
            self._show_error(_("Erro ao abrir: {error}").format(error=exc))
        return False

    # ------------------------------------------------- edições em itens vistos
    def _on_active_changed(self, *_args) -> None:
        if self.is_active():
            self._check_views()

    def _check_views(self, then=None, *, closing: bool = False) -> None:
        """Se algum item aberto com "Ver" foi editado, pergunta o que fazer.

        ``then`` roda depois da resposta (e, ao atualizar, depois de gravar),
        a menos que o usuário cancele. Sem edições, roda na hora.
        """
        if self._asking_views:
            return
        changed = self._views.modified(self._archive) if self._archive is not None else []
        if not changed:
            if then is not None:
                then()
            return

        self._asking_views = True

        def on_choice(response: str) -> None:
            self._asking_views = False
            if response == "update":
                self._update_views(changed, then)
                return
            if response == "discard":
                for item in changed:
                    self._views.mark_seen(item)
                if then is not None:
                    then()
            # "cancel"/fechar a pergunta: nada muda; pergunta de novo depois.

        self._ask_update_views(changed, on_choice, closing=closing)

    def _ask_update_views(self, items: list[OpenedItem], on_choice, closing: bool = False) -> None:
        names = "\n".join(f"• {item.member}" for item in items[:5])
        if len(items) > 5:
            names += "\n" + _("… e mais {count}").format(count=len(items) - 5)
        heading = _("Atualizar {name}?").format(name=items[0].archive.name)
        body = (
            (
                _("Este item foi modificado:")
                if len(items) == 1
                else _("Estes itens foram modificados:")
            )
            + "\n"
            + names
        )
        dialog = Adw.AlertDialog(heading=heading, body=body)
        if closing:
            dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("discard", _("Descartar alterações"))
        dialog.add_response("update", _("Atualizar"))
        dialog.set_response_appearance("update", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_response_appearance("discard", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("update")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, response: on_choice(response))
        dialog.present(self)

    def _update_views(self, items: list[OpenedItem], then=None) -> None:
        """Grava as cópias editadas de volta no arquivo (na fila de tarefas)."""
        blocked = [item for item in items if not self._views.can_update(item)]
        if blocked:
            for item in blocked:
                self._views.mark_seen(item)
            self._show_error(
                _(
                    "Não é possível atualizar {name} (formato ou ferramenta). "
                    "A cópia editada está em:\n{path}\n"
                    "Copie-a antes de fechar o arquivo."
                ).format(name=blocked[0].archive.name, path=blocked[0].path)
            )
        items = [item for item in items if item not in blocked]
        if not items:
            if then is not None:
                then()
            return

        archive = items[0].archive
        task = Task.new_add(
            f"update-{uuid.uuid4().hex[:8]}", str(archive), [item.member for item in items]
        )

        def worker(task: Task) -> None:
            cancel = threading.Event()
            task.set_cancel_event(cancel)
            try:
                for item in items:
                    self._views.update_archive(
                        item, password=self._password_for(item.archive), cancel=cancel
                    )
            except backend.ArchiveError as exc:
                GLib.idle_add(self._task_queue.finish_task, task.id, str(exc))
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)
                GLib.idle_add(self._reload_if_open, archive)
                if then is not None:
                    GLib.idle_add(lambda: (then(), False)[1])

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._refresh_state()

    def _show_info(self) -> None:
        """Show file properties in a 2-column modal dialog."""
        if self._archive is None:
            return
        selection = self._selection.get_selection()
        if not selection or selection.get_size() != 1:
            return
        for i in range(self._filter.get_n_items()):
            if selection.contains(i):
                item = self._filter.get_item(i)
                if item is not None:
                    dialog = PropertiesDialog(self, item)
                    dialog.present(self)
                break

    def _show_archive_info(self) -> None:
        """``Alt+I``: informações do arquivo compactado inteiro (não do item).

        Roda o ``unrar``/``7z`` numa thread; num arquivo aninhado, mostra o
        interno (a cópia temporária).
        """
        archive = self._archive
        if archive is None:
            return
        entries = list(self._entries)
        password = self._password_for(archive)
        self._status_message.set_text(_("Lendo informações…"))

        def worker() -> None:
            try:
                info = backend.archive_info(archive, entries, password=password)
            except backend.ArchiveError as exc:
                GLib.idle_add(done, None, str(exc))
            else:
                GLib.idle_add(done, info, None)

        def done(info: backend.ArchiveInfo | None, error: str | None) -> bool:
            self._status_message.set_text("")
            if self._archive != archive:
                return False  # fechado ou trocado enquanto lia
            if info is None:
                self._show_error(error or _("Não foi possível ler as informações."))
            else:
                if self._nested:
                    info = replace(info, path=Path(self._display.rsplit(" › ", 1)[-1]))
                ArchiveInfoDialog(info).present(self)
            return False

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------- proteger, bloquear, converter
    def _queue_archive_job(
        self,
        kind: str,
        message: str,
        job: Callable[[threading.Event], None],
        *,
        on_success: Callable[[], None] | None = None,
    ) -> None:
        """Enfileira uma operação sobre o arquivo aberto e recarrega no fim."""
        archive = self._archive
        assert archive is not None
        task = Task()
        task.id = f"{kind}-{uuid.uuid4().hex[:8]}"
        task.type = kind
        task.status = "pending"
        task.source = str(archive)
        task.message = message
        task.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        def worker(task: Task) -> None:
            cancel = threading.Event()
            task.set_cancel_event(cancel)
            try:
                job(cancel)
            except backend.ArchiveError as exc:
                if isinstance(exc, backend.PasswordError):
                    GLib.idle_add(self._forget_password, archive)
                GLib.idle_add(self._task_queue.finish_task, task.id, str(exc))
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)
                GLib.idle_add(self._after_delete, archive)
                if on_success is not None:
                    GLib.idle_add(lambda: on_success() and False)

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._status_message.set_text(message)
        self._refresh_state()

    def _protect_archive(self) -> None:
        """``Alt+P``: acrescenta registro de recuperação (3%, como o WinRAR)."""
        archive = self._archive
        if archive is None or not backend.is_rar(archive) or self._nested:
            return
        password = self._password_for(archive)
        self._queue_archive_job(
            "protect",
            _("Protegendo {name}").format(name=archive.name),
            lambda cancel: backend.protect_archive(archive, password=password, cancel=cancel),
            on_success=lambda: self._toast(_("Registro de recuperação adicionado.")),
        )

    def _lock_archive(self) -> None:
        """``Alt+L``: bloqueia o RAR, depois de confirmar (não tem volta)."""
        archive = self._archive
        if archive is None or not backend.is_rar(archive) or self._nested:
            return
        dialog = Adw.AlertDialog(
            heading=_("Bloquear arquivo"),
            body=_(
                "Depois de bloqueado, {name} não pode mais ser alterado: não será "
                "possível adicionar, excluir, renomear, comentar nem proteger. "
                "Isso não pode ser desfeito."
            ).format(name=archive.name),
        )
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("lock", _("Bloquear"))
        dialog.set_response_appearance("lock", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect(
            "response",
            lambda _d, response: self._start_lock(archive) if response == "lock" else None,
        )
        dialog.present(self)

    def _start_lock(self, archive: Path) -> None:
        if self._archive != archive:
            return
        password = self._password_for(archive)
        self._queue_archive_job(
            "lock",
            _("Bloqueando {name}").format(name=archive.name),
            lambda cancel: backend.lock_archive(archive, password=password, cancel=cancel),
            on_success=lambda: self._toast(_("Arquivo bloqueado.")),
        )

    def _convert_formats(self) -> list[str]:
        """Formatos que as ferramentas instaladas conseguem criar."""
        available = []
        for fmt in backend.CONVERT_FORMATS:
            if fmt == "rar" and self._tools.rar is None:
                continue
            if fmt in ("zip", "7z") and self._tools.sevenzip is None:
                continue
            available.append(fmt)
        return available

    @staticmethod
    def _converted_name(archive: Path, fmt: str) -> Path:
        base = backend.default_extract_dir(archive).name
        return archive.parent / f"{base}.{fmt}"

    def _convert_archive(self) -> None:
        """``Alt+Q``: converte o arquivo aberto para outro formato (ao lado)."""
        archive = self._archive
        formats = self._convert_formats()
        if archive is None or self._nested or not formats:
            return
        current = backend.default_extract_dir(archive)
        suffix = archive.name[len(current.name) :].lower().lstrip(".")
        choices = [f for f in formats if f != suffix] or formats
        dropdown = Gtk.DropDown.new_from_strings([_FORMAT_LABELS[f] for f in choices])
        dropdown.update_property([Gtk.AccessibleProperty.LABEL], [_("Formato")])
        target = Gtk.Label(xalign=0.0, wrap=True, selectable=True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.append(dropdown)
        box.append(target)

        def chosen() -> str:
            return choices[dropdown.get_selected()]

        def update(*_args: object) -> None:
            dest = self._converted_name(archive, chosen())
            target.set_text(_("Será criado: {name}").format(name=dest.name))
            dialog.set_response_enabled("convert", not dest.exists())
            if dest.exists():
                target.set_text(_("Já existe {name}.").format(name=dest.name))

        dialog = Adw.AlertDialog(
            heading=_("Converter arquivo"),
            body=_("Converter {name} para:").format(name=archive.name),
            extra_child=box,
        )
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("convert", _("Converter"))
        dialog.set_response_appearance("convert", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("convert")
        dialog.set_close_response("cancel")
        dropdown.connect("notify::selected", update)
        update()
        dialog.connect(
            "response",
            lambda _d, response: (
                self._start_convert(archive, chosen()) if response == "convert" else None
            ),
        )
        dialog.present(self)

    def _start_convert(self, archive: Path, fmt: str) -> None:
        if self._archive != archive:
            return
        dest = self._converted_name(archive, fmt)
        password = self._password_for(archive)
        self._queue_archive_job(
            "convert",
            _("Convertendo {name} → {dest}").format(name=archive.name, dest=dest.name),
            lambda cancel: backend.convert_archive(
                archive, dest, fmt, password=password, cancel=cancel
            ),
            on_success=lambda: self._toast(_("Criado {name}.").format(name=dest.name)),
        )

    def _reload(self) -> None:
        """Relê o arquivo aberto mantendo a pasta atual, se ela ainda existir."""
        # F5 também procura de novo os binários (instalou o rar agora?).
        self._tools = backend.detect_tools(refresh=True)
        if self._archive is None:
            self._browse(self._browse_dir)
            return
        folder = self._current_archive_path

        def restore_folder() -> None:
            if folder and any(e.name.startswith(folder) for e in self._entries):
                self._current_archive_path = folder
                self._apply_archive_filter()
                self._update_address_bar()

        self.load_archive(self._archive, then=restore_folder)

    def _close_archive(self) -> None:
        if self._nested:
            self._leave_nested(self._close_archive)
            return
        self._check_views(self._close_archive_now, closing=True)

    def _close_archive_now(self) -> None:
        self._loading = None  # uma abertura em andamento não reabre nada
        closed = self._archive
        if closed is not None:
            self._views.forget(closed)
            self._forget_password(closed)
        self._archive = None
        self._display = ""
        self._entries = []
        self._archive_root = []
        self._current_archive_path = ""
        self._status_message.set_text("")
        self._store.remove_all()
        self._refresh_state()
        self._update_address_bar()
        # Como o WinRAR: ao fechar, a lista volta para a pasta do arquivo.
        if closed is not None:
            self._browse(closed.parent, select=closed.name)
        else:
            self._browse(self._browse_dir)

    def _select_all(self) -> None:
        if self._archive is None:
            return
        if self._store.get_n_items() == 0:
            return
        self._selection.select_all()

    # ------------------------------------------------- arrastar para fora
    def _on_drag_prepare(self, _source, _x: float, _y: float) -> Gdk.ContentProvider | None:
        if self._archive is None or self._busy:
            return None
        members = self._selected_members()
        if not members:
            return None
        archive = self._archive
        if backend.needs_password(self._entries, members) and self._password_for(archive) is None:
            # O destino não espera uma pergunta no meio do arraste: pede a
            # senha agora e o usuário arrasta de novo.
            self._with_password(
                archive,
                self._entries,
                members,
                lambda _pw: self._toast(_("Senha aceita. Arraste os itens de novo.")),
            )
            return None
        password = self._password_for(archive)
        return _ExtractOnDrop(
            lambda: self._views.stage(archive, members, password=password),
            on_start=lambda: self._status_message.set_text(_("Extraindo itens arrastados…")),
            on_done=self._on_drag_extracted,
        )

    def _on_drag_extracted(self, error: str | None) -> None:
        self._status_message.set_text("")
        if error:
            self._show_error(_("Erro ao extrair: {error}").format(error=error))

    def _on_drag_begin(self, source: Gtk.DragSource, _drag: Gdk.Drag) -> None:
        self._dragging = True
        count = len(self._selected_members())
        icon = "folder-documents" if count > 1 else "text-x-generic"
        display = self.get_display()
        if display is not None:
            paintable = Gtk.IconTheme.get_for_display(display).lookup_icon(
                icon, None, 32, self.get_scale_factor(), Gtk.TextDirection.NONE, 0
            )
            source.set_icon(paintable, 0, 0)

    def _on_drag_end(self, _source, _drag, _delete: bool) -> None:
        self._dragging = False

    def _on_drop_accept(self, target: Gtk.DropTarget, drop: Gdk.Drop) -> bool:
        # Soltar de volta na própria janela adicionaria ao arquivo o que acabou
        # de sair dele: recusa (o WinRAR também ignora).
        if self._dragging:
            return False
        # Inclui os tipos que o GTK sabe converter (text/uri-list → GdkFileList),
        # como faz a aceitação padrão do DropTarget.
        formats = drop.get_formats().union_deserialize_gtypes()
        return formats.match(target.get_formats())

    def _on_drop(self, _target, value: Gdk.FileList, _x: float, _y: float) -> bool:
        if self._dragging:
            return False
        paths = [Path(f.get_path()) for f in value.get_files() if f.get_path()]
        if not paths:
            return False
        self._handle_dropped_paths(paths)
        return True

    def _handle_dropped_paths(self, paths: list[Path]) -> None:
        """Soltar na janela segue o WinRAR.

        Com um arquivo aberto, os itens são adicionados a ele (mesmo que sejam
        outros arquivos compactados). Sem arquivo aberto, um único arquivo
        compactado é aberto e qualquer outra coisa vai para "Novo arquivo".
        """
        if self._archive is not None:
            if not backend.can_add_to(self._archive, self._tools):
                self._show_error(
                    _("Não é possível adicionar itens a {name}.").format(name=self._archive.name)
                )
                return
            self._confirm_add(paths)
            return
        if len(paths) == 1 and _looks_like_archive(paths[0]):
            self.load_archive(paths[0])
            return
        self._new_archive(sources=[str(p) for p in paths])

    # ----------------------------------------------------------- adicionar
    def _add_items(self) -> None:
        """``Alt+A``: adiciona ao arquivo aberto ou, sem arquivo, cria um novo
        (no modo navegador, já com os itens selecionados)."""
        if self._archive is None:
            sources = self._browse_selection()
            if not sources:
                self._new_archive()
                return
            if len(sources) == 1:
                stem = sources[0].name if sources[0].is_dir() else sources[0].stem
            else:
                stem = self._browse_dir.name or "arquivo"
            self._new_archive(
                str(self._browse_dir / f"{stem}.rar"), [str(path) for path in sources]
            )
            return
        dialog = Adw.AlertDialog(
            heading=_("Adicionar a {name}").format(name=self._archive.name),
            body=_("Os itens serão gravados em “{folder}”.").format(
                folder=self._current_archive_path or "/"
            ),
        )
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("folders", _("Pastas…"))
        dialog.add_response("files", _("Arquivos…"))
        dialog.set_default_response("files")
        dialog.set_close_response("cancel")
        dialog.connect("response", self._on_add_kind_chosen)
        dialog.present(self)

    def _on_add_kind_chosen(self, _dialog: Adw.AlertDialog, response: str) -> None:
        if response not in ("files", "folders"):
            return
        chooser = Gtk.FileDialog()
        chooser.set_modal(True)
        if response == "files":
            chooser.set_title(_("Escolher arquivos para adicionar"))
            chooser.open_multiple(self, None, self._on_add_chosen, "files")
        else:
            chooser.set_title(_("Escolher pastas para adicionar"))
            chooser.select_multiple_folders(self, None, self._on_add_chosen, "folders")

    def _on_add_chosen(self, chooser: Gtk.FileDialog, result, kind: str) -> None:
        try:
            if kind == "files":
                files = chooser.open_multiple_finish(result)
            else:
                files = chooser.select_multiple_folders_finish(result)
        except GLib.Error:
            return
        paths = [
            Path(files.get_item(i).get_path())
            for i in range(files.get_n_items())
            if files.get_item(i).get_path()
        ]
        if paths:
            self._add_paths(paths)

    def _confirm_add(self, paths: list[Path]) -> None:
        """Arrastar e soltar pede confirmação antes de alterar o arquivo."""
        assert self._archive is not None
        dialog = Adw.AlertDialog(
            heading=_("Adicionar ao arquivo"),
            body=_("Adicionar {count} item(ns) a {name}, em “{folder}”?").format(
                count=len(paths),
                name=self._archive.name,
                folder=self._current_archive_path or "/",
            ),
        )
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("add", _("Adicionar"))
        dialog.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("add")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, r: self._add_paths(paths) if r == "add" else None)
        dialog.present(self)

    def _add_paths(self, paths: list[Path]) -> None:
        """Enfileira a adição de ``paths`` na pasta atual do arquivo aberto."""
        if self._archive is None or not paths:
            return
        archive = self._archive
        folder = self._current_archive_path

        task = Task.new_add(f"add-{uuid.uuid4().hex[:8]}", str(archive), [str(p) for p in paths])

        def worker(task: Task) -> None:
            cancel = threading.Event()
            task.set_cancel_event(cancel)
            try:
                backend.add_to_archive(
                    archive,
                    paths,
                    folder=folder,
                    password=self._password_for(archive),
                    on_progress=lambda frac, msg: GLib.idle_add(
                        self._safe_update_progress, task.id, frac, msg
                    ),
                    cancel=cancel,
                )
            except backend.ArchiveError as exc:
                GLib.idle_add(self._task_queue.finish_task, task.id, str(exc))
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)
                GLib.idle_add(self._reload_if_open, archive)

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._progress.set_visible(True)
        self._progress.set_fraction(0.0)
        self._progress.set_text(_("Adicionando…"))
        self._status_message.set_text(_("Adicionando…"))
        self._refresh_state()

    def _reload_if_open(self, archive: Path) -> bool:
        if self._archive == archive:
            self._reload()
        return False

    # ------------------------------------------------------------- extrair
    def _choose_destination(self, on_done: Callable[[], None] | None = None) -> None:
        """``Alt+E``: diálogo "Caminho e opções de extração".

        ``on_done`` (vale para as três formas de extrair) é chamado quando o
        pedido termina: extração na fila, ou desistência/erro no caminho.
        """
        if self._archive is None or self._busy:
            if on_done is not None:
                on_done()
            return
        # Captura o estado agora: o diálogo é assíncrono e outro arquivo pode
        # ser aberto antes da resposta (ex.: CLI com vários arquivos).
        archive, members, entries = self._archive, self._selected_members(), self._entries
        dialog = ExtractDialog(
            self,
            archive,
            selected=len(members),
            default_dest=self._extract_base() / backend.default_extract_dir(archive).name,
        )

        def on_response(_dialog: ExtractDialog, response: str) -> None:
            config = dialog.get_config() if response == "extract" else None
            if config is None:
                if on_done is not None:
                    on_done()
                return
            self._request_extract(
                config["dest"],
                config["overwrite"],
                archive=archive,
                members=members,
                entries=entries,
                on_done=on_done,
            )

        dialog.connect("response", on_response)
        dialog.present(self)

    def _extract_base(self) -> Path:
        """Pasta real onde "aqui" fica: a do arquivo aberto ou, se ele está
        dentro de outro, a do arquivo mais externo (nunca a cópia temporária)."""
        assert self._archive is not None
        top = self._nested[0].archive if self._nested else self._archive
        return top.parent

    def _extract_here(self, on_done: Callable[[], None] | None = None) -> None:
        if self._archive is None or self._busy:
            if on_done is not None:
                on_done()
            return
        self._request_extract(self._extract_base(), "ask", on_done=on_done)

    def _extract_to_folder(self, on_done: Callable[[], None] | None = None) -> None:
        """ "Extrair para “nome/”": pasta com o nome do arquivo, ao lado dele.

        Como no WinRAR, uma pasta existente é reaproveitada; arquivos repetidos
        passam pela pergunta de sobrescrita.
        """
        if self._archive is None or self._busy:
            if on_done is not None:
                on_done()
            return
        name = backend.default_extract_dir(self._archive).name
        self._request_extract(self._extract_base() / name, "ask", on_done=on_done)

    def _folder_item_label(self) -> str:
        if self._archive is None:
            return _("Extrair para a pasta do arquivo")
        name = backend.default_extract_dir(self._archive).name
        return _("Extrair para “{name}/”").format(name=name)

    def _track_folder_item(self, menu: Gio.Menu) -> None:
        """Acrescenta o item "Extrair para “nome/”" e guarda a posição dele."""
        self._folder_label = self._folder_item_label()
        self._folder_items.append((menu, menu.get_n_items()))
        menu.append(self._folder_label, "win.extract-to-folder")

    def _update_folder_items(self) -> None:
        """O rótulo acompanha o arquivo aberto (Gio.Menu não tem rótulo dinâmico)."""
        label = self._folder_item_label()
        if label == self._folder_label:
            return
        self._folder_label = label
        for menu, index in self._folder_items:
            menu.remove(index)
            menu.insert(index, label, "win.extract-to-folder")

    def _request_extract(
        self,
        destination: Path,
        overwrite: str,
        *,
        archive: Path | None = None,
        members: list[str] | None = None,
        entries: list[backend.Entry] | None = None,
        on_done: Callable[[], None] | None = None,
    ) -> None:
        """Resolve "perguntar" e enfileira a extração.

        Com ``overwrite="ask"``, os conflitos são calculados a partir da
        listagem já carregada; só se houver algum o usuário é consultado. Sem
        conflito, extrai em modo "pular", para que um arquivo que apareça no
        meio do caminho também não seja sobrescrito.
        """
        archive = archive or self._archive
        if archive is None:
            if on_done is not None:
                on_done()
            return
        if members is None:
            members = self._selected_members()
        if entries is None:
            entries = self._entries
        self._with_password(
            archive,
            entries,
            members or None,
            lambda password: self._request_extract_now(
                destination, overwrite, archive, members, entries, password, on_done
            ),
            on_abort=on_done,
        )

    def _request_extract_now(
        self,
        destination: Path,
        overwrite: str,
        archive: Path,
        members: list[str],
        entries: list[backend.Entry],
        password: str | None = None,
        on_done: Callable[[], None] | None = None,
    ) -> None:
        def start(mode: str) -> None:
            # A senha vai junto: até a resposta chegar, outro arquivo pode ter
            # sido aberto (e a senha deste, esquecida).
            if mode in backend.OVERWRITE_MODES:
                self._start_extract(
                    destination, mode, archive=archive, members=members, password=password
                )
            if on_done is not None:
                on_done()

        if overwrite != "ask":
            start(overwrite)
            return
        conflicts = backend.find_conflicts(entries, destination, members or None)
        if conflicts:
            self._ask_overwrite(conflicts, start)
        else:
            start("skip")

    def _ask_overwrite(self, conflicts: list[str], on_choice) -> None:
        """Pergunta uma vez para todos os conflitos (como "Sim para todos")."""
        shown = "\n".join(f"• {name}" for name in conflicts[:5])
        if len(conflicts) > 5:
            shown += "\n" + _("… e mais {count}").format(count=len(conflicts) - 5)
        heading = (
            _("1 arquivo já existe no destino")
            if len(conflicts) == 1
            else _("{count} arquivos já existem no destino").format(count=len(conflicts))
        )
        dialog = Adw.AlertDialog(heading=heading, body=shown)
        # Empilhados, os botões aparecem na ordem inversa: "Pular" (seguro) no
        # topo e destacado; "Sobrescrever" em vermelho.
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("overwrite", _("Sobrescrever"))
        dialog.add_response("rename", _("Renomear"))
        dialog.add_response("skip", _("Pular"))
        dialog.set_response_appearance("skip", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_response_appearance("overwrite", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("skip")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, response: on_choice(response))
        dialog.present(self)

    def _test_archive(self) -> None:
        """Testa a integridade do arquivo aberto."""
        if self._archive is None or self._busy:
            return
        archive = self._archive
        self._with_password(archive, self._entries, None, lambda pw: self._start_test(archive, pw))

    def _start_test(self, archive: Path, password: str | None) -> None:
        # Create task
        task_id = f"test-{uuid.uuid4().hex[:8]}"
        task = Task.new_test(task_id, str(archive))

        # Add to queue with custom worker
        def worker(task: Task) -> None:
            cancel = threading.Event()
            task.set_cancel_event(cancel)
            try:
                backend.test_archive(
                    archive,
                    password=password,
                    on_progress=lambda fraction, message: GLib.idle_add(
                        self._safe_update_progress, task.id, fraction, message
                    ),
                    cancel=cancel,
                )
            except backend.ArchiveError as exc:
                if isinstance(exc, backend.PasswordError):
                    # Pergunta de novo na próxima vez.
                    GLib.idle_add(self._forget_password, archive)
                GLib.idle_add(self._task_queue.finish_task, task.id, str(exc))
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._progress.set_visible(True)
        self._progress.set_fraction(0.0)
        self._progress.set_text("Testando…")
        self._status_message.set_text("Testando…")
        self._refresh_state()

    # ---------------------------------------------------------- Fase 5: Manutenção
    def _repair_archive(self) -> None:
        """Abre diálogo para reparar arquivo RAR."""
        if self._archive is None:
            return
        dialog = RepairArchiveDialog(self, self._archive)
        dialog.present(self)

    def _show_comment(self) -> None:
        """Abre diálogo para ver/editar comentário do arquivo RAR."""
        if self._archive is None:
            return
        dialog = CommentDialog(self, self._archive)
        dialog.present(self)

    def _delete_selected(self) -> None:
        """``Del``: remove os itens selecionados (RAR, ZIP, 7z, tar)."""
        if self._archive is None or not backend.can_remove_from(self._archive, self._tools):
            return
        archive = self._archive
        members = self._selected_members()
        if not members:
            return

        # Confirm dialog
        dialog = Adw.AlertDialog(
            heading=_("Excluir itens do arquivo"),
            body=_("Remover {count} item(s) de {name}?").format(
                count=len(members), name=archive.name
            ),
        )
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("delete", _("Excluir"))
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.connect("response", lambda d, r: self._on_delete_confirmed(d, r, members))
        dialog.present(self)

    def _on_delete_confirmed(
        self, dialog: Adw.AlertDialog, response: str, members: list[str]
    ) -> None:
        if response != "delete" or self._archive is None:
            return
        archive = self._archive
        password = self._password_for(archive)

        # Create task
        task_id = f"delete-{uuid.uuid4().hex[:8]}"
        task = Task()
        task.id = task_id
        task.type = "delete"
        task.status = "pending"
        task.source = str(archive)
        task.message = _("Removendo {count} itens de {name}").format(
            count=len(members), name=archive.name
        )
        task.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        def worker(task: Task) -> None:
            cancel = threading.Event()
            task.set_cancel_event(cancel)
            try:
                backend.remove_from_archive(
                    archive,
                    members,
                    password=password,
                    on_progress=lambda frac, msg: GLib.idle_add(
                        self._safe_update_progress, task.id, frac, msg
                    ),
                    cancel=cancel,
                )
            except backend.ArchiveError as exc:
                if isinstance(exc, backend.PasswordError):
                    GLib.idle_add(self._forget_password, archive)
                GLib.idle_add(self._task_queue.finish_task, task.id, str(exc))
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)
                GLib.idle_add(self._after_delete, archive)

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._progress.set_visible(True)
        self._progress.set_fraction(0.0)
        self._progress.set_text(_("Excluindo…"))
        self._status_message.set_text(_("Excluindo…"))
        self._refresh_state()

    def _rename_selected(self) -> None:
        """``F2``: renomeia o item selecionado (pastas levam o conteúdo)."""
        archive = self._archive
        members = self._selected_members()
        if archive is None or len(members) != 1 or self._nested:
            return
        if not backend.can_remove_from(archive, self._tools):
            return
        member = members[0]
        current = member.rstrip("/").rsplit("/", 1)[-1]

        entry = Gtk.Entry(text=current, activates_default=True, hexpand=True)
        entry.update_property([Gtk.AccessibleProperty.LABEL], [_("Novo nome")])
        dialog = Adw.AlertDialog(
            heading=_("Renomear"),
            body=_("Novo nome para “{name}”:").format(name=current),
            extra_child=entry,
        )
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("rename", _("Renomear"))
        dialog.set_response_appearance("rename", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("rename")
        dialog.set_close_response("cancel")

        def on_changed(_entry: Gtk.Entry) -> None:
            text = entry.get_text().strip()
            dialog.set_response_enabled(
                "rename", bool(text) and text != current and "/" not in text
            )

        entry.connect("changed", on_changed)
        on_changed(entry)
        dialog.connect(
            "response",
            lambda _d, response: (
                self._start_rename(archive, member, entry.get_text())
                if response == "rename"
                else None
            ),
        )
        dialog.present(self)
        entry.grab_focus()  # o nome inteiro já vem selecionado

    def _start_rename(self, archive: Path, member: str, new_name: str) -> None:
        try:
            backend.check_new_name(new_name)
        except backend.ArchiveError as exc:
            self._show_error(str(exc))
            return
        password = self._password_for(archive)
        task = Task()
        task.id = f"rename-{uuid.uuid4().hex[:8]}"
        task.type = "rename"
        task.status = "pending"
        task.source = str(archive)
        task.message = _("Renomeando {old} → {new}").format(
            old=member.rstrip("/"), new=new_name.strip()
        )
        task.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        def worker(task: Task) -> None:
            cancel = threading.Event()
            task.set_cancel_event(cancel)
            try:
                backend.rename_in_archive(
                    archive, member, new_name, password=password, cancel=cancel
                )
            except backend.ArchiveError as exc:
                if isinstance(exc, backend.PasswordError):
                    GLib.idle_add(self._forget_password, archive)
                GLib.idle_add(self._task_queue.finish_task, task.id, str(exc))
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)
                GLib.idle_add(self._after_delete, archive)

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._status_message.set_text(_("Renomeando…"))
        self._refresh_state()

    def _after_delete(self, archive: Path) -> bool:
        """Recarrega; se o ``rar`` apagou o arquivo que ficou vazio, fecha-o."""
        if self._archive != archive:
            return False
        if archive.exists():
            self._reload()
        else:
            self._close_archive_now()
            self._status_message.set_text(
                _("{name} ficou vazio e foi removido.").format(name=archive.name)
            )
        return False

    def _create_sfx(self) -> None:
        """Abre diálogo para criar arquivo SFX."""
        dialog = CreateSFXDialog(self)
        dialog.present(self)

    def _start_extract(
        self,
        destination: Path,
        overwrite: str = "skip",
        *,
        archive: Path | None = None,
        members: list[str] | None = None,
        password: str | None = None,
    ) -> None:
        archive = archive or self._archive
        assert archive is not None
        if members is None:
            members = self._selected_members()

        # Create task
        task_id = f"extract-{uuid.uuid4().hex[:8]}"
        task = Task.new_extract(task_id, str(archive), str(destination))
        if password is None:
            password = self._password_for(archive)
        if members:
            task.message = f"Extraindo {len(members)} itens de {archive.name} → {destination}"

        # Add to queue with custom worker
        def worker(task: Task) -> None:
            cancel = threading.Event()
            task.set_cancel_event(cancel)
            try:
                backend.extract(
                    archive,
                    destination,
                    password=password,
                    members=members or None,
                    overwrite=overwrite,
                    on_progress=lambda fraction, message: GLib.idle_add(
                        self._safe_update_progress, task.id, fraction, message
                    ),
                    cancel=cancel,
                )
            except backend.ArchiveError as exc:
                if isinstance(exc, backend.PasswordError):
                    # Pergunta de novo na próxima vez.
                    GLib.idle_add(self._forget_password, archive)
                GLib.idle_add(self._task_queue.finish_task, task.id, str(exc))
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._progress.set_visible(True)
        self._progress.set_fraction(0.0)
        self._progress.set_text(_("Extraindo…"))
        self._status_message.set_text(_("Extraindo…"))
        self._refresh_state()

    def _selected_members(self) -> list[str]:
        """Nomes dos itens marcados; vazio significa 'extrair tudo'."""
        selection = self._selection.get_selection()
        if selection is None or selection.get_size() == 0:
            return []
        members: list[str] = []
        for index in range(self._sorted.get_n_items()):
            if selection.contains(index):
                item = self._selection.get_item(index)
                if item is not None:
                    members.append(item.name)
        return members

    # -------------------------------------------------------------- extras
    def _toast(self, message: str) -> None:
        self._toasts.add_toast(Adw.Toast.new(message))

    def _notify(self, summary: str, body: str = "") -> None:
        """Envia notificação do sistema (libnotify)."""
        try:
            notification = Notify.Notification.new(summary, body, "io.github.arkivo")
            notification.show()
        except Exception:
            pass  # Silently ignore notification failures

    def _show_error(self, message: str) -> None:
        dialog = Adw.AlertDialog(heading=_("Não foi possível concluir"))
        dialog.set_body(message)
        dialog.add_response("ok", _("OK"))
        dialog.set_default_response("ok")
        dialog.present(self)

    # ------------------------------------------------ preferências (F12-7)
    def set_large_icons(self, value: bool) -> None:
        self._large_icons = value
        self._prefs["large_icons"] = value
        prefs.save(self._prefs)
        self._apply_toolbar_icon_size()

    def set_column_visible(self, key: str, visible: bool) -> None:
        if key not in prefs.COLUMN_IDS:
            return
        self._prefs["visible_columns"][key] = visible
        prefs.save(self._prefs)
        self._apply_column_visibility()

    def set_show_hidden(self, value: bool) -> None:
        self._show_hidden = value
        self._prefs["show_hidden"] = value
        prefs.save(self._prefs)
        if self._archive is None:
            self._browse(self._browse_dir)

    def set_language_choice(self, choice: str) -> None:
        if choice not in prefs.LANGUAGES or choice == self._prefs.get("language"):
            return
        self._prefs["language"] = choice
        prefs.save(self._prefs)
        self._toast(_("O idioma muda na próxima vez que o Arkivo for aberto."))

    def _show_preferences(self) -> None:
        PreferencesDialog(self, self._prefs).present(self)

    def _toggle_icons(self) -> None:
        self.set_large_icons(not self._large_icons)
        self._toast(
            _("Ícones {size}").format(size=_("grandes") if self._large_icons else _("pequenos"))
        )

    def _on_show_column(self, _action, parameter: GLib.Variant) -> None:
        key = parameter.get_string()
        if key not in prefs.COLUMN_IDS:
            return
        visible = not self._prefs["visible_columns"].get(key, True)
        self.set_column_visible(key, visible)
        title = next(
            (column.get_title() for column, k in self._column_keys.items() if k == key), key
        )
        state = _("visível") if visible else _("oculta")
        self._toast(_("Coluna {name} {state}").format(name=title, state=state))

    def _on_close_request(self, *_args) -> bool:
        if self._nested and not self._closing_confirmed:
            # Sai de cada nível (perguntando sobre edições) e fecha de novo.
            self._leave_nested(self.close)
            return True
        if (
            not self._closing_confirmed
            and self._archive is not None
            and self._views.modified(self._archive)
        ):

            def close_now() -> None:
                self._closing_confirmed = True
                self.close()

            self._check_views(close_now, closing=True)
            return True  # segura o fechamento até a resposta
        self._views.cleanup()
        self._prefs["window_width"] = self.get_default_size()[0]
        self._prefs["window_height"] = self.get_default_size()[1]
        prefs.save(self._prefs)
        return False  # propagate

    def _show_find(self) -> None:
        """Show search entry and focus it."""
        if hasattr(self, "_search_entry"):
            self._search_entry.set_visible(True)
            self._search_entry.grab_focus()

    def _view_selected(self) -> None:
        """View selected file (same as Enter/Double-click)."""
        if self._archive is None:
            return
        selection = self._selection.get_selection()
        if selection and selection.get_size() == 1:
            for i in range(self._filter.get_n_items()):
                if selection.contains(i):
                    item = self._filter.get_item(i)
                    if item is not None:
                        if item.is_dir:
                            self._enter_directory(item.name)
                        else:
                            self._view_file(item.name)
                        break

    def _show_shortcuts(self) -> None:
        dialog = Adw.AlertDialog(heading=_("Atalhos de teclado"))
        dialog.set_body(
            "Ctrl+O\t" + _("Abrir arquivo") + "\n"
            "Ctrl+N\t" + _("Novo arquivo") + "\n"
            "Ctrl+W\t" + _("Fechar arquivo") + "\n"
            "Ctrl+Q\t" + _("Sair") + "\n"
            "Alt+E / Ctrl+E\t" + _("Extrair para…") + "\n"
            "Alt+A\t" + _("Adicionar ao arquivo") + "\n"
            "Alt+T\t" + _("Testar") + "\n"
            "Alt+V\t" + _("Ver") + "\n"
            "Del\t" + _("Excluir") + "\n"
            "Ctrl+F\t" + _("Localizar") + "\n"
            "Ctrl+A\t" + _("Selecionar tudo") + "\n"
            "F5\t" + _("Atualizar") + "\n"
            "F1\t" + _("Esta ajuda")
        )
        dialog.add_response("ok", _("OK"))
        dialog.present(self)

    def _show_about(self) -> None:
        dialog = Adw.AboutDialog(
            application_name="Arkivo",
            application_icon="io.github.arkivo",
            developer_name="WerneckLab",
            version=__version__,
            comments=_(
                "Frontend gráfico para rar, unrar e 7z no Linux.\nDesenvolvido por WerneckLab — https://lab.werneck.dev.br/"
            ),
            website="https://github.com/viniciuswerneck/arkivo",
        )
        dialog.add_link("WerneckLab", "https://lab.werneck.dev.br/")
        dialog.present(self)
