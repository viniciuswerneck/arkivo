"""Testes da camada backend (sem GTK)."""

from __future__ import annotations

import os
import shutil
import sys
import tarfile
import tempfile
import threading
import time
import unittest
import unittest.mock
import zipfile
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

    def test_folder_member_with_trailing_slash(self) -> None:
        backend.create_archive(self.archive, ["docs", "imagem.bin"], level=1)
        out = self.tmp / "out"
        backend.extract(self.archive, out, members=["docs/"])
        self.assertTrue((out / "docs" / "nota.txt").is_file())
        self.assertFalse((out / "imagem.bin").exists())

        backend.remove_from_archive(self.archive, ["docs/"])
        self.assertTrue(self.archive.is_file())
        names = [e.name for e in backend.list_entries(self.archive)]
        self.assertEqual(names, ["imagem.bin"])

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


class CompressedTarTest(unittest.TestCase):
    """tar.gz/tar.bz2/tar.xz: criar, listar o conteúdo do tar e extrair."""

    FORMATS = ("tar.gz", "tar.bz2", "tar.xz")

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-tar-"))
        self.src = self.tmp / "src"
        self.src.mkdir()
        _make_samples(self.src)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _create(self, fmt: str, **kwargs: object) -> Path:
        archive = self.tmp / f"amostra.{fmt}"
        backend.create_archive(
            archive, [self.src / "docs", self.src / "imagem.bin"], fmt=fmt, **kwargs
        )
        return archive

    def test_create_list_extract_roundtrip(self) -> None:
        for fmt in self.FORMATS:
            with self.subTest(fmt=fmt):
                archive = self._create(fmt, level=5)
                entries = {e.name: e for e in backend.list_entries(archive)}
                self.assertIn("docs", entries)
                self.assertTrue(entries["docs"].is_dir)
                self.assertIn("docs/nota.txt", entries)
                self.assertEqual(entries["imagem.bin"].size, 2048)

                dest = self.tmp / f"out-{fmt}"
                progress: list[float | None] = []
                backend.extract(archive, dest, on_progress=lambda f, _m, p=progress: p.append(f))
                self.assertEqual(
                    (dest / "docs" / "nota.txt").read_bytes(),
                    (self.src / "docs" / "nota.txt").read_bytes(),
                )
                self.assertEqual(
                    (dest / "imagem.bin").read_bytes(), (self.src / "imagem.bin").read_bytes()
                )
                self.assertEqual(progress[-1], 1.0)

    def test_extract_selected_folder(self) -> None:
        archive = self._create("tar.gz")
        dest = self.tmp / "parcial"
        backend.extract(archive, dest, members=["docs"])
        self.assertTrue((dest / "docs" / "nota.txt").is_file())
        self.assertFalse((dest / "imagem.bin").exists())

    def test_lists_tar_made_by_system_tool(self) -> None:
        archive = self.tmp / "sistema.tgz"
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(self.src / "docs", arcname="docs")
        names = {e.name for e in backend.list_entries(archive)}
        self.assertEqual(names, {"docs", "docs/nota.txt"})

    def test_password_is_rejected(self) -> None:
        with self.assertRaises(backend.ArchiveError):
            self._create("tar.gz", password="segredo")
        self.assertFalse((self.tmp / "amostra.tar.gz").exists())

    def test_cancel_leaves_no_partial_file(self) -> None:
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(backend.ArchiveError):
            self._create("tar.xz", cancel=cancel)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["src"])

    def test_unsafe_member_is_refused(self) -> None:
        archive = self.tmp / "mal.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            info = tarfile.TarInfo("../fora.txt")
            info.size = 0
            tar.addfile(info)
        with self.assertRaises(backend.UnsafeEntryError):
            backend.extract(archive, self.tmp / "dest")
        self.assertFalse((self.tmp / "fora.txt").exists())


class FolderMemberSlashTest(unittest.TestCase):
    """Nome de pasta com "/" final: o unrar extraía tudo e o "rar d" apagava
    tudo (e o próprio arquivo, que ficava vazio)."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.archive = self.tmp / "a.rar"
        self.archive.write_bytes(b"Rar!\x1a\x07\x01\x00")

    def _command(self, call, *args, **kwargs) -> list[str]:
        tools = backend.Toolset(unrar="unrar", rar="rar", sevenzip=None)
        with (
            unittest.mock.patch.object(backend, "detect_tools", return_value=tools),
            unittest.mock.patch.object(backend, "_run") as run,
        ):
            call(*args, **kwargs)
        self.last_cwd = run.call_args.kwargs.get("cwd")
        return run.call_args.args[0]

    def test_extract_strips_trailing_slash(self) -> None:
        cmd = self._command(backend.extract, self.archive, self.tmp / "o", members=["pasta/"])
        self.assertEqual(cmd[cmd.index("--") + 2], "pasta")
        self.assertNotIn("pasta/", cmd)
        # Nome igual a uma pasta do diretório atual também virava destino:
        # o unrar roda numa pasta vazia, com caminhos absolutos.
        self.assertIsNotNone(self.last_cwd)
        self.assertTrue(Path(cmd[-1]).is_absolute())
        self.assertTrue(Path(cmd[cmd.index("--") + 1]).is_absolute())

    def test_remove_strips_trailing_slash(self) -> None:
        cmd = self._command(backend.remove_from_archive, self.archive, ["pasta/", "x.txt"])
        self.assertEqual(cmd[cmd.index("--") + 2 :], ["pasta", "x.txt"])

    def test_remove_rejects_only_slashes(self) -> None:
        with self.assertRaises(backend.ArchiveError):
            self._command(backend.remove_from_archive, self.archive, ["/"])


class CreateOptionsCommandTest(unittest.TestCase):
    """F16-7: switches gerados para cada opção (sem precisar dos binários)."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src = self.tmp / "src"
        self.src.mkdir()
        (self.src / "a.txt").write_text("a", encoding="utf-8")
        (self.src / "pasta").mkdir()
        (self.src / "pasta" / "b.txt").write_text("b", encoding="utf-8")

    def _calls(self, fmt: str, sources=None, **kwargs) -> list[unittest.mock._Call]:
        tools = backend.Toolset(unrar="unrar", rar="rar", sevenzip="7z")
        with (
            unittest.mock.patch.object(backend, "detect_tools", return_value=tools),
            unittest.mock.patch.object(backend, "_run") as run,
            unittest.mock.patch.object(backend, "test_archive") as test,
        ):
            backend.create_archive(
                self.tmp / f"out.{fmt}",
                sources or [self.src / "a.txt", self.src / "pasta"],
                fmt=fmt,
                **kwargs,
            )
        self.tested = test.call_args
        return run.call_args_list

    def test_rar_options(self) -> None:
        calls = self._calls(
            "rar", password="S3nha#X", solid=True, recovery_percent=3, encrypt_names=True
        )
        self.assertEqual(len(calls), 2)  # sem volumes: uma chamada por origem
        cmd = calls[0].args[0]
        for switch in ("-s", "-rr3%", "-hp", "-@"):
            self.assertIn(switch, cmd)
        self.assertNotIn("-p", cmd)
        self.assertLess(cmd.index("-s"), cmd.index("--"))
        # F11-7: a senha vai pela entrada padrão, nunca na linha de comando.
        # Senha com maiúscula e "#": nomes de pasta temporária (mkdtemp) só têm
        # minúsculas, dígitos e "_", então ela nunca aparece por acaso no
        # caminho (com "pw", isso acontecia em ~1 de cada 8 execuções).
        self.assertFalse(any("S3nha#X" in arg for arg in cmd))
        self.assertEqual(calls[0].kwargs["stdin_text"], "S3nha#X\n")

    def test_rar_volumes_use_one_call_without_recursion(self) -> None:
        calls = self._calls("rar", volume_size=5_000_000)
        self.assertEqual(len(calls), 1)
        cmd = calls[0].args[0]
        self.assertIn("-v5000000b", cmd)
        self.assertNotIn("-r", cmd)
        self.assertEqual(cmd[cmd.index("--") + 2 :], ["a.txt", "pasta"])
        self.assertEqual(calls[0].kwargs["cwd"], str(self.src.resolve()))

    def test_sevenzip_options(self) -> None:
        call = self._calls("7z", password="S3nha#X", encrypt_names=True, volume_size=1000)[0]
        for switch in ("-p", "-mhe=on", "-v1000b"):
            self.assertIn(switch, call.args[0])
        self.assertFalse(any("S3nha#X" in arg for arg in call.args[0]))
        # Duas vezes: ao atualizar um 7z com nomes cifrados, o 7z pergunta duas.
        self.assertEqual(call.kwargs["stdin_text"], "S3nha#X\nS3nha#X\n")

    def test_test_after_checks_archive_with_password(self) -> None:
        self._calls("zip", password="S3nha#X", test_after=True)
        self.assertEqual(self.tested.kwargs["password"], "S3nha#X")

    def test_volumes_from_different_folders_are_staged(self) -> None:
        other = self.tmp / "outra"
        other.mkdir()
        (other / "c.txt").write_text("c", encoding="utf-8")
        calls = self._calls("7z", sources=[self.src / "a.txt", other / "c.txt"], volume_size=10)
        self.assertEqual(len(calls), 1)
        self.assertIn("arkivo-stage-", calls[0].kwargs["cwd"])

    def test_same_name_from_different_folders_is_refused_for_volumes(self) -> None:
        other = self.tmp / "outra"
        other.mkdir()
        (other / "a.txt").write_text("x", encoding="utf-8")
        with self.assertRaises(backend.ArchiveError):
            self._calls("7z", sources=[self.src / "a.txt", other / "a.txt"], volume_size=10)

    def test_unsupported_combinations_are_refused(self) -> None:
        cases = [
            ("zip", {"solid": True}),
            ("7z", {"recovery_percent": 3}),
            ("rar", {"recovery_percent": 101}),
            ("rar", {"encrypt_names": True}),
            ("zip", {"encrypt_names": True, "password": "x"}),
            ("tar.gz", {"volume_size": 100}),
            ("rar", {"volume_size": 0}),
        ]
        for fmt, kwargs in cases:
            with self.subTest(fmt=fmt, **kwargs), self.assertRaises(backend.ArchiveError):
                self._calls(fmt, **kwargs)

    def test_delete_refuses_archive_inside_source(self) -> None:
        with (
            unittest.mock.patch.object(backend, "_run") as run,
            self.assertRaises(backend.ArchiveError),
        ):
            backend.create_archive(
                self.src / "pasta" / "x.zip",
                [self.src / "pasta"],
                fmt="zip",
                delete_sources=True,
            )
        run.assert_not_called()
        self.assertTrue((self.src / "pasta" / "b.txt").exists())

    def test_delete_only_after_successful_test(self) -> None:
        with unittest.mock.patch.object(
            backend, "test_archive", side_effect=backend.ArchiveError("corrompido")
        ):
            tools = backend.Toolset(unrar=None, rar=None, sevenzip="7z")
            with (
                unittest.mock.patch.object(backend, "detect_tools", return_value=tools),
                unittest.mock.patch.object(backend, "_run"),
                self.assertRaises(backend.ArchiveError),
            ):
                backend.create_archive(
                    self.tmp / "o.zip", [self.src / "a.txt"], fmt="zip", delete_sources=True
                )
        self.assertTrue((self.src / "a.txt").exists())


