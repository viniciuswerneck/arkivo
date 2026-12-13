"""Um teste por módulo da janela dividida (F12-1).

``test_ui.py`` cobre os fluxos completos; aqui cada mixin tem ao menos um
teste que exercita diretamente o que ele faz.
"""

from __future__ import annotations

import ast
import os
import shutil
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from arkivo import window_common

_HAS_DISPLAY = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
_UI_ERROR = "sem DISPLAY/WAYLAND_DISPLAY"
if _HAS_DISPLAY:
    try:
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gio, GLib

        from arkivo import backend, prefs, task_queue
        from arkivo.window import ArkivoWindow

        _UI_ERROR = ""
    except Exception as exc:  # pragma: no cover - depende do ambiente
        _UI_ERROR = repr(exc)

SRC = Path(__file__).resolve().parent.parent / "src" / "arkivo"


class WindowCommonTest(unittest.TestCase):
    """window_common.py"""

    def test_archive_names(self) -> None:
        self.assertTrue(window_common._is_archive_name("pasta/Interno.ZIP"))
        self.assertTrue(window_common._is_archive_name("a.tar.gz"))
        self.assertFalse(window_common._is_archive_name("nota.txt"))

    def test_looks_like_archive_needs_a_file(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        self.assertFalse(window_common._looks_like_archive(tmp / "nao-existe.zip"))
        (tmp / "a.zip").write_bytes(b"PK")
        self.assertTrue(window_common._looks_like_archive(tmp / "a.zip"))
        disguised = tmp / "instalador.bin"
        disguised.write_bytes(b"Rar!\x1a\x07\x01\x00" + b"\0" * 16)
        self.assertTrue(window_common._looks_like_archive(disguised))


def _pump_until(predicate, timeout: float = 10.0) -> bool:
    context = GLib.MainContext.default()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        while context.iteration(False):
            pass
        if predicate():
            return True
        time.sleep(0.02)
    return bool(predicate())


@unittest.skipIf(_UI_ERROR, f"UI indisponível: {_UI_ERROR}")
class _WindowFixture(unittest.TestCase):
    app: Adw.Application

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = Adw.Application(
            application_id="io.github.arkivo.PartsTest",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        try:
            cls.app.register(None)
        except Exception:
            pass

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-parts-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "home").mkdir()
        for target, name, value in (
            (task_queue, "HISTORY_FILE", self.tmp / "tarefas.json"),
            (prefs, "CONFIG_DIR", self.tmp / "config"),
            (prefs, "CONFIG_FILE", self.tmp / "config" / "config.json"),
            (Path, "home", lambda: self.tmp / "home"),
        ):
            patch = (
                mock.patch.object(target, name, side_effect=value)
                if callable(value)
                else mock.patch.object(target, name, value)
            )
            patch.start()
            self.addCleanup(patch.stop)
        self.window = ArkivoWindow(application=self.app)
        self.addCleanup(self._close)

    def _close(self) -> None:
        self.window._views.cleanup()
        self.window.destroy()

    def _zip(self, names: list[str]) -> Path:
        archive = self.tmp / "amostra.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for name in names:
                zf.writestr(name, name)
        return archive

    def _open(self, archive: Path) -> None:
        self.window.load_archive(archive)
        self.assertTrue(_pump_until(lambda: self.window._archive == archive))


class WindowBaseTest(_WindowFixture):
    """window_base.py: a interface declarada existe de verdade na janela."""

    def test_declared_interface_is_implemented(self) -> None:
        tree = ast.parse((SRC / "window_base.py").read_text(encoding="utf-8"))
        base = next(n for n in tree.body if isinstance(n, ast.ClassDef))
        attrs = [n.target.id for n in base.body if isinstance(n, ast.AnnAssign)]
        methods = [n.name for n in base.body if isinstance(n, ast.FunctionDef)]
        self.assertTrue(attrs and methods)
        self.assertEqual([a for a in attrs if not hasattr(self.window, a)], [])
        for name in methods:
            with self.subTest(name):
                owner = getattr(ArkivoWindow, name).__qualname__.split(".")[0]
                self.assertNotEqual(owner, "WindowBase")


class LayoutTest(_WindowFixture):
    """window_layout.py"""

    def test_menubar_and_toolbar(self) -> None:
        self.assertTrue(self.window._toolbar_buttons)
        self.window.set_large_icons(False)
        image = self.window._toolbar_buttons[0].get_child().get_first_child()
        self.assertEqual(image.get_pixel_size(), 18)
        self.window.set_large_icons(True)
        self.assertEqual(image.get_pixel_size(), 28)


class ListTest(_WindowFixture):
    """window_list.py"""

    def test_columns_fill_and_selection(self) -> None:
        self.assertEqual(sorted(self.window._column_keys.values()), sorted(prefs.COLUMN_IDS))
        self.window._archive = self.tmp / "x.zip"  # modo arquivo, sem abrir
        self.window._fill_list([backend.Entry("a.txt", 1, False), backend.Entry("b.txt", 2, False)])
        self.window._select_all()
        self.assertEqual(sorted(self.window._selected_members()), ["a.txt", "b.txt"])
        self.window._archive = None


class TasksTest(_WindowFixture):
    """window_tasks.py"""

    def test_archive_job_runs_and_reports(self) -> None:
        self.window._archive = self.tmp / "x.zip"
        ran: list[bool] = []
        with mock.patch.object(self.window, "_after_delete", return_value=False):
            self.window._queue_archive_job("protect", "fazendo", lambda _cancel: ran.append(True))
            self.assertTrue(
                _pump_until(
                    lambda: any(t.status == "done" for t in self.window._task_queue.get_tasks())
                )
            )
        self.assertEqual(ran, [True])
        self.window._archive = None


class OpenTest(_WindowFixture):
    """window_open.py"""

    def test_open_and_close_keeps_password_only_while_open(self) -> None:
        archive = self._zip(["a.txt"])
        self._open(archive)
        self.window._passwords[archive.resolve()] = "abc"
        self.assertEqual(self.window._password_for(archive), "abc")
        self.window._close_archive_now()
        self.assertIsNone(self.window._archive)
        self.assertIsNone(self.window._password_for(archive))

    def test_failed_open_calls_on_fail(self) -> None:
        failed: list[bool] = []
        with mock.patch.object(self.window, "_show_error"):
            self.window.load_archive(
                self.tmp / "nao-existe.zip", on_fail=lambda: failed.append(True)
            )
            self.assertTrue(_pump_until(lambda: bool(failed)))
        self.assertIsNone(self.window._archive)


class NavigationTest(_WindowFixture):
    """window_navigation.py"""

    def test_enter_and_leave_folder_inside_archive(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de listagem disponível")
        self._open(self._zip(["pasta/a.txt", "raiz.txt"]))
        self.window._enter_directory("pasta")
        self.assertEqual(self.window._current_archive_path, "pasta/")
        self.window._go_up_directory()
        self.assertEqual(self.window._current_archive_path, "")


class ViewsTest(_WindowFixture):
    """window_views.py"""

    def test_check_views_without_edits_continues(self) -> None:
        done: list[bool] = []
        self.window._check_views(lambda: done.append(True))
        self.assertEqual(done, [True])


class CommandsTest(_WindowFixture):
    """window_commands.py"""

    def test_converted_name_and_formats(self) -> None:
        name = self.window._converted_name(self.tmp / "fotos.tar.gz", "7z")
        self.assertEqual(name, self.tmp / "fotos.7z")
        formats = self.window._convert_formats()
        self.assertEqual("rar" in formats, backend.detect_tools().rar is not None, formats)


class TransferTest(_WindowFixture):
    """window_dnd.py"""

    def test_dropping_one_archive_opens_it(self) -> None:
        archive = self._zip(["a.txt"])
        with mock.patch.object(self.window, "load_archive") as load:
            self.window._handle_dropped_paths([archive])
        load.assert_called_once_with(archive)

    def test_dropping_files_without_archive_creates_one(self) -> None:
        note = self.tmp / "nota.txt"
        note.write_text("x")
        with mock.patch.object(self.window, "_new_archive") as new:
            self.window._handle_dropped_paths([note])
        new.assert_called_once_with(sources=[str(note)])


class ExtractTest(_WindowFixture):
    """window_extract.py"""

    def test_folder_label_follows_archive_name(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de listagem disponível")
        self._open(self._zip(["a.txt"]))
        self.assertIn("amostra/", self.window._folder_item_label())
        self.assertEqual(self.window._extract_base(), self.tmp)


class OptionsTest(_WindowFixture):
    """window_options.py"""

    def test_column_and_hidden_preferences_are_saved(self) -> None:
        self.window.set_column_visible("method", True)
        self.window.set_show_hidden(True)
        saved = prefs.load()
        self.assertTrue(saved["visible_columns"]["method"])
        self.assertTrue(saved["show_hidden"])
        self.window.set_column_visible("inexistente", False)  # ignorado
        self.assertNotIn("inexistente", prefs.load()["visible_columns"])


if __name__ == "__main__":
    unittest.main()
