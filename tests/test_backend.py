"""Testes da camada backend (sem GTK)."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from arkivo import backend


def _make_samples(root: Path) -> None:
    (root / "docs").mkdir()
    (root / "docs" / "nota.txt").write_text("olá arkivo\n", encoding="utf-8")
    (root / "imagem.bin").write_bytes(os.urandom(2048))


@unittest.skipUnless(backend.detect_tools().rar, "binário 'rar' ausente")
class RarRoundTripTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.src = self.tmp / "src"
        self.src.mkdir()
        _make_samples(self.src)
        self.old_cwd = Path.cwd()
        os.chdir(self.src)
        self.archive = self.tmp / "amostra.rar"

    def tearDown(self) -> None:
        os.chdir(self.old_cwd)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_create_list_extract(self) -> None:
        backend.create_archive(self.archive, ["docs", "imagem.bin"], level=1)
        self.assertTrue(self.archive.is_file())

        entries = backend.list_entries(self.archive)
        names = {e.name for e in entries}
        self.assertIn("imagem.bin", names)
        self.assertIn("docs/nota.txt", names)

        files = [e for e in entries if not e.is_dir]
        self.assertEqual(len(files), 2)
        self.assertTrue(all(e.size > 0 for e in files))

        dest = self.tmp / "out"
        progress: list[float | None] = []
        backend.extract(self.archive, dest, on_progress=lambda f, _m: progress.append(f))

        self.assertEqual((dest / "imagem.bin").read_bytes(), (self.src / "imagem.bin").read_bytes())
        self.assertEqual((dest / "docs" / "nota.txt").read_text(encoding="utf-8"), "olá arkivo\n")
        self.assertTrue(progress, "nenhum progresso reportado")

    def test_extract_selected_members(self) -> None:
        backend.create_archive(self.archive, ["docs", "imagem.bin"], level=1)
        dest = self.tmp / "parcial"
        backend.extract(self.archive, dest, members=["docs/nota.txt"])

        self.assertTrue((dest / "docs" / "nota.txt").is_file())
        self.assertFalse((dest / "imagem.bin").exists())

    def test_password(self) -> None:
        backend.create_archive(self.archive, ["imagem.bin"], password="segredo")
        entries = backend.list_entries(self.archive, password="segredo")
        self.assertEqual([e.name for e in entries], ["imagem.bin"])

        dest = self.tmp / "out"
        backend.extract(self.archive, dest, password="segredo")
        self.assertTrue((dest / "imagem.bin").is_file())

        with self.assertRaises(backend.ArchiveError):
            backend.extract(self.archive, self.tmp / "wrong")


@unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
class SevenZipTest(unittest.TestCase):
    def test_create_and_list_zip(self) -> None:
        with tempfile.TemporaryDirectory(prefix="arkivo-7z-") as tmp:
            root = Path(tmp)
            _make_samples(root)
            archive = root / "amostra.zip"
            old_cwd = Path.cwd()
            os.chdir(root)
            try:
                backend.create_archive(archive, ["docs", "imagem.bin"], fmt="zip")
            finally:
                os.chdir(old_cwd)

            entries = backend.list_entries(archive)
            names = {e.name for e in entries}
            self.assertIn("imagem.bin", names)
            self.assertTrue(any(name.endswith("nota.txt") for name in names))


class FormatSizeTest(unittest.TestCase):
    def test_units(self) -> None:
        self.assertEqual(backend.format_size(0), "0 B")
        self.assertEqual(backend.format_size(1024), "1.0 KB")
        self.assertEqual(backend.format_size(1536), "1.5 KB")
        self.assertEqual(backend.format_size(5 * 1024 * 1024), "5.0 MB")


if __name__ == "__main__":
    unittest.main()
