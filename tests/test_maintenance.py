"""Reparar, comentário e SFX, sem tela (F13-3).

Os diálogos são acionados clicando no botão de verdade: o ``Adw.AlertDialog``
fecha ao clicar, e antes o trabalho rodava dentro do diálogo fechado — o
usuário nunca via o resultado nem o erro.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from arkivo import backend

_TOOLS = backend.detect_tools()
_HAS_RAR = bool(_TOOLS.rar and _TOOLS.unrar)
_HAS_DISPLAY = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
_UI_ERROR = "sem DISPLAY/WAYLAND_DISPLAY"
if _HAS_DISPLAY:
    try:
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gio, GLib, Gtk

        from arkivo import prefs, task_queue
        from arkivo.comment_dialog import CommentDialog
        from arkivo.repair_dialog import RepairArchiveDialog
        from arkivo.sfx_dialog import CreateSFXDialog
        from arkivo.window import ArkivoWindow

        _UI_ERROR = ""
    except Exception as exc:  # pragma: no cover - depende do ambiente
        _UI_ERROR = repr(exc)


def _rar(folder: Path, name: str = "t.rar", *extra: str) -> Path:
    (folder / "a.txt").write_text("conteúdo de teste " * 50)
    target = folder / name
    subprocess.run(
        [str(_TOOLS.rar), "a", "-idq", *extra, "--", str(target), "a.txt"],
        cwd=folder,
        check=True,
    )
    return target


class SfxModuleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_found_next_to_the_rar_binary(self) -> None:
        """O rar só procura em /etc, /usr/lib…; o pacote traz o módulo ao lado do binário."""
        (self.tmp / "rar").write_text("")
        (self.tmp / "default.sfx").write_bytes(b"x")
        with mock.patch.object(backend, "SFX_DIRS", ()):
            found = backend.find_sfx_module("default.sfx", str(self.tmp / "rar"))
            self.assertEqual(found, (self.tmp / "default.sfx").resolve())
            self.assertIsNone(backend.find_sfx_module("outro.sfx", str(self.tmp / "rar")))

    def test_explicit_path(self) -> None:
        module = self.tmp / "meu.sfx"
        self.assertIsNone(backend.find_sfx_module(str(module)))
        module.write_bytes(b"x")
        self.assertEqual(backend.find_sfx_module(str(module)), module.resolve())


@unittest.skipUnless(_HAS_RAR, "rar/unrar ausentes")
class RepairBackendTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_repaired_copy_goes_next_to_the_archive(self) -> None:
        """Antes o ``rebuilt.*`` ia para a pasta de onde o Arkivo foi aberto."""
        archive = _rar(self.tmp)
        elsewhere = self.tmp / "outra"
        elsewhere.mkdir()
        cwd = os.getcwd()
        os.chdir(elsewhere)
        self.addCleanup(os.chdir, cwd)
        repaired = backend.repair_archive(archive)
        self.assertEqual(repaired, self.tmp / "rebuilt.t.rar")
        self.assertTrue(repaired is not None and repaired.is_file())
        self.assertEqual(list(elsewhere.iterdir()), [])
        backend.test_archive(repaired)

    def test_recovery_volumes_rebuild_a_missing_volume(self) -> None:
        """Antes o ``.rev`` era passado como se fosse o arquivo a reparar."""
        (self.tmp / "dado.bin").write_bytes(os.urandom(120_000))
        subprocess.run(
            [str(_TOOLS.rar), "a", "-idq", "-v40k", "-rv1", "--", "multi.rar", "dado.bin"],
            cwd=self.tmp,
            check=True,
        )
        missing = self.tmp / "multi.part2.rar"
        missing.unlink()
        result = backend.repair_archive(
            self.tmp / "multi.part1.rar", recovery_volumes=[str(self.tmp / "multi.part1.rev")]
        )
        self.assertIsNone(result)
        self.assertTrue(missing.is_file())
        backend.test_archive(self.tmp / "multi.part1.rar")

    def test_recovery_volumes_must_be_next_to_the_archive(self) -> None:
        archive = _rar(self.tmp)
        other = self.tmp / "outra"
        other.mkdir()
        (other / "x.rev").write_bytes(b"x")
        with self.assertRaises(backend.ArchiveError) as ctx:
            backend.repair_archive(archive, recovery_volumes=[str(other / "x.rev")])
        self.assertIn("x.rev", str(ctx.exception))


def _pump_until(predicate, timeout: float = 20.0) -> bool:
    context = GLib.MainContext.default()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        while context.iteration(False):
            pass
        if predicate():
            return True
        time.sleep(0.02)
    return bool(predicate())


def _button(widget, label: str):
    if isinstance(widget, Gtk.Button) and widget.get_label() == label:
        return widget
    child = widget.get_first_child()
    while child is not None:
        found = _button(child, label)
        if found is not None:
            return found
        child = child.get_next_sibling()
    return None


@unittest.skipIf(_UI_ERROR, f"UI indisponível: {_UI_ERROR}")
@unittest.skipUnless(_HAS_RAR, "rar/unrar ausentes")
class MaintenanceDialogsTest(unittest.TestCase):
    app: Adw.Application

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = Adw.Application(
            application_id="io.github.arkivo.MaintenanceTest",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        try:
            cls.app.register(None)
        except Exception:
            pass

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-maint-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "home").mkdir()
        for target, name, value in (
            (task_queue, "HISTORY_FILE", self.tmp / "tarefas.json"),
            (prefs, "CONFIG_DIR", self.tmp / "config"),
            (prefs, "CONFIG_FILE", self.tmp / "config" / "config.json"),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        home = mock.patch.object(Path, "home", return_value=self.tmp / "home")
        home.start()
        self.addCleanup(home.stop)
        self.window = ArkivoWindow(application=self.app)
        self.window.present()
        self.addCleanup(self.window.destroy)
        self.errors: list[str] = []
        error = mock.patch.object(self.window, "_show_error", side_effect=self.errors.append)
        error.start()
        self.addCleanup(error.stop)
        self.toasts: list[str] = []
        toast = mock.patch.object(self.window, "_toast", side_effect=self.toasts.append)
        toast.start()
        self.addCleanup(toast.stop)

    def _open(self, archive: Path) -> None:
        self.window.load_archive(archive)
        self.assertTrue(_pump_until(lambda: self.window._archive == archive))

    def _present(self, action: str, dialog_class):
        presented: list = []
        original = dialog_class.present

        def capture(dialog, *args):
            presented.append(dialog)
            original(dialog, *args)

        with mock.patch.object(dialog_class, "present", capture):
            self.window.activate_action(action, None)
        self.assertEqual(len(presented), 1)
        dialog = presented[0]
        closed: list[bool] = []
        dialog.connect("closed", lambda *_a: closed.append(True))
        self.assertTrue(
            _pump_until(lambda: _button(dialog, "Cancelar") or _button(dialog, "Fechar"))
        )
        return dialog, closed

    def _click(self, dialog, label: str) -> None:
        button = _button(dialog, label)
        self.assertIsNotNone(button, label)
        button.emit("clicked")

    def _toasted(self, text: str) -> bool:
        return any(text in toast for toast in self.toasts)

    def _idle(self) -> bool:
        return not any(
            t.status in ("pending", "running") for t in self.window._task_queue.get_tasks()
        )

    def test_repair_runs_after_the_dialog_closes(self) -> None:
        archive = _rar(self.tmp)
        self._open(archive)
        dialog, closed = self._present("win.repair", RepairArchiveDialog)
        self.assertEqual(dialog.get_recovery_volumes(), [])
        self._click(dialog, "Reparar")
        self.assertTrue(_pump_until(lambda: bool(closed)))
        self.assertTrue(_pump_until(lambda: self._toasted("rebuilt.t.rar") and self._idle()))
        self.assertTrue((self.tmp / "rebuilt.t.rar").is_file())
        self.assertEqual(self.errors, [])

    def test_repair_failure_is_shown(self) -> None:
        archive = _rar(self.tmp)
        self._open(archive)
        dialog, _closed = self._present("win.repair", RepairArchiveDialog)
        with mock.patch.object(
            backend, "repair_archive", side_effect=backend.ArchiveError("disco cheio")
        ):
            self._click(dialog, "Reparar")
            self.assertTrue(_pump_until(lambda: bool(self.errors)))
        self.assertEqual(self.errors, ["disco cheio"])

    def test_comment_is_loaded_and_saved(self) -> None:
        archive = _rar(self.tmp)
        backend.set_comment(archive, "primeiro")
        self._open(archive)
        dialog, closed = self._present("win.comment", CommentDialog)
        self.assertTrue(_pump_until(lambda: dialog.get_text() == "primeiro"))
        dialog._text_view.get_buffer().set_text("segundo comentário")
        self._click(dialog, "Salvar")
        self.assertTrue(_pump_until(lambda: bool(closed)))
        self.assertTrue(_pump_until(lambda: "Comentário salvo" in self.toasts and self._idle()))
        self.assertEqual(backend.get_comment(archive).strip(), "segundo comentário")

    def _sfx_dialog(self, module: str):
        source = self.tmp / "programa.txt"
        source.write_text("conteúdo")
        dialog, closed = self._present("win.sfx", CreateSFXDialog)
        self.assertIsNone(dialog.get_options())  # sem origens: inválido
        dialog._dest_row.set_text(str(self.tmp / "instalador.sfx"))
        dialog._sfx_row.set_text(module)
        dialog._sources.append(source.resolve())
        dialog._store.append(str(source.resolve()))
        return dialog, closed, source

    def test_sfx_is_created_from_the_options(self) -> None:
        # O rar aceita qualquer arquivo como módulo: não depende do default.sfx.
        module = self.tmp / "teste.sfx"
        module.write_bytes(b"\0" * 4096)
        dialog, closed, source = self._sfx_dialog(str(module))
        options = dialog.get_options()
        self.assertIsNotNone(options)
        assert options is not None
        self.assertEqual(options["sources"], [source.resolve()])
        self.assertEqual(options["sfx_module"], str(module))
        self._click(dialog, "Criar SFX")
        self.assertTrue(_pump_until(lambda: bool(closed)))
        self.assertTrue(_pump_until(lambda: self._toasted("instalador.sfx") and self._idle()))
        self.assertEqual(self.errors, [])
        created = self.tmp / "instalador.sfx"
        self.assertTrue(created.read_bytes().startswith(b"\0" * 4096))
        backend.test_archive(created)

    def test_missing_sfx_module_is_explained(self) -> None:
        dialog, _closed, _source = self._sfx_dialog("nao-existe.sfx")
        self._click(dialog, "Criar SFX")
        self.assertTrue(_pump_until(lambda: bool(self.errors)))
        self.assertIn("nao-existe.sfx", self.errors[0])
        self.assertIn("rarlinux", self.errors[0])
        self.assertFalse((self.tmp / "instalador.sfx").exists())


if __name__ == "__main__":
    unittest.main()