class CreateOptionsRoundTripTest(unittest.TestCase):
    """F16-7 com os binários de verdade."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src = self.tmp / "src"
        self.src.mkdir()
        (self.src / "big.bin").write_bytes(os.urandom(300_000))
        (self.src / "pasta").mkdir()
        (self.src / "pasta" / "nota.txt").write_text("nota", encoding="utf-8")

    @unittest.skipUnless(backend.detect_tools().rar, "binário 'rar' ausente")
    def test_rar_volumes_recovery_and_test(self) -> None:
        target = self.tmp / "out.rar"
        backend.create_archive(
            target,
            [self.src / "big.bin", self.src / "pasta"],
            level=0,
            volume_size=100_000,
            recovery_percent=3,
            solid=True,
            test_after=True,
        )
        parts = sorted(self.tmp.glob("out.part*.rar"))
        self.assertGreater(len(parts), 1)
        names = {e.name for e in backend.list_entries(parts[0])}
        self.assertTrue({"big.bin", "pasta/nota.txt"} <= names)
        out = self.tmp / "x"
        backend.extract(parts[0], out)
        self.assertEqual((out / "big.bin").read_bytes(), (self.src / "big.bin").read_bytes())

    @unittest.skipUnless(backend.detect_tools().rar, "binário 'rar' ausente")
    def test_rar_encrypted_names_hide_listing(self) -> None:
        target = self.tmp / "out.rar"
        backend.create_archive(
            target, [self.src / "pasta"], password="segredo", encrypt_names=True, test_after=True
        )
        with self.assertRaises(backend.ArchiveError):
            backend.list_entries(target)
        names = {e.name for e in backend.list_entries(target, password="segredo")}
        self.assertIn("pasta/nota.txt", names)

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_sevenzip_volumes_then_delete_sources(self) -> None:
        target = self.tmp / "out.7z"
        backend.create_archive(
            target,
            [self.src / "big.bin", self.src / "pasta"],
            fmt="7z",
            level=0,
            volume_size=100_000,
            delete_sources=True,
        )
        self.assertTrue((self.tmp / "out.7z.002").is_file())
        self.assertFalse((self.src / "big.bin").exists())
        self.assertFalse((self.src / "pasta").exists())
        out = self.tmp / "x"
        backend.extract(self.tmp / "out.7z.001", out)
        self.assertEqual((out / "pasta" / "nota.txt").read_text(encoding="utf-8"), "nota")

    def test_tar_delete_sources(self) -> None:
        target = self.tmp / "out.tar.gz"
        backend.create_archive(target, [self.src / "pasta"], fmt="tar.gz", delete_sources=True)
        self.assertFalse((self.src / "pasta").exists())
        names = {e.name for e in backend.list_entries(target)}
        self.assertIn("pasta/nota.txt", names)


class SplitEntriesTest(unittest.TestCase):
    """RAR dividido: ``unrar lt -v`` repete o item em cada volume."""

    def test_parts_are_merged(self) -> None:
        parts = [
            backend.Entry("big.bin", 300, False, packed_size=100),
            backend.Entry("pasta", 0, True),
            backend.Entry("big.bin", 300, False, packed_size=120, crc="ABCD1234"),
        ]
        merged = backend._merge_split_entries(parts)
        self.assertEqual([e.name for e in merged], ["big.bin", "pasta"])
        self.assertEqual(merged[0].packed_size, 220)
        self.assertEqual(merged[0].crc, "ABCD1234")
        self.assertEqual(merged[0].size, 300)


class PasswordTest(unittest.TestCase):
    """F11-6: senha ausente/errada vira PasswordError; itens marcados como cifrados."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src = self.tmp / "src"
        self.src.mkdir()
        (self.src / "a.txt").write_text("segredo", encoding="utf-8")

    def _make(self, fmt: str, **kwargs) -> Path:
        target = self.tmp / f"c.{fmt}"
        backend.create_archive(target, [self.src / "a.txt"], fmt=fmt, password="abc", **kwargs)
        return target

    def test_failure_classifies_password_messages(self) -> None:
        for text in (
            "Incorrect password for a.txt",
            "ERROR: Wrong password : a.txt",
            "ERROR: x.7z : Cannot open encrypted archive. Wrong password?",
        ):
            self.assertIsInstance(backend._failure(text, "x"), backend.PasswordError)
        self.assertNotIsInstance(backend._failure("CRC failed", "x"), backend.PasswordError)

    def _check_content_encrypted(self, archive: Path) -> None:
        entries = backend.list_entries(archive)  # lista sem senha
        self.assertTrue(backend.needs_password(entries))
        with self.assertRaises(backend.PasswordError):
            backend.extract(archive, self.tmp / "o1")
        with self.assertRaises(backend.PasswordError):
            backend.check_password(archive, "errada", entries)
        backend.check_password(archive, "abc", entries)
        backend.extract(archive, self.tmp / "o2", password="abc")
        self.assertEqual((self.tmp / "o2" / "a.txt").read_text(encoding="utf-8"), "segredo")

    def _check_names_encrypted(self, archive: Path) -> None:
        with self.assertRaises(backend.PasswordError):
            backend.list_entries(archive)
        with self.assertRaises(backend.PasswordError):
            backend.list_entries(archive, "errada")
        entries = backend.list_entries(archive, "abc")
        self.assertEqual([e.name for e in entries], ["a.txt"])
        self.assertTrue(entries[0].encrypted)

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_zip(self) -> None:
        self._check_content_encrypted(self._make("zip"))

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_sevenzip(self) -> None:
        self._check_content_encrypted(self._make("7z"))

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_sevenzip_encrypted_names(self) -> None:
        self._check_names_encrypted(self._make("7z", encrypt_names=True))

    @unittest.skipUnless(
        backend.detect_tools().rar and backend.detect_tools().unrar, "binários RAR ausentes"
    )
    def test_rar(self) -> None:
        self._check_content_encrypted(self._make("rar"))

    @unittest.skipUnless(
        backend.detect_tools().rar and backend.detect_tools().unrar, "binários RAR ausentes"
    )
    def test_rar_encrypted_names(self) -> None:
        self._check_names_encrypted(self._make("rar", encrypt_names=True))

    def test_plain_archive_needs_no_password(self) -> None:
        entries = [backend.Entry("a", 1, False), backend.Entry("d", 0, True)]
        self.assertFalse(backend.needs_password(entries))
        backend.check_password(self.tmp / "nada.zip", "x", entries)  # nada a conferir


