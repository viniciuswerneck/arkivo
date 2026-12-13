"""O roteiro docs/CONFERENCIA_ATALHOS.md acompanha os atalhos do código (F16-11)."""

from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WINDOW = ROOT / "src" / "arkivo" / "window.py"
CHECKLIST = ROOT / "docs" / "CONFERENCIA_ATALHOS.md"


def _human(accel: str) -> str:
    text = accel.replace("<Control>", "Ctrl+").replace("<Alt>", "Alt+")
    text = text.replace("<Shift>", "Shift+").replace("comma", ",").replace("Delete", "Del")
    return re.sub(r"\+([a-z])$", lambda m: "+" + m.group(1).upper(), text)


def _code_accels() -> dict[str, list[str]]:
    tree = ast.parse(WINDOW.read_text(encoding="utf-8"))
    method = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "_install_accels"
    )
    table = next(
        node.value
        for node in ast.walk(method)
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict)
    )
    return {
        action: [_human(a) for a in accels] for action, accels in ast.literal_eval(table).items()
    }


def _checklist_accels() -> dict[str, list[str]]:
    rows: dict[str, list[str]] = {}
    for line in CHECKLIST.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) == 5 and cells[1].startswith("`win."):
            rows[cells[1].strip("`")] = re.findall(r"`([^`]+)`", cells[2])
    return rows


class ShortcutChecklistTest(unittest.TestCase):
    def test_checklist_matches_the_code(self) -> None:
        code = _code_accels()
        self.assertGreater(len(code), 20)
        self.assertEqual(_checklist_accels(), code)


if __name__ == "__main__":
    unittest.main()
