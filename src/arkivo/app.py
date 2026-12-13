"""Aplicação GTK do Arkivo."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import __version__, prefs  # noqa: E402
from .i18n import apply_language, setup_gettext  # noqa: E402
from .splash import show_splash  # noqa: E402
from .window import ArkivoWindow  # noqa: E402

# Inicializa gettext o mais cedo possível
setup_gettext()

APP_ID = "io.github.arkivo"
APP_ICON = APP_ID
SPLASH_PATH = Path(__file__).parent.parent.parent / "splash.jpeg"


USAGE = """Uso: arkivo [OPÇÃO] [ARQUIVO...]

Abre, cria e extrai arquivos compactados (RAR, ZIP, 7z, tar).
Sem opção, cada ARQUIVO abre numa janela.

Opções:
  --extract-here         extrai cada arquivo na pasta em que ele está
  --extract-to-folder    extrai cada arquivo numa pasta com o nome dele
  --extract              pergunta o destino de cada arquivo
  --create [--destination ARQUIVO] ITEM...
                         abre "Novo arquivo" com os itens
  -h, --help             mostra esta ajuda
  --version              mostra a versão
"""

_MODE_FLAGS = {
    "--create": "create",
    "--extract-here": "extract_here",
    "--extract-to-folder": "extract_to_folder",
    "--extract": "extract",
}
_EXTRACT_ACTIONS = {
    "extract_here": "_extract_here",
    "extract_to_folder": "_extract_to_folder",
    "extract": "_choose_destination",
}


class UsageError(Exception):
    """Linha de comando inválida (a mensagem vai para o usuário)."""


@dataclass(frozen=True)
class CliOptions:
    """O que a linha de comando pede. ``files`` já vêm com caminho absoluto."""

    mode: str = "open"  # open | create | extract_here | extract_to_folder | extract
    files: tuple[str, ...] = ()
    destination: str | None = None
    help: bool = False
    version: bool = False


def _absolute(path: str, cwd: str | None) -> str:
    """Caminho absoluto em relação ao diretório de quem chamou.

    Importa quando o Arkivo já está aberto: o comando é repassado à instância
    em execução, que tem outro diretório atual.
    """
    expanded = os.path.expanduser(path)
    return os.path.normpath(os.path.join(cwd or os.getcwd(), expanded))


def parse_args(args: list[str], cwd: str | None = None) -> CliOptions:
    """Interpreta ``args`` (sem o nome do programa); levanta :class:`UsageError`."""
    mode: str | None = None
    files: list[str] = []
    destination: str | None = None
    only_files = False
    i = 0
    while i < len(args):
        arg = args[i]
        if only_files or not arg.startswith("-") or arg == "-":
            files.append(_absolute(arg, cwd))
        elif arg == "--":
            only_files = True
        elif arg in ("-h", "--help"):
            return CliOptions(help=True)
        elif arg == "--version":
            return CliOptions(version=True)
        elif arg in _MODE_FLAGS:
            if mode is not None and mode != _MODE_FLAGS[arg]:
                raise UsageError(
                    "use só uma das opções --create, --extract-here, "
                    "--extract-to-folder e --extract"
                )
            mode = _MODE_FLAGS[arg]
        elif arg == "--destination" or arg.startswith("--destination="):
            if "=" in arg:
                value = arg.split("=", 1)[1]
            else:
                i += 1
                value = args[i] if i < len(args) else ""
            if not value:
                raise UsageError("--destination precisa de um caminho")
            destination = _absolute(value, cwd)
        else:
            raise UsageError(f"opção inválida: {arg}")
        i += 1

    mode = mode or "open"
    if destination is not None and mode != "create":
        raise UsageError("--destination só vale com --create")
    if mode in _EXTRACT_ACTIONS and not files:
        raise UsageError("informe ao menos um arquivo para extrair")
    return CliOptions(mode=mode, files=tuple(files), destination=destination)


def _to_argv(options: CliOptions) -> list[str]:
    """Linha de comando equivalente, com caminhos absolutos (para a instância
    em execução, que pode ter outro diretório atual)."""
    args = [flag for flag, mode in _MODE_FLAGS.items() if mode == options.mode]
    if options.destination:
        args += ["--destination", options.destination]
    return [*args, "--", *options.files]


class ArkivoApplication(Adw.Application):
    def __init__(self, **kwargs) -> None:
        # HANDLES_COMMAND_LINE: se o Arkivo já estiver aberto, a linha de
        # comando inteira (opções incluídas) chega à instância em execução.
        # Antes só os arquivos eram repassados e "Extrair aqui" pelo Nautilus,
        # com o Arkivo aberto, não fazia nada.
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE | Gio.ApplicationFlags.HANDLES_OPEN,
            **kwargs,
        )
        self._splash_shown = False
        # Pedidos de extração (de uma ou várias linhas de comando) atendidos
        # um de cada vez: (janela, arquivo, ação).
        self._extract_jobs: list[tuple[ArkivoWindow, str, str]] = []
        self._extracting = False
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

    # ------------------------------------------------------- entrada
    def do_command_line(self, command_line: Gio.ApplicationCommandLine) -> int:
        args = command_line.get_arguments()[1:]
        try:
            options = parse_args(args, command_line.get_cwd())
        except UsageError as exc:
            command_line.printerr_literal(f"arkivo: {exc}\n")
            return 2
        self.dispatch(options)
        return 0

    def do_activate(self) -> None:
        self.dispatch(CliOptions())

    def do_open(self, files, _n_files, _hint) -> None:
        paths = tuple(path for f in files if (path := f.get_path()))
        self.dispatch(CliOptions(files=paths))

    # ------------------------------------------------------- ações
    def _main_window(self) -> ArkivoWindow:
        window = self.props.active_window
        if isinstance(window, ArkivoWindow):
            return window
        return ArkivoWindow(application=self)

    def _window_for(self) -> ArkivoWindow:
        """Janela livre (sem arquivo aberto nem abrindo) ou uma nova."""
        window = self.props.active_window
        if isinstance(window, ArkivoWindow) and window._archive is None and window._loading is None:
            return window
        return ArkivoWindow(application=self)

    def dispatch(self, options: CliOptions) -> None:
        """Executa o que a linha de comando (ou o sistema) pediu."""
        if options.mode == "create":
            window = self._main_window()
            window._new_archive(options.destination, list(options.files) or None)
            self._present(window, splash=False)
        elif options.mode in _EXTRACT_ACTIONS:
            window = self._main_window()
            action = _EXTRACT_ACTIONS[options.mode]
            self._extract_jobs += [(window, path, action) for path in options.files]
            self._present(window, splash=False)
            if not self._extracting:
                self._extract_next()
        elif options.files:
            # Como no WinRAR, cada arquivo abre na sua janela.
            for path in options.files:
                window = self._window_for()
                window.load_archive(Path(path))
                self._present(window, splash=True)
        else:
            self._present(self._main_window(), splash=True)

    def _extract_next(self) -> None:
        """Abre e extrai o próximo pedido; cada arquivo uma única vez.

        O próximo só é aberto quando o pedido do anterior terminou (extração
        na fila, senha ou destino cancelados) ou ele não abriu: assim duas
        aberturas não se atropelam e os diálogos aparecem um de cada vez.
        A extração em si corre na fila de tarefas, em paralelo com isso.
        """
        if not self._extract_jobs:
            self._extracting = False
            return
        self._extracting = True
        window, path, action = self._extract_jobs.pop(0)

        def extract() -> None:
            getattr(window, action)(on_done=self._extract_next)

        window.load_archive(Path(path), then=extract, on_fail=self._extract_next)

    def _present(self, window: ArkivoWindow, *, splash: bool) -> None:
        if self._splash_shown:
            window.present()
            return
        self._splash_shown = True
        if splash and SPLASH_PATH.exists():
            show_splash(self, str(SPLASH_PATH), duration_ms=1800)
            GLib.timeout_add(1900, lambda: (window.present(), False)[1])
        else:
            window.present()


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv
    # Opções são conferidas aqui, antes do GTK: opção inválida não abre janela.
    try:
        options = parse_args(argv[1:])
    except UsageError as exc:
        sys.stderr.write(f"arkivo: {exc}\n\n{USAGE}")
        return 2
    if options.help:
        sys.stdout.write(USAGE)
        return 0
    if options.version:
        sys.stdout.write(f"Arkivo {__version__}\n")
        return 0

    # GNOME/Ubuntu associam a janela ao .desktop pelo application-id e WM_CLASS.
    # Sem isso o dock mostra o ícone genérico do Python/terminal.
    # Idioma escolhido nas Preferências (F12-7), antes de criar qualquer texto.
    apply_language(prefs.load()["language"])

    GLib.set_prgname(APP_ID)
    GLib.set_application_name("Arkivo")
    Gtk.Window.set_default_icon_name(APP_ICON)

    app = ArkivoApplication()
    return app.run([argv[0], *_to_argv(options)])
