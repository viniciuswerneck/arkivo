"""O catálogo em inglês tem de estar completo e coerente com o código."""

from __future__ import annotations

import os
import re
import shutil
import string
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import update_po  # noqa: E402

from arkivo import backend, i18n  # noqa: E402

# Iguais em português e inglês de propósito.
SAME_IN_BOTH = {
    "—",
    "CRC32",
    "OK",
    "SFX",
    "item",
    "Volumes",
    "{percent:.0%}",
    "100 MB",
    "700 MB (CD)",
    "4095 MB (FAT32)",
    "4481 MB (DVD)",
}


def _entries(path: Path) -> list[tuple[str, str, bool]]:
    entries = []
    for block in path.read_text(encoding="utf-8").split("\n\n"):
        lines = block.splitlines()
        if any(line.startswith("#~") for line in lines):
            continue  # obsoleta
        msgid = update_po._field(lines, "msgid")
        if not msgid:
            continue
        fuzzy = any(line.startswith("#,") and "fuzzy" in line for line in lines)
        entries.append((msgid, update_po._field(lines, "msgstr"), fuzzy))
    return entries


def _fields(text: str) -> set[str]:
    return {name for _lit, name, _spec, _conv in string.Formatter().parse(text) if name}


class EnglishCatalogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.entries = _entries(ROOT / "po" / "en.po")

    def test_every_entry_is_translated(self) -> None:
        self.assertGreater(len(self.entries), 200)
        missing = [
            msgid
            for msgid, msgstr, fuzzy in self.entries
            if fuzzy or not msgstr or (msgstr == msgid and msgid not in SAME_IN_BOTH)
        ]
        self.assertEqual(missing, [], "sem tradução em po/en.po")

    def test_placeholders_match(self) -> None:
        for msgid, msgstr, _fuzzy in self.entries:
            with self.subTest(msgid=msgid):
                self.assertEqual(_fields(msgid), _fields(msgstr))
                self.assertEqual(msgid.count("\n"), msgstr.count("\n"))

    def test_catalog_covers_the_code(self) -> None:
        """Toda frase marcada com _() no código está no catálogo."""
        known = {msgid for msgid, _s, _f in self.entries}
        pattern = re.compile(r'\b_\(\s*"((?:[^"\\]|\\.)*)"\s*\)')
        for source in sorted((ROOT / "src" / "arkivo").glob("*.py")):
            text = source.read_text(encoding="utf-8")
            for raw in pattern.findall(text):
                message = raw.encode().decode("unicode_escape").encode("latin-1").decode()
                with self.subTest(source=source.name, message=message):
                    self.assertIn(message, known, "rode scripts/update_po.py")


@unittest.skipUnless(shutil.which("msgfmt"), "msgfmt (gettext) ausente")
class RuntimeLanguageTest(unittest.TestCase):
    """F12-8: erros do backend no idioma do sistema; F12-6: troca em execução."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for language in ("en", "pt_BR"):
            target = self.tmp / language / "LC_MESSAGES" / "arkivo.mo"
            target.parent.mkdir(parents=True)
            subprocess.run(
                ["msgfmt", "-o", str(target), str(ROOT / "po" / f"{language}.po")], check=True
            )
        previous_env = os.environ.get("ARKIVO_LOCALE_DIR")
        previous_lang = os.environ.get("LANG")
        previous = i18n._translation

        def restore() -> None:
            i18n._translation = previous
            for name, value in (("ARKIVO_LOCALE_DIR", previous_env), ("LANG", previous_lang)):
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

        self.addCleanup(restore)
        os.environ["ARKIVO_LOCALE_DIR"] = str(self.tmp)

    def _error(self) -> str:
        with self.assertRaises(backend.ArchiveError) as ctx:
            backend.check_new_name("")
        return str(ctx.exception)

    def test_backend_errors_follow_the_language(self) -> None:
        self.assertTrue(i18n.set_language("en"))
        self.assertEqual(self._error(), "Enter a name.")
        with self.assertRaises(backend.UnsafeEntryError) as ctx:
            backend.validate_entry_names(["../fora"])
        self.assertIn("reference to the parent folder", str(ctx.exception))
        self.assertTrue(i18n.set_language("pt_BR"))
        self.assertEqual(self._error(), "Informe um nome.")

    def test_strings_imported_elsewhere_change_too(self) -> None:
        """Quem fez ``from .i18n import _`` também passa a ver o idioma novo."""
        from arkivo import archive_info_dialog

        i18n.set_language("en")
        self.assertEqual(archive_info_dialog._yes_no(True), "Yes")
        i18n.set_language("pt_BR")
        self.assertEqual(archive_info_dialog._yes_no(True), "Sim")
        self.assertFalse(i18n.set_language("xx"))


if __name__ == "__main__":
    unittest.main()
