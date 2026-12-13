"""Painel e fila de tarefas: linhas, progresso e execução dos workers.

Parte da janela principal (F12-1): ``ArkivoWindow`` herda este mixin; o estado
(``self._archive``, ``self._store``...) é criado em ``ArkivoWindow.__init__``.
"""

from __future__ import annotations

import logging
import threading
import time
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

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from . import backend  # noqa: E402
from .i18n import _  # noqa: E402
from .task_queue import Task  # noqa: E402

if TYPE_CHECKING:
    from .window_base import WindowBase
else:
    WindowBase = object

log = logging.getLogger("arkivo.window")


class TasksMixin(WindowBase):
    """Painel e fila de tarefas: linhas, progresso e execução dos workers."""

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
        self._queue_job(kind, message, job, archive=archive, on_success=on_success)

    def _show_error_once(self, message: str) -> bool:
        """Para ``GLib.idle_add``: mostra o erro e não repete."""
        self._show_error(message)
        return False

    def _queue_job(
        self,
        kind: str,
        message: str,
        job: Callable[[threading.Event], None],
        *,
        archive: Path | None = None,
        on_success: Callable[[], None] | None = None,
    ) -> None:
        """Enfileira uma operação; com ``archive``, recarrega-o no fim.

        Uma falha aparece num diálogo de erro (além do painel de tarefas);
        cancelar não é falha.
        """
        task = Task()
        task.id = f"{kind}-{uuid.uuid4().hex[:8]}"
        task.type = kind
        task.status = "pending"
        task.source = str(archive) if archive is not None else ""
        task.message = message
        task.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        def worker(task: Task) -> None:
            cancel = threading.Event()
            task.set_cancel_event(cancel)
            try:
                job(cancel)
            except backend.ArchiveError as exc:
                error = str(exc)  # "exc" deixa de existir ao sair do except
                if isinstance(exc, backend.PasswordError) and archive is not None:
                    GLib.idle_add(self._forget_password, archive)
                GLib.idle_add(self._task_queue.finish_task, task.id, error)
                if not isinstance(exc, backend.CancelledError):
                    GLib.idle_add(self._show_error_once, error)
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)
                if archive is not None:
                    GLib.idle_add(self._after_delete, archive)
                if on_success is not None:
                    GLib.idle_add(lambda: on_success() and False)

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._status_message.set_text(message)
        self._refresh_state()
