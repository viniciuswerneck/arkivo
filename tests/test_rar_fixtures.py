"""Leitura de RAR com arquivos prontos, sem precisar do ``rar`` (F13-7).

O ``rar`` é trialware e não pode ser redistribuído, então o CI não o tem e
os testes que criam RAR são pulados lá. Estes usam arquivos pequenos de
``tests/fixtures/rar/`` (dados, gerados uma vez com o ``rar``: veja o README
da pasta) e só precisam de quem lê: ``unrar`` ou ``7z``.

No CI, ``ARKIVO_REQUIRE_RAR_READ=1`` transforma "pulado" em falha: se o
leitor sumir da imagem, o CI acusa em vez de passar calado.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from arkivo import backend

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "rar"
PASSWORD = "Senha123"
DATA_SHA256 = "883c4331bdc6bda04b84ad3d2659664c19f03720483a282f862acae807546571"

_TOOLS = backend.detect_tools()
_CAN_READ = bool(_TOOLS.unrar or _TOOLS.sevenzip)
_REQUIRED = os.environ.get("ARKIVO_REQUIRE_RAR_READ") == "1"


@unittest.skipUnless(_CAN_READ or _REQUIRED, "nem 'unrar' nem '7z' instalados")
class RarFixtureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not _CAN_READ:
            raise AssertionError("ARKIVO_REQUIRE_RAR_READ=1, mas não há 'unrar' nem '7z'")

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_list(self) -> None:
        entries = {e.name: e for e in backend.list_entries(FIXTURES / "simples.rar")}
        self.assertEqual(set(entries), {"leia-me.txt", "pasta", "pasta/dentro.txt"})
        self.assertTrue(entries["pasta"].is_dir)
        self.assertEqual(entries["leia-me.txt"].size, len("Olá, Arkivo!\n".encode()))

    def test_extract_and_test(self) -> None:
        archive = FIXTURES / "simples.rar"
        backend.test_archive(archive)
        backend.extract(archive, self.tmp)
        self.assertEqual((self.tmp / "leia-me.txt").read_text(encoding="utf-8"), "Olá, Arkivo!\n")
        self.assertEqual(
            (self.tmp / "pasta" / "dentro.txt").read_text(encoding="utf-8"),
            "conteúdo da pasta\n",
        )

    def test_comment(self) -> None:
        comment = backend.get_comment(FIXTURES / "simples.rar")
        self.assertEqual(comment.strip(), "Comentário de teste")

    def test_password(self) -> None:
        archive = FIXTURES / "senha.rar"
        with self.assertRaises(backend.PasswordError):
            backend.extract(archive, self.tmp / "errada", password="errada")
        backend.extract(archive, self.tmp / "certa", password=PASSWORD)
        self.assertEqual(
            (self.tmp / "certa" / "leia-me.txt").read_text(encoding="utf-8"), "Olá, Arkivo!\n"
        )

    def test_encrypted_names_need_the_password_to_list(self) -> None:
        archive = FIXTURES / "nomes-cifrados.rar"
        with self.assertRaises(backend.PasswordError):
            backend.list_entries(archive)
        names = [e.name for e in backend.list_entries(archive, PASSWORD)]
        self.assertEqual(names, ["leia-me.txt"])

    def test_volumes(self) -> None:
        first = FIXTURES / "volumes.part1.rar"
        entries = backend.list_entries(first)
        self.assertEqual([e.name for e in entries], ["dados.bin"])
        self.assertEqual(entries[0].size, 60_000)
        backend.extract(first, self.tmp)
        digest = hashlib.sha256((self.tmp / "dados.bin").read_bytes()).hexdigest()
        self.assertEqual(digest, DATA_SHA256)

    def test_detected_as_rar_by_signature(self) -> None:
        disguised = self.tmp / "sem-extensao"
        shutil.copy(FIXTURES / "simples.rar", disguised)
        self.assertTrue(backend.is_rar(disguised))
        self.assertEqual(len(backend.list_entries(disguised)), 3)


class PasswordMessageTest(unittest.TestCase):
    """Mensagens de senha errada reconhecidas sem depender do binário."""

    def test_known_messages(self) -> None:
        for text in (
            "Incorrect password for leia-me.txt",  # unrar lt/t
            "The specified password is incorrect.",  # unrar 7.x x
            "ERROR: Wrong password : a.txt",  # 7z
            "Cannot open encrypted archive. Wrong password?",  # 7z, nomes cifrados
        ):
            with self.subTest(text):
                self.assertIsInstance(backend._failure(text, "x"), backend.PasswordError)
        self.assertNotIsInstance(backend._failure("CRC failed", "x"), backend.PasswordError)


if __name__ == "__main__":
    unittest.main()
