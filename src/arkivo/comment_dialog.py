"""Diálogo de comentários de arquivo RAR."""

from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from . import backend  # noqa: E402
from .i18n import _  # noqa: E402


class CommentDialog(Adw.AlertDialog):
    """Diálogo modal para ver/editar comentário de arquivo RAR."""

    __gtype_name__ = "CommentDialog"

    def __init__(self, parent: Gtk.Window, archive: Path, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_heading(_("Comentário do arquivo"))
        self.set_body(_("Arquivo: {name}").format(name=archive.name))

        self._parent = parent
        self._archive = archive
        self._tools = backend.detect_tools()

        self._build_ui()
        self._build_responses()
        self._load_comment()

    def _build_ui(self) -> None:
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(12)
        content.set_margin_end(12)

        # Text view for comment
        self._text_view = Gtk.TextView()
        self._text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._text_view.set_top_margin(6)
        self._text_view.set_bottom_margin(6)
        self._text_view.set_left_margin(6)
        self._text_view.set_right_margin(6)
        self._text_view.set_monospace(False)

        scroller = Gtk.ScrolledWindow()
        scroller.set_child(self._text_view)
        scroller.set_vexpand(True)
        scroller.set_size_request(-1, 200)
        content.append(scroller)

        # Status
        self._status = Gtk.Label(label="", xalign=0.0)
        self._status.add_css_class("dim-label")
        content.append(self._status)

        self.set_extra_child(content)

    def _build_responses(self) -> None:
        self.add_response("cancel", _("Fechar"))
        self.add_response("save", _("Salvar"))
        self.set_response_enabled("save", self._tools.rar is not None)
        self.set_default_response("save")
        self.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
        self.set_close_response("cancel")

    def _load_comment(self) -> None:
        def worker() -> None:
            try:
                comment = backend.get_comment(self._archive)
                GLib.idle_add(self._set_comment, comment)
            except backend.ArchiveError as exc:
                GLib.idle_add(self._set_error, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _set_comment(self, comment: str) -> None:
        buffer = self._text_view.get_buffer()
        buffer.set_text(comment)

    def _set_error(self, error: str) -> None:
        self._status.set_text(_("Erro: {error}").format(error=error))
        self._status.add_css_class("error")
        self.set_response_enabled("save", False)

    def do_response(self, response: str) -> None:
        if response != "save":
            return

        buffer = self._text_view.get_buffer()
        start = buffer.get_start_iter()
        end = buffer.get_end_iter()
        comment = buffer.get_text(start, end, True)

        self.set_response_enabled("save", False)
        self._status.set_text(_("Salvando comentário…"))
        self._status.remove_css_class("error")

        cancel_evt = threading.Event()

        def worker() -> None:
            try:
                backend.set_comment(
                    self._archive,
                    comment,
                    on_progress=lambda frac, msg: GLib.idle_add(self._on_progress, frac, msg),
                    cancel=cancel_evt,
                )
            except backend.ArchiveError as exc:
                GLib.idle_add(self._finish, str(exc))
            else:
                GLib.idle_add(self._finish, None)

        threading.Thread(target=worker, daemon=True).start()

    def _on_progress(self, fraction: float | None, message: str) -> bool:
        if fraction is None:
            self._status.set_text(_("Salvando… {message}").format(message=message))
        else:
            self._status.set_text(
                _("Salvando… {percent:.0%} {message}").format(percent=fraction, message=message)
            )
        return GLib.SOURCE_REMOVE

    def _finish(self, error: str | None) -> bool:
        self.set_response_enabled("save", True)
        if error:
            self._status.set_text(_("Erro: {error}").format(error=error))
            self._status.add_css_class("error")
        else:
            self._status.set_text(_("Comentário salvo"))
            self._status.remove_css_class("error")
            GLib.timeout_add(800, self._close_after_success)
        return GLib.SOURCE_REMOVE

    def _close_after_success(self) -> bool:
        self.close()
        return GLib.SOURCE_REMOVE
