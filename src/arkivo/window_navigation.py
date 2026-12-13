"""Pastas internas, arquivos aninhados, busca e o modo navegador de pastas (F16-12).

Parte da janela principal (F12-1): ``ArkivoWindow`` herda este mixin; o estado
(``self._archive``, ``self._store``...) é criado em ``ArkivoWindow.__init__``.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")
gi.require_version("Adw", "1")
gi.require_version("Notify", "0.7")

from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from . import backend, items  # noqa: E402
from .i18n import _  # noqa: E402
from .window_common import (  # noqa: E402
    _NestedLevel,
)

if TYPE_CHECKING:
    from .window_base import WindowBase
else:
    WindowBase = object

log = logging.getLogger("arkivo.window")


class NavigationMixin(WindowBase):
    """Pastas internas, arquivos aninhados, busca e o modo navegador de pastas (F16-12)."""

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

    def _show_find(self) -> None:
        """Show search entry and focus it."""
        if hasattr(self, "_search_entry"):
            self._search_entry.set_visible(True)
            self._search_entry.grab_focus()