class PasswordNotInArgvTest(unittest.TestCase):
    """F11-7: nenhuma operação põe a senha na linha de comando (visível no ``ps``)."""

    SECRET = "SenhaSecreta#42"

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "a.txt").write_text("a", encoding="utf-8")
        self.rar = self.tmp / "x.rar"
        self.rar.write_bytes(b"Rar!\x1a\x07\x01\x00")
        self.zip = self.tmp / "x.zip"
        self.zip.write_bytes(b"PK\x03\x04")

    def _commands(self, call, *args, **kwargs) -> list[tuple[list[str], str | None]]:
        tools = backend.Toolset(unrar="unrar", rar="rar", sevenzip="7z")
        captured = unittest.mock.MagicMock(
            return_value=unittest.mock.MagicMock(returncode=0, stdout="", stderr="")
        )
        with (
            unittest.mock.patch.object(backend, "detect_tools", return_value=tools),
            unittest.mock.patch.object(backend, "_run") as run,
            unittest.mock.patch.object(backend, "_capture", captured),
        ):
            call(*args, **kwargs)
        found = [(c.args[0], c.kwargs.get("stdin_text")) for c in run.call_args_list]
        found += [
            (c.args[0], c.args[1] if len(c.args) > 1 else None) for c in captured.call_args_list
        ]
        self.assertTrue(found, "nenhum comando executado")
        return found

    def _assert_hidden(self, found) -> None:
        for cmd, stdin_text in found:
            self.assertFalse(any(self.SECRET in arg for arg in cmd), cmd)
            # Só a senha, uma linha por pergunta (o "7z a" pode fazer duas).
            self.assertIsNotNone(stdin_text)
            self.assertEqual(set(stdin_text.splitlines()), {self.SECRET})
            self.assertTrue(stdin_text.endswith("\n"))

    def test_every_operation(self) -> None:
        pw = self.SECRET
        module = self.tmp / "teste.sfx"  # o rar aceita qualquer arquivo como módulo
        module.write_bytes(b"x")
        cases = [
            (backend.list_entries, (self.rar, pw), {}),
            (backend.list_entries, (self.zip, pw), {}),
            (backend.extract, (self.rar, self.tmp / "o"), {"password": pw, "validate": False}),
            (backend.extract, (self.zip, self.tmp / "o"), {"password": pw, "validate": False}),
            (backend.test_archive, (self.rar,), {"password": pw}),
            (backend.test_archive, (self.zip,), {"password": pw}),
            (backend.create_archive, (self.tmp / "n.rar", [self.tmp / "a.txt"]), {"password": pw}),
            (
                backend.create_archive,
                (self.tmp / "n.7z", [self.tmp / "a.txt"]),
                {"fmt": "7z", "password": pw, "encrypt_names": True},
            ),
            (backend.add_to_archive, (self.rar, [self.tmp / "a.txt"]), {"password": pw}),
            (backend.add_to_archive, (self.zip, [self.tmp / "a.txt"]), {"password": pw}),
            (
                backend.add_to_archive,
                (self.zip, [self.tmp / "a.txt"]),
                {"password": pw, "folder": "sub"},
            ),
            (
                backend.create_sfx,
                (self.tmp / "s.exe", [self.tmp / "a.txt"]),
                {"password": pw, "sfx_module": str(module)},
            ),
        ]
        for call, args, kwargs in cases:
            with self.subTest(
                call=call.__name__, args=args, **{k: str(v) for k, v in kwargs.items()}
            ):
                self._assert_hidden(self._commands(call, *args, **kwargs))

    def test_without_password_never_prompts(self) -> None:
        for cmd, stdin_text in self._commands(
            backend.extract, self.rar, self.tmp / "o", validate=False
        ):
            self.assertIn("-p-", cmd)
            self.assertIsNone(stdin_text)

    def test_newline_in_password_is_refused(self) -> None:
        with self.assertRaises(backend.ArchiveError):
            backend._read_password("a\nb")

    @unittest.skipUnless(sys.platform.startswith("linux"), "usa /proc")
    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_ps_does_not_show_password_during_extraction(self) -> None:
        src = self.tmp / "src"
        src.mkdir()
        for i in range(3):
            (src / f"f{i}.bin").write_bytes(os.urandom(3_000_000))
        archive = self.tmp / "c.7z"
        backend.create_archive(archive, [src], fmt="7z", level=0, password=self.SECRET)

        seen: list[str] = []

        def scan(_fraction, _message) -> None:
            # Chamado enquanto o 7z ainda roda: varre o que o ps mostraria.
            for cmdline in Path("/proc").glob("[0-9]*/cmdline"):
                try:
                    text = cmdline.read_bytes().replace(b"\0", b" ").decode(errors="replace")
                except OSError:
                    continue
                if str(archive) in text:
                    seen.append(text)

        backend.extract(archive, self.tmp / "out", password=self.SECRET, on_progress=scan)
        self.assertTrue(seen, "o processo do 7z não foi observado")
        self.assertFalse([text for text in seen if self.SECRET in text])
        self.assertTrue((self.tmp / "out" / "src" / "f2.bin").is_file())


