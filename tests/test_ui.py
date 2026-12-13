"""Testes de UI headless (F8-1) e performance da lista (F8-2).

Executam apenas quando há um display (Xvfb serve). Em ambiente sem display os
testes são ignorados, para não quebrar o ``unittest discover`` padrão.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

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
        # Nunca ler/gravar o histórico real do usuário durante os testes.
        from arkivo import task_queue

        history = mock.patch.object(task_queue, "HISTORY_FILE", self.tmp / "tarefas.json")
        history.start()
        self.addCleanup(history.stop)
        # Nem as preferências reais.
        from arkivo import prefs

        for name, value in (
            ("CONFIG_DIR", self.tmp / "config"),
            ("CONFIG_FILE", self.tmp / "config" / "config.json"),
        ):
            patch = mock.patch.object(prefs, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        # O modo navegador (F16-12) começa na pasta pessoal: uma de teste.
        self.home = self.tmp / "home"
        self.home.mkdir()
        home = mock.patch.object(Path, "home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)
        self.window = ArkivoWindow(application=self.app)

    def tearDown(self) -> None:
        # Janelas nunca exibidas não disparam "unrealize": limpar à mão.
        self.window._views.cleanup()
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
        self._open(archive)
        return archive

    def test_window_starts_in_folder_browser(self) -> None:
        """F16-12: sem arquivo aberto, a lista mostra a pasta pessoal."""
        (self.home / "doc.txt").write_text("x")
        self.window._browse(self.home)
        self.assertTrue(_pump_until(lambda: self.window._browse_listed))
        self.assertEqual(self.window._stack.get_visible_child_name(), "list")
        self.assertEqual(self.window._title.get_title(), "Arkivo")
        self.assertEqual(self.window._address.get_text(), str(self.home))

    def _browse_to(self, folder: Path) -> None:
        self.window._browse_listed = False
        self.window._browse(folder)
        self.assertTrue(_pump_until(lambda: self.window._browse_listed))

    def _names(self) -> list[str]:
        return sorted(
            self.window._filter.get_item(i).name for i in range(self.window._filter.get_n_items())
        )

    def _position(self, name: str) -> int:
        for i in range(self.window._filter.get_n_items()):
            if self.window._filter.get_item(i).name == name:
                return i
        raise AssertionError(f"{name} não está na lista: {self._names()}")

    def test_folder_browser_navigation(self) -> None:
        """F16-12: entrar em pastas, subir (selecionando a anterior) e buscar."""
        (self.home / "docs").mkdir()
        (self.home / "docs" / "nota.txt").write_text("x")
        (self.home / "foto.jpg").write_text("x")
        self._browse_to(self.home)
        self.assertEqual(self._names(), ["docs", "foto.jpg"])
        self.assertTrue(self.window._up_button.get_visible())

        self.window._browse_listed = False
        self.window._on_row_activated(None, self._position("docs"))
        self.assertTrue(_pump_until(lambda: self.window._browse_listed))
        self.assertEqual(self._names(), ["nota.txt"])
        self.assertEqual(self.window._address.get_text(), str(self.home / "docs"))

        self.window._browse_listed = False
        self.window._go_up_directory()
        self.assertTrue(_pump_until(lambda: self.window._browse_listed))
        self.assertEqual(self.window._browse_dir, self.home)
        selected = self.window._browse_selection()
        self.assertEqual(selected, [self.home / "docs"])  # volta com a pasta marcada

        self.window._search_entry.set_text("fot")
        self.window._apply_archive_filter()
        self.assertEqual(self._names(), ["foto.jpg"])

    def test_folder_browser_opens_archives_and_returns_on_close(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de listagem disponível")
        _make_zip(self.home / "pacote.zip", [("dentro.txt", "x")])
        self._browse_to(self.home)
        self.window._on_row_activated(None, self._position("pacote.zip"))
        self.assertTrue(_pump_until(lambda: self.window._archive is not None))
        self.assertEqual(self.window._archive, self.home / "pacote.zip")
        self.assertEqual(self._names(), ["dentro.txt"])
        # Uma listagem de pasta atrasada não pode cobrir o arquivo aberto.
        self.window._browse(self.home)
        _pump_until(lambda: False, timeout=0.3)
        self.assertEqual(self._names(), ["dentro.txt"])

        self.window._browse_listed = False
        self.window._close_archive_now()
        self.assertTrue(_pump_until(lambda: self.window._browse_listed))
        self.assertEqual(self.window._browse_dir, self.home)
        self.assertEqual(self.window._browse_selection(), [self.home / "pacote.zip"])

    def test_folder_browser_add_uses_selection(self) -> None:
        """F16-12: "Adicionar" no navegador cria um arquivo com a seleção."""
        (self.home / "relatorio.pdf").write_text("x")
        (self.home / "planilha.ods").write_text("x")
        self._browse_to(self.home)
        calls: list = []
        with mock.patch.object(self.window, "_new_archive", lambda *args: calls.append(args)):
            self.window._selection.select_item(self._position("relatorio.pdf"), True)
            self.window.activate_action("win.add", None)
            self.window._selection.select_all()
            self.window.activate_action("win.add", None)
        self.assertEqual(
            calls[0],
            (str(self.home / "relatorio.rar"), [str(self.home / "relatorio.pdf")]),
        )
        destination, sources = calls[1]
        self.assertEqual(destination, str(self.home / "home.rar"))  # nome da pasta
        self.assertEqual(
            sorted(sources), sorted(str(self.home / n) for n in ("planilha.ods", "relatorio.pdf"))
        )

    def test_load_archive_populates_view(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de listagem disponível")

        self._load_samples()
        self.assertEqual(self.window._stack.get_visible_child_name(), "list")
        self.assertGreaterEqual(self.window._store.get_n_items(), 1)
        self.assertEqual(self.window._title.get_title(), "amostra.zip")

    def _enabled(self, *names: str) -> dict[str, bool]:
        return {name: self.window.lookup_action(name).get_enabled() for name in names}

    def test_action_states_without_archive(self) -> None:
        """F11-13: sem arquivo, Adicionar e as opções de exibição ficam ativas."""
        self.assertEqual(
            self._enabled("add", "new", "toggle-icons", "show-column"),
            {"add": True, "new": True, "toggle-icons": True, "show-column": True},
        )
        self.assertEqual(
            self._enabled("view", "find", "extract", "delete"),
            # Localizar filtra a pasta do modo navegador (F16-12).
            {"view": False, "find": True, "extract": False, "delete": False},
        )

    def test_action_states_with_archive_and_selection(self) -> None:
        """F11-13: Adicionar, Ver e Localizar não podem ficar sempre cinza."""
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de listagem disponível")

        self._load_samples()
        self.assertEqual(
            self._enabled("add", "find", "view", "toggle-icons", "show-column"),
            {"add": True, "find": True, "view": False, "toggle-icons": True, "show-column": True},
        )
        self.window._selection.select_item(0, True)
        self.assertTrue(self._enabled("view")["view"])
        # Placeholders continuam desabilitados.
        self.assertEqual(
            self._enabled("wizard", "compare", "favorites", "prefs"),
            # Preferências deixou de ser um "futuro" (F12-7).
            {"wizard": False, "compare": False, "favorites": False, "prefs": True},
        )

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

    def _wait_queue(self) -> None:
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
        self._settle()

    def _settle(self) -> None:
        """Deixa rodar callbacks pendentes e espera aberturas em andamento (F11-5)."""
        context = GLib.MainContext.default()
        for _ in range(200):
            if not context.pending():
                break
            context.iteration(False)
        self.assertTrue(_pump_until(lambda: self.window._loading is None), "abertura não terminou")
        for _ in range(200):
            if not context.pending():
                break
            context.iteration(False)

    def _open(self, path: Path, **kwargs) -> None:
        self.window.load_archive(path, **kwargs)
        self._settle()

    def test_add_into_current_folder_of_open_archive(self) -> None:
        """F16-1: Adicionar grava na pasta em que o usuário está e recarrega."""
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")

        self._load_samples()
        self.window._enter_directory("pasta/")
        novo = self.tmp / "novo.txt"
        novo.write_text("novo", encoding="utf-8")

        self.window._add_paths([novo])
        self._wait_queue()
        self.assertTrue(
            _pump_until(lambda: any(e.name == "pasta/novo.txt" for e in self.window._entries)),
            [e.name for e in self.window._entries],
        )
        # Recarregar mantém a pasta atual, como no WinRAR.
        self.assertEqual(self.window._current_archive_path, "pasta/")

    def test_drop_on_open_archive_asks_to_add(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")

        self._load_samples()
        other = self.tmp / "outro.zip"
        _make_zip(other, [("x.txt", "x")])
        with (
            mock.patch.object(self.window, "_confirm_add") as confirm,
            mock.patch.object(self.window, "load_archive") as load,
        ):
            self.window._handle_dropped_paths([other])
        # Com um arquivo aberto, até outro .zip é adicionado (como no WinRAR).
        confirm.assert_called_once_with([other])
        load.assert_not_called()

    def test_drop_without_archive(self) -> None:
        archive = self.tmp / "abrir.zip"
        _make_zip(archive, [("x.txt", "x")])
        plain = self.tmp / "texto.txt"
        plain.write_text("t", encoding="utf-8")

        with mock.patch.object(self.window, "load_archive") as load:
            self.window._handle_dropped_paths([archive])
        load.assert_called_once_with(archive)

        with mock.patch.object(self.window, "_new_archive") as new:
            self.window._handle_dropped_paths([plain, archive])
        new.assert_called_once_with(sources=[str(plain), str(archive)])

    def test_add_disabled_for_compressed_tar(self) -> None:
        tar = self.tmp / "a.tar.gz"
        src = self.tmp / "t.txt"
        src.write_text("t", encoding="utf-8")
        backend.create_archive(tar, [src], fmt="tar.gz")
        self._open(tar)
        self.assertFalse(self._enabled("add")["add"])

    def _answer_overwrite(self, choice: str):
        """Substitui a pergunta de sobrescrita por uma resposta fixa."""
        calls: list[list[str]] = []

        def fake(conflicts, on_choice):
            calls.append(list(conflicts))
            on_choice(choice)

        return calls, mock.patch.object(self.window, "_ask_overwrite", side_effect=fake)

    def _conflicting_dest(self) -> Path:
        dest = self.tmp / "destino"
        dest.mkdir()
        (dest / "raiz.txt").write_text("VELHO", encoding="utf-8")
        return dest

    def test_extract_dialog_defaults(self) -> None:
        """F16-2: destino padrão ao lado do arquivo e sobrescrita = perguntar."""
        from arkivo.extract_dialog import ExtractDialog

        archive = self.tmp / "amostra.zip"
        _make_zip(archive, [("x.txt", "x")])
        dialog = ExtractDialog(self.window, archive)
        self.assertEqual(dialog.get_config(), {"dest": self.tmp / "amostra", "overwrite": "ask"})
        dialog._dest_row.set_text("")
        self.assertIsNone(dialog.get_config())

    def test_extract_asks_and_skips_existing(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        self._load_samples()
        dest = self._conflicting_dest()

        calls, patch = self._answer_overwrite("skip")
        with patch:
            self.window._request_extract(dest, "ask")
        self._wait_queue()
        self.assertEqual(calls, [["raiz.txt"]])
        self.assertEqual((dest / "raiz.txt").read_text(encoding="utf-8"), "VELHO")
        self.assertTrue((dest / "pasta" / "a.txt").is_file())

    def test_extract_cancel_on_conflict_does_nothing(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        self._load_samples()
        dest = self._conflicting_dest()

        _calls, patch = self._answer_overwrite("cancel")
        with patch:
            self.window._request_extract(dest, "ask")
        self.assertEqual(self.window._task_queue.get_tasks(), [])
        self.assertFalse((dest / "pasta").exists())

    def test_extract_overwrite_when_confirmed(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        self._load_samples()
        dest = self._conflicting_dest()

        _calls, patch = self._answer_overwrite("overwrite")
        with patch:
            self.window._request_extract(dest, "ask")
        self._wait_queue()
        self.assertEqual((dest / "raiz.txt").read_text(encoding="utf-8"), "raiz")

    def test_extract_without_conflict_does_not_ask(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        self._load_samples()
        calls, patch = self._answer_overwrite("cancel")
        with patch:
            self.window._request_extract(self.tmp / "vazio", "ask")
        self._wait_queue()
        self.assertEqual(calls, [])
        self.assertTrue((self.tmp / "vazio" / "raiz.txt").is_file())

    def test_extract_here_asks_before_overwriting(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        archive = self._load_samples()
        (archive.parent / "raiz.txt").write_text("VELHO", encoding="utf-8")

        calls, patch = self._answer_overwrite("cancel")
        with patch:
            self.window._extract_here()
        self.assertEqual(calls, [["raiz.txt"]])
        self.assertEqual((archive.parent / "raiz.txt").read_text(encoding="utf-8"), "VELHO")

    def _menu_labels(self, menu) -> list[str]:
        labels: list[str] = []
        for i in range(menu.get_n_items()):
            label = menu.get_item_attribute_value(i, "label", None)
            if label is not None:
                labels.append(label.get_string())
            for link in ("section", "submenu"):
                child = menu.get_item_link(i, link)
                if child is not None:
                    labels.extend(self._menu_labels(child))
        return labels

    def test_extract_to_folder_menu_label_follows_archive(self) -> None:
        """F16-3: o item mostra o nome da pasta, na barra de menus e no contexto."""
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de listagem disponível")
        self.assertFalse(self._enabled("extract-to-folder")["extract-to-folder"])
        self._load_samples()
        self.assertTrue(self._enabled("extract-to-folder")["extract-to-folder"])
        for menu in (self.window._menu_model, self.window._context_model):
            self.assertIn("Extrair para “amostra/”", self._menu_labels(menu))

    def test_extract_to_folder_creates_named_folder(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        self._load_samples()
        calls, patch = self._answer_overwrite("cancel")
        with patch:
            self.window._extract_to_folder()
        self._wait_queue()
        self.assertEqual(calls, [])
        self.assertEqual((self.tmp / "amostra" / "raiz.txt").read_text(encoding="utf-8"), "raiz")

    def test_extract_to_existing_folder_asks_on_conflict(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        self._load_samples()
        (self.tmp / "amostra").mkdir()
        (self.tmp / "amostra" / "raiz.txt").write_text("VELHO", encoding="utf-8")
        calls, patch = self._answer_overwrite("skip")
        with patch:
            self.window._extract_to_folder()
        self._wait_queue()
        self.assertEqual(calls, [["raiz.txt"]])
        self.assertEqual((self.tmp / "amostra" / "raiz.txt").read_text(encoding="utf-8"), "VELHO")
        self.assertTrue((self.tmp / "amostra" / "pasta" / "a.txt").is_file())

    # ----------------------------------------------------------- F16-4: Ver
    def _view(self, member: str) -> Path:
        """Abre ``member`` com "Ver" e devolve o caminho entregue ao app padrão."""
        launched: list[Path] = []
        with mock.patch("arkivo.window._launch_default_app", side_effect=launched.append):
            self.window._view_file(member)
            # A extração roda em thread: nada é aberto antes do loop principal.
            self.assertEqual(launched, [])
            self.assertTrue(_pump_until(lambda: bool(launched)), "o item não foi aberto")
        return launched[0]

    def _answer_views(self, choice: str):
        calls: list[list[str]] = []

        def fake(items, on_choice, closing=False):
            calls.append([item.member for item in items])
            on_choice(choice)

        return calls, mock.patch.object(self.window, "_ask_update_views", side_effect=fake)

    def _present(self) -> None:
        """Close/destroy só disparam seus sinais numa janela já exibida."""
        self.window.present()
        _pump_until(lambda: self.window.get_realized(), timeout=5.0)

    @staticmethod
    def _edit(path: Path, text: str) -> None:
        stat = path.stat()
        path.write_text(text, encoding="utf-8")
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))

    def test_view_runs_in_background_and_keeps_copy(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        self._load_samples()
        path = self._view("pasta/a.txt")
        self.assertEqual(path.read_text(encoding="utf-8"), "a")
        # A cópia continua lá (antes era apagada em 30 s)…
        _pump_until(lambda: False, timeout=0.3)
        self.assertTrue(path.is_file())
        # …até o arquivo ser fechado.
        self.window._close_archive()
        self.assertFalse(path.exists())

    def test_edited_item_is_written_back_on_focus(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        archive = self._load_samples()
        path = self._view("pasta/a.txt")
        self._edit(path, "editado")

        calls, patch = self._answer_views("update")
        with patch:
            self.window._check_views()
        self._wait_queue()
        self.assertEqual(calls, [["pasta/a.txt"]])
        with zipfile.ZipFile(archive) as zf:
            self.assertEqual(zf.read("pasta/a.txt").decode(), "editado")
        # Respondido uma vez, não pergunta de novo.
        calls2, patch2 = self._answer_views("update")
        with patch2:
            self.window._check_views()
        self.assertEqual(calls2, [])

    def test_close_archive_with_edit_asks_and_discard_keeps_archive(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        archive = self._load_samples()
        path = self._view("raiz.txt")
        self._edit(path, "descartar")

        calls, patch = self._answer_views("discard")
        with patch:
            self.window._close_archive()
        self.assertEqual(calls, [["raiz.txt"]])
        self.assertIsNone(self.window._archive)
        self.assertFalse(path.exists())
        with zipfile.ZipFile(archive) as zf:
            self.assertEqual(zf.read("raiz.txt").decode(), "raiz")

    def test_cancel_keeps_archive_open(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        archive = self._load_samples()
        path = self._view("raiz.txt")
        self._edit(path, "x")
        _calls, patch = self._answer_views("cancel")
        with patch:
            self.window._close_archive()
        self.assertEqual(self.window._archive, archive)
        self.assertTrue(path.is_file())

    def test_quit_action_goes_through_close_request(self) -> None:
        """Ctrl+Q não pode pular a pergunta sobre edições."""
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        self._load_samples()
        self._present()
        path = self._view("raiz.txt")
        self._edit(path, "x")
        with mock.patch.object(self.window, "_ask_update_views") as ask:
            self.window.activate_action("win.quit", None)
        ask.assert_called_once()
        self.assertTrue(path.is_file())

    def test_destroy_removes_view_copies(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        self._load_samples()
        self._present()
        path = self._view("raiz.txt")
        self.window.destroy()
        self.assertFalse(path.exists())

    def test_window_close_with_edit_is_held_until_answer(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        self._load_samples()
        path = self._view("raiz.txt")
        self._edit(path, "x")
        with mock.patch.object(self.window, "_ask_update_views") as ask:
            self.assertTrue(self.window._on_close_request(), "a janela fechou sem perguntar")
        ask.assert_called_once()
        self.assertTrue(path.is_file())

    # ------------------------------------------------- F16-5: arquivo aninhado
    def _select_names(self, *names: str) -> None:
        model = self.window._selection
        self.window._selection.unselect_all()
        for index in range(model.get_n_items()):
            if model.get_item(index).name in names:
                model.select_item(index, False)

    def test_delete_from_zip(self) -> None:
        """F16-8: ``Del`` em ZIP via ``7z d``; a lista recarrega."""
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        self._load_samples()
        self.window._refresh_state()
        self.assertFalse(self._enabled("delete")["delete"])  # nada selecionado
        self._select_names("pasta", "raiz.txt")
        self.window._refresh_state()
        self.assertTrue(self._enabled("delete")["delete"])
        members = self.window._selected_members()
        self.assertEqual(sorted(members), ["pasta", "raiz.txt"])
        self.window._on_delete_confirmed(None, "delete", members)
        self._wait_queue()
        names = {e.name.rstrip("/") for e in backend.list_entries(self.window._archive)}
        self.assertEqual(names, {"outra/c.txt"})
        # A janela mostra a pasta implícita "outra" (o ZIP não tem entrada para ela).
        shown = {
            self.window._selection.get_item(i).name
            for i in range(self.window._selection.get_n_items())
        }
        self.assertEqual(shown, {"outra"})

    def test_rename_with_f2(self) -> None:
        """F16-9: F2 renomeia; a lista mostra o novo nome."""
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        self._load_samples()
        self._select_names("pasta", "raiz.txt")
        self.window._refresh_state()
        self.assertFalse(self._enabled("rename")["rename"])  # só um item por vez
        self._select_names("raiz.txt")
        self.window._refresh_state()
        self.assertTrue(self._enabled("rename")["rename"])
        self.assertIn("F2", self.app.get_accels_for_action("win.rename"))
        self.window._start_rename(self.window._archive, "raiz.txt", "inicio.txt")
        self._wait_queue()
        shown = {
            self.window._selection.get_item(i).name
            for i in range(self.window._selection.get_n_items())
        }
        self.assertEqual(shown, {"inicio.txt", "pasta", "outra"})

    def test_rename_to_existing_name_reports_error(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        archive = self._load_samples()
        before = archive.read_bytes()
        self.window._start_rename(archive, "raiz.txt", "pasta")
        self._wait_queue()
        task = self.window._task_queue.get_tasks()[-1]
        self.assertEqual(task.status, "error")
        self.assertEqual(archive.read_bytes(), before)

    def test_archive_info_with_alt_i(self) -> None:
        """F16-10: Alt+I mostra as informações do arquivo, sem item selecionado."""
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        self.window._refresh_state()
        self.assertFalse(self._enabled("archive-info")["archive-info"])  # sem arquivo
        self._load_samples()
        self.window._selection.unselect_all()
        self.window._refresh_state()
        self.assertTrue(self._enabled("archive-info")["archive-info"])
        self.assertIn("<Alt>i", self.app.get_accels_for_action("win.archive-info"))
        shown: list = []
        with mock.patch(
            "arkivo.window.ArchiveInfoDialog",
            side_effect=lambda info: shown.append(info) or mock.Mock(),
        ):
            self.window.activate_action("win.archive-info", None)
            self.assertTrue(_pump_until(lambda: bool(shown), timeout=10))
        info = shown[0]
        self.assertEqual(info.path, self.window._archive)
        self.assertEqual(info.format, "ZIP")
        self.assertEqual((info.files, info.folders), (4, 2))

    def test_column_visibility_uses_stable_ids(self) -> None:
        """F12-5: a preferência é guardada pelo id, não pelo título traduzido."""
        from arkivo import prefs

        crc = next(c for c, key in self.window._column_keys.items() if key == "crc")
        self.assertTrue(crc.get_visible())
        self.window.activate_action("win.show-column", GLib.Variant("s", "crc"))
        self.assertFalse(crc.get_visible())
        saved = json.loads(prefs.CONFIG_FILE.read_text(encoding="utf-8"))
        self.assertEqual(saved["version"], prefs.SCHEMA_VERSION)
        self.assertFalse(saved["visible_columns"]["crc"])
        self.window.activate_action("win.show-column", GLib.Variant("s", "inexistente"))
        self.assertNotIn("inexistente", self.window._prefs["visible_columns"])
        self.assertEqual(sorted(self.window._column_keys.values()), sorted(prefs.COLUMN_IDS))

    def _preferences(self):
        from arkivo.preferences_dialog import PreferencesDialog

        presented: list = []
        with mock.patch.object(PreferencesDialog, "present", lambda d, *_a: presented.append(d)):
            self.window.activate_action("win.prefs", None)
        self.assertEqual(len(presented), 1)
        return presented[0]

    def test_preferences_apply_now_and_persist(self) -> None:
        """F12-7: abre pelo menu, a janela muda na hora e a escolha fica gravada."""
        from arkivo import prefs

        self.assertIn("<Control>comma", self.app.get_accels_for_action("win.prefs"))
        dialog = self._preferences()

        crc = next(c for c, key in self.window._column_keys.items() if key == "crc")
        dialog.switches["column:crc"].set_active(False)
        self.assertFalse(crc.get_visible())

        dialog.switches["large_icons"].set_active(False)
        self.assertFalse(self.window._large_icons)

        (self.home / ".oculto").write_text("x")
        self._browse_to(self.home)
        self.assertNotIn(".oculto", self._names())
        self.window._browse_listed = False
        dialog.switches["show_hidden"].set_active(True)
        self.assertTrue(_pump_until(lambda: self.window._browse_listed))
        self.assertIn(".oculto", self._names())

        dialog.language_row.set_selected(prefs.LANGUAGES.index("en"))

        saved = prefs.load()  # o que a próxima execução vai ler
        self.assertFalse(saved["visible_columns"]["crc"])
        self.assertFalse(saved["large_icons"])
        self.assertTrue(saved["show_hidden"])
        self.assertEqual(saved["language"], "en")

        # Uma janela nova (próxima execução) já começa com tudo isso.
        other = ArkivoWindow(application=self.app)
        self.addCleanup(other.destroy)
        other_crc = next(c for c, key in other._column_keys.items() if key == "crc")
        self.assertFalse(other_crc.get_visible())
        self.assertFalse(other._large_icons)
        self.assertTrue(other._show_hidden)
        reopened = self._preferences()
        self.assertEqual(reopened.language_row.get_selected(), prefs.LANGUAGES.index("en"))

    def test_winrar_shortcuts(self) -> None:
        """F16-11: Alt+F localiza; Alt+P, Alt+L e Alt+Q existem."""
        accels = {
            "win.find": "<Alt>f",
            "win.protect": "<Alt>p",
            "win.lock": "<Alt>l",
            "win.convert": "<Alt>q",
        }
        for action, accel in accels.items():
            with self.subTest(action):
                self.assertIn(accel, self.app.get_accels_for_action(action))
        self.assertIn("<Control>f", self.app.get_accels_for_action("win.find"))
        # Nenhum atalho repetido entre ações diferentes.
        seen: dict[str, str] = {}
        for action in self.window.list_actions():
            for accel in self.app.get_accels_for_action(f"win.{action}"):
                self.assertNotIn(accel, seen, f"{accel}: {seen.get(accel)} e {action}")
                seen[accel] = action

    def test_protect_and_lock_only_for_rar(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        self._load_samples()  # ZIP
        self.window._refresh_state()
        state = self._enabled("protect", "lock", "convert")
        self.assertEqual((state["protect"], state["lock"]), (False, False))
        self.assertTrue(state["convert"])

    def test_lock_asks_first_then_locks(self) -> None:
        tools = backend.detect_tools()
        if not (tools.rar and tools.unrar):
            self.skipTest("rar/unrar ausentes")
        src = self.tmp / "x.txt"
        src.write_text("x")
        archive = self.tmp / "x.rar"
        backend.create_archive(archive, [src], fmt="rar")
        self._open(archive)
        self.window._refresh_state()
        self.assertTrue(self._enabled("lock")["lock"])
        presented: list = []
        with mock.patch.object(Adw.AlertDialog, "present", lambda d, *_a: presented.append(d)):
            self.window.activate_action("win.lock", None)
        self.assertEqual(len(presented), 1)  # pergunta antes; nada mudou ainda
        self.assertFalse(backend.archive_info(archive, []).locked)
        presented[0].emit("response", "lock")
        self._wait_queue()
        self.assertTrue(backend.archive_info(archive, []).locked)

    def test_convert_creates_next_to_the_original(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        archive = self._load_samples()
        self.window._start_convert(archive, "7z")
        self._wait_queue()
        converted = self.tmp / "amostra.7z"
        self.assertTrue(converted.is_file())
        names = {e.name for e in backend.list_entries(converted)}
        self.assertIn("pasta/a.txt", names)
        self.assertEqual(self.window._archive, archive)  # continua no original

    def test_delete_disabled_for_read_only_formats(self) -> None:
        archive = self.tmp / "a.tar.gz"
        backend.create_archive(archive, [self._load_samples()], fmt="tar.gz")
        self._open(archive)
        self.window._selection.select_all()
        self.window._refresh_state()
        self.assertFalse(self._enabled("delete")["delete"])

    def test_deleting_everything_from_rar_closes_it(self) -> None:
        if not backend.detect_tools().rar:
            self.skipTest("binário 'rar' ausente")
        src = self.tmp / "so.txt"
        src.write_text("x")
        archive = self.tmp / "so.rar"
        backend.create_archive(archive, [src], fmt="rar")
        self._open(archive)
        self.window._on_delete_confirmed(None, "delete", ["so.txt"])
        self._wait_queue()
        self.assertFalse(archive.exists())  # o rar apaga o arquivo vazio
        self.assertIsNone(self.window._archive)
        self.assertIn("removido", self.window._status_message.get_text())

    def _drop_data(self, provider) -> list[Path]:
        """Pede os dados como o gerenciador de arquivos faz ao soltar."""
        stream = Gio.MemoryOutputStream.new_resizable()
        result: dict[str, object] = {}

        def done(source, res) -> None:
            try:
                result["ok"] = source.write_mime_type_finish(res)
            except GLib.Error as exc:
                result["error"] = exc.message

        provider.write_mime_type_async("text/uri-list", stream, GLib.PRIORITY_DEFAULT, None, done)
        self.assertTrue(_pump_until(lambda: bool(result)))
        if "error" in result:
            raise AssertionError(result["error"])
        stream.close()
        text = bytes(stream.steal_as_bytes().get_data()).decode("utf-8")
        return [Path(Gio.File.new_for_uri(uri).get_path()) for uri in text.split("\r\n") if uri]

    def test_drag_out_extracts_only_when_dropped(self) -> None:
        if not backend.detect_tools().can_extract:
            self.skipTest("nenhum binário de extração disponível")
        self._load_samples()
        self.window._enter_directory("pasta/")
        self._select_names("pasta/a.txt", "pasta/b.txt")

        provider = self.window._on_drag_prepare(None, 0, 0)
        self.assertIsNotNone(provider)
        self.assertIn("text/uri-list", provider.ref_formats().to_string())
        # Começar a arrastar não extrai nada.
        self.assertEqual(self.window._views.modified(), [])
        root = self.window._views._root
        self.assertTrue(root is None or not any(root.iterdir()))

        paths = self._drop_data(provider)
        self.assertEqual(sorted(p.name for p in paths), ["a.txt", "b.txt"])
        self.assertEqual({p.read_text(encoding="utf-8") for p in paths}, {"a", "b"})
        # Um segundo pedido do mesmo arraste reaproveita a extração.
        self.assertEqual(self._drop_data(provider), paths)
        self.assertEqual(self.window._status_message.get_text(), "")

    def test_drag_out_needs_selection(self) -> None:
        self._load_samples()
        self.window._selection.unselect_all()
        self.assertIsNone(self.window._on_drag_prepare(None, 0, 0))

    def test_drag_out_error_is_shown(self) -> None:
        self._load_samples()
        self._select_names("raiz.txt")
        provider = self.window._on_drag_prepare(None, 0, 0)
        with (
            mock.patch.object(
                self.window._views, "stage", side_effect=backend.ArchiveError("quebrado")
            ),
            mock.patch.object(self.window, "_show_error") as show,
            self.assertRaises(AssertionError),
        ):
            self._drop_data(provider)
        show.assert_called_once()
        self.assertIn("quebrado", show.call_args.args[0])

    def test_drop_of_own_drag_is_ignored(self) -> None:
        self._load_samples()
        self.window._dragging = True
        files = Gdk.FileList.new_from_list([Gio.File.new_for_path(str(self.tmp / "x.txt"))])
        with mock.patch.object(self.window, "_handle_dropped_paths") as handle:
            self.assertFalse(self.window._on_drop(None, files, 0, 0))
        handle.assert_not_called()

    def _protected(self, *, names: bool) -> Path:
        src = self.tmp / "orig"
        src.mkdir(exist_ok=True)
        (src / "a.txt").write_text("segredo", encoding="utf-8")
        target = self.tmp / ("nomes.7z" if names else "conteudo.zip")
        backend.create_archive(
            target,
            [src / "a.txt"],
            fmt="7z" if names else "zip",
            password="abc",
            encrypt_names=names,
        )
        return target

    def _answers(self, *answers: str | None):
        """Simula o diálogo de senha: cada pedido consome uma resposta (None = cancelar)."""
        asked: list[tuple[str, bool]] = []
        queue = list(answers)

        def fake(name, on_password, *, wrong=False, on_cancel=None) -> None:
            asked.append((name, wrong))
            answer = queue.pop(0) if queue else None
            if answer is not None:
                on_password(answer)
            elif on_cancel is not None:
                on_cancel()

        return asked, mock.patch.object(self.window, "_ask_password", side_effect=fake)

    def _extract_each(self, paths: list[Path], mode: str = "extract_here") -> None:
        """Roda o fluxo da CLI (F11-9) nesta janela."""
        from types import MethodType, SimpleNamespace

        from arkivo.app import ArkivoApplication, CliOptions

        fake = SimpleNamespace(_extract_jobs=[], _extracting=False)
        fake._main_window = lambda: self.window
        fake._present = lambda *_a, **_k: None
        fake._extract_next = MethodType(ArkivoApplication._extract_next, fake)
        ArkivoApplication.dispatch(fake, CliOptions(mode=mode, files=tuple(map(str, paths))))

    def test_cli_extracts_every_archive_once(self) -> None:
        """F11-9: --extract-here a.zip ruim.zip b.zip (+ protegido cancelado)."""
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        a, b = self.tmp / "a.zip", self.tmp / "b.zip"
        _make_zip(a, [("a.txt", "a")])
        _make_zip(b, [("b.txt", "b")])
        protected = self._protected(names=False)
        missing = self.tmp / "ruim.zip"
        calls: list[str] = []
        real = backend.extract

        def counting(archive, *args, **kwargs):
            calls.append(Path(archive).name)
            return real(archive, *args, **kwargs)

        asked, patch = self._answers(None)  # cancela a senha do protegido
        with (
            patch,
            mock.patch.object(backend, "extract", side_effect=counting),
            mock.patch.object(self.window, "_show_error") as show,
        ):
            self._extract_each([a, missing, protected, b], "extract_to_folder")
            self.assertTrue(_pump_until(lambda: len(calls) == 2, timeout=20))
            self._wait_queue()
        self.assertEqual(calls, ["a.zip", "b.zip"])
        self.assertEqual(len(asked), 1)
        show.assert_called_once()  # ruim.zip não existe
        self.assertEqual((self.tmp / "a" / "a.txt").read_text(), "a")
        self.assertEqual((self.tmp / "b" / "b.txt").read_text(), "b")

    def test_cli_extract_keeps_each_password(self) -> None:
        """A senha conferida vai com a tarefa, mesmo depois de abrir o próximo."""
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        protected = self._protected(names=False)
        other = self.tmp / "outro.zip"
        _make_zip(other, [("o.txt", "o")])
        _asked, patch = self._answers("abc")
        with patch:
            self._extract_each([protected, other], "extract_to_folder")
            self.assertTrue(_pump_until(lambda: self.window._archive == other, timeout=20))
            self._wait_queue()
        errors = [t for t in self.window._task_queue.get_tasks() if t.status != "done"]
        self.assertEqual(errors, [])
        extracted = self.tmp / backend.default_extract_dir(protected).name
        self.assertTrue(any(extracted.rglob("*")), list(self.tmp.rglob("*")))

    def test_encrypted_names_ask_password_to_open(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        archive = self._protected(names=True)
        opened = []
        asked, patch = self._answers("errada", "abc")
        with patch:
            self._open(archive, then=lambda: opened.append(True))
        self.assertEqual(asked, [("nomes.7z", False), ("nomes.7z", True)])
        self.assertEqual(self.window._archive, archive)
        self.assertEqual(opened, [True])
        self.assertEqual(self.window._password_for(archive), "abc")

        # Recarregar não pergunta de novo; fechar esquece a senha.
        asked, patch = self._answers()
        with patch:
            self.window._reload()
        self.assertEqual(asked, [])
        self.window._close_archive_now()
        self.assertIsNone(self.window._password_for(archive))

    def test_cancel_password_opens_nothing(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        archive = self._protected(names=True)
        asked, patch = self._answers(None)
        with patch:
            self._open(archive, then=self.fail)
        self.assertEqual(len(asked), 1)
        self.assertIsNone(self.window._archive)

    def test_encrypted_content_asks_before_extracting(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        archive = self._protected(names=False)
        asked, patch = self._answers()
        with patch:
            self._open(archive)
        self.assertEqual(asked, [], "o conteúdo cifrado não impede a listagem")

        asked, patch = self._answers("errada", "abc")
        with patch:
            self.window._extract_to_folder()
            self.assertTrue(_pump_until(lambda: self.window._password_for(archive) == "abc"))
            self._wait_queue()
        self.assertEqual(asked, [("conteudo.zip", False), ("conteudo.zip", True)])
        self.assertEqual((self.tmp / "conteudo" / "a.txt").read_text(encoding="utf-8"), "segredo")

        # A senha vale para a sessão: testar não pergunta de novo.
        asked, patch = self._answers()
        with patch:
            self.window._test_archive()
            self._wait_queue()
        self.assertEqual(asked, [])

    def test_drag_of_encrypted_item_asks_first(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        self._open(self._protected(names=False))
        self._select_names("a.txt")
        _asked, patch = self._answers("abc")
        with patch:
            self.assertIsNone(self.window._on_drag_prepare(None, 0, 0))
            self.assertTrue(_pump_until(lambda: self.window._password_for(self.window._archive)))
        provider = self.window._on_drag_prepare(None, 0, 0)
        self.assertIsNotNone(provider)
        paths = self._drop_data(provider)
        self.assertEqual(paths[0].read_text(encoding="utf-8"), "segredo")

    def _slow_listing(self):
        """``list_entries`` que só responde quando o teste liberar."""
        release = threading.Event()
        real = backend.list_entries

        def slow(path, password=None):
            release.wait(10)
            return real(path, password)

        return release, mock.patch.object(backend, "list_entries", side_effect=slow)

    def test_open_does_not_block_the_ui(self) -> None:
        archive = self.tmp / "lento.zip"
        _make_zip(archive, [("a.txt", "a")])
        release, patch = self._slow_listing()
        ticks: list[int] = []
        with patch:
            start = time.monotonic()
            self.window.load_archive(archive)
            self.assertLess(time.monotonic() - start, 1.0, "load_archive esperou a listagem")
            self.assertIsNone(self.window._archive)
            self.assertIn("lento.zip", self.window._status_message.get_text())
            # A janela continua processando eventos enquanto a thread lista.
            GLib.timeout_add(10, lambda: ticks.append(1) or len(ticks) < 5)
            self.assertTrue(_pump_until(lambda: len(ticks) >= 5, timeout=5))
            self.assertIsNone(self.window._archive)
            release.set()
            self._settle()
        self.assertEqual(self.window._archive, archive)
        self.assertEqual(self.window._store.get_n_items(), 1)
        self.assertNotIn("Abrindo", self.window._status_message.get_text())

    def test_superseded_open_is_discarded(self) -> None:
        slow_zip = self.tmp / "lento.zip"
        fast_zip = self.tmp / "rapido.zip"
        _make_zip(slow_zip, [("a.txt", "a")])
        _make_zip(fast_zip, [("b.txt", "b"), ("c.txt", "c")])
        release = threading.Event()
        real = backend.list_entries

        def listing(path, password=None):
            if Path(path) == slow_zip:
                release.wait(10)
            return real(path, password)

        with mock.patch.object(backend, "list_entries", side_effect=listing):
            self.window.load_archive(slow_zip)
            self._open(fast_zip)
            self.assertEqual(self.window._archive, fast_zip)
            release.set()
            time.sleep(0.2)
            self._settle()
        self.assertEqual(self.window._archive, fast_zip, "a abertura antiga sobrescreveu a nova")
        self.assertEqual(self.window._store.get_n_items(), 2)

    def test_close_while_opening_opens_nothing(self) -> None:
        archive = self.tmp / "lento.zip"
        _make_zip(archive, [("a.txt", "a")])
        release, patch = self._slow_listing()
        with patch:
            self.window.load_archive(archive)
            self.window._close_archive_now()
            release.set()
            time.sleep(0.2)
            self._settle()
        self.assertIsNone(self.window._archive)

    def test_failed_open_keeps_previous_archive(self) -> None:
        previous = self._load_samples()
        self._settle()
        self.window._passwords[previous.resolve()] = "segredo"
        broken = self.tmp / "quebrado.zip"
        broken.write_bytes(b"isto nao e um zip")
        with mock.patch.object(self.window, "_show_error") as show:
            self._open(broken)
        show.assert_called_once()
        self.assertEqual(self.window._archive, previous)
        self.assertEqual(self.window._password_for(previous), "segredo")

    def test_cancel_long_extraction_starts_next_task(self) -> None:
        """F11-8: cancelar um processo longo marca "cancelada" e a fila segue."""
        archive = self._load_samples()
        calls: list[str] = []

        def fake_extract(_archive, destination, *, cancel=None, **_kwargs) -> None:
            calls.append(Path(destination).name)
            if Path(destination).name == "lenta":
                backend._run(["sleep", "30"], on_progress=None, cancel=cancel)

        with mock.patch.object(backend, "extract", side_effect=fake_extract):
            self.window._start_extract(self.tmp / "lenta", archive=archive, members=[])
            self.window._start_extract(self.tmp / "rapida", archive=archive, members=[])
            tasks = self.window._task_queue.get_tasks()
            slow, fast = tasks[-2], tasks[-1]
            self.assertTrue(_pump_until(lambda: calls == ["lenta"], timeout=5))
            start = time.monotonic()
            self.window._task_queue.cancel_task(slow.id)
            self._wait_queue()
        self.assertLess(time.monotonic() - start, 5.0)
        self.assertEqual(slow.status, "cancelled")
        self.assertEqual(fast.status, "done")
        self.assertEqual(calls, ["lenta", "rapida"])

    def _nested_sample(self) -> Path:
        inner = self.tmp / "inner.zip"
        _make_zip(inner, [("dentro.txt", "dentro"), ("d/funda.txt", "funda")])
        outer = self.tmp / "outer.zip"
        with zipfile.ZipFile(outer, "w") as zf:
            zf.writestr("raiz.txt", "raiz")
            zf.write(inner, "sub/inner.zip")
        inner.unlink()
        self._open(outer)
        return outer

    def _open_inner(self) -> None:
        self.window._enter_directory("sub/")
        with mock.patch("arkivo.window._launch_default_app") as launch:
            self.window._view_file("sub/inner.zip")
            self.assertTrue(
                _pump_until(lambda: self.window._archive.name == "inner.zip"),
                "o arquivo interno não foi aberto",
            )
        launch.assert_not_called()

    def test_nested_archive_opens_in_window(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        outer = self._nested_sample()
        self._open_inner()
        names = {e.name for e in self.window._entries}
        self.assertIn("dentro.txt", names)
        address = self.window._address.get_text()
        self.assertIn("outer.zip", address)
        self.assertIn("inner.zip", address)
        self.assertNotIn("arkivo-view", address, "endereço mostra o caminho temporário")
        self.assertTrue(str(outer.parent) in address)
        # Na raiz do interno ainda dá para subir (volta ao externo).
        self.assertTrue(self.window._up_button.get_visible())

    def test_go_up_from_nested_root_returns_to_outer_folder(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        outer = self._nested_sample()
        self._open_inner()
        self.window._enter_directory("d/")
        self.window._go_up_directory()
        self.assertEqual(self.window._archive.name, "inner.zip")
        self.window._go_up_directory()
        self.assertEqual(self.window._archive, outer)
        self.assertEqual(self.window._current_archive_path, "sub/")
        self.assertFalse(self.window._nested)

    def test_backspace_at_nested_root_goes_up(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        outer = self._nested_sample()
        self._open_inner()
        handled = self.window._on_key_pressed(None, Gdk.KEY_BackSpace, 0, 0)
        self.assertTrue(handled)
        self.assertEqual(self.window._archive, outer)

    def test_changed_nested_archive_offers_to_update_outer(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        outer = self._nested_sample()
        self._open_inner()
        novo = self.tmp / "novo.txt"
        novo.write_text("novo", encoding="utf-8")
        self.window._add_paths([novo])
        self._wait_queue()

        calls, patch = self._answer_views("update")
        with patch:
            self.window._go_up_directory()
            self._wait_queue()
        self.assertEqual(calls, [["sub/inner.zip"]])
        self.assertEqual(self.window._archive, outer)
        with zipfile.ZipFile(outer) as zf:
            data = zf.read("sub/inner.zip")
        nested = self.tmp / "conferir.zip"
        nested.write_bytes(data)
        with zipfile.ZipFile(nested) as zf:
            self.assertIn("novo.txt", zf.namelist())

    def test_close_while_nested_closes_everything(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        self._nested_sample()
        self._open_inner()
        copy = self.window._archive
        self.window._close_archive()
        self.assertIsNone(self.window._archive)
        self.assertFalse(self.window._nested)
        self.assertFalse(copy.exists())

    def test_open_other_archive_while_nested_unwinds(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        self._nested_sample()
        self._open_inner()
        other = self.tmp / "outro.zip"
        _make_zip(other, [("o.txt", "o")])
        self._open(other)
        self.assertEqual(self.window._archive, other)
        self.assertFalse(self.window._nested)
        self.assertEqual(self.window._address.get_text(), str(other))

    def test_window_close_while_nested_asks_about_changed_inner(self) -> None:
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        self._nested_sample()
        self._present()
        self._open_inner()
        novo = self.tmp / "novo.txt"
        novo.write_text("novo", encoding="utf-8")
        self.window._add_paths([novo])
        self._wait_queue()
        calls, patch = self._answer_views("cancel")
        with patch:
            self.assertTrue(self.window._on_close_request(), "fechou sem perguntar")
        self.assertEqual(calls, [["sub/inner.zip"]])

    def test_extract_destinations_from_nested_use_real_folder(self) -> None:
        """Dentro de um aninhado, nada pode ir para a pasta temporária."""
        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        from arkivo.extract_dialog import ExtractDialog

        self._nested_sample()
        self._open_inner()
        self.window._extract_here()
        self._wait_queue()
        self.assertEqual((self.tmp / "dentro.txt").read_text(encoding="utf-8"), "dentro")

        self.window._extract_to_folder()
        self._wait_queue()
        self.assertTrue((self.tmp / "inner" / "dentro.txt").is_file())

        dialog = ExtractDialog(
            self.window, self.window._archive, default_dest=self.window._extract_base() / "inner"
        )
        self.assertEqual(dialog.get_config()["dest"], self.tmp / "inner")
        with mock.patch("arkivo.window.ExtractDialog") as dialog_cls:
            self.window._choose_destination()
        self.assertEqual(dialog_cls.call_args.kwargs["default_dest"], self.tmp / "inner")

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

    def _format(self, name: str) -> None:
        model = self.dialog._fmt_row.get_model()
        for index in range(model.get_n_items()):
            if model.get_string(index) == name:
                self.dialog._fmt_row.set_selected(index)
                return
        raise AssertionError(name)

    def _sensitive(self) -> dict[str, bool]:
        d = self.dialog
        return {
            "volumes": d._volume_row.get_sensitive(),
            "solid": d._solid_row.get_sensitive(),
            "recovery": d._recovery_row.get_sensitive(),
            "encrypt_names": d._encrypt_names_row.get_sensitive(),
        }

    def test_options_follow_format_and_password(self) -> None:
        self._format("RAR")
        self.assertEqual(
            self._sensitive(),
            {"volumes": True, "solid": True, "recovery": True, "encrypt_names": False},
        )
        self.dialog._pwd_row.set_text("x")
        self.assertTrue(self._sensitive()["encrypt_names"])
        self._format("ZIP")
        self.assertEqual(
            self._sensitive(),
            {"volumes": True, "solid": False, "recovery": False, "encrypt_names": False},
        )
        self._format("7z")
        self.assertEqual(
            self._sensitive(),
            {"volumes": True, "solid": False, "recovery": False, "encrypt_names": True},
        )
        self._format("tar.gz")
        self.assertFalse(any(self._sensitive().values()))

    def test_options_reach_config(self) -> None:
        from arkivo.create_dialog import MB, VOLUME_PRESETS

        if not backend.detect_tools().sevenzip:
            self.skipTest("binário '7z' ausente")
        self._fill(["a.txt"])
        self._format("7z")
        self.assertEqual(
            self.dialog.get_config()["options"], {"test_after": False, "delete_sources": False}
        )

        custom = [size for _label, size in VOLUME_PRESETS].index(0)
        self.dialog._volume_row.set_selected(custom)
        self.assertTrue(self.dialog._volume_custom_row.get_visible())
        self.dialog._volume_custom_row.set_value(25)
        self.dialog._pwd_row.set_text("s")
        self.dialog._confirm_row.set_text("s")
        self.dialog._encrypt_names_row.set_active(True)
        self.dialog._solid_row.set_active(True)  # ignorado: 7z não usa
        self.dialog._test_row.set_active(True)
        self.dialog._delete_row.set_active(True)
        self.assertEqual(
            self.dialog.get_config()["options"],
            {
                "test_after": True,
                "delete_sources": True,
                "volume_size": 25 * MB,
                "encrypt_names": True,
            },
        )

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
            self.dialog._store.get_string(i) for i in range(self.dialog._store.get_n_items())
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
