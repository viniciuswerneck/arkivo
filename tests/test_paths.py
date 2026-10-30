"""Testes de caminhos não triviais: espaços, acentos e bytes não-UTF-8."""

from __future__ import annotations

import os
import tarfile
import tempfile
import unittest
from pathlib import Path

from arkivo import backend


def _rar_or_skip() -> None:
    if not backend.detect_tools().rar:
        raise unittest.SkipTest("binário 'rar' ausente")


class SpaceAndAccentTest(unittest.TestCase):
    def test_zip_roundtrip_with_spaces_and_accents(self) -> None:
        tools = backend.detect_tools()
        if not tools.sevenzip:
            self.skipTest("binário '7z' ausente")

        with tempfile.TemporaryDirectory(prefix="arkivo-nomes-") as tmp:
            root = Path(tmp)
            src = root / "origem com espaço"
            src.mkdir()
            names = ["relatório final.txt", "ação çãõ.txt", "sub pasta/arquivo 1.txt"]
            for name in names:
                target = src / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(f"conteúdo de {name}\n", encoding="utf-8")

            archive = root / "nomes.zip"
            old_cwd = Path.cwd()
            os.chdir(src)
            try:
                backend.create_archive(archive, ["."], fmt="zip")
            finally:
                os.chdir(old_cwd)

            entries = backend.list_entries(archive)
            listed = {entry.name.replace("\\", "/") for entry in entries}
            for name in names:
                self.assertTrue(
                    any(part.endswith(name) for part in listed),
                    f"{name!r} não apareceu em {sorted(listed)}",
                )

            dest = root / "saída com acento"
            backend.extract(archive, dest)
            found = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}
            for name in names:
                self.assertTrue(
                    any(part.endswith(name) for part in found),
                    f"{name!r} não foi extraído; encontrado: {sorted(found)}",
                )

    def test_rar_roundtrip_with_spaces_and_accents(self) -> None:
        _rar_or_skip()
        with tempfile.TemporaryDirectory(prefix="arkivo-nomes-rar-") as tmp:
            root = Path(tmp)
            src = root / "origem"
            src.mkdir()
            (src / "nota ção.txt").write_text("olá\n", encoding="utf-8")

            archive = root / "nomes.rar"
            old_cwd = Path.cwd()
            os.chdir(src)
            try:
                backend.create_archive(archive, ["nota ção.txt"], level=1)
            finally:
                os.chdir(old_cwd)

            dest = root / "destino"
            backend.extract(archive, dest)
            self.assertTrue((dest / "nota ção.txt").is_file())


class NonUtf8NameTest(unittest.TestCase):
    """Nomes com bytes inválidos em UTF-8 não devem derrubar listagem/extração."""

    def test_list_and_extract_non_utf8_filename(self) -> None:
        tools = backend.detect_tools()
        if not tools.sevenzip:
            self.skipTest("binário '7z' ausente")

        raw_name = b"arquivo_\xff\xfe.txt"
        fs_name = os.fsdecode(raw_name)

        with tempfile.TemporaryDirectory(prefix="arkivo-bytes-") as tmp:
            root = Path(tmp)
            src = root / "origem"
            src.mkdir()
            file_path = os.path.join(os.fsencode(src), raw_name)
            with open(file_path, "wb") as handle:
                handle.write(b"conteudo binario\n")

            archive = root / "bytes.zip"
            old_cwd = os.getcwd()
            os.chdir(src)
            try:
                backend.create_archive(archive, [fs_name], fmt="zip")
            finally:
                os.chdir(old_cwd)

            # Não deve levantar UnicodeDecodeError.
            entries = backend.list_entries(archive)
            self.assertTrue(entries, "nenhuma entrada listada")

            dest = root / "destino"
            backend.extract(archive, dest)
            produced = os.listdir(os.fsencode(dest))
            self.assertIn(raw_name, produced, f"bytes extraídos: {produced!r}")

            extracted = os.path.join(os.fsencode(dest), raw_name)
            with open(extracted, "rb") as handle:
                self.assertEqual(handle.read(), b"conteudo binario\n")


class LargeArchiveTest(unittest.TestCase):
    """F8-2: listar 10k+ entradas sem degradação grosseira."""

    def test_list_ten_thousand_entries(self) -> None:
        tools = backend.detect_tools()
        if not tools.sevenzip and not tools.unrar:
            self.skipTest("nenhum binário de listagem disponível")

        with tempfile.TemporaryDirectory(prefix="arkivo-10k-") as tmp:
            root = Path(tmp)
            archive = root / "muitos.tar"
            count = 10_000
            with tarfile.open(archive, "w") as tar:
                payload = b"x"
                for index in range(count):
                    info = tarfile.TarInfo(f"pasta/arquivo_{index:05d}.txt")
                    info.size = len(payload)
                    tar.addfile(info, io_bytes(payload))

            import time

            started = time.monotonic()
            entries = backend.list_entries(archive)
            elapsed = time.monotonic() - started

            self.assertEqual(len(entries), count)
            self.assertLess(elapsed, 20.0, f"listagem de {count} entradas levou {elapsed:.1f}s")


def io_bytes(data: bytes):
    """Pequeno helper para evitar import de io no topo (legibilidade)."""
    import io

    return io.BytesIO(data)


if __name__ == "__main__":
    unittest.main()
