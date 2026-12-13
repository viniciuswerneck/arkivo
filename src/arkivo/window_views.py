"""Ver itens no aplicativo padrão e gravar de volta as edições (F16-4).

Parte da janela principal (F12-1): ``ArkivoWindow`` herda este mixin; o estado
(``self._archive``, ``self._store``...) é criado em ``ArkivoWindow.__init__``.
"""

from __future__ import annotations

import logging
import threading
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")
gi.require_version("Adw", "1")
gi.require_version("Notify", "0.7")

from gi.repository import Adw, GLib  # noqa: E402

from . import backend  # noqa: E402
from .i18n import _  # noqa: E402
from .properties_dialog import PropertiesDialog  # noqa: E402
from .task_queue import Task  # noqa: E402
from .viewer import OpenedItem  # noqa: E402
from .window_common import (  # noqa: E402
    _is_archive_name,
)

if TYPE_CHECKING:
    from .window_base import WindowBase
else:
    WindowBase = object

log = logging.getLogger("arkivo.window")


class ViewsMixin(WindowBase):
    """Ver itens no aplicativo padrão e gravar de volta as edições (F16-4)."""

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
