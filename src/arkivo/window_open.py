"""Abrir, criar, recarregar e fechar arquivos; senhas da sessão.

Parte da janela principal (F12-1): ``ArkivoWindow`` herda este mixin; o estado
(``self._archive``, ``self._store``...) é criado em ``ArkivoWindow.__init__``.
"""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")
gi.require_version("Adw", "1")
gi.require_version("Notify", "0.7")

from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from . import backend  # noqa: E402
from .create_dialog import CreateArchiveDialog  # noqa: E402
from .i18n import _  # noqa: E402
from .task_queue import Task  # noqa: E402
from .window_common import (  # noqa: E402
    ARCHIVE_PATTERNS,
)

if TYPE_CHECKING:
    from .window_base import WindowBase
else:
    WindowBase = object

log = logging.getLogger("arkivo.window")


class OpenMixin(WindowBase):
    """Abrir, criar, recarregar e fechar arquivos; senhas da sessão."""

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
