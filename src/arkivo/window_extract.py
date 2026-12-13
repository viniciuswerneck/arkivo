"""Extrair e testar: destino, "Extrair aqui", "Extrair para nome/", sobrescrita e execução.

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

from gi.repository import Adw, Gio, GLib  # noqa: E402

from . import backend  # noqa: E402
from .i18n import _  # noqa: E402
from .task_queue import Task  # noqa: E402

if TYPE_CHECKING:
    from .window_base import WindowBase
else:
    WindowBase = object

log = logging.getLogger("arkivo.window")


class ExtractMixin(WindowBase):
    """Extrair e testar: destino, "Extrair aqui", "Extrair para nome/", sobrescrita e execução."""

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
