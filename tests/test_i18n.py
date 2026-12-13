"""Idioma: troca em execução, preferência e erros do backend (F12-6, F12-8, F13-2)."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from arkivo import backend, i18n

ROOT = Path(__file__).resolve().parent.parent


class LocaleDirTest(unittest.TestCase):
    def test_environment_override(self) -> None:
        with mock.patch.dict(os.environ, {"ARKIVO_LOCALE_DIR": "/algum/lugar"}):
            self.assertEqual(i18n.get_locale_dir(), Path("/algum/lugar"))

    def test_unknown_language_is_refused(self) -> None:
        self.assertFalse(i18n.set_language("xx"))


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

    def test_preference_choice(self) -> None:
        """F12-7: "system" segue o sistema; um idioma fixo vale mesmo com outro LANG."""
        with mock.patch.dict(os.environ, {"LANG": "pt_BR.UTF-8"}):
            self.assertTrue(i18n.apply_language("en"))
            self.assertEqual(self._error(), "Enter a name.")
            with mock.patch.object(i18n.locale, "getlocale", return_value=("pt_BR", "UTF-8")):
                self.assertTrue(i18n.apply_language("system"))
            self.assertEqual(self._error(), "Informe um nome.")
        self.assertFalse(i18n.apply_language("xx"))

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
