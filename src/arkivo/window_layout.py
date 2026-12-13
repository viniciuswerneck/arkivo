"""Menus, barra de ferramentas, barra de endereço e barra de status.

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

from gi.repository import Gio, Gtk, Pango  # noqa: E402

from .i18n import _  # noqa: E402

if TYPE_CHECKING:
    from .window_base import WindowBase
else:
    WindowBase = object

log = logging.getLogger("arkivo.window")


class LayoutMixin(WindowBase):
    """Menus, barra de ferramentas, barra de endereço e barra de status."""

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
