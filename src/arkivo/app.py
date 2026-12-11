"""Aplicação GTK do Arkivo."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from .i18n import setup_gettext  # noqa: E402
from .splash import show_splash  # noqa: E402
from .window import ArkivoWindow  # noqa: E402

# Inicializa gettext o mais cedo possível
setup_gettext()

APP_ID = "io.github.arkivo"
APP_ICON = APP_ID
SPLASH_PATH = Path(__file__).parent.parent.parent / "splash.jpeg"


class ArkivoApplication(Adw.Application):
    def __init__(self, **kwargs) -> None:
        # Extract custom flags before calling parent
        self._create_mode = kwargs.pop("create_mode", False)
        self._extract_here = kwargs.pop("extract_here", False)
        self._extract_mode = kwargs.pop("extract_mode", False)
        self._extract_to_folder = kwargs.pop("extract_to_folder", False)
        self._create_destination = kwargs.pop("create_destination", None)
        self._cli_files = kwargs.pop("cli_files", [])

        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_OPEN,
        )
        self.connect("startup", self._on_startup)
        self.connect("shutdown", self._on_shutdown)

    def _on_shutdown(self, _app: Adw.Application) -> None:
        # Encerramento sem fechar a janela (ex.: fim da sessão): não deixar
        # cópias de "Ver" no /tmp.
        for window in self.get_windows():
            views = getattr(window, "_views", None)
            if views is not None:
                views.cleanup()

    def _on_startup(self, _app: Adw.Application) -> None:
        Adw.StyleManager.get_default()
        self._register_icon_path()

    def _register_icon_path(self) -> None:
        """Garante o ícone também ao rodar direto do código-fonte.

        A instalação coloca o SVG no tema ``hicolor``; em desenvolvimento não há
        instalação, então adicionamos ``data/`` como caminho de busca do tema.
        """
        display = Gdk.Display.get_default()
        if display is None:
            return
        dev_icons = Path(__file__).parent.parent.parent / "data"
        if dev_icons.is_dir():
            theme = Gtk.IconTheme.get_for_display(display)
            theme.add_search_path(str(dev_icons))

    def do_activate(self) -> None:
        window = self.props.active_window
        if window is None:
            window = ArkivoWindow(application=self)

        # Handle CLI modes
        if self._create_mode:
            window._new_archive(self._create_destination, self._cli_files or None)
        elif self._extract_here and self._cli_files:
            for path in self._cli_files:
                window.load_archive(Path(path))
                window._extract_here()
        elif self._extract_to_folder and self._cli_files:
            for path in self._cli_files:
                window.load_archive(Path(path))
                window._extract_to_folder()
        elif self._extract_mode and self._cli_files:
            for path in self._cli_files:
                window.load_archive(Path(path))
                window._choose_destination()
        elif self._cli_files:
            # Normal open mode
            for path in self._cli_files:
                window.load_archive(Path(path))
                break  # Only open first file
        else:
            # Normal activate (no CLI args)
            pass

        # Mostra splash apenas na primeira ativação (sem arquivo)
        if not getattr(self, "_splash_shown", False):
            self._splash_shown = True
            if SPLASH_PATH.exists() and not (
                self._create_mode
                or self._extract_here
                or self._extract_mode
                or self._extract_to_folder
            ):
                show_splash(self, str(SPLASH_PATH), duration_ms=1800)
                # Apresenta a janela após o splash
                GLib.timeout_add(1900, lambda: (window.present(), False))
            else:
                window.present()
        else:
            window.present()

    def do_open(self, files, n_files, _hint) -> None:
        self.do_activate()
        window = self.props.active_window
        if window is None or not files:
            return
        path = files[0].get_path()
        if path:
            window.load_archive(Path(path))


def _parse_args(argv: list[str]) -> tuple[dict[str, Any], list[str]]:
    """Parse command line arguments for Nautilus extension."""
    kwargs: dict[str, Any] = {
        "create_mode": False,
        "extract_here": False,
        "extract_mode": False,
        "extract_to_folder": False,
        "create_destination": None,
        "cli_files": [],
    }
    remaining: list[str] = []
    i = 1  # skip program name
    while i < len(argv):
        arg = argv[i]
        if arg == "--create":
            kwargs["create_mode"] = True
        elif arg == "--extract-here":
            kwargs["extract_here"] = True
        elif arg == "--extract":
            kwargs["extract_mode"] = True
        elif arg == "--extract-to-folder":
            kwargs["extract_to_folder"] = True
        elif arg == "--destination":
            i += 1
            if i < len(argv):
                kwargs["create_destination"] = argv[i]
        elif arg.startswith("-"):
            # Unknown option, pass through
            remaining.append(arg)
        else:
            # File argument
            kwargs["cli_files"].append(arg)
        i += 1
    return kwargs, remaining


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv
    # GNOME/Ubuntu associam a janela ao .desktop pelo application-id e WM_CLASS.
    # Sem isso o dock mostra o ícone genérico do Python/terminal.
    GLib.set_prgname(APP_ID)
    GLib.set_application_name("Arkivo")
    Gtk.Window.set_default_icon_name(APP_ICON)

    kwargs, remaining = _parse_args(argv)
    app = ArkivoApplication(**kwargs)
    return app.run(remaining)
