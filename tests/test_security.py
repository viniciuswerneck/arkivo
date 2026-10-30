"""Testes de segurança: validação de caminhos internos (anti zip-slip)."""

from __future__ import annotations

import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from arkivo import backend


class EntryNameValidationTest(unittest.TestCase):
    """Validação pura, sem depender de binários externos."""

    def test_accepts_common_names(self) -> None:
        for name in (
            "arquivo.txt",
            "docs/nota.txt",
            "pasta com espaço/áéíõü.txt",
            "./relativo.txt",
            "pasta..com..pontos/arquivo.txt",
        ):
            with self.subTest(name=name):
                self.assertTrue(backend.is_safe_entry_name(name))

    def test_rejects_traversal(self) -> None:
        for name in (
            "../evil.txt",
            "docs/../../evil.txt",
            "..\\evil.txt",
            "a/b/../../../evil.txt",
            # Conservador de propósito: qualquer segmento '..' é recusado.
            "a/b/../c/../d.txt",
        ):
            with self.subTest(name=name):
                self.assertFalse(backend.is_safe_entry_name(name))
                self.assertIn("pai", backend.unsafe_entry_reason(name) or "")

    def test_rejects_absolute_paths(self) -> None:
        for name in (
            "/etc/passwd",
            "\\Windows\\system32\\evil.dll",
            "//servidor/share/evil.txt",
            "C:\\Windows\\evil.dll",
            "C:/Windows/evil.dll",
            "C:relativo-ambiguo.txt",
        ):
            with self.subTest(name=name):
                self.assertFalse(backend.is_safe_entry_name(name))

    def test_rejects_empty_and_nul(self) -> None:
        self.assertFalse(backend.is_safe_entry_name(""))
        self.assertFalse(backend.is_safe_entry_name("a\x00b.txt"))

    def test_validate_entry_names_raises(self) -> None:
        backend.validate_entry_names(["ok/a.txt", "ok/b.txt"])
        with self.assertRaises(backend.UnsafeEntryError):
            backend.validate_entry_names(["ok/a.txt", "../evil.txt"])


@unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
class ZipSlipExtractTest(unittest.TestCase):
    """Garante que a extração recusa o arquivo antes de escrever no disco."""

    def test_extract_refuses_traversal_zip(self) -> None:
        with tempfile.TemporaryDirectory(prefix="arkivo-slip-") as tmp:
            root = Path(tmp)
            archive = root / "malicioso.zip"
            info = zipfile.ZipInfo("../escapou.txt")
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr(info, "não deveria sair da pasta")

            dest = root / "destino"
            outside = root / "escapou.txt"

            with self.assertRaises(backend.UnsafeEntryError):
                backend.extract(archive, dest)

            self.assertFalse(outside.exists(), "arquivo escapou do destino")
            self.assertFalse(dest.exists(), "pasta de destino foi criada antes da validação")

    def test_extract_refuses_absolute_zip(self) -> None:
        with tempfile.TemporaryDirectory(prefix="arkivo-abs-") as tmp:
            root = Path(tmp)
            archive = root / "absoluto.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr(zipfile.ZipInfo("/tmp/arkivo-nao-deve-existir.txt"), "x")

            with self.assertRaises(backend.UnsafeEntryError):
                backend.extract(archive, root / "destino")

    def test_validate_false_skips_check(self) -> None:
        """O escape hatch existe, mas é explícito."""
        with tempfile.TemporaryDirectory(prefix="arkivo-skip-") as tmp:
            root = Path(tmp)
            archive = root / "ok.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("dentro.txt", "conteúdo")

            dest = root / "destino"
            backend.extract(archive, dest, validate=False)
            self.assertTrue((dest / "dentro.txt").is_file())


class ZipInfoHelperTest(unittest.TestCase):
    """Sanidade do helper usado nos testes (evita falso positivo)."""

    def test_zipfile_allows_traversal_name(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            zf.writestr(zipfile.ZipInfo("../x.txt"), "x")
        with zipfile.ZipFile(buffer) as zf:
            self.assertIn("../x.txt", zf.namelist())


if __name__ == "__main__":
    unittest.main()
