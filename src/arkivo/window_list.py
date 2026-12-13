"""A lista de itens: colunas, células, menu de contexto e seleção.

Parte da janela principal (F12-1): ``ArkivoWindow`` herda este mixin; o estado
(``self._archive``, ``self._store``...) é criado em ``ArkivoWindow.__init__``.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")
gi.require_version("Adw", "1")
gi.require_version("Notify", "0.7")

from gi.repository import Adw, Gdk, Gio, Gtk, Pango  # noqa: E402

from . import backend, items  # noqa: E402
from .i18n import _  # noqa: E402
from .prefs import DEFAULTS  # noqa: E402

if TYPE_CHECKING:
    from .window_base import WindowBase
else:
    WindowBase = object

log = logging.getLogger("arkivo.window")


class ListMixin(WindowBase):
    """A lista de itens: colunas, células, menu de contexto e seleção."""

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
        self,
        gesture: Gtk.GestureClick,
        _n_press: int,
        x: float,
        y: float,
        list_item: Gtk.ListItem,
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

    def _fill_list(self, entries: list[backend.Entry]) -> None:
        new_items = [items.EntryItem.from_entry(entry) for entry in entries]
        self._store.splice(0, self._store.get_n_items(), new_items)
        self._selection.unselect_all()

    def _select_all(self) -> None:
        if self._archive is None:
            return
        if self._store.get_n_items() == 0:
            return
        self._selection.select_all()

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