@unittest.skipUnless(sys.platform.startswith("linux"), "usa sinais POSIX e /proc")
class CancelTest(unittest.TestCase):
    """F11-8: cancelar encerra o processo (e seus filhos) dentro da carência."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _cancel_after(self, delay: float) -> threading.Event:
        event = threading.Event()
        timer = threading.Timer(delay, event.set)
        timer.start()
        self.addCleanup(timer.cancel)
        return event

    def _pids(self, name: str) -> list[int]:
        return [int(x) for x in (self.tmp / name).read_text().split()]

    @staticmethod
    def _alive(pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        # Zumbi (já saiu, aguardando o pai) também conta como encerrado.
        try:
            state = Path(f"/proc/{pid}/stat").read_text().split(")")[-1].split()[0]
        except OSError:
            return False
        return state != "Z"

    def test_silent_process_is_cancelled_promptly(self) -> None:
        cmd = ["sh", "-c", f"echo $$ > {self.tmp / 'pid'}; exec sleep 30"]
        start = time.monotonic()
        with self.assertRaises(backend.CancelledError):
            backend._run(cmd, on_progress=None, cancel=self._cancel_after(0.3))
        self.assertLess(time.monotonic() - start, 2.0)
        self.assertFalse(self._alive(self._pids("pid")[0]))

    def test_process_ignoring_sigterm_is_killed_with_its_children(self) -> None:
        cmd = [
            "sh",
            "-c",
            f"trap '' TERM; sleep 30 & echo $$ $! > {self.tmp / 'pids'}; wait",
        ]
        start = time.monotonic()
        with (
            unittest.mock.patch.object(backend, "CANCEL_GRACE", 0.3),
            self.assertRaises(backend.CancelledError),
        ):
            backend._run(cmd, on_progress=None, cancel=self._cancel_after(0.3))
        self.assertLess(time.monotonic() - start, 3.0)
        time.sleep(0.1)
        for pid in self._pids("pids"):
            self.assertFalse(self._alive(pid), f"processo {pid} sobreviveu")

    def test_output_and_errors_still_work(self) -> None:
        seen: list[str] = []
        backend._run(
            ["sh", "-c", "echo 10%; echo 100%"],
            on_progress=lambda _f, msg: seen.append(msg),
            cancel=threading.Event(),
        )
        self.assertEqual(seen, ["10%", "100%"])
        with self.assertRaises(backend.ArchiveError) as ctx:
            backend._run(["sh", "-c", "echo deu ruim; exit 3"], on_progress=None, cancel=None)
        self.assertNotIsInstance(ctx.exception, backend.CancelledError)
        self.assertIn("deu ruim", str(ctx.exception))


class TestArchiveTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_corrupted_tar_fails(self) -> None:
        good = self.tmp / "a.tar.gz"
        with tarfile.open(good, "w:gz") as tar:
            data = self.tmp / "d.bin"
            data.write_bytes(os.urandom(200_000))
            tar.add(data, arcname="d.bin")
        backend.test_archive(good)
        bad = self.tmp / "b.tar.gz"
        raw = good.read_bytes()
        bad.write_bytes(raw[: len(raw) // 2])
        with self.assertRaises(backend.ArchiveError):
            backend.test_archive(bad)

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_corrupted_zip_fails(self) -> None:
        import zipfile

        good = self.tmp / "a.zip"
        with zipfile.ZipFile(good, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("d.bin", os.urandom(50_000))
        backend.test_archive(good)
        raw = bytearray(good.read_bytes())
        raw[100:120] = b"\0" * 20
        bad = self.tmp / "b.zip"
        bad.write_bytes(bytes(raw))
        with self.assertRaises(backend.ArchiveError):
            backend.test_archive(bad)


class FormatSizeTest(unittest.TestCase):
    def test_units(self) -> None:
        self.assertEqual(backend.format_size(0), "0 B")
        self.assertEqual(backend.format_size(1024), "1.0 KB")
        self.assertEqual(backend.format_size(1536), "1.5 KB")
        self.assertEqual(backend.format_size(5 * 1024 * 1024), "5.0 MB")


if __name__ == "__main__":
    unittest.main()


class OptionInjectionTest(unittest.TestCase):
    """F11-11: nomes internos e de origem nunca viram switches do rar/7z."""

    NAMES = ("-oEVIL", "@lista")

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-inj-"))
        self.src = self.tmp / "src"
        self.src.mkdir()
        for name in self.NAMES:
            (self.src / name).write_text(name, encoding="utf-8")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _roundtrip(self, fmt: str) -> None:
        archive = self.tmp / f"amostra.{fmt}"
        backend.create_archive(archive, [self.src / n for n in self.NAMES], fmt=fmt, level=1)
        names = {e.name for e in backend.list_entries(archive)}
        self.assertEqual(names, set(self.NAMES))

        dest = self.tmp / f"out-{fmt}"
        backend.extract(archive, dest, members=list(self.NAMES))
        for name in self.NAMES:
            self.assertEqual((dest / name).read_text(encoding="utf-8"), name)
        self.assertEqual(
            sorted(p.name for p in self.tmp.iterdir() if p.name.startswith("EVIL")), []
        )

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_zip_members_with_switch_like_names(self) -> None:
        self._roundtrip("zip")

    @unittest.skipUnless(
        backend.detect_tools().rar and backend.detect_tools().unrar, "rar/unrar ausentes"
    )
    def test_rar_members_with_switch_like_names(self) -> None:
        self._roundtrip("rar")

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_create_does_not_treat_source_as_switch(self) -> None:
        source = self.src / "-sdel"
        source.write_text("não apague", encoding="utf-8")
        archive = self.tmp / "sdel.7z"
        backend.create_archive(archive, [source], fmt="7z", level=1)
        self.assertTrue(source.is_file(), "a origem foi apagada (-sdel virou switch)")
        self.assertEqual({e.name for e in backend.list_entries(archive)}, {"-sdel"})


@unittest.skipUnless(
    backend.detect_tools().rar and backend.detect_tools().unrar, "rar/unrar ausentes"
)
class RarCommentTest(unittest.TestCase):
    """F11-12: gravar e ler o comentário de um RAR."""

    COMMENT = "olá ação ✓\nlinha com dois-pontos: sim\n\nArchive comment: fim"

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-comment-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "x.txt").write_text("x", encoding="utf-8")
        self.archive = self.tmp / "c.rar"
        backend.create_archive(self.archive, [self.tmp / "x.txt"], level=1)

    def test_without_comment_is_empty(self) -> None:
        self.assertEqual(backend.get_comment(self.archive), "")

    def test_set_then_get_roundtrip(self) -> None:
        backend.set_comment(self.archive, self.COMMENT)
        self.assertEqual(backend.get_comment(self.archive), self.COMMENT)
        # O conteúdo do arquivo continua intacto.
        self.assertEqual({e.name for e in backend.list_entries(self.archive)}, {"x.txt"})

    def test_get_with_unrar_only(self) -> None:
        backend.set_comment(self.archive, "comentário\nem duas linhas")
        tools = backend.detect_tools()
        only_unrar = backend.Toolset(unrar=tools.unrar, rar=None, sevenzip=tools.sevenzip)
        with unittest.mock.patch.object(backend, "detect_tools", return_value=only_unrar):
            self.assertEqual(backend.get_comment(self.archive), "comentário\nem duas linhas")

    def test_replace_existing_comment(self) -> None:
        backend.set_comment(self.archive, "primeiro")
        backend.set_comment(self.archive, "segundo")
        self.assertEqual(backend.get_comment(self.archive), "segundo")


class AddToArchiveTest(unittest.TestCase):
    """F16-1: adicionar itens a um arquivo existente (raiz ou subpasta)."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-add-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.base = self.tmp / "base.txt"
        self.base.write_text("base", encoding="utf-8")
        self.src = self.tmp / "novos"
        self.src.mkdir()
        (self.src / "a.txt").write_text("a", encoding="utf-8")
        (self.src / "dir").mkdir()
        (self.src / "dir" / "b.txt").write_text("b", encoding="utf-8")
        (self.src / "-sdel").write_text("hífen", encoding="utf-8")

    def _sources(self) -> list[Path]:
        return [self.src / "a.txt", self.src / "dir", self.src / "-sdel"]

    def _names(self, archive: Path) -> set[str]:
        return {e.name for e in backend.list_entries(archive) if not e.is_dir}

    def _check(self, fmt: str) -> None:
        archive = self.tmp / f"alvo.{fmt}"
        backend.create_archive(archive, [self.base], fmt=fmt, level=1)

        backend.add_to_archive(archive, self._sources())
        self.assertEqual(self._names(archive), {"base.txt", "a.txt", "dir/b.txt", "-sdel"})
        self.assertTrue((self.src / "-sdel").is_file(), "a origem foi apagada")

        backend.add_to_archive(archive, [self.src / "a.txt", self.src / "dir"], folder="sub/pasta/")
        self.assertLessEqual({"sub/pasta/a.txt", "sub/pasta/dir/b.txt"}, self._names(archive))

        dest = self.tmp / f"out-{fmt}"
        backend.extract(archive, dest)
        self.assertEqual(
            (dest / "sub" / "pasta" / "dir" / "b.txt").read_text(encoding="utf-8"), "b"
        )
        self.assertEqual((dest / "base.txt").read_text(encoding="utf-8"), "base")

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_add_to_zip(self) -> None:
        self._check("zip")

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_add_to_7z(self) -> None:
        self._check("7z")

    @unittest.skipUnless(
        backend.detect_tools().rar and backend.detect_tools().unrar, "rar/unrar ausentes"
    )
    def test_add_to_rar(self) -> None:
        self._check("rar")

    def test_add_to_tar_is_refused(self) -> None:
        archive = self.tmp / "alvo.tar.gz"
        backend.create_archive(archive, [self.base], fmt="tar.gz", level=1)
        with self.assertRaises(backend.ArchiveError):
            backend.add_to_archive(archive, [self.src / "a.txt"])

    def test_unsafe_folder_is_refused(self) -> None:
        archive = self.tmp / "alvo.zip"
        archive.write_bytes(b"PK\x05\x06" + b"\x00" * 18)
        for folder in ("../fora", "/abs", "a/../../b"):
            with self.subTest(folder=folder), self.assertRaises(backend.UnsafeEntryError):
                backend.add_to_archive(archive, [self.src / "a.txt"], folder=folder)

    def test_adding_archive_to_itself_is_refused(self) -> None:
        archive = self.tmp / "alvo.zip"
        archive.write_bytes(b"PK\x05\x06" + b"\x00" * 18)
        with self.assertRaises(backend.ArchiveError):
            backend.add_to_archive(archive, [archive])

    def test_can_add_to(self) -> None:
        tools = backend.Toolset(unrar="unrar", rar=None, sevenzip="7z")
        rar = self.tmp / "x.rar"
        rar.write_bytes(b"Rar!\x1a\x07\x01\x00")
        self.assertFalse(backend.can_add_to(rar, tools))
        self.assertTrue(backend.can_add_to(rar, backend.Toolset("unrar", "rar", None)))
        self.assertTrue(backend.can_add_to(self.tmp / "x.zip", tools))
        self.assertFalse(backend.can_add_to(self.tmp / "x.tar.gz", tools))
        self.assertFalse(
            backend.can_add_to(self.tmp / "x.zip", backend.Toolset("unrar", "rar", None))
        )


