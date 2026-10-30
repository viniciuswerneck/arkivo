#!/usr/bin/env python3
"""
Nautilus extension for Arkivo.
Adds "Compactar com Arkivo" and "Extrair aqui com Arkivo" menu items.
"""

from __future__ import annotations

import subprocess
import os
from pathlib import Path

try:
    import gi
    gi.require_version("Nautilus", "3.0")
    gi.require_version("GObject", "2.0")
    from gi.repository import Nautilus, GObject
except (ImportError, ValueError):
    # Nautilus Python bindings not available
    Nautilus = None
    GObject = object


if Nautilus is not None and GObject is not None:
    class ArkivoExtension(GObject.GObject, Nautilus.MenuProvider):
        """Nautilus extension to add Arkivo menu items."""

        def __init__(self):
            super().__init__()

        def _get_arkivo_cmd(self) -> list[str]:
            """Get the arkivo command to execute."""
            # Try wrapper first, then python module
            wrapper = Path.home() / ".local" / "bin" / "arkivo"
            if wrapper.is_file():
                return [str(wrapper)]
            return ["python3", "-m", "arkivo"]

        def _get_selected_paths(self, files: list) -> list[str]:
            """Get local paths from Nautilus file objects."""
            paths = []
            for f in files:
                uri = f.get_uri()
                if uri.startswith("file://"):
                    path = uri[7:]  # Remove file://
                    # Handle URL encoding
                    import urllib.parse
                    path = urllib.parse.unquote(path)
                    paths.append(path)
            return paths

        def _on_compress(self, _menu: Nautilus.MenuItem, files: list) -> None:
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
            cmd = self._get_arkivo_cmd() + ["--create", "--destination", str(dest)] + paths
            subprocess.Popen(cmd, start_new_session=True)

        def _on_extract_here(self, _menu: Nautilus.MenuItem, files: list) -> None:
            """Handle 'Extrair aqui com Arkivo' action."""
            paths = self._get_selected_paths(files)
            if not paths:
                return

            for path in paths:
                p = Path(path)
                # Extract to same directory
                cmd = self._get_arkivo_cmd() + ["--extract-here", str(p)]
                subprocess.Popen(cmd, start_new_session=True)

        def _on_extract_to(self, _menu: Nautilus.MenuItem, files: list) -> None:
            """Handle 'Extrair para… com Arkivo' action."""
            paths = self._get_selected_paths(files)
            if not paths:
                return

            for path in paths:
                cmd = self._get_arkivo_cmd() + ["--extract", str(path)]
                subprocess.Popen(cmd, start_new_session=True)

        def _on_open_with_arkivo(self, _menu: Nautilus.MenuItem, files: list) -> None:
            """Handle 'Abrir com Arkivo' action."""
            paths = self._get_selected_paths(files)
            if not paths:
                return

            for path in paths:
                cmd = self._get_arkivo_cmd() + [str(path)]
                subprocess.Popen(cmd, start_new_session=True)

        def get_file_items(self, files: list) -> list[Nautilus.MenuItem]:
            """Create menu items for selected files."""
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
                item = Nautilus.MenuItem(
                    name="Arkivo::ExtractHere",
                    label="Extrair aqui com Arkivo",
                    tip="Extrai o(s) arquivo(s) selecionado(s) na pasta atual usando o Arkivo",
                    icon="arkivo"
                )
                item.connect("activate", self._on_extract_here, files)
                items.append(item)

                # Extrair para… com Arkivo
                item = Nautilus.MenuItem(
                    name="Arkivo::ExtractTo",
                    label="Extrair para… com Arkivo",
                    tip="Escolhe pasta de destino e extrai usando o Arkivo",
                    icon="arkivo"
                )
                item.connect("activate", self._on_extract_to, files)
                items.append(item)

            # Always show: Compactar com Arkivo (for any files/folders)
            item = Nautilus.MenuItem(
                name="Arkivo::Compress",
                label="Compactar com Arkivo",
                tip="Cria um novo arquivo compactado com os itens selecionados usando o Arkivo",
                icon="arkivo"
            )
            item.connect("activate", self._on_compress, files)
            items.append(item)

            # Abrir com Arkivo (for archives)
            if is_archive:
                item = Nautilus.MenuItem(
                    name="Arkivo::Open",
                    label="Abrir com Arkivo",
                    tip="Abre o arquivo no Arkivo para visualizar conteúdo",
                    icon="arkivo"
                )
                item.connect("activate", self._on_open_with_arkivo, files)
                items.append(item)

            return items

        def get_background_items(self, current_folder: Nautilus.FileInfo) -> list[Nautilus.MenuItem]:
            """Create menu items for right-click on background (empty space)."""
            items = []

            # Compactar com Arkivo (create new archive)
            item = Nautilus.MenuItem(
                name="Arkivo::CompressNew",
                label="Compactar com Arkivo",
                tip="Cria um novo arquivo compactado vazio ou com seleção",
                icon="arkivo"
            )
            # For background, we pass empty file list - dialog will let user choose files
            def on_compress_new(_menu):
                cmd = self._get_arkivo_cmd() + ["--create"]
                subprocess.Popen(cmd, start_new_session=True)

            item.connect("activate", on_compress_new)
            items.append(item)

            return items
else:
    # Fallback if Nautilus bindings not available
    class ArkivoExtension:
        pass