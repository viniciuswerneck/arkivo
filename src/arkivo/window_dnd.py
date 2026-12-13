"""Arrastar para fora (extrai ao soltar), soltar na janela e adicionar itens.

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

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import backend  # noqa: E402
from .i18n import _  # noqa: E402
from .task_queue import Task  # noqa: E402
from .window_common import (  # noqa: E402
    _looks_like_archive,
)

if TYPE_CHECKING:
    from .window_base import WindowBase
else:
    WindowBase = object

log = logging.getLogger("arkivo.window")


class _ExtractOnDrop(Gdk.ContentProvider):
    """Conteúdo de um arraste da lista (F16-6): uma lista de arquivos que só é
    extraída quando o destino (Nautilus, área de trabalho…) pede os dados.

    Assim, começar a arrastar não trava nada nem extrai à toa: a extração
    roda numa thread no momento em que o usuário solta. O resultado fica em
    cache, para um segundo pedido do mesmo arraste não extrair de novo.
    """

    __gtype_name__ = "ArkivoExtractOnDrop"
    MIME = "text/uri-list"

    def __init__(
        self,
        stage: Callable[[], list[Path]],
        on_start: Callable[[], None] | None = None,
        on_done: Callable[[str | None], None] | None = None,
    ) -> None:
        super().__init__()
        self._stage = stage
        self._on_start = on_start
        self._on_done = on_done
        self._paths: list[Path] | None = None
        self._lock = threading.Lock()

    def do_ref_formats(self) -> Gdk.ContentFormats:
        builder = Gdk.ContentFormatsBuilder()
        builder.add_mime_type(self.MIME)
        return builder.to_formats()

    def _staged_paths(self) -> list[Path]:
        with self._lock:
            if self._paths is None:
                self._paths = self._stage()
            return self._paths

    def do_write_mime_type_async(
        self, mime_type, stream, _priority, cancellable, callback, data=None
    ) -> None:
        task = Gio.Task.new(self, cancellable, callback, data)
        if mime_type != self.MIME:
            task.return_error(
                GLib.Error.new_literal(
                    Gio.io_error_quark(),
                    f"Formato não suportado: {mime_type}",
                    int(Gio.IOErrorEnum.NOT_SUPPORTED),
                )
            )
            return
        if self._on_start is not None and self._paths is None:
            self._on_start()

        def finish(paths: list[Path] | None, error: str | None) -> bool:
            if paths is None:
                task.return_error(
                    GLib.Error.new_literal(
                        Gio.io_error_quark(), error or "", int(Gio.IOErrorEnum.FAILED)
                    )
                )
            else:
                uris = "".join(Gio.File.new_for_path(str(p)).get_uri() + "\r\n" for p in paths)
                try:
                    stream.write_all(uris.encode("utf-8"), cancellable)
                except GLib.Error as exc:
                    task.return_error(exc)
                    error = exc.message
                else:
                    task.return_boolean(True)
            if self._on_done is not None:
                self._on_done(error)
            return False

        def worker() -> None:
            try:
                paths = self._staged_paths()
            except Exception as exc:  # erro de extração chega ao usuário
                log.warning("Falha ao extrair itens arrastados: %s", exc)
                GLib.idle_add(finish, None, str(exc) or repr(exc))
            else:
                GLib.idle_add(finish, paths, None)

        threading.Thread(target=worker, daemon=True).start()

    def do_write_mime_type_finish(self, result: Gio.AsyncResult) -> bool:
        return result.propagate_boolean()


class TransferMixin(WindowBase):
    """Arrastar para fora (extrai ao soltar), soltar na janela e adicionar itens."""

    def _on_drag_prepare(self, _source, _x: float, _y: float) -> Gdk.ContentProvider | None:
        if self._archive is None or self._busy:
            return None
        members = self._selected_members()
        if not members:
            return None
        archive = self._archive
        if backend.needs_password(self._entries, members) and self._password_for(archive) is None:
            # O destino não espera uma pergunta no meio do arraste: pede a
            # senha agora e o usuário arrasta de novo.
            self._with_password(
                archive,
                self._entries,
                members,
                lambda _pw: self._toast(_("Senha aceita. Arraste os itens de novo.")),
            )
            return None
        password = self._password_for(archive)
        return _ExtractOnDrop(
            lambda: self._views.stage(archive, members, password=password),
            on_start=lambda: self._status_message.set_text(_("Extraindo itens arrastados…")),
            on_done=self._on_drag_extracted,
        )

    def _on_drag_extracted(self, error: str | None) -> None:
        self._status_message.set_text("")
        if error:
            self._show_error(_("Erro ao extrair: {error}").format(error=error))

    def _on_drag_begin(self, source: Gtk.DragSource, _drag: Gdk.Drag) -> None:
        self._dragging = True
        count = len(self._selected_members())
        icon = "folder-documents" if count > 1 else "text-x-generic"
        display = self.get_display()
        if display is not None:
            paintable = Gtk.IconTheme.get_for_display(display).lookup_icon(
                icon, None, 32, self.get_scale_factor(), Gtk.TextDirection.NONE, 0
            )
            source.set_icon(paintable, 0, 0)

    def _on_drag_end(self, _source, _drag, _delete: bool) -> None:
        self._dragging = False

    def _on_drop_accept(self, target: Gtk.DropTarget, drop: Gdk.Drop) -> bool:
        # Soltar de volta na própria janela adicionaria ao arquivo o que acabou
        # de sair dele: recusa (o WinRAR também ignora).
        if self._dragging:
            return False
        # Inclui os tipos que o GTK sabe converter (text/uri-list → GdkFileList),
        # como faz a aceitação padrão do DropTarget.
        formats = drop.get_formats().union_deserialize_gtypes()
        return formats.match(target.get_formats())

    def _on_drop(self, _target, value: Gdk.FileList, _x: float, _y: float) -> bool:
        if self._dragging:
            return False
        paths = [Path(f.get_path()) for f in value.get_files() if f.get_path()]
        if not paths:
            return False
        self._handle_dropped_paths(paths)
        return True

    def _handle_dropped_paths(self, paths: list[Path]) -> None:
        """Soltar na janela segue o WinRAR.

        Com um arquivo aberto, os itens são adicionados a ele (mesmo que sejam
        outros arquivos compactados). Sem arquivo aberto, um único arquivo
        compactado é aberto e qualquer outra coisa vai para "Novo arquivo".
        """
        if self._archive is not None:
            if not backend.can_add_to(self._archive, self._tools):
                self._show_error(
                    _("Não é possível adicionar itens a {name}.").format(name=self._archive.name)
                )
                return
            self._confirm_add(paths)
            return
        if len(paths) == 1 and _looks_like_archive(paths[0]):
            self.load_archive(paths[0])
            return
        self._new_archive(sources=[str(p) for p in paths])

    def _add_items(self) -> None:
        """``Alt+A``: adiciona ao arquivo aberto ou, sem arquivo, cria um novo
        (no modo navegador, já com os itens selecionados)."""
        if self._archive is None:
            sources = self._browse_selection()
            if not sources:
                self._new_archive()
                return
            if len(sources) == 1:
                stem = sources[0].name if sources[0].is_dir() else sources[0].stem
            else:
                stem = self._browse_dir.name or "arquivo"
            self._new_archive(
                str(self._browse_dir / f"{stem}.rar"), [str(path) for path in sources]
            )
            return
        dialog = Adw.AlertDialog(
            heading=_("Adicionar a {name}").format(name=self._archive.name),
            body=_("Os itens serão gravados em “{folder}”.").format(
                folder=self._current_archive_path or "/"
            ),
        )
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("folders", _("Pastas…"))
        dialog.add_response("files", _("Arquivos…"))
        dialog.set_default_response("files")
        dialog.set_close_response("cancel")
        dialog.connect("response", self._on_add_kind_chosen)
        dialog.present(self)

    def _on_add_kind_chosen(self, _dialog: Adw.AlertDialog, response: str) -> None:
        if response not in ("files", "folders"):
            return
        chooser = Gtk.FileDialog()
        chooser.set_modal(True)
        if response == "files":
            chooser.set_title(_("Escolher arquivos para adicionar"))
            chooser.open_multiple(self, None, self._on_add_chosen, "files")
        else:
            chooser.set_title(_("Escolher pastas para adicionar"))
            chooser.select_multiple_folders(self, None, self._on_add_chosen, "folders")

    def _on_add_chosen(self, chooser: Gtk.FileDialog, result, kind: str) -> None:
        try:
            if kind == "files":
                files = chooser.open_multiple_finish(result)
            else:
                files = chooser.select_multiple_folders_finish(result)
        except GLib.Error:
            return
        paths = [
            Path(files.get_item(i).get_path())
            for i in range(files.get_n_items())
            if files.get_item(i).get_path()
        ]
        if paths:
            self._add_paths(paths)

    def _confirm_add(self, paths: list[Path]) -> None:
        """Arrastar e soltar pede confirmação antes de alterar o arquivo."""
        assert self._archive is not None
        dialog = Adw.AlertDialog(
            heading=_("Adicionar ao arquivo"),
            body=_("Adicionar {count} item(ns) a {name}, em “{folder}”?").format(
                count=len(paths),
                name=self._archive.name,
                folder=self._current_archive_path or "/",
            ),
        )
        dialog.add_response("cancel", _("Cancelar"))
        dialog.add_response("add", _("Adicionar"))
        dialog.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("add")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, r: self._add_paths(paths) if r == "add" else None)
        dialog.present(self)

    def _add_paths(self, paths: list[Path]) -> None:
        """Enfileira a adição de ``paths`` na pasta atual do arquivo aberto."""
        if self._archive is None or not paths:
            return
        archive = self._archive
        folder = self._current_archive_path

        task = Task.new_add(f"add-{uuid.uuid4().hex[:8]}", str(archive), [str(p) for p in paths])

        def worker(task: Task) -> None:
            cancel = threading.Event()
            task.set_cancel_event(cancel)
            try:
                backend.add_to_archive(
                    archive,
                    paths,
                    folder=folder,
                    password=self._password_for(archive),
                    on_progress=lambda frac, msg: GLib.idle_add(
                        self._safe_update_progress, task.id, frac, msg
                    ),
                    cancel=cancel,
                )
            except backend.ArchiveError as exc:
                GLib.idle_add(self._task_queue.finish_task, task.id, str(exc))
            else:
                GLib.idle_add(self._task_queue.finish_task, task.id, None)
                GLib.idle_add(self._reload_if_open, archive)

        task._worker = worker
        task.connect("notify::status", lambda t, _pspec: self._on_task_status_change(t, None))
        self._task_queue.add_task(task)
        self._progress.set_visible(True)
        self._progress.set_fraction(0.0)
        self._progress.set_text(_("Adicionando…"))
        self._status_message.set_text(_("Adicionando…"))
        self._refresh_state()

    def _reload_if_open(self, archive: Path) -> bool:
        if self._archive == archive:
            self._reload()
        return False