class _InfoFixture:
    """Uma pasta e dois arquivos de 1000 bytes (F16-10/F16-11)."""

    tmp: Path
    sources: list[Path]

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        src = self.tmp / "src"
        (src / "pasta").mkdir(parents=True)
        (src / "pasta" / "a.txt").write_text("a" * 1000)
        (src / "b.txt").write_text("b" * 1000)
        self.sources = sorted(src.iterdir())

    def _info(self, archive: Path, password: str | None = None) -> backend.ArchiveInfo:
        entries = backend.list_entries(archive, password=password)
        return backend.archive_info(archive, entries, password=password)


class ArchiveInfoTest(_InfoFixture, unittest.TestCase):
    """F16-10: informações do arquivo inteiro, não só do item."""

    @unittest.skipUnless(
        backend.detect_tools().rar and backend.detect_tools().unrar, "rar/unrar ausentes"
    )
    def test_rar_flags(self) -> None:
        plain = self.tmp / "plain.rar"
        backend.create_archive(plain, self.sources, fmt="rar")
        info = self._info(plain)
        self.assertEqual(info.format, "RAR 5")
        self.assertEqual((info.solid, info.recovery, info.locked), (False, False, False))
        self.assertEqual((info.files, info.folders, info.size), (2, 1, 2000))
        self.assertEqual(info.packed, plain.stat().st_size)
        self.assertAlmostEqual(info.ratio or 0, plain.stat().st_size / 2000)

        solid = self.tmp / "solid.rar"
        backend.create_archive(
            solid,
            self.sources,
            fmt="rar",
            solid=True,
            recovery_percent=3,
            password="abc",
            encrypt_names=True,
        )
        info = self._info(solid, "abc")
        self.assertEqual((info.solid, info.recovery, info.encrypted_names), (True, True, True))
        self.assertTrue(info.encrypted_items)

    @unittest.skipUnless(backend.detect_tools().rar, "binário 'rar' ausente")
    def test_rar_volumes_are_summed(self) -> None:
        big = self.tmp / "src" / "grande.bin"
        big.write_bytes(os.urandom(300_000))
        target = self.tmp / "vol.rar"
        backend.create_archive(target, [big], fmt="rar", level=0, volume_size=100_000)
        parts = sorted(self.tmp.glob("vol.part*.rar"))
        self.assertGreater(len(parts), 1)
        info = self._info(parts[0])
        self.assertEqual(info.volumes, parts)
        self.assertEqual(info.packed, sum(p.stat().st_size for p in parts))

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_7z_zip_and_tar(self) -> None:
        seven = self.tmp / "a.7z"
        backend.create_archive(seven, self.sources, fmt="7z")  # 7z já é sólido
        info = self._info(seven)
        self.assertEqual(info.format, "7z")
        self.assertTrue(info.solid)
        self.assertIsNotNone(info.method)
        self.assertIsNone(info.recovery)  # não se aplica

        names = self.tmp / "n.7z"
        backend.create_archive(names, self.sources, fmt="7z", password="abc", encrypt_names=True)
        self.assertTrue(self._info(names, "abc").encrypted_names)

        zipped = self.tmp / "a.zip"
        backend.create_archive(zipped, self.sources, fmt="zip")
        info = self._info(zipped)
        self.assertEqual((info.format, info.solid), ("ZIP", False))
        self.assertEqual((info.files, info.folders), (2, 1))

        tarred = self.tmp / "a.tar.gz"
        backend.create_archive(tarred, self.sources, fmt="tar.gz")
        self.assertEqual(self._info(tarred).format, "tar (gz)")

    def test_info_rows_hide_what_does_not_apply(self) -> None:
        try:
            from arkivo.archive_info_dialog import info_rows
        except (ImportError, ValueError) as exc:  # sem GTK
            self.skipTest(str(exc))
        info = backend.ArchiveInfo(
            path=Path("/x/a.zip"),
            format="ZIP",
            volumes=[Path("/x/a.zip")],
            files=3,
            folders=1,
            size=4000,
            packed=1000,
            solid=False,
        )
        rows = dict(info_rows(info))
        self.assertEqual(rows["Formato"], "ZIP")
        self.assertEqual(rows["Sólido"], "Não")
        self.assertEqual(rows["Taxa"], "25%")
        self.assertEqual(rows["Pasta"], "/x")
        for absent in ("Registro de recuperação", "Bloqueado", "Volumes", "Método"):
            self.assertNotIn(absent, rows)


class ProtectLockConvertTest(_InfoFixture, unittest.TestCase):
    """F16-11: Proteger (Alt+P), Bloquear (Alt+L) e Converter (Alt+Q)."""

    def _rar(self, **kwargs) -> Path:
        target = self.tmp / "a.rar"
        backend.create_archive(target, self.sources, fmt="rar", **kwargs)
        return target

    @unittest.skipUnless(
        backend.detect_tools().rar and backend.detect_tools().unrar, "rar/unrar ausentes"
    )
    def test_protect_then_lock_keeps_recovery_record(self) -> None:
        archive = self._rar()
        backend.protect_archive(archive)
        self.assertTrue(self._info(archive).recovery)
        # Sozinho, o "rar k" descartaria o registro acrescentado com "rr".
        backend.lock_archive(archive)
        info = self._info(archive)
        self.assertEqual((info.locked, info.recovery), (True, True))
        before = archive.read_bytes()
        for change in (
            lambda: backend.remove_from_archive(archive, ["b.txt"]),
            lambda: backend.rename_in_archive(archive, "b.txt", "c.txt"),
            lambda: backend.protect_archive(archive),
        ):
            with self.assertRaises(backend.ArchiveError) as ctx:
                change()
            self.assertIn("bloqueado", str(ctx.exception))
        self.assertEqual(archive.read_bytes(), before)
        backend.test_archive(archive)  # continua legível

    @unittest.skipUnless(
        backend.detect_tools().rar and backend.detect_tools().unrar, "rar/unrar ausentes"
    )
    def test_protect_and_lock_with_encrypted_names(self) -> None:
        archive = self._rar(password="abc", encrypt_names=True)
        with self.assertRaises(backend.PasswordError):
            backend.protect_archive(archive)
        backend.protect_archive(archive, password="abc")
        backend.lock_archive(archive, password="abc")
        info = self._info(archive, "abc")
        self.assertEqual((info.locked, info.recovery), (True, True))

    def test_protect_and_lock_refuse_other_formats(self) -> None:
        other = self.tmp / "a.zip"
        other.write_bytes(b"PK\x05\x06" + b"\0" * 18)
        for call in (backend.protect_archive, backend.lock_archive):
            with self.subTest(call.__name__), self.assertRaises(backend.ArchiveError):
                call(other)

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_convert_zip_to_7z_and_tar(self) -> None:
        source = self.tmp / "a.zip"
        backend.create_archive(source, self.sources, fmt="zip")
        original = source.read_bytes()
        for fmt in ("7z", "tar.xz"):
            with self.subTest(fmt):
                target = self.tmp / f"a.{fmt}"
                backend.convert_archive(source, target, fmt)
                names = {e.name.rstrip("/") for e in backend.list_entries(target)}
                self.assertTrue({"b.txt", "pasta/a.txt"} <= names, names)
        self.assertEqual(source.read_bytes(), original)  # o original não muda
        with self.assertRaises(backend.ArchiveError):  # destino já existe
            backend.convert_archive(source, self.tmp / "a.7z", "7z")
        leftovers = [p.name for p in self.tmp.iterdir() if p.name.startswith(".arkivo-")]
        self.assertEqual(leftovers, [])

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_convert_keeps_password_and_encrypted_names(self) -> None:
        source = self.tmp / "s.7z"
        backend.create_archive(source, self.sources, fmt="7z", password="abc", encrypt_names=True)
        target = self.tmp / "t.zip"
        backend.convert_archive(source, target, "zip", password="abc")
        entries = backend.list_entries(target)
        self.assertTrue(any(e.encrypted for e in entries))  # a senha foi junto
        with self.assertRaises(backend.PasswordError):
            backend.test_archive(target, password="errada")
        backend.test_archive(target, password="abc")
        target7 = self.tmp / "t.7z"
        backend.convert_archive(source, target7, "7z", password="abc")
        self.assertTrue(self._info(target7, "abc").encrypted_names)
        with self.assertRaises(backend.ArchiveError):  # tar não tem senha
            backend.convert_archive(source, self.tmp / "t.tar.gz", "tar.gz", password="abc")
        self.assertFalse((self.tmp / "t.tar.gz").exists())

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_failed_conversion_leaves_nothing(self) -> None:
        source = self.tmp / "a.zip"
        backend.create_archive(source, self.sources, fmt="zip")
        target = self.tmp / "a.7z"
        with (
            unittest.mock.patch.object(
                backend, "test_archive", side_effect=backend.ArchiveError("falhou")
            ),
            self.assertRaises(backend.ArchiveError),
        ):
            backend.convert_archive(source, target, "7z")
        self.assertFalse(target.exists())
        self.assertEqual([p for p in self.tmp.iterdir() if p.name.startswith(".")], [])


