"""Diálogo de Preferências (F12-7).

Cada mudança vale na hora (a janela é avisada) e é gravada em
``~/.config/arkivo/config.json``; só o idioma pede para reabrir o Arkivo, porque
os textos já desenhados não são refeitos.
"""

from __future__ import annotations

from typing import Protocol

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk  # noqa: E402

from . import prefs  # noqa: E402
from .i18n import _  # noqa: E402


class PreferencesTarget(Protocol):
    """O que o diálogo precisa da janela."""

    def set_large_icons(self, value: bool) -> None: ...

    def set_column_visible(self, key: str, visible: bool) -> None: ...

    def set_show_hidden(self, value: bool) -> None: ...

    def set_language_choice(self, choice: str) -> None: ...


def column_titles() -> dict[str, str]:
    """Títulos (traduzidos) das colunas que podem ser escondidas."""
    return {
        "size": _("Tamanho"),
        "packed": _("Compactado"),
        "modified": _("Modificado"),
        "crc": _("CRC32"),
        "method": _("Método"),
    }


def language_labels() -> dict[str, str]:
    return {
        "system": _("Idioma do sistema"),
        "pt_BR": "Português (Brasil)",
        "en": "English",
    }


class PreferencesDialog(Adw.PreferencesDialog):
    __gtype_name__ = "ArkivoPreferencesDialog"

    def __init__(self, target: PreferencesTarget, current: dict, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_title(_("Preferências"))
        self._target = target
        self.switches: dict[str, Adw.SwitchRow] = {}

        page = Adw.PreferencesPage(title=_("Geral"), icon_name="preferences-system-symbolic")
        self.add(page)

        look = Adw.PreferencesGroup(title=_("Aparência"))
        page.add(look)
        icons = self._switch(
            "large_icons",
            _("Ícones grandes"),
            _("Botões maiores na barra de ferramentas"),
            current["large_icons"],
        )
        icons.connect("notify::active", lambda row, _p: target.set_large_icons(row.get_active()))
        look.add(icons)

        columns = Adw.PreferencesGroup(
            title=_("Colunas"), description=_("O que aparece na lista de itens")
        )
        page.add(columns)
        visible = current["visible_columns"]
        for key, title in column_titles().items():
            row = self._switch(f"column:{key}", title, None, visible.get(key, True))
            row.connect(
                "notify::active",
                lambda r, _p, key=key: target.set_column_visible(key, r.get_active()),
            )
            columns.add(row)

        browser = Adw.PreferencesGroup(
            title=_("Navegador de pastas"),
            description=_("A lista mostrada quando nenhum arquivo está aberto"),
        )
        page.add(browser)
        hidden = self._switch(
            "show_hidden",
            _("Mostrar itens ocultos"),
            _("Arquivos e pastas cujo nome começa com ponto"),
            current["show_hidden"],
        )
        hidden.connect("notify::active", lambda row, _p: target.set_show_hidden(row.get_active()))
        browser.add(hidden)

        language = Adw.PreferencesGroup(title=_("Idioma"))
        page.add(language)
        labels = language_labels()
        self.language_row = Adw.ComboRow(
            title=_("Idioma da interface"),
            subtitle=_("Vale na próxima vez que o Arkivo for aberto"),
            model=Gtk.StringList.new(list(labels.values())),
        )
        self.language_row.set_selected(list(labels).index(current["language"]))
        self.language_row.connect(
            "notify::selected",
            lambda row, _p: target.set_language_choice(prefs.LANGUAGES[row.get_selected()]),
        )
        language.add(self.language_row)

    def _switch(self, key: str, title: str, subtitle: str | None, active: bool) -> Adw.SwitchRow:
        row = Adw.SwitchRow(title=title)
        if subtitle:
            row.set_subtitle(subtitle)
        row.set_active(bool(active))
        self.switches[key] = row
        return row
