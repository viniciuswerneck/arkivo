"""Testes das preferências: configuração corrompida não pode derrubar o app."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from arkivo import prefs


class PrefsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.file = self.tmp / "arkivo" / "config.json"
        for name, value in (("CONFIG_DIR", self.file.parent), ("CONFIG_FILE", self.file)):
            patch = mock.patch.object(prefs, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def _write(self, text: str) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(text, encoding="utf-8")

    def test_missing_file_gives_defaults(self) -> None:
        self.assertEqual(prefs.load(), prefs.DEFAULTS)

    def test_corrupted_files_fall_back_to_defaults(self) -> None:
        for text in (
            "",
            '{"icon_size": ',
            "[1, 2]",
            '"texto"',
            "null",
            '{"visible_columns": "x"}',
            '{"window_width": "abc", "window_height": null}',
            '{"window_width": true, "large_icons": "sim"}',
            '{"window_width": -5, "window_height": 999999}',
        ):
            with self.subTest(text=text):
                self._write(text)
                loaded = prefs.load()
                self.assertEqual(loaded, prefs.DEFAULTS)

    def test_invalid_bytes_fall_back_to_defaults(self) -> None:
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(b"\xff\xfe\x00{")
        self.assertEqual(prefs.load(), prefs.DEFAULTS)

    def test_valid_values_are_kept_and_unknown_dropped(self) -> None:
        self._write(
            json.dumps(
                {
                    "large_icons": False,
                    "version": 2,
                    "visible_columns": {"crc": False, "method": True, "Inventada": True},
                    "window_width": 1280,
                    "window_height": 720,
                    "estranha": 1,
                }
            )
        )
        loaded = prefs.load()
        self.assertFalse(loaded["large_icons"])
        self.assertEqual((loaded["window_width"], loaded["window_height"]), (1280, 720))
        self.assertFalse(loaded["visible_columns"]["crc"])
        self.assertTrue(loaded["visible_columns"]["method"])
        self.assertTrue(loaded["visible_columns"]["name"])  # padrão para o que faltou
        self.assertNotIn("Inventada", loaded["visible_columns"])
        self.assertNotIn("estranha", loaded)

    def test_version_1_is_migrated(self) -> None:
        """Até a 1.2.1 as preferências guardavam as colunas pelo título em português."""
        self._write(
            json.dumps(
                {
                    "version": 1,
                    "large_icons": False,
                    "visible_columns": {"CRC32": False, "Método": True, "Tamanho": False},
                    "window_width": 1280,
                    "window_height": 720,
                }
            )
        )
        loaded = prefs.load()
        self.assertEqual(loaded["version"], prefs.SCHEMA_VERSION)
        columns = loaded["visible_columns"]
        self.assertEqual(
            (columns["crc"], columns["method"], columns["size"], columns["name"]),
            (False, True, False, True),
        )
        self.assertEqual(set(columns), set(prefs.COLUMN_IDS))
        self.assertFalse(loaded["large_icons"])
        self.assertEqual(loaded["window_width"], 1280)
        # Sem "version" também é v1.
        self._write('{"visible_columns": {"Método": true}}')
        self.assertTrue(prefs.load()["visible_columns"]["method"])

    def test_newer_version_keeps_what_it_understands(self) -> None:
        self._write(json.dumps({"version": 99, "large_icons": False, "novidade": [1]}))
        loaded = prefs.load()
        self.assertFalse(loaded["large_icons"])
        self.assertEqual(loaded["version"], prefs.SCHEMA_VERSION)
        self.assertNotIn("novidade", loaded)

    def test_defaults_are_not_shared(self) -> None:
        first = prefs.load()
        first["visible_columns"]["name"] = False
        self.assertTrue(prefs.load()["visible_columns"]["name"])
        self.assertTrue(prefs.DEFAULTS["visible_columns"]["name"])

    def test_save_round_trip_and_leaves_no_temporary_files(self) -> None:
        data = prefs.load()
        data["window_width"] = 1111
        prefs.save(data)
        self.assertEqual(prefs.load()["window_width"], 1111)
        self.assertEqual(sorted(p.name for p in self.file.parent.iterdir()), ["config.json"])

    def test_failed_write_keeps_the_old_file(self) -> None:
        prefs.save(prefs.load())
        before = self.file.read_text(encoding="utf-8")
        with mock.patch.object(prefs.json, "dump", side_effect=OSError("disco cheio")):
            prefs.save({"window_width": 1})  # não levanta
        self.assertEqual(self.file.read_text(encoding="utf-8"), before)
        self.assertEqual(sorted(p.name for p in self.file.parent.iterdir()), ["config.json"])

    @unittest.skipIf(os.geteuid() == 0, "root ignora permissões")
    def test_read_only_folder_does_not_raise(self) -> None:
        self.file.parent.mkdir(parents=True)
        self.file.parent.chmod(0o500)
        self.addCleanup(self.file.parent.chmod, 0o700)
        with self.assertLogs("arkivo.prefs", "WARNING"):
            prefs.save(prefs.load())


if __name__ == "__main__":
    unittest.main()