class FolderBrowserTest(unittest.TestCase):
    """F16-12: listagem de pastas do disco para o modo navegador."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_lists_files_and_folders(self) -> None:
        (self.tmp / "pasta").mkdir()
        (self.tmp / "a.txt").write_text("12345")
        (self.tmp / ".oculto").write_text("x")
        (self.tmp / "quebrado").symlink_to(self.tmp / "nao-existe")
        entries = {e.name: e for e in backend.list_directory(self.tmp)}
        self.assertEqual(set(entries), {"pasta", "a.txt"})  # sem ocultos nem link quebrado
        self.assertTrue(entries["pasta"].is_dir)
        self.assertEqual((entries["a.txt"].size, entries["a.txt"].is_dir), (5, False))
        self.assertRegex(entries["a.txt"].mtime or "", r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
        hidden = {e.name for e in backend.list_directory(self.tmp, show_hidden=True)}
        self.assertIn(".oculto", hidden)

    def test_missing_folder_is_an_archive_error(self) -> None:
        with self.assertRaises(backend.ArchiveError):
            backend.list_directory(self.tmp / "nao-existe")

    def test_looks_like_archive(self) -> None:
        for name in ("a.zip", "B.RAR", "c.tar.gz", "d.7z", "e.part2.rar", "f.r01", "g.001"):
            with self.subTest(name):
                self.assertTrue(backend.looks_like_archive(self.tmp / name))
        for name in ("nota.txt", "foto.jpg", "sem-extensao"):
            with self.subTest(name):
                self.assertFalse(backend.looks_like_archive(self.tmp / name))
        # RAR sem extensão conhecida: reconhecido pela assinatura.
        disguised = self.tmp / "instalador.bin"
        disguised.write_bytes(b"Rar!\x1a\x07\x01\x00" + b"\0" * 16)
        self.assertTrue(backend.looks_like_archive(disguised))


class ImpliedDirsTest(unittest.TestCase):
    def test_folders_only_in_paths_become_entries(self) -> None:
        entries = [
            backend.Entry(name="raiz.txt", size=1, is_dir=False),
            backend.Entry(name="pasta/sub/b.txt", size=1, is_dir=False),
            backend.Entry(name="pasta/a.txt", size=1, is_dir=False),
            backend.Entry(name="outra", size=0, is_dir=True),
            backend.Entry(name="outra/c.txt", size=1, is_dir=False),
        ]
        result = backend.with_implied_dirs(entries)
        self.assertEqual(result[: len(entries)], entries)  # originais intactos
        added = [(e.name, e.is_dir) for e in result[len(entries) :]]
        self.assertEqual(added, [("pasta", True), ("pasta/sub", True)])

    def test_nothing_to_add(self) -> None:
        entries = [backend.Entry(name="a.txt", size=1, is_dir=False)]
        self.assertEqual(backend.with_implied_dirs(entries), entries)

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_implied_folder_extracts_and_deletes_by_name(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        archive = tmp / "n.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for name in ("raiz.txt", "pasta/a.txt", "pasta/sub/b.txt"):
                zf.writestr(name, "x")
        backend.extract(archive, tmp / "o", members=["pasta"])
        self.assertEqual(
            sorted(p.relative_to(tmp / "o").as_posix() for p in (tmp / "o").rglob("*.txt")),
            ["pasta/a.txt", "pasta/sub/b.txt"],
        )
        backend.remove_from_archive(archive, ["pasta"])
        self.assertEqual([e.name for e in backend.list_entries(archive)], ["raiz.txt"])


class _SampleArchives:
    """Origens com pasta, subpasta e nomes com curinga (F16-8/F16-9)."""

    tmp: Path
    sources: list[Path]

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        src = self.tmp / "src"
        (src / "pasta" / "sub").mkdir(parents=True)
        (src / "pasta" / "a.txt").write_text("a")
        (src / "pasta" / "sub" / "s.txt").write_text("s")
        (src / "raiz.txt").write_text("r")
        (src / "a*b.txt").write_text("x")  # nome com curinga
        (src / "aXb.txt").write_text("y")
        self.sources = sorted(src.iterdir())

    def _names(self, archive: Path, password: str | None = None) -> set[str]:
        return {e.name.rstrip("/") for e in backend.list_entries(archive, password=password)}

    def _made(self, fmt: str, **kwargs) -> Path:
        target = self.tmp / f"t.{fmt}"
        backend.create_archive(target, self.sources, fmt=fmt, **kwargs)
        return target


class RemoveFromArchiveTest(_SampleArchives, unittest.TestCase):
    """F16-8: ``Del`` também em ZIP, 7z e tar (``7z d``), sem curingas."""

    def test_can_remove_from(self) -> None:
        tools = backend.Toolset(unrar=None, rar=None, sevenzip="7z")
        for name, expected in (
            ("a.zip", True),
            ("a.7z", True),
            ("a.tar", True),
            ("a.tar.gz", False),  # tar comprimido não se altera
            ("a.iso", False),  # o 7z só lê
            ("a.rar", False),  # sem o rar
        ):
            with self.subTest(name):
                self.assertEqual(backend.can_remove_from(self.tmp / name, tools), expected)
        with_rar = backend.Toolset(unrar=None, rar="rar", sevenzip=None)
        self.assertTrue(backend.can_remove_from(self.tmp / "a.rar", with_rar))
        self.assertFalse(backend.can_remove_from(self.tmp / "a.zip", with_rar))

    def test_sevenzip_command_is_literal_and_never_carries_a_password(self) -> None:
        archive = self.tmp / "a.zip"
        archive.write_bytes(b"PK\x05\x06" + b"\0" * 18)
        tools = backend.Toolset(unrar=None, rar=None, sevenzip="7z")
        with (
            unittest.mock.patch.object(backend, "detect_tools", return_value=tools),
            unittest.mock.patch.object(backend, "_run") as run,
        ):
            backend.remove_from_archive(archive, ["pasta/", "a*b.txt"], password="segredo")
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[:4], ["7z", "d", "-y", "-spd"])
        self.assertEqual(cmd[cmd.index("--") + 2 :], ["pasta", "a*b.txt"])
        self.assertFalse(any("segredo" in part for part in cmd))
        self.assertEqual(run.call_args.kwargs["stdin_text"], "segredo\n")

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_delete_from_zip_7z_and_tar(self) -> None:
        for fmt in ("zip", "7z", "tar"):
            with self.subTest(fmt):
                archive = self._made(fmt)
                backend.remove_from_archive(archive, ["pasta/", "a*b.txt"])
                # A pasta sai com o conteúdo; "aXb.txt" fica (nome literal).
                self.assertEqual(self._names(archive), {"raiz.txt", "aXb.txt"})

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_delete_from_7z_with_encrypted_names(self) -> None:
        archive = self._made("7z", password="abc", encrypt_names=True)
        with self.assertRaises(backend.PasswordError):
            backend.remove_from_archive(archive, ["raiz.txt"])
        with self.assertRaises(backend.PasswordError):
            backend.remove_from_archive(archive, ["raiz.txt"], password="errada")
        backend.remove_from_archive(archive, ["raiz.txt"], password="abc")
        self.assertNotIn("raiz.txt", self._names(archive, "abc"))
        self.assertIn("aXb.txt", self._names(archive, "abc"))

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_read_only_format_is_refused(self) -> None:
        archive = self.tmp / "a.tar.gz"
        backend.create_archive(archive, self.sources, fmt="tar.gz")
        with self.assertRaises(backend.ArchiveError):
            backend.remove_from_archive(archive, ["raiz.txt"])

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_7z_with_encrypted_names_accepts_several_items_and_additions(self) -> None:
        """Regressão: com uma linha de senha, o 7z travava na 2ª pergunta."""
        archive = self._made("7z", password="abc", encrypt_names=True)
        extra = self.tmp / "extra.txt"
        extra.write_text("e")
        backend.add_to_archive(archive, [extra], password="abc")
        backend.add_to_archive(archive, [extra], folder="sub", password="abc")
        names = self._names(archive, "abc")
        self.assertTrue({"pasta/sub/s.txt", "raiz.txt", "extra.txt", "sub/extra.txt"} <= names)

    @unittest.skipUnless(backend.detect_tools().rar, "binário 'rar' ausente")
    def test_rar_wildcard_that_would_hit_other_items_is_refused(self) -> None:
        archive = self._made("rar")
        with self.assertRaises(backend.ArchiveError) as ctx:
            backend.remove_from_archive(archive, ["a*b.txt"])
        self.assertIn("aXb.txt", str(ctx.exception))
        self.assertIn("aXb.txt", self._names(archive))  # nada foi apagado
        # Escolhendo os dois, não há o que proteger.
        backend.remove_from_archive(archive, ["a*b.txt", "aXb.txt"])
        self.assertEqual(self._names(archive) & {"a*b.txt", "aXb.txt"}, set())

    @unittest.skipUnless(backend.detect_tools().rar, "binário 'rar' ausente")
    def test_delete_from_rar_with_encrypted_names(self) -> None:
        archive = self._made("rar", password="abc", encrypt_names=True)
        with self.assertRaises(backend.PasswordError):
            backend.remove_from_archive(archive, ["raiz.txt"])
        backend.remove_from_archive(archive, ["raiz.txt"], password="abc")
        self.assertNotIn("raiz.txt", self._names(archive, "abc"))


class RenameTest(_SampleArchives, unittest.TestCase):
    """F16-9: ``F2`` renomeia na mesma pasta (``rar rn`` / ``7z rn -spd``)."""

    def test_check_new_name(self) -> None:
        self.assertEqual(backend.check_new_name("  novo.txt "), "novo.txt")
        for bad in ("", "  ", ".", "..", "a/b", "a\\b", "a\0b"):
            with self.subTest(bad=bad), self.assertRaises(backend.ArchiveError):
                backend.check_new_name(bad)

    def test_sevenzip_command(self) -> None:
        archive = self.tmp / "a.zip"
        archive.write_bytes(b"PK\x05\x06" + b"\0" * 18)
        tools = backend.Toolset(unrar=None, rar=None, sevenzip="7z")
        listing = [backend.Entry(name="pasta/a*b.txt", size=1, is_dir=False)]
        with (
            unittest.mock.patch.object(backend, "detect_tools", return_value=tools),
            unittest.mock.patch.object(backend, "list_entries", return_value=listing),
            unittest.mock.patch.object(backend, "_run") as run,
        ):
            new = backend.rename_in_archive(archive, "pasta/a*b.txt", "c.txt", password="S3nha#X")
        self.assertEqual(new, "pasta/c.txt")
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[:4], ["7z", "rn", "-y", "-spd"])
        self.assertEqual(cmd[cmd.index("--") + 2 :], ["pasta/a*b.txt", "pasta/c.txt"])
        self.assertFalse(any("S3nha#X" in part for part in cmd))

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_rename_file_and_folder_in_zip_7z_and_tar(self) -> None:
        for fmt in ("zip", "7z", "tar"):
            with self.subTest(fmt):
                archive = self._made(fmt)
                backend.rename_in_archive(archive, "pasta/", "nova")
                backend.rename_in_archive(archive, "nova/a.txt", "b.txt")
                names = self._names(archive)
                self.assertTrue({"nova", "nova/b.txt", "nova/sub/s.txt"} <= names, names)
                self.assertFalse(any(n.startswith("pasta") for n in names), names)

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_existing_name_is_refused(self) -> None:
        archive = self._made("zip")
        before = archive.read_bytes()
        for target in ("aXb.txt", "pasta"):
            with self.subTest(target), self.assertRaises(backend.ArchiveError) as ctx:
                backend.rename_in_archive(archive, "raiz.txt", target)
            self.assertIn("Já existe", str(ctx.exception))
        self.assertEqual(archive.read_bytes(), before)
        with self.assertRaises(backend.ArchiveError):
            backend.rename_in_archive(archive, "nada.txt", "x.txt")
        # Mudar só maiúsculas/minúsculas do próprio item é permitido.
        backend.rename_in_archive(archive, "raiz.txt", "RAIZ.txt")
        self.assertIn("RAIZ.txt", self._names(archive))

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_implied_folder(self) -> None:
        archive = self.tmp / "n.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for name in ("raiz.txt", "pasta/a.txt", "pasta/sub/b.txt"):
                zf.writestr(name, "x")
        backend.rename_in_archive(archive, "pasta", "nova")
        self.assertEqual(
            sorted(e.name for e in backend.list_entries(archive)),
            ["nova/a.txt", "nova/sub/b.txt", "raiz.txt"],
        )

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_7z_with_encrypted_names(self) -> None:
        archive = self._made("7z", password="abc", encrypt_names=True)
        with self.assertRaises(backend.PasswordError):
            backend.rename_in_archive(archive, "raiz.txt", "x.txt")
        backend.rename_in_archive(archive, "raiz.txt", "x.txt", password="abc")
        self.assertIn("x.txt", self._names(archive, "abc"))

    @unittest.skipUnless(backend.detect_tools().rar, "binário 'rar' ausente")
    def test_rar_rename_and_wildcards(self) -> None:
        archive = self._made("rar", password="abc", encrypt_names=True)
        backend.rename_in_archive(archive, "pasta", "nova", password="abc")
        self.assertIn("nova/sub/s.txt", self._names(archive, "abc"))
        # "a*b.txt" alcançaria "aXb.txt": recusado, nada muda.
        with self.assertRaises(backend.ArchiveError):
            backend.rename_in_archive(archive, "a*b.txt", "z.txt", password="abc")
        with self.assertRaises(backend.ArchiveError):
            backend.rename_in_archive(archive, "raiz.txt", "r*.txt", password="abc")
        self.assertTrue({"a*b.txt", "aXb.txt", "raiz.txt"} <= self._names(archive, "abc"))


@unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
class SevenZipFolderListingTest(unittest.TestCase):
    """Pastas de um .7z precisam ser listadas como pastas (sem campo "Folder")."""

    def test_7z_directories_are_dirs(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="arkivo-7zdir-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "pasta" / "sub").mkdir(parents=True)
        (tmp / "pasta" / "sub" / "f.txt").write_text("f", encoding="utf-8")
        archive = tmp / "a.7z"
        backend.create_archive(archive, [tmp / "pasta"], fmt="7z", level=1)
        kinds = {e.name: e.is_dir for e in backend.list_entries(archive)}
        self.assertEqual(kinds, {"pasta": True, "pasta/sub": True, "pasta/sub/f.txt": False})


class OverwriteModeTest(unittest.TestCase):
    """F16-2: sobrescrever, pular ou renomear ao extrair; detectar conflitos."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-ow-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        src = self.tmp / "src"
        (src / "p").mkdir(parents=True)
        (src / "a.txt").write_text("NOVO", encoding="utf-8")
        (src / "p" / "b.txt").write_text("NOVO", encoding="utf-8")
        self.sources = [src / "a.txt", src / "p"]

    def _dest(self, name: str) -> Path:
        dest = self.tmp / name
        (dest / "p").mkdir(parents=True)
        (dest / "a.txt").write_text("VELHO", encoding="utf-8")
        return dest

    def _files(self, dest: Path) -> dict[str, str]:
        return {
            str(p.relative_to(dest)): p.read_text(encoding="utf-8")
            for p in dest.rglob("*")
            if p.is_file()
        }

    def _check(self, fmt: str) -> None:
        archive = self.tmp / f"t.{fmt}"
        backend.create_archive(archive, self.sources, fmt=fmt, level=1)
        entries = backend.list_entries(archive)

        dest = self._dest(f"conf-{fmt}")
        self.assertEqual(backend.find_conflicts(entries, dest), ["a.txt"])
        self.assertEqual(backend.find_conflicts(entries, dest, members=["p"]), [])
        self.assertEqual(backend.find_conflicts(entries, self.tmp / "nao-existe"), [])

        dest = self._dest(f"skip-{fmt}")
        backend.extract(archive, dest, overwrite="skip")
        self.assertEqual(self._files(dest), {"a.txt": "VELHO", "p/b.txt": "NOVO"})

        dest = self._dest(f"over-{fmt}")
        backend.extract(archive, dest, overwrite="overwrite")
        self.assertEqual(self._files(dest), {"a.txt": "NOVO", "p/b.txt": "NOVO"})

        dest = self._dest(f"ren-{fmt}")
        backend.extract(archive, dest, overwrite="rename")
        files = self._files(dest)
        self.assertEqual(files.pop("a.txt"), "VELHO")
        self.assertEqual(files.pop("p/b.txt"), "NOVO")
        self.assertEqual(list(files.values()), ["NOVO"], files)
        renamed = next(iter(files))
        self.assertTrue(renamed.startswith("a") and renamed.endswith(".txt"), renamed)

    @unittest.skipUnless(backend.detect_tools().sevenzip, "binário '7z' ausente")
    def test_zip(self) -> None:
        self._check("zip")

    @unittest.skipUnless(
        backend.detect_tools().rar and backend.detect_tools().unrar, "rar/unrar ausentes"
    )
    def test_rar(self) -> None:
        self._check("rar")

    def test_tar_gz(self) -> None:
        self._check("tar.gz")

    def test_invalid_mode(self) -> None:
        archive = self.tmp / "t.tar.gz"
        backend.create_archive(archive, self.sources, fmt="tar.gz")
        with self.assertRaises(ValueError):
            backend.extract(archive, self.tmp / "x", overwrite="ask")


class DefaultExtractDirTest(unittest.TestCase):
    """Destino padrão como no WinRAR: pasta com o nome do arquivo, ao lado dele."""

    def test_names(self) -> None:
        base = Path("/dados")
        cases = {
            "backup.rar": "backup",
            "fotos.tar.gz": "fotos",
            "a.b.zip": "a.b",
            "docs.tgz": "docs",
            "sem_extensao": "sem_extensao_extraido",
            "filme.part1.rar": "filme",
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(backend.default_extract_dir(base / name), base / expected)

    def test_relative_path_becomes_absolute(self) -> None:
        self.assertEqual(backend.default_extract_dir("x.zip"), Path.cwd() / "x")
