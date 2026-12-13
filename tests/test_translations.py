"""O catálogo em inglês tem de estar completo e coerente com o código."""

from __future__ import annotations

import re
import string
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import update_po  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
