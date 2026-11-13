"""Janela principal do Arkivo — layout inspirado no WinRAR."""

from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")
gi.require_version("Adw", "1")
gi.require_version("Notify", "0.7")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Notify, Pango  # noqa: E402

from . import __version__, backend, items, prefs  # noqa: E402
from .comment_dialog import CommentDialog  # noqa: E402
from .create_dialog import CreateArchiveDialog  # noqa: E402
from .i18n import _  # noqa: E402
from .prefs import DEFAULTS  # noqa: E402
from .properties_dialog import PropertiesDialog  # noqa: E402
from .repair_dialog import RepairArchiveDialog  # noqa: E402
from .sfx_dialog import CreateSFXDialog  # noqa: E402
from .task_queue import Task, TaskQueue  # noqa: E402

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
    "add": _("Adicionar ao arquivo (Fase 2)"),
    "wizard": _("Assistente"),
    "compare": _("Comparar arquivos"),
    "favorites": _("Favoritos"),
    "prefs": _("Preferências"),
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
        self._entries: list[backend.Entry] = []
        self._archive_root: list[backend.Entry] = []  # all entries from archive
        self._current_archive_path: str = ""  # current folder within archive
        self._busy = False
        self._tools = backend.detect_tools()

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
        self.connect("close-request", self._on_close_request)

    # ------------------------------------------------------------- ações
    def _build_actions(self) -> None:
        self._add_action("open", self._choose_archive)
        self._add_action("new", self._new_archive)
        self._add_action("add", self._new_archive)
        self._add_action("extract", self._choose_destination)
        self._add_action("extract-here", self._extract_here)
        self._add_action("test", self._test_archive)
        self._add_action("repair", self._repair_archive)
        self._add_action("comment", self._show_comment)
        self._add_action("delete", self._delete_selected)
        self._add_action("sfx", self._create_sfx)
        self._add_action("close", self._close_archive)
        self._add_action("quit", lambda: self.get_application().quit())
        self._add_action("select-all", self._select_all)
        self._add_action("refresh", self._reload)
        self._add_action("shortcuts", self._show_shortcuts)
        self._add_action("about", self._show_about)
        self._add_action("toggle-icons", self._toggle_icons)
        self._add_action("show-column", self._on_show_column)
        self._add_action("find", self._show_find)
        self._add_action("view", self._view_selected)
        self._add_action("info", self._show_info)

        for name in FUTURE_ACTIONS:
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
            "win.find": ["<Control>f"],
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

        file_menu = Gio.Menu()
        file_menu.append(_("Abrir…"), "win.open")
        file_menu.append(_("Novo arquivo…"), "win.new")
        file_menu.append(_("Fechar arquivo"), "win.close")
        file_menu.append(_("Sair"), "win.quit")
        menu.append_submenu(_("Arquivo"), file_menu)

        commands = Gio.Menu()
        commands.append(_("Adicionar…"), "win.add")
        commands.append(_("Extrair para…"), "win.extract")
        commands.append(_("Testar"), "win.test")
        commands.append(_("Reparar"), "win.repair")
        commands.append(_("Ver"), "win.view")
        commands.append(_("Excluir"), "win.delete")
        commands.append(_("Localizar…"), "win.find")
        commands.append(_("Assistente"), "win.wizard")
        menu.append_submenu(_("Comandos"), commands)

        tools = Gio.Menu()
        tools.append(_("Comentário…"), "win.comment")
        tools.append(_("Gerar SFX…"), "win.sfx")
        tools.append(_("Informações"), "win.info")
        tools.append(_("Comparar arquivos"), "win.compare")
        menu.append_submenu(_("Ferramentas"), tools)

        favorites = Gio.Menu()
        favorites.append(_("Adicionar aos favoritos"), "win.favorites")
        menu.append_submenu(_("Favoritos"), favorites)

        options = Gio.Menu()
        options.append(_("Ícones grandes"), "win.toggle-icons")
        options.append(_("Coluna: Tamanho"), "win.show-column::Tamanho")
        options.append(_("Coluna: Compactado"), "win.show-column::Compactado")
        options.append(_("Coluna: Modificado"), "win.show-column::Modificado")
        options.append(_("Coluna: CRC32"), "win.show-column::CRC32")
        options.append(_("Coluna: Método"), "win.show-column::Método")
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
            _("Nome"), self._name_factory(), items.compare_names, expand=True, key="Nome"
        )
        self._add_column(
            _("Tamanho"),
            self._text_factory("size_text", numeric=True),
            items.compare_sizes,
            width=100,
            key="Tamanho",
        )
        self._add_column(
            _("Compactado"),
            self._text_factory("packed_text", numeric=True),
            items.compare_packed,
            width=100,
            key="Compactado",
        )
        self._add_column(
            _("Modificado"),
            self._text_factory("mtime"),
            items.compare_mtime,
            width=140,
            key="Modificado",
        )
        self._add_column(
            _("CRC32"), self._text_factory("crc"), items.compare_crc, width=95, key="CRC32"
        )
        self._add_column(
            _("Método"),
            self._text_factory("method"),
            items.compare_method,
            width=90,
            visible=False,
            key="Método",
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
        menu.append(_("Extrair para…"), "win.extract")
        menu.append(_("Extrair aqui"), "win.extract-here")
        menu.append(_("Ver"), "win.view")
        menu.append(_("Abrir com…"), "win.view")
        menu.append(_("Testar"), "win.test")
        menu.append(_("Reparar"), "win.repair")
        menu.append(_("Excluir"), "win.delete")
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
        selection = self._selection.get_selection()
        has_selection = has_archive and selection is not None and selection.get_size() > 0
        has_single_selection = (
            has_archive and selection is not None and selection.get_size() == 1
        )

        enabled = {
            "open": not has_active_task,
            "extract": can_work and self._tools.can_extract,
            "extract-here": can_work and self._tools.can_extract,
            "test": can_work and self._tools.can_extract,
            "repair": can_work and is_rar and self._tools.rar is not None,
            "comment": can_work and is_rar and self._tools.rar is not None,
            "delete": can_work and has_selection and is_rar and self._tools.rar is not None,
            "sfx": not has_active_task and self._tools.rar is not None,
            "close": can_work,
            "refresh": can_work,
            "select-all": can_work,
            "info": can_work and has_single_selection,
        }
        for name in (
            *FUTURE_ACTIONS,
            "quit",
            "about",
            "shortcuts",
            "toggle-icons",
            "show-column",
            "find",
            "view",
            "add",
        ):
            enabled.setdefault(name, name in ("quit", "about", "shortcuts"))
        for name, value in enabled.items():
            action = self.lookup_action(name)
            if action is not None:
                action.set_enabled(bool(value))

        self._stack.set_visible_child_name("list" if has_archive else "empty")
        if archive is not None:
            total = sum(e.size for e in self._entries if not e.is_dir)
            files = sum(1 for e in self._entries if not e.is_dir)
            packed = sum(e.packed_size or 0 for e in self._entries if not e.is_dir)
            self._title.set_title(archive.name)
            self._title.set_subtitle(
                f"{files} {_('arquivo') if files == 1 else _('arquivos')} · {backend.format_size(total)}"
            )
            self._address.set_text(str(archive))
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
            self._title.set_subtitle(_("Nenhum arquivo aberto"))
            self._address.set_text(_("Nenhum arquivo aberto"))
            self._status_items.set_text(_("Nenhum arquivo aberto"))
            self._status_selection.set_text("")
            self._status_message.set_text("")

    def _update_selection_label(self) -> None:
        if self._archive is None:
            return
        selection = self._selection.get_selection()
        count = selection.get_size() if selection is not None else 0
        if not count:
            self._status_selection.set_text("")
            return

        total = 0
        for index in range(self._sorted.get_n_items()):
            if not selection.contains(index):
                continue
            item = self._selection.get_item(index)
            if item is not None and not item.is_dir:
                total += item.size
        self._status_selection.set_text(
            _("{count} selecionado(s), {size}").format(count=count, size=backend.format_size(total))
        )

    def _on_selection_changed(self, *_args) -> None:
        self._update_selection_label()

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
            threading.Thread(target=lambda: task._worker(task), daemon=True).start()

    def _safe_update_progress(self, task_id: str, fraction: float | None, message: str) -> None:
        """Safely update progress, handling None fraction."""
        if fraction is not None:
            self._task_queue.update_progress(task_id, fraction, message)
        else:
            # Just update message for pulse
            task = self._task_queue._find_task(task_id)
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

    def load_archive(self, path: Path) -> None:
        try:
            entries = backend.list_entries(path)
        except backend.ArchiveError as exc:
            self._show_error(str(exc))
            return

        self._archive = path
        self._entries = entries  # update entries for status bar
        self._archive_root = entries  # store all entries
        self._current_archive_path = ""  # start at root
        self._fill_list(entries)
        self._apply_archive_filter()
        self._refresh_state()
        self._toast(_("{name} aberto").format(name=path.name))

    def _fill_list(self, entries: list[backend.Entry]) -> None:
        new_items = [items.EntryItem.from_entry(entry) for entry in entries]
        self._store.splice(0, self._store.get_n_items(), new_items)
        self._selection.unselect_all()

    def _apply_archive_filter(self) -> None:
        """Apply folder navigation and search filter to the archive entries."""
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
            if self._current_archive_path:
                self._address.set_text(f"{self._archive.name} › {self._current_archive_path}")
                self._up_button.set_visible(True)
            else:
                self._address.set_text(str(self._archive))
                self._up_button.set_visible(False)
        else:
            self._address.set_text(_("Nenhum arquivo aberto"))
            self._up_button.set_visible(False)

    def _on_search_changed(self, _entry) -> None:
        self._apply_archive_filter()
        self._search_entry.set_visible(True)

    def _on_row_activated(self, _view, position: int) -> None:
        """Handle double-click / Enter on a row."""
        if self._archive is None:
            return
        item = self._filter.get_item(position)
        if item is None:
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
        if keyval == Gdk.KEY_BackSpace and self._current_archive_path:
            self._go_up_directory()
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and self._archive is not None:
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
        """Navigate up one level in the archive."""
        if not self._current_archive_path:
            return
        # Remove trailing slash and find parent
        path = self._current_archive_path.rstrip("/")
        if "/" in path:
            self._current_archive_path = path.rsplit("/", 1)[0] + "/"
        else:
            self._current_archive_path = ""
        self._apply_archive_filter()

    def _view_file(self, file_name: str) -> None:
        """Extract file to temp and open with default application."""
        if self._archive is None:
            return
        import shutil
        import tempfile

        temp_dir = Path(tempfile.mkdtemp(prefix="arkivo-view-"))
        try:
            backend.extract(self._archive, temp_dir, members=[file_name])
            extracted = temp_dir / file_name
            if extracted.is_file():
                import subprocess

                subprocess.Popen(["xdg-open", str(extracted)], start_new_session=True)
            else:
                self._toast(_("Não foi possível abrir o arquivo"))
        except Exception as e:
            self._show_error(_("Erro ao abrir: {error}").format(error=e))
        finally:
            # Clean up after a delay
            GLib.timeout_add_seconds(30, lambda: shutil.rmtree(temp_dir, ignore_errors=True))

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

    def _reload(self) -> None:
        if self._archive is not None:
            self.load_archive(self._archive)

    def _close_archive(self) -> None:
        self._archive = None
        self._entries = []
        self._store.remove_all()
        self._refresh_state()

    def _select_all(self) -> None:
        if self._archive is None:
            return
        if self._store.get_n_items() == 0:
            return
        self._selection.select_all()

    def _on_drop(self, _target, value: Gdk.FileList, _x: float, _y: float) -> bool:
        files = value.get_files()
        if not files:
            return False
        path = files[0].get_path()
        if path is None:
            return False
        self.load_archive(Path(path))
        return True

    # ------------------------------------------------------------- extrair
    def _choose_destination(self) -> None:
        if self._archive is None or self._busy:
            return

        dialog = Gtk.FileDialog()
        dialog.set_title(_("Escolha a pasta de destino"))
        dialog.set_modal(True)
        dialog.select_folder(self, None, self._on_destination_chosen)

    def _extract_here(self) -> None:
        if self._archive is None or self._busy:
            return
        self._start_extract(self._archive.parent)

    def _test_archive(self) -> None:
        """Testa a integridade do arquivo aberto."""
        if self._archive is None or self._busy:
            return
        archive = self._archive

        # Create task
        task_id = f"test-{uuid.uuid4().hex[:8]}"
        task = Task.new_test(task_id, str(archive))

        # Add to queue with custom worker
        def worker(task: Task) -> None:
            cancel = threading.Event()
            task.set_cancel_event(cancel)
            try:
                # Use unrar t or 7z t to test integrity
                tools = backend.detect_tools()
                if tools.unrar and (backend.is_rar(archive) or not tools.sevenzip):
                    cmd = [tools.unrar, "t"]
                    cmd.append("-p-")
                    cmd += ["--", str(archive)]
                elif tools.sevenzip:
                    cmd = [tools.sevenzip, "t", "-y"]
                    cmd.append("-p-")
                    cmd.append(str(archive))
                else:
                    raise backend.ArchiveError("Instale 'unrar' ou '7z' para testar arquivos.")

                def on_progress(fraction, message):
                    GLib.idle_add(self._safe_update_progress, task.id, fraction, message)

                backend._run(cmd, on_progress=on_progress, cancel=cancel)
            except backend.ArchiveError as exc:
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
        """Remove itens selecionados do arquivo RAR."""
        if self._archive is None:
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
                    on_progress=lambda frac, msg: GLib.idle_add(
                        self._safe_update_progress, task.id, frac, msg
                    ),
                    cancel=cancel,
                )
            except backend.ArchiveError as exc:
                GLib.idle_add(self._task_queue.finish_task, task.id, str(exc))
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)
                # Reload archive after deletion
                GLib.idle_add(self._reload)

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._progress.set_visible(True)
        self._progress.set_fraction(0.0)
        self._progress.set_text(_("Excluindo…"))
        self._status_message.set_text(_("Excluindo…"))
        self._refresh_state()

    def _create_sfx(self) -> None:
        """Abre diálogo para criar arquivo SFX."""
        dialog = CreateSFXDialog(self)
        dialog.present(self)

    def _on_destination_chosen(self, dialog: Gtk.FileDialog, result) -> None:
        try:
            folder = dialog.select_folder_finish(result)
        except GLib.Error:
            return
        if folder is None or folder.get_path() is None:
            return
        self._start_extract(Path(folder.get_path()))

    def _start_extract(self, destination: Path) -> None:
        assert self._archive is not None
        archive = self._archive
        members = self._selected_members()

        # Create task
        task_id = f"extract-{uuid.uuid4().hex[:8]}"
        task = Task.new_extract(task_id, str(archive), str(destination))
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
                    members=members or None,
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

    def _toggle_icons(self) -> None:
        self._large_icons = not self._large_icons
        self._prefs["large_icons"] = self._large_icons
        prefs.save(self._prefs)
        self._apply_toolbar_icon_size()
        self._toast(
            _("Ícones {size}").format(size=_("grandes") if self._large_icons else _("pequenos"))
        )

    def _on_show_column(self, _action, parameter: GLib.Variant) -> None:
        column_name = parameter.get_string()
        visible_map = self._prefs["visible_columns"]
        visible_map[column_name] = not visible_map.get(column_name, True)
        prefs.save(self._prefs)
        self._apply_column_visibility()
        state = _("visível") if visible_map[column_name] else _("oculta")
        self._toast(_("Coluna {name} {state}").format(name=column_name, state=state))

    def _on_close_request(self, *_args) -> bool:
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
