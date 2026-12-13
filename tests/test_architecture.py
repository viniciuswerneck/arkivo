"""Regras de arquitetura do AGENTS.md verificadas automaticamente."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path
from unittest import mock

from arkivo import backend

SRC = Path(__file__).resolve().parent.parent / "src" / "arkivo"


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


class LayeringTest(unittest.TestCase):
    def test_backend_never_imports_gtk(self) -> None:
        for module in ("backend.py", "i18n.py", "prefs.py"):
            with self.subTest(module):
                imported = _imports(SRC / module)
                self.assertFalse(
                    [name for name in imported if name.startswith(("gi", "gi."))], imported
                )

    def test_no_private_backend_api_outside_backend(self) -> None:
        """F12-2: a interface só usa a API pública do backend."""
        offenders = []
        for path in sorted(SRC.glob("*.py")):
            if path.name == "backend.py":
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if (
                    isinstance(node, ast.Attribute)
                    and isinstance(node.value, ast.Name)
                    and node.value.id == "backend"
                    and node.attr.startswith("_")
                ):
                    offenders.append(f"{path.name}:{node.lineno} backend.{node.attr}")
                if isinstance(node, ast.ImportFrom) and node.module in (
                    "backend",
                    "arkivo.backend",
                ):
                    offenders += [
                        f"{path.name}:{node.lineno} {alias.name}"
                        for alias in node.names
                        if alias.name.startswith("_")
                    ]
        self.assertEqual(offenders, [])

    def test_no_shell_true(self) -> None:
        for path in sorted(SRC.glob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.keyword) and node.arg == "shell":
                    with self.subTest(f"{path.name}:{node.value.lineno}"):
                        self.assertFalse(
                            isinstance(node.value, ast.Constant) and node.value.value is True
                        )


class ToolCacheTest(unittest.TestCase):
    """F12-4: ``shutil.which`` no máximo uma vez por ferramenta por sessão."""

    def setUp(self) -> None:
        backend._tools = None
        self.addCleanup(setattr, backend, "_tools", None)

    def test_tools_are_resolved_once(self) -> None:
        with mock.patch.object(backend.shutil, "which", side_effect=lambda n: f"/x/{n}") as which:
            for _attempt in range(5):
                tools = backend.detect_tools()
            self.assertEqual(which.call_count, 3)
            self.assertEqual(
                sorted(call.args[0] for call in which.call_args_list),
                sorted([backend.UNRAR, backend.RAR, backend.SEVENZIP]),
            )
            self.assertEqual(tools.rar, f"/x/{backend.RAR}")

    def test_refresh_sees_a_tool_installed_later(self) -> None:
        installed: dict[str, str] = {}
        with mock.patch.object(backend.shutil, "which", side_effect=installed.get):
            self.assertIsNone(backend.detect_tools().rar)
            installed[backend.RAR] = "/usr/bin/rar"
            self.assertIsNone(backend.detect_tools().rar)  # ainda o resultado guardado
            self.assertEqual(backend.detect_tools(refresh=True).rar, "/usr/bin/rar")
            self.assertEqual(backend.detect_tools().rar, "/usr/bin/rar")


if __name__ == "__main__":
    unittest.main()
