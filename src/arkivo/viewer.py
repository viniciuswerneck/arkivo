"""Itens abertos com "Ver" (F16-4): cópias temporárias e detecção de edição.

Como no WinRAR: o item é extraído para uma pasta temporária e aberto no
aplicativo padrão; se o usuário editar e salvar, o Arkivo oferece atualizar o
arquivo compactado. As cópias só são apagadas ao fechar o arquivo ou o app,
nunca enquanto o outro programa ainda pode estar lendo.

Sem GTK, para ser testável sem display.
"""

from __future__ import annotations

import shutil
import tempfile
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from . import backend


@dataclass
class OpenedItem:
    """Uma cópia temporária de um item do arquivo compactado."""

    archive: Path
    member: str
    path: Path
    stamp: tuple[int, int]

    def current_stamp(self) -> tuple[int, int] | None:
        try:
            stat = self.path.stat()
        except OSError:
            return None
        return (stat.st_mtime_ns, stat.st_size)


class ViewSession:
    """Cópias abertas nesta sessão, por (arquivo compactado, item)."""

    def __init__(self, root: Path | None = None) -> None:
        self._root = root
        self._items: dict[tuple[Path, str], OpenedItem] = {}
        self._lock = threading.Lock()

    def _root_dir(self) -> Path:
        if self._root is None:
            self._root = Path(tempfile.mkdtemp(prefix="arkivo-view-"))
        self._root.mkdir(parents=True, exist_ok=True)
        return self._root

    @staticmethod
    def _key(archive: Path, member: str) -> tuple[Path, str]:
        return (Path(archive).expanduser().resolve(), member)

    def extract(self, archive: Path, member: str, *, password: str | None = None) -> Path:
        """Extrai ``member`` para a sessão e devolve o caminho da cópia.

        Reabrir um item já aberto reaproveita a cópia existente, para não
        descartar uma edição que ainda não foi gravada no arquivo.
        """
        key = self._key(archive, member)
        with self._lock:
            existing = self._items.get(key)
        if existing is not None and existing.path.is_file():
            return existing.path

        dest = self._root_dir() / uuid.uuid4().hex[:12]
        backend.extract(key[0], dest, password=password, members=[member], overwrite="overwrite")
        path = dest / PurePosixPath(member.replace("\\", "/"))
        if not path.is_file():
            shutil.rmtree(dest, ignore_errors=True)
            raise backend.ArchiveError(f"Item não encontrado no arquivo: {member}")
        stat = path.stat()
        item = OpenedItem(key[0], member, path, (stat.st_mtime_ns, stat.st_size))
        with self._lock:
            self._items[key] = item
        return path

    def stage(
        self, archive: Path, members: list[str], *, password: str | None = None
    ) -> list[Path]:
        """Extrai ``members`` para uma pasta nova da sessão (F16-6, arrastar).

        Devolve o caminho de cada item extraído, para o gerenciador de arquivos
        copiar só esses itens (sem as pastas de cima, como no WinRAR). Não entra
        na detecção de edição: é uma cópia de passagem, apagada com a sessão.
        """
        dest = self._root_dir() / uuid.uuid4().hex[:12]
        backend.extract(
            Path(archive).expanduser(),
            dest,
            password=password,
            members=members,
            overwrite="overwrite",
        )
        paths: list[Path] = []
        for member in members:
            name = member.replace("\\", "/").rstrip("/")
            path = dest / PurePosixPath(name)
            if name and (path.exists() or path.is_symlink()) and path not in paths:
                paths.append(path)
        if not paths:
            shutil.rmtree(dest, ignore_errors=True)
            raise backend.ArchiveError("Nenhum dos itens foi encontrado no arquivo.")
        return paths

    def modified(self, archive: Path | None = None) -> list[OpenedItem]:
        """Cópias alteradas desde a extração (ou desde a última resposta)."""
        wanted = Path(archive).expanduser().resolve() if archive is not None else None
        with self._lock:
            items = list(self._items.values())
        changed = []
        for item in items:
            if wanted is not None and item.archive != wanted:
                continue
            stamp = item.current_stamp()
            if stamp is not None and stamp != item.stamp:
                changed.append(item)
        return changed

    def mark_seen(self, item: OpenedItem) -> None:
        """Aceita o estado atual da cópia (atualizada ou descartada)."""
        stamp = item.current_stamp()
        if stamp is not None:
            item.stamp = stamp

    @staticmethod
    def can_update(item: OpenedItem) -> bool:
        return backend.can_add_to(item.archive)

    def update_archive(self, item: OpenedItem, **kwargs) -> None:
        """Grava a cópia editada de volta no arquivo, no mesmo caminho interno."""
        folder = str(PurePosixPath(item.member.replace("\\", "/")).parent)
        backend.add_to_archive(
            item.archive, [item.path], folder="" if folder == "." else folder, **kwargs
        )
        self.mark_seen(item)

    def forget(self, archive: Path) -> None:
        """Apaga as cópias de ``archive`` (ao fechar ou trocar de arquivo)."""
        wanted = Path(archive).expanduser().resolve()
        with self._lock:
            keys = [key for key in self._items if key[0] == wanted]
            removed = [self._items.pop(key) for key in keys]
        for item in removed:
            root = self._root_dir()
            # Remove a pasta exclusiva desta cópia (primeiro nível sob a raiz).
            top = root / item.path.relative_to(root).parts[0]
            shutil.rmtree(top, ignore_errors=True)

    def cleanup(self) -> None:
        """Apaga todas as cópias (ao fechar o app)."""
        with self._lock:
            self._items.clear()
        if self._root is not None:
            shutil.rmtree(self._root, ignore_errors=True)
