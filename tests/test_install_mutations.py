"""Os testes do instalador pegam os defeitos que importam (F13-5)?

Cada caso planta um defeito numa **cópia** do ``install.sh`` e roda a classe
de ``test_install_script`` que deveria pegá-lo: o caso passa só se ela
falhar. Assim um teste que deixasse de verificar de verdade (por exemplo,
aceitando qualquer pacote) é notado.
"""

from __future__ import annotations

import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:  # "discover -s tests" põe tests/ no sys.path; "-m unittest tests.x", a raiz
    import test_install_script as installer_tests
except ImportError:  # pragma: no cover
    from tests import test_install_script as installer_tests

ROOT = Path(__file__).resolve().parent.parent

# nome → (trocas no script, classe de teste que deve falhar)
MUTANTS: dict[str, tuple[list[tuple[str, str]], type[unittest.TestCase]]] = {
    "pacotes Debian e Fedora trocados": (
        [
            (
                'PKG_CMD=(apt-get install -y)\n            PKG_NAME="python3-nautilus"',
                'PKG_CMD=(apt-get install -y)\n            PKG_NAME="nautilus-python"',
            ),
            (
                "PKG_CMD=(dnf install -y)\n            return",
                'PKG_CMD=(dnf install -y)\n            PKG_NAME="python3-nautilus"\n'
                "            return",
            ),
        ],
        installer_tests.PackageSelectionTest,
    ),
    "--no-prompt ignorado": (
        [('if [[ "$arg" == "--no-prompt" ]]; then', 'if [[ "$arg" == "--nunca" ]]; then')],
        installer_tests.NoPromptTest,
    ),
    "--no-prompt ainda pergunta": (
        [('    elif [[ "$NO_PROMPT" == true ]]; then\n', "    elif false; then\n")],
        installer_tests.NoPromptTest,
    ),
    "sem auxiliar, finge que há sudo": (
        [("if command -v sudo >/dev/null 2>&1; then", "if true; then")],
        installer_tests.PackageSelectionTest,
    ),
    "typelib presente basta (runtime ignorado)": (
        [("if nautilus_runtime_present; then", "if nautilus_typelib_present; then")],
        installer_tests.RuntimeDetectionTest,
    ),
}


class InstallerMutationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.original = (ROOT / "install.sh").read_text(encoding="utf-8")
        # Cópia do projeto com links: o script acha data/, po/ etc. ao lado dele.
        self.root = Path(tempfile.mkdtemp(prefix="arkivo-mutant-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        for entry in ROOT.iterdir():
            if entry.name not in ("install.sh", ".git"):
                (self.root / entry.name).symlink_to(entry)

    def _suite_fails(self, script: str, test_class: type[unittest.TestCase]) -> bool:
        target = self.root / "install.sh"
        target.write_text(script, encoding="utf-8")
        target.chmod(0o755)
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(test_class)
        with mock.patch.object(installer_tests, "INSTALL_SH", target):
            result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        self.assertGreater(result.testsRun, 0)
        return not result.wasSuccessful()

    def test_unchanged_copy_passes(self) -> None:
        """Controle: sem defeito, a cópia passa — a falha vem da mutação."""
        for _name, (_reps, test_class) in MUTANTS.items():
            with self.subTest(test_class.__name__):
                self.assertFalse(self._suite_fails(self.original, test_class))

    def test_every_mutant_is_caught(self) -> None:
        for name, (replacements, test_class) in MUTANTS.items():
            with self.subTest(name):
                script = self.original
                for old, new in replacements:
                    self.assertIn(old, script, "o install.sh mudou: atualize a mutação")
                    script = script.replace(old, new, 1)
                self.assertTrue(
                    self._suite_fails(script, test_class),
                    f"{test_class.__name__} não percebeu: {name}",
                )


if __name__ == "__main__":
    unittest.main()
