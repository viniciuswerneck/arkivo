"""Aplicação GTK do Arkivo."""

from __future__ import annotations

import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, Gtk  # noqa: E402

from .window import ArkivoWindow  # noqa: E402

APP_ID = "io.github.arkivo"


class ArkivoApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_OPEN,
        )
        self.connect("startup", self._on_startup)

    def _on_startup(self, _app: Adw.Application) -> None:
        Adw.StyleManager.get_default()

    def do_activate(self) -> None:  # type: ignore[override]
        window = self.props.active_window
        if window is None:
            window = ArkivoWindow(application=self)
        window.present()

    def do_open(self, files, n_files, _hint) -> None:  # type: ignore[override]
        self.do_activate()
        window = self.props.active_window
        if window is None or not files:
            return
        path = files[0].get_path()
        if path:
            window.load_archive(Path(path))


def main(argv: list[str] | None = None) -> int:
    app = ArkivoApplication()
    return app.run(argv if argv is not None else sys.argv)
