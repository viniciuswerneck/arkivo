"""Preferências (F12-7), ícones, colunas, atalhos e "Sobre".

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

from gi.repository import Adw, GLib  # noqa: E402

from . import __version__, prefs  # noqa: E402
from .i18n import _  # noqa: E402
from .preferences_dialog import PreferencesDialog  # noqa: E402

if TYPE_CHECKING:
    from .window_base import WindowBase
else:
    WindowBase = object

log = logging.getLogger("arkivo.window")


class OptionsMixin(WindowBase):
    """Preferências (F12-7), ícones, colunas, atalhos e "Sobre"."""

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
