"""Comandos sobre o arquivo aberto: reparar, comentar, excluir, renomear, SFX, proteger, bloquear e converter.

Parte da janela principal (F12-1): ``ArkivoWindow`` herda este mixin; o estado
(``self._archive``, ``self._store``...) é criado em ``ArkivoWindow.__init__``.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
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
from .comment_dialog import CommentDialog  # noqa: E402
from .i18n import _  # noqa: E402
from .repair_dialog import RepairArchiveDialog  # noqa: E402
from .sfx_dialog import CreateSFXDialog  # noqa: E402
from .task_queue import Task  # noqa: E402

if TYPE_CHECKING:
    from .window_base import WindowBase
else:
    WindowBase = object

log = logging.getLogger("arkivo.window")


_FORMAT_LABELS = {
    "rar": "RAR",
    "zip": "ZIP",
    "7z": "7z",
    "tar.gz": "tar.gz",
    "tar.bz2": "tar.bz2",
    "tar.xz": "tar.xz",
}


class CommandsMixin(WindowBase):
    """Comandos sobre o arquivo aberto: reparar, comentar, excluir, renomear, SFX, proteger, bloquear e converter."""

    def _protect_archive(self) -> None:
        """``Alt+P``: acrescenta registro de recuperação (3%, como o WinRAR)."""
        archive = self._archive
        if archive is None or not backend.is_rar(archive) or self._nested:
            return
        password = self._password_for(archive)
        self._queue_archive_job(
            "protect",
            _("Protegendo {name}").format(name=archive.name),
            lambda cancel: backend.protect_archive(archive, password=password, cancel=cancel),
            on_success=lambda: self._toast(_("Registro de recuperação adicionado.")),
        )

    def _lock_archive(self) -> None:
        """``Alt+L``: bloqueia o RAR, depois de confirmar (não tem volta)."""
        archive = self._archive
        if archive is None or not backend.is_rar(archive) or self._nested:
            return
        dialog = Adw.AlertDialog(
            heading=_("Bloquear arquivo"),
            body=_(
                "Depois de bloqueado, {name} não pode mais ser alterado: não será "
                "possível adicionar, excluir, renomear, comentar nem proteger. "
                "Isso não pode ser desfeito."
            ).format(name=archive.name),
        )
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("lock", _("Bloquear"))
        dialog.set_response_appearance("lock", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect(
            "response",
            lambda _d, response: self._start_lock(archive) if response == "lock" else None,
        )
        dialog.present(self)

    def _start_lock(self, archive: Path) -> None:
        if self._archive != archive:
            return
        password = self._password_for(archive)
        self._queue_archive_job(
            "lock",
            _("Bloqueando {name}").format(name=archive.name),
            lambda cancel: backend.lock_archive(archive, password=password, cancel=cancel),
            on_success=lambda: self._toast(_("Arquivo bloqueado.")),
        )

    def _convert_formats(self) -> list[str]:
        """Formatos que as ferramentas instaladas conseguem criar."""
        available = []
        for fmt in backend.CONVERT_FORMATS:
            if fmt == "rar" and self._tools.rar is None:
                continue
            if fmt in ("zip", "7z") and self._tools.sevenzip is None:
                continue
            available.append(fmt)
        return available

    @staticmethod
    def _converted_name(archive: Path, fmt: str) -> Path:
        base = backend.default_extract_dir(archive).name
        return archive.parent / f"{base}.{fmt}"

    def _convert_archive(self) -> None:
        """``Alt+Q``: converte o arquivo aberto para outro formato (ao lado)."""
        archive = self._archive
        formats = self._convert_formats()
        if archive is None or self._nested or not formats:
            return
        current = backend.default_extract_dir(archive)
        suffix = archive.name[len(current.name) :].lower().lstrip(".")
        choices = [f for f in formats if f != suffix] or formats
        dropdown = Gtk.DropDown.new_from_strings([_FORMAT_LABELS[f] for f in choices])
        dropdown.update_property([Gtk.AccessibleProperty.LABEL], [_("Formato")])
        target = Gtk.Label(xalign=0.0, wrap=True, selectable=True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.append(dropdown)
        box.append(target)

        def chosen() -> str:
            return choices[dropdown.get_selected()]

        def update(*_args: object) -> None:
            dest = self._converted_name(archive, chosen())
            target.set_text(_("Será criado: {name}").format(name=dest.name))
            dialog.set_response_enabled("convert", not dest.exists())
            if dest.exists():
                target.set_text(_("Já existe {name}.").format(name=dest.name))

        dialog = Adw.AlertDialog(
            heading=_("Converter arquivo"),
            body=_("Converter {name} para:").format(name=archive.name),
            extra_child=box,
        )
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("convert", _("Converter"))
        dialog.set_response_appearance("convert", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("convert")
        dialog.set_close_response("cancel")
        dropdown.connect("notify::selected", update)
        update()
        dialog.connect(
            "response",
            lambda _d, response: (
                self._start_convert(archive, chosen()) if response == "convert" else None
            ),
        )
        dialog.present(self)

    def _start_convert(self, archive: Path, fmt: str) -> None:
        if self._archive != archive:
            return
        dest = self._converted_name(archive, fmt)
        password = self._password_for(archive)
        self._queue_archive_job(
            "convert",
            _("Convertendo {name} → {dest}").format(name=archive.name, dest=dest.name),
            lambda cancel: backend.convert_archive(
                archive, dest, fmt, password=password, cancel=cancel
            ),
            on_success=lambda: self._toast(_("Criado {name}.").format(name=dest.name)),
        )

    def _repair_archive(self) -> None:
        """``Alt+R``: o diálogo coleta os ``.rev``; o reparo roda na fila."""
        archive = self._archive
        if archive is None:
            return
        dialog = RepairArchiveDialog(self, archive)
        dialog.connect(
            "response",
            lambda d, response: (
                self._start_repair(archive, d.get_recovery_volumes())
                if response == "repair"
                else None
            ),
        )
        dialog.present(self)

    def _start_repair(self, archive: Path, volumes: list[Path]) -> None:
        if self._archive != archive:
            return
        result: list[Path | None] = []

        def done() -> None:
            repaired = result[0] if result else None
            if repaired is not None:
                self._toast(_("Arquivo reparado: {name}").format(name=repaired.name))
            else:
                self._toast(_("Reparação concluída"))

        self._queue_archive_job(
            "repair",
            _("Reparando {name}").format(name=archive.name),
            lambda cancel: result.append(
                backend.repair_archive(
                    archive, recovery_volumes=[str(v) for v in volumes], cancel=cancel
                )
            ),
            on_success=done,
        )

    def _show_comment(self) -> None:
        """``Alt+C``: o diálogo mostra e edita; gravar roda na fila."""
        archive = self._archive
        if archive is None:
            return
        dialog = CommentDialog(self, archive)
        dialog.connect(
            "response",
            lambda d, response: (
                self._start_comment(archive, d.get_text()) if response == "save" else None
            ),
        )
        dialog.present(self)

    def _start_comment(self, archive: Path, comment: str) -> None:
        if self._archive != archive:
            return
        self._queue_archive_job(
            "comment",
            _("Salvando comentário de {name}").format(name=archive.name),
            lambda cancel: backend.set_comment(archive, comment, cancel=cancel),
            on_success=lambda: self._toast(_("Comentário salvo")),
        )

    def _delete_selected(self) -> None:
        """``Del``: remove os itens selecionados (RAR, ZIP, 7z, tar)."""
        if self._archive is None or not backend.can_remove_from(self._archive, self._tools):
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
        password = self._password_for(archive)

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
                    password=password,
                    on_progress=lambda frac, msg: GLib.idle_add(
                        self._safe_update_progress, task.id, frac, msg
                    ),
                    cancel=cancel,
                )
            except backend.ArchiveError as exc:
                if isinstance(exc, backend.PasswordError):
                    GLib.idle_add(self._forget_password, archive)
                GLib.idle_add(self._task_queue.finish_task, task.id, str(exc))
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)
                GLib.idle_add(self._after_delete, archive)

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._progress.set_visible(True)
        self._progress.set_fraction(0.0)
        self._progress.set_text(_("Excluindo…"))
        self._status_message.set_text(_("Excluindo…"))
        self._refresh_state()

    def _rename_selected(self) -> None:
        """``F2``: renomeia o item selecionado (pastas levam o conteúdo)."""
        archive = self._archive
        members = self._selected_members()
        if archive is None or len(members) != 1 or self._nested:
            return
        if not backend.can_remove_from(archive, self._tools):
            return
        member = members[0]
        current = member.rstrip("/").rsplit("/", 1)[-1]

        entry = Gtk.Entry(text=current, activates_default=True, hexpand=True)
        entry.update_property([Gtk.AccessibleProperty.LABEL], [_("Novo nome")])
        dialog = Adw.AlertDialog(
            heading=_("Renomear"),
            body=_("Novo nome para “{name}”:").format(name=current),
            extra_child=entry,
        )
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("rename", _("Renomear"))
        dialog.set_response_appearance("rename", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("rename")
        dialog.set_close_response("cancel")

        def on_changed(_entry: Gtk.Entry) -> None:
            text = entry.get_text().strip()
            dialog.set_response_enabled(
                "rename", bool(text) and text != current and "/" not in text
            )

        entry.connect("changed", on_changed)
        on_changed(entry)
        dialog.connect(
            "response",
            lambda _d, response: (
                self._start_rename(archive, member, entry.get_text())
                if response == "rename"
                else None
            ),
        )
        dialog.present(self)
        entry.grab_focus()  # o nome inteiro já vem selecionado

    def _start_rename(self, archive: Path, member: str, new_name: str) -> None:
        try:
            backend.check_new_name(new_name)
        except backend.ArchiveError as exc:
            self._show_error(str(exc))
            return
        password = self._password_for(archive)
        task = Task()
        task.id = f"rename-{uuid.uuid4().hex[:8]}"
        task.type = "rename"
        task.status = "pending"
        task.source = str(archive)
        task.message = _("Renomeando {old} → {new}").format(
            old=member.rstrip("/"), new=new_name.strip()
        )
        task.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        def worker(task: Task) -> None:
            cancel = threading.Event()
            task.set_cancel_event(cancel)
            try:
                backend.rename_in_archive(
                    archive, member, new_name, password=password, cancel=cancel
                )
            except backend.ArchiveError as exc:
                if isinstance(exc, backend.PasswordError):
                    GLib.idle_add(self._forget_password, archive)
                GLib.idle_add(self._task_queue.finish_task, task.id, str(exc))
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)
                GLib.idle_add(self._after_delete, archive)

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._status_message.set_text(_("Renomeando…"))
        self._refresh_state()

    def _after_delete(self, archive: Path) -> bool:
        """Recarrega; se o ``rar`` apagou o arquivo que ficou vazio, fecha-o."""
        if self._archive != archive:
            return False
        if archive.exists():
            self._reload()
        else:
            self._close_archive_now()
            self._status_message.set_text(
                _("{name} ficou vazio e foi removido.").format(name=archive.name)
            )
        return False

    def _create_sfx(self) -> None:
        """``Alt+S``: o diálogo coleta as opções; a criação roda na fila."""
        dialog = CreateSFXDialog(self)
        dialog.connect(
            "response",
            lambda d, response: self._start_sfx(d.get_options()) if response == "create" else None,
        )
        dialog.present(self)

    def _start_sfx(self, options: dict | None) -> None:
        if options is None:
            return
        target: Path = options.pop("archive")
        sources = options.pop("sources")
        self._queue_job(
            "sfx",
            _("Criando {name}").format(name=target.name),
            lambda cancel: backend.create_sfx(target, sources, cancel=cancel, **options),
            on_success=lambda: self._toast(_("SFX criado: {name}").format(name=target.name)),
        )
