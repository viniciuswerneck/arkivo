"""Splash screen for Arkivo."""

from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402


class SplashWindow(Gtk.Window):
    """Janela de splash que mostra a imagem e fecha automaticamente."""

    __gtype_name__ = "SplashWindow"

    def __init__(self, image_path: str, duration_ms: int = 2000, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_decorated(False)
        self.set_modal(True)
        self.set_resizable(False)
        self.set_default_size(600, 350)
        self.set_hide_on_close(True)

        # CSS para fundo sem bordas
        provider = Gtk.CssProvider()
        provider.load_from_data(b"""
            window { background: #1e1e1e; }
            picture { border-radius: 12px; }
        """)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        # Imagem
        picture = Gtk.Picture.new_for_filename(image_path)
        picture.set_content_fit(Gtk.ContentFit.COVER)
        picture.set_size_request(600, 350)
        self.set_child(picture)

        # Fecha após duration_ms
        GLib.timeout_add(duration_ms, self._close)

    def _close(self) -> bool:
        self.close()
        return GLib.SOURCE_REMOVE


def show_splash(app: Adw.Application, image_path: str, duration_ms: int = 2000) -> None:
    """Mostra splash screen e depois ativa a aplicação principal."""
    splash = SplashWindow(image_path, duration_ms)
    splash.set_transient_for(app.get_active_window())
    splash.present()

    def on_timeout() -> bool:
        splash.close()
        return GLib.SOURCE_REMOVE

    GLib.timeout_add(duration_ms, on_timeout)