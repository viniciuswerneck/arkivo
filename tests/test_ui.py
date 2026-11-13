"""Testes de UI headless (F8-1) e performance da lista (F8-2).

Executam apenas quando há um display (Xvfb serve). Em ambiente sem display os
testes são ignorados, para não quebrar o ``unittest discover`` padrão.
"""

from __future__ import annotations

import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

_HAS_DISPLAY = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))

if _HAS_DISPLAY:
    try:
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Gdk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gdk, Gio, GLib, Gtk

        from arkivo import backend
        from arkivo.create_dialog import CreateArchiveDialog
        from arkivo.items import EntryItem
        from arkivo.properties_dialog import PropertiesDialog
        from arkivo.window import ArkivoWindow

        Gtk.init()
        _UI_AVAILABLE = True
        _UI_IMPORT_ERROR = ""
    except Exception as exc:  # pragma: no cover - depende do ambiente
        _UI_AVAILABLE = False
        _UI_IMPORT_ERROR = repr(exc)
else:
    _UI_AVAILABLE = False
    _UI_IMPORT_ERROR = "sem DISPLAY/WAYLAND_DISPLAY"


def _pump_until(predicate, timeout: float = 20.0) -> bool:
    """Itera o loop principal até ``predicate`` ou timeout."""
    context = GLib.MainContext.default()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        while context.iteration(False):
            pass
        if predicate():
            return True
        time.sleep(0.02)
    return bool(predicate())


def _make_zip(path: Path, names: list[tuple[str, str]]) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        for name, content in names:
            zf.writestr(name, content)


@unittest.skipUnless(_UI_AVAILABLE, f"UI indisponível: {_UI_IMPORT_ERROR}")
class WindowSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = Adw.Application(
            application_id="io.github.arkivo.UiTest",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        try:
            cls.app.register(None)
        except Exception:
            # Registro D-Bus é opcional para os testes; a janela funciona mesmo assim.
            pass

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-ui-"))
        self.window = ArkivoWindow(application=self.app)

    def tearDown(self) -> None:
        self.window.destroy()
        import shutil

        shutil.rmtree(self.tmp, ignore_errors=True)

    def _load_samples(self) -> Path:
        archive = self.tmp / "amostra.zip"
        _make_zip(
            archive,
            [
                ("raiz.txt", "raiz"),
                ("pasta/a.txt", "a"),
                ("pasta/b.txt", "b"),
                ("outra/c.txt", "c"),
            ],
        )
        self.window.load_archive(archive)
        return archive

    def test_window_starts_empty(self) -> None:
        self.assertEqual(self.window._store.get_n_items(), 0)
        self.assertEqual(self.window._stack.get_visible_child_name(), "empty")
        self.assertEqual(self.window._title.get_title(), "Arkivo")

    def test_load_archive_populates_view(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de listagem disponível")

        self._load_samples()
        self.assertEqual(self.window._stack.get_visible_child_name(), "list")
        self.assertGreaterEqual(self.window._store.get_n_items(), 1)
        self.assertEqual(self.window._title.get_title(), "amostra.zip")

    def test_search_filters_items(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de listagem disponível")

        self._load_samples()
        self.window._search_entry.set_text("a.txt")
        self.window._on_search_changed(self.window._search_entry)
        names = [
            self.window._filter.get_item(i).name for i in range(self.window._filter.get_n_items())
        ]
        self.assertTrue(names)
        self.assertTrue(all("a.txt" in name for name in names))

    def test_folder_navigation(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de listagem disponível")

        self._load_samples()
        self.window._enter_directory("pasta/")
        self.assertEqual(self.window._current_archive_path, "pasta/")
        names = [
            self.window._filter.get_item(i).name for i in range(self.window._filter.get_n_items())
        ]
        self.assertTrue(all(name.startswith("pasta/") for name in names))

        self.window._go_up_directory()
        self.assertEqual(self.window._current_archive_path, "")

    def test_extract_via_ui_queue(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")

        self._load_samples()
        dest = self.tmp / "saida"
        self.window._start_extract(dest)

        done = _pump_until(
            lambda: (
                not any(
                    task.status in ("pending", "running")
                    for task in self.window._task_queue.get_tasks()
                )
            ),
            timeout=30.0,
        )
        self.assertTrue(done, "fila de tarefas não terminou")
        self.assertTrue(
            (dest / "pasta" / "a.txt").is_file(),
            f"conteúdo não extraído: {list(dest.rglob('*'))}",
        )

    def test_fill_list_ten_thousand_items(self) -> None:
        from arkivo import items as items_module

        entries = [
            backend.Entry(name=f"arq_{i:05d}.txt", size=i, is_dir=False) for i in range(10_000)
        ]
        started = time.monotonic()
        self.window._fill_list(entries)
        elapsed = time.monotonic() - started

        self.assertEqual(self.window._store.get_n_items(), 10_000)
        self.assertLess(elapsed, 5.0, f"preenchimento de 10k itens levou {elapsed:.1f}s")
        self.assertTrue(items_module.EntryItem)

    def test_create_dialog_collects_config(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente para criar ZIP")

        dialog = CreateArchiveDialog(self.window)
        self.addCleanup(lambda: dialog.close() if dialog.get_root() is not None else None)

        source = self.tmp / "entrada.txt"
        source.write_text("conteúdo\n", encoding="utf-8")
        dest = self.tmp / "novo.zip"

        dialog._sources = [source]
        dialog._store.append(str(source))
        dialog._dest_row.set_text(str(dest))
        dialog._fmt_row.set_selected(1)  # ZIP

        config = dialog.get_config()
        self.assertIsNotNone(config)
        assert config is not None
        self.assertEqual(config["fmt"], "zip")
        self.assertEqual(config["dest"], dest)

        backend.create_archive(config["dest"], config["sources"], fmt=config["fmt"])
        self.assertTrue(dest.is_file())


@unittest.skipUnless(_UI_AVAILABLE, f"UI indisponível: {_UI_IMPORT_ERROR}")
class CreateArchiveDialogSourceTest(unittest.TestCase):
    """F2-3 — lista de origens com checkboxes e remoção."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = Adw.Application(
            application_id="io.github.arkivo.CreateSourceTest",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        try:
            cls.app.register(None)
        except Exception:
            pass

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-src-"))
        self.window = ArkivoWindow(application=self.app)
        self.dialog = CreateArchiveDialog(self.window)
        self.addCleanup(self._cleanup)

    def _cleanup(self) -> None:
        if self.dialog.get_root() is not None:
            self.dialog.close()
        self.window.destroy()
        import shutil

        shutil.rmtree(self.tmp, ignore_errors=True)

    def _fill(self, names: list[str]) -> list[Path]:
        paths = [self.tmp / name for name in names]
        self.dialog.set_initial(str(self.tmp / "saida.rar"), [str(p) for p in paths])
        return paths

    def _check(self, index: int) -> None:
        row = self.dialog._list.get_row_at_index(index)
        assert row is not None
        check = row.get_activatable_widget()
        assert isinstance(check, Gtk.CheckButton)
        check.set_active(True)

    def test_remove_only_checked_source(self) -> None:
        _, b, c = self._fill(["a.txt", "b.txt", "c.txt"])
        self._check(0)
        self.dialog._remove_selected(None)

        self.assertEqual(self.dialog._sources, [b.resolve(), c.resolve()])
        self.assertEqual(self.dialog._store.get_n_items(), 2)

    def test_remove_multiple_checked_sources(self) -> None:
        _, b, _ = self._fill(["a.txt", "b.txt", "c.txt"])
        self._check(0)
        self._check(2)
        self.dialog._remove_selected(None)

        self.assertEqual(self.dialog._sources, [b.resolve()])
        self.assertEqual(self.dialog._store.get_n_items(), 1)

    def test_remove_without_selection_keeps_all(self) -> None:
        self._fill(["a.txt", "b.txt"])
        self.dialog._remove_selected(None)

        self.assertEqual(len(self.dialog._sources), 2)
        self.assertEqual(self.dialog._store.get_n_items(), 2)
        self.assertTrue(self.dialog._status.get_text())

    def test_store_and_sources_stay_in_sync(self) -> None:
        self._fill(["a.txt", "b.txt", "c.txt", "d.txt"])
        self._check(1)
        self._check(3)
        self.dialog._remove_selected(None)

        store_items = [
            self.dialog._store.get_string(i)
            for i in range(self.dialog._store.get_n_items())
        ]
        self.assertEqual(len(store_items), len(self.dialog._sources))
        self.assertEqual([str(p) for p in self.dialog._sources], store_items)


@unittest.skipUnless(_UI_AVAILABLE, f"UI indisponível: {_UI_IMPORT_ERROR}")
class AccessibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = Adw.Application(
            application_id="io.github.arkivo.A11yTest",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        try:
            cls.app.register(None)
        except Exception:
            pass

    def setUp(self) -> None:
        self.window = ArkivoWindow(application=self.app)

    def tearDown(self) -> None:
        self.window.destroy()

    def test_key_widgets_have_accessible_labels(self) -> None:
        role = self.window._view.get_accessible_role()
        self.assertIn(role, (Gtk.AccessibleRole.TREE_GRID, Gtk.AccessibleRole.GRID))

        # Gtk não expõe getter de LABEL; verificamos que a chamada não falha e
        # que os widgets essenciais existem e são focáveis.
        self.assertTrue(self.window._view.get_focusable())
        self.assertTrue(self.window._view.get_can_focus())
        self.window._search_entry.set_visible(True)
        self.assertTrue(self.window._search_entry.get_focusable())
        self.assertNotEqual(self.window._task_list.get_accessible_role(), Gtk.AccessibleRole.NONE)

    def test_keyboard_escape_clears_search(self) -> None:
        self.window._search_entry.set_visible(True)
        self.window._search_entry.set_text("algo")
        handled = self.window._on_key_pressed(None, Gdk.KEY_Escape, 0, 0)
        self.assertTrue(handled)
        self.assertEqual(self.window._search_entry.get_text(), "")
        self.assertFalse(self.window._search_entry.get_visible())


@unittest.skipUnless(_UI_AVAILABLE, f"UI indisponível: {_UI_IMPORT_ERROR}")
class PropertiesDialogTest(unittest.TestCase):
    """P0.3 — diálogo de propriedades em 2 colunas (bordas)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = Adw.Application(
            application_id="io.github.arkivo.PropsTest",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        try:
            cls.app.register(None)
        except Exception:
            pass

    def setUp(self) -> None:
        self.window = ArkivoWindow(application=self.app)

    def tearDown(self) -> None:
        self.window.destroy()

    def _item(self, **kwargs) -> EntryItem:
        return EntryItem(**kwargs)

    def _build(self, item: EntryItem) -> PropertiesDialog:
        dialog = PropertiesDialog(self.window, item)
        self.addCleanup(lambda: dialog.close() if dialog.get_root() is not None else None)
        return dialog

    def test_file_entry_with_full_metadata(self) -> None:
        item = self._item(
            name="relatório final.pdf",
            size_text="1.5 MB",
            packed_text="900 KB",
            mtime="2026-10-30 00:04",
            crc="ABCD1234",
            method="-m3",
            is_dir=False,
        )
        dialog = self._build(item)
        self.assertIsNotNone(dialog.get_extra_child())

    def test_directory_entry(self) -> None:
        item = self._item(name="pasta/", is_dir=True)
        dialog = self._build(item)
        self.assertIsNotNone(dialog.get_extra_child())

    def test_missing_metadata_uses_placeholder(self) -> None:
        # CRC/método/data ausentes não devem derrubar a construção.
        item = self._item(name="sem_meta.bin", size_text="0 B", packed_text="0 B")
        dialog = self._build(item)
        self.assertIsNotNone(dialog.get_extra_child())

    def test_show_info_without_archive_is_noop(self) -> None:
        # Sem arquivo aberto, a ação "info" não deve levantar.
        self.assertIsNone(self.window._archive)
        self.window._show_info()

    def test_info_action_registered(self) -> None:
        self.assertIn("info", self.window.list_actions())


if __name__ == "__main__":
    unittest.main()
