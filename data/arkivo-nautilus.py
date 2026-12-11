#!/usr/bin/env python3
"""
Nautilus extension for Arkivo.
Adds "Compactar com Arkivo" and "Extrair aqui com Arkivo" menu items.

Compatibilidade: a API do Nautilus mudou em 43 (API 4.x). O módulo C do
``nautilus-python`` já fixa a versão do namespace do GObject Introspection
antes de carregar este arquivo, então exigir uma versão fixa aqui falharia e
deixaria a extensão inerte (nenhum item no menu de contexto). Por isso
descobrimos a versão disponível em vez de exigi-la.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any

# Extensões removidas para obter o nome da pasta em "Extrair para “nome/”".
# Mantém o mesmo resultado de ``arkivo.backend.default_extract_dir`` (a
# extensão roda dentro do Nautilus e não importa o pacote do Arkivo).
_ARCHIVE_SUFFIXES = (
    ".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".tbz", ".txz",
    ".rar", ".zip", ".7z", ".tar", ".gz", ".bz2", ".xz",
)


def _folder_name(path: str) -> str:
    """``backup.rar`` → ``backup``; ``filme.part1.rar`` → ``filme``."""
    name = Path(path).name
    lowered = name.lower()
    for suffix in _ARCHIVE_SUFFIXES:
        if lowered.endswith(suffix) and len(name) > len(suffix):
            stem = name[: -len(suffix)]
            head, dot, tail = stem.rpartition(".")
            if dot and tail.lower().startswith("part") and tail[4:].isdigit():
                stem = head
            return stem
    return f"{name}_extraido"


# Versões da API do Nautilus suportadas, da mais nova para a mais antiga.
NAUTILUS_API_VERSIONS = ("4.1", "4.0", "3.0")

# A extensão roda dentro do Nautilus: avisos vão para o stderr dele (visível
# com ``nautilus -q; nautilus`` no terminal ou no journal). Com
# ``NAUTILUS_PYTHON_DEBUG`` definido, como o próprio nautilus-python faz, os
# detalhes de depuração também aparecem.
log = logging.getLogger("arkivo-nautilus")
if os.environ.get("NAUTILUS_PYTHON_DEBUG") and not log.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(name)s: %(levelname)s: %(message)s"))
    log.addHandler(_handler)
    log.setLevel(logging.DEBUG)

try:
    import gi

    gi.require_version("GObject", "2.0")
    for _version in NAUTILUS_API_VERSIONS:
        try:
            gi.require_version("Nautilus", _version)
        except ValueError:
            # Versão indisponível ou namespace já fixado em outra versão.
            continue
        break
    else:
        raise ImportError("Nenhuma versão da API do Nautilus disponível")

    from gi.repository import GObject, Nautilus
except (ImportError, ValueError) as _exc:
    # Sem as bindings a extensão fica inerte (o Nautilus continua abrindo),
    # mas avisa: antes o menu do Arkivo simplesmente não aparecia.
    log.warning(
        "menu do Arkivo desativado: bindings do Nautilus indisponíveis (%s). "
        "Instale o nautilus-python e as bindings GObject do Nautilus "
        "(ex.: python3-nautilus e gir1.2-nautilus-4.0) e reinicie o Nautilus.",
        _exc,
        exc_info=log.isEnabledFor(logging.DEBUG),
    )
    Nautilus = None
    GObject = object


if Nautilus is not None and GObject is not None:
    class ArkivoExtension(GObject.GObject, Nautilus.MenuProvider):
        """Nautilus extension to add Arkivo menu items."""

        def __init__(self):
            super().__init__()

        def _get_arkivo_cmd(self) -> list[str]:
            """Get the arkivo command to execute.

            A instalação por usuário põe o wrapper em ``$XDG_BIN_HOME`` ou
            ``~/.local/bin``; o ``.deb`` o põe em ``/usr/bin/arkivo``. Procurar
            só um dos dois deixa o menu do Nautilus sem efeito em metade das
            instalações — por isso o PATH também é consultado.
            """
            bin_home = os.environ.get("XDG_BIN_HOME") or str(Path.home() / ".local" / "bin")
            per_user = Path(bin_home) / "arkivo"
            if per_user.is_file():
                return [str(per_user)]

            found = shutil.which("arkivo")
            if found:
                return [found]

            system = Path("/usr/bin/arkivo")
            if system.is_file():
                return [str(system)]

            log.warning(
                "comando 'arkivo' não encontrado em %s, no PATH nem em /usr/bin; "
                "tentando 'python3 -m arkivo'",
                per_user,
            )
            return ["python3", "-m", "arkivo"]

        def _get_selected_paths(self, files: list) -> list[str]:
            """Get local paths from Nautilus file objects."""
            paths = []
            for f in files:
                uri = f.get_uri()
                if uri.startswith("file://"):
                    path = uri[7:]  # Remove file://
                    # Handle URL encoding
                    path = urllib.parse.unquote(path)
                    paths.append(path)
            return paths

        def _menu_item(self, name: str, label: str, tip: str, icon: str) -> Any:
            """Cria um MenuItem.

            ``tip`` e ``icon`` foram descontinuados na API 4.x; construímos com
            o mínimo (``name``/``label``) e só os adicionamos se suportados.
            """
            try:
                return Nautilus.MenuItem(name=name, label=label, tip=tip, icon=icon)
            except TypeError as exc:
                # Só a recusa de ``tip``/``icon`` justifica o fallback. O
                # PyGObject nomeia a propriedade na mensagem ("doesn't support
                # property `tip'"); qualquer outro erro é real e não pode ser
                # mascarado por uma segunda tentativa que "funcionaria".
                message = str(exc)
                if "tip" not in message and "icon" not in message:
                    raise
                return Nautilus.MenuItem(name=name, label=label)

        def _on_compress(self, _menu: Any, files: list) -> None:
            """Handle 'Compactar com Arkivo' action."""
            paths = self._get_selected_paths(files)
            if not paths:
                return

            # Get directory of first file
            first_path = Path(paths[0])
            dest_dir = first_path.parent

            # Default archive name
            if len(paths) == 1 and first_path.is_file():
                default_name = first_path.stem + ".rar"
            else:
                default_name = "arquivo.rar"

            dest = dest_dir / default_name

            # Show create archive dialog
            self._launch(["--create", "--destination", str(dest)], paths)

        def _launch(self, options: list[str], paths: list[str]) -> None:
            """Uma única chamada com todos os arquivos (F11-9).

            Antes era um processo por arquivo, todos ao mesmo tempo; o Arkivo
            agora processa a lista em ordem, um arquivo de cada vez. O ``--``
            protege nomes que começam com hífen.
            """
            cmd = self._get_arkivo_cmd() + options
            if paths:
                cmd += ["--", *map(str, paths)]
            self._spawn(cmd)

        def _spawn(self, cmd: list[str]) -> None:
            """Inicia o Arkivo sem esperar; uma falha vira aviso, não silêncio."""
            log.debug("executando %s", cmd)
            try:
                subprocess.Popen(cmd, start_new_session=True)
            except OSError as exc:
                log.warning("não foi possível iniciar o Arkivo (%s): %s", cmd[0], exc)

        def _on_extract_here(self, _menu: Any, files: list) -> None:
            """Handle 'Extrair aqui com Arkivo' action."""
            paths = self._get_selected_paths(files)
            if not paths:
                return

            self._launch(["--extract-here"], paths)

        def _on_extract_to_folder(self, _menu: Any, files: list) -> None:
            """Handle 'Extrair para “nome/”' action."""
            paths = self._get_selected_paths(files)
            if paths:
                self._launch(["--extract-to-folder"], paths)

        def _on_extract_to(self, _menu: Any, files: list) -> None:
            """Handle 'Extrair para… com Arkivo' action."""
            paths = self._get_selected_paths(files)
            if not paths:
                return

            self._launch(["--extract"], paths)

        def _on_open_with_arkivo(self, _menu: Any, files: list) -> None:
            """Handle 'Abrir com Arkivo' action."""
            paths = self._get_selected_paths(files)
            if not paths:
                return

            self._launch([], paths)

        def get_file_items(self, *args: Any) -> list[Any]:
            """Create menu items for selected files.

            A API 3.x passa ``(window, files)`` e a 4.x passa apenas ``(files)``.
            O último argumento é sempre a lista de arquivos.
            """
            files = args[-1]
            if not files:
                return []

            paths = self._get_selected_paths(files)
            if not paths:
                return []

            items = []

            # Check if any selected file is an archive
            archive_extensions = {".rar", ".zip", ".7z", ".tar", ".tar.gz", ".tgz",
                                  ".tar.bz2", ".tbz2", ".tar.xz", ".txz",
                                  ".tar.lzma", ".tar.zst", ".gz", ".bz2", ".xz", ".lzma", ".zst"}
            is_archive = any(Path(p).suffix.lower() in archive_extensions
                             or (Path(p).suffixes and "".join(Path(p).suffixes[-2:]).lower() in archive_extensions)
                             for p in paths)

            # If archive: show extract options
            if is_archive:
                # Extrair aqui com Arkivo
                item = self._menu_item(
                    "Arkivo::ExtractHere",
                    "Extrair aqui com Arkivo",
                    "Extrai o(s) arquivo(s) selecionado(s) na pasta atual usando o Arkivo",
                    "arkivo",
                )
                item.connect("activate", self._on_extract_here, files)
                items.append(item)

                # Extrair para “nome/” (o atalho mais usado do WinRAR no Explorer)
                if len(paths) == 1:
                    label = f"Extrair para “{_folder_name(paths[0])}/”"
                else:
                    label = "Extrair cada um para sua pasta"
                item = self._menu_item(
                    "Arkivo::ExtractToFolder",
                    label,
                    "Extrai em uma pasta com o nome do arquivo, ao lado dele",
                    "arkivo",
                )
                item.connect("activate", self._on_extract_to_folder, files)
                items.append(item)

                # Extrair para… com Arkivo
                item = self._menu_item(
                    "Arkivo::ExtractTo",
                    "Extrair para… com Arkivo",
                    "Escolhe pasta de destino e extrai usando o Arkivo",
                    "arkivo",
                )
                item.connect("activate", self._on_extract_to, files)
                items.append(item)

            # Always show: Compactar com Arkivo (for any files/folders)
            item = self._menu_item(
                "Arkivo::Compress",
                "Compactar com Arkivo",
                "Cria um novo arquivo compactado com os itens selecionados usando o Arkivo",
                "arkivo",
            )
            item.connect("activate", self._on_compress, files)
            items.append(item)

            # Abrir com Arkivo (for archives)
            if is_archive:
                item = self._menu_item(
                    "Arkivo::Open",
                    "Abrir com Arkivo",
                    "Abre o arquivo no Arkivo para visualizar conteúdo",
                    "arkivo",
                )
                item.connect("activate", self._on_open_with_arkivo, files)
                items.append(item)

            return items

        def get_background_items(self, *args: Any) -> list[Any]:
            """Create menu items for right-click on background (empty space).

            A API 3.x passa ``(window, current_folder)`` e a 4.x passa apenas
            ``(current_folder)``. O último argumento é sempre a pasta atual.
            """
            current_folder = args[-1]
            items = []

            # Compactar com Arkivo (create new archive)
            item = self._menu_item(
                "Arkivo::CompressNew",
                "Compactar com Arkivo",
                "Cria um novo arquivo compactado vazio ou com seleção",
                "arkivo",
            )
            # For background, we pass empty file list - dialog will let user choose files
            def on_compress_new(_menu):
                self._spawn([*self._get_arkivo_cmd(), "--create"])

            item.connect("activate", on_compress_new)
            items.append(item)

            return items
else:
    # Fallback if Nautilus bindings not available
    class ArkivoExtension:
        pass
