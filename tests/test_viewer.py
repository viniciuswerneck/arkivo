"""Testes da sessão de visualização (F16-4), sem GTK."""

from __future__ import annotations

import os
import shutil
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from arkivo import backend
from arkivo.viewer import ViewSession


def _touch_later(path: Path, text: str) -> None:
    """Grava ``text`` garantindo mtime diferente (sistemas de arquivo com 1 s)."""
    stat = path.stat()
    path.write_text(text, encoding="utf-8")
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))


class ViewSessionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-viewer-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.session = ViewSession(root=self.tmp / "sessao")
        self.addCleanup(self.session.cleanup)
        self.archive = self.tmp / "a.zip"
        with zipfile.ZipFile(self.archive, "w") as zf:
            zf.writestr("raiz.txt", "raiz")
            zf.writestr("pasta/nota.txt", "original")

    def test_open_extracts_into_session_and_tracks(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        path = self.session.extract(self.archive, "pasta/nota.txt")
        self.assertEqual(path.read_text(encoding="utf-8"), "original")
        self.assertTrue(path.is_relative_to(self.tmp / "sessao"))
        self.assertEqual(self.session.modified(self.archive), [])

    def test_open_same_item_twice_reuses_copy(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        first = self.session.extract(self.archive, "raiz.txt")
        _touch_later(first, "editado")
        second = self.session.extract(self.archive, "raiz.txt")
        # Reabrir não pode descartar uma edição ainda não salva no arquivo.
        self.assertEqual(second, first)
        self.assertEqual(second.read_text(encoding="utf-8"), "editado")

    def test_modified_and_update_archive(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        path = self.session.extract(self.archive, "pasta/nota.txt")
        _touch_later(path, "alterado")

        changed = self.session.modified(self.archive)
        self.assertEqual([item.member for item in changed], ["pasta/nota.txt"])
        self.assertEqual(self.session.modified(self.tmp / "outro.zip"), [])

        self.session.update_archive(changed[0])
        self.assertEqual(self.session.modified(self.archive), [])
        with zipfile.ZipFile(self.archive) as zf:
            self.assertEqual(zf.read("pasta/nota.txt").decode(), "alterado")
            self.assertEqual(zf.read("raiz.txt").decode(), "raiz")

    def test_discard_marks_as_seen(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        path = self.session.extract(self.archive, "raiz.txt")
        _touch_later(path, "x")
        item = self.session.modified(self.archive)[0]
        self.session.mark_seen(item)
        self.assertEqual(self.session.modified(self.archive), [])

    def test_forget_and_cleanup_remove_copies(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        path = self.session.extract(self.archive, "raiz.txt")
        self.session.forget(self.archive)
        self.assertFalse(path.exists())
        self.session.extract(self.archive, "raiz.txt")
        self.session.cleanup()
        self.assertFalse((self.tmp / "sessao").exists())

    def test_missing_member_raises(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        with self.assertRaises(backend.ArchiveError):
            self.session.extract(self.archive, "nao-existe.txt")

    def test_tar_cannot_be_updated(self) -> None:
        tar = self.tmp / "t.tar.gz"
        src = self.tmp / "f.txt"
        src.write_text("f", encoding="utf-8")
        backend.create_archive(tar, [src], fmt="tar.gz")
        path = self.session.extract(tar, "f.txt")
        _touch_later(path, "novo")
        item = self.session.modified(tar)[0]
        self.assertFalse(self.session.can_update(item))
        with self.assertRaises(backend.ArchiveError):
            self.session.update_archive(item)

    def test_deleted_copy_is_not_reported(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        path = self.session.extract(self.archive, "raiz.txt")
        time.sleep(0.01)
        path.unlink()
        self.assertEqual(self.session.modified(self.archive), [])


if __name__ == "__main__":
    unittest.main()


class StageTest(unittest.TestCase):
    """Extração de passagem para arrastar itens para fora (F16-6)."""

    def setUp(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-viewer-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.session = ViewSession(root=self.tmp / "sessao")
        self.addCleanup(self.session.cleanup)
        self.archive = self.tmp / "a.zip"
        with zipfile.ZipFile(self.archive, "w") as zf:
            zf.writestr("raiz.txt", "raiz")
            zf.writestr("pasta/nota.txt", "nota")
            zf.writestr("pasta/sub/funda.txt", "funda")

    def test_returns_each_item_without_parent_folders(self) -> None:
        paths = self.session.stage(self.archive, ["pasta/nota.txt", "pasta/sub/"])
        self.assertEqual([p.name for p in paths], ["nota.txt", "sub"])
        self.assertEqual(paths[0].read_text(encoding="utf-8"), "nota")
        self.assertEqual((paths[1] / "funda.txt").read_text(encoding="utf-8"), "funda")
        self.assertFalse((paths[0].parent.parent / "raiz.txt").exists())
        self.assertTrue(paths[0].is_relative_to(self.tmp / "sessao"))

    def test_is_not_tracked_as_viewed(self) -> None:
        path = self.session.stage(self.archive, ["raiz.txt"])[0]
        _touch_later(path, "mudou")
        self.assertEqual(self.session.modified(), [])

    def test_missing_member_raises_and_leaves_nothing(self) -> None:
        with self.assertRaises(backend.ArchiveError):
            self.session.stage(self.archive, ["nao-existe.txt"])
        self.assertEqual(list((self.tmp / "sessao").iterdir()), [])
