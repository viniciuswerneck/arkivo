"""Aplicação GTK do Arkivo."""

from __future__ import annotations

import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, Gtk, GLib  # noqa: E402

from .window import ArkivoWindow  # noqa: E402
from .splash import show_splash  # noqa: E402

APP_ID = "io.github.arkivo"
SPLASH_PATH = Path(__file__).parent.parent.parent / "splash.jpeg"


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

        # Mostra splash apenas na primeira ativação (sem arquivo)
        if not getattr(self, "_splash_shown", False):
            self._splash_shown = True
            if SPLASH_PATH.exists():
                show_splash(self, str(SPLASH_PATH), duration_ms=1800)
                # Apresenta a janela após o splash
                GLib.timeout_add(1900, lambda: (window.present(), False))
            else:
                window.present()
        else:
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
