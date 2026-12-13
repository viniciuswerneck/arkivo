"""Testes da linha de comando (integração com o Nautilus)."""

from __future__ import annotations

import io
import unittest
from collections.abc import Callable
from pathlib import Path
from types import MethodType, SimpleNamespace
from unittest import mock

from arkivo import app
from arkivo.app import CliOptions, UsageError, parse_args


class ParseArgsTest(unittest.TestCase):
    def test_create_with_destination_and_sources(self) -> None:
        opts = parse_args(["--create", "--destination", "/tmp/x.rar", "/tmp/a.txt", "/tmp/b"])
        self.assertEqual(opts.mode, "create")
        self.assertEqual(opts.destination, "/tmp/x.rar")
        self.assertEqual(opts.files, ("/tmp/a.txt", "/tmp/b"))

    def test_destination_with_equals(self) -> None:
        opts = parse_args(["--create", "--destination=/tmp/x.rar"])
        self.assertEqual(opts.destination, "/tmp/x.rar")

    def test_extract_modes_keep_every_file(self) -> None:
        for flag, mode in (
            ("--extract-here", "extract_here"),
            ("--extract-to-folder", "extract_to_folder"),
            ("--extract", "extract"),
        ):
            with self.subTest(flag=flag):
                opts = parse_args([flag, "/tmp/a.zip", "/tmp/b.zip"])
                self.assertEqual(opts.mode, mode)
                self.assertEqual(opts.files, ("/tmp/a.zip", "/tmp/b.zip"))

    def test_normal_open(self) -> None:
        opts = parse_args(["/tmp/x.rar", "/tmp/y.rar"])
        self.assertEqual(opts.mode, "open")
        self.assertEqual(opts.files, ("/tmp/x.rar", "/tmp/y.rar"))

    def test_relative_paths_use_the_callers_directory(self) -> None:
        # A instância já aberta recebe o diretório de quem chamou.
        opts = parse_args(["--extract-here", "a.zip", "../b.zip"], cwd="/home/u/Downloads")
        self.assertEqual(opts.files, ("/home/u/Downloads/a.zip", "/home/u/b.zip"))

    def test_double_dash_ends_options(self) -> None:
        opts = parse_args(["--extract-here", "--", "--estranho.zip"], cwd="/d")
        self.assertEqual(opts.files, ("/d/--estranho.zip",))

    def test_help_and_version(self) -> None:
        self.assertTrue(parse_args(["--help"]).help)
        self.assertTrue(parse_args(["-h", "--opcao-invalida"]).help)
        self.assertTrue(parse_args(["--version"]).version)

    def test_invalid_input_is_rejected(self) -> None:
        cases = {
            "opção inválida": ["--opcao-invalida"],
            "duas ações": ["--extract-here", "--create", "/tmp/a.zip"],
            "destino sem valor": ["--create", "--destination"],
            "destino vazio": ["--create", "--destination="],
            "destino sem --create": ["--destination", "/tmp/x.rar", "/tmp/a"],
            "extrair sem arquivo": ["--extract-here"],
        }
        for label, args in cases.items():
            with self.subTest(label), self.assertRaises(UsageError):
                parse_args(args)

    def test_round_trip_to_running_instance(self) -> None:
        opts = parse_args(["--create", "--destination", "x.rar", "--", "-a"], cwd="/d")
        again = parse_args(app._to_argv(opts), cwd="/outro")
        self.assertEqual(again, opts)


class MainTest(unittest.TestCase):
    def _main(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch("sys.stdout", out),
            mock.patch("sys.stderr", err),
            mock.patch.object(app, "ArkivoApplication") as application,
        ):
            code = app.main(["arkivo", *args])
        self.assertFalse(application.called, "não deveria iniciar o GTK")
        return code, out.getvalue(), err.getvalue()

    def test_invalid_option_prints_usage_and_fails(self) -> None:
        code, out, err = self._main("--opcao-invalida")
        self.assertNotEqual(code, 0)
        self.assertEqual(out, "")
        self.assertIn("opção inválida: --opcao-invalida", err)
        self.assertIn("Uso: arkivo", err)

    def test_help_prints_usage(self) -> None:
        code, out, _err = self._main("--help")
        self.assertEqual(code, 0)
        self.assertIn("--extract-here", out)

    def test_version(self) -> None:
        code, out, _err = self._main("--version")
        self.assertEqual(code, 0)
        self.assertIn(app.__version__, out)


class _FakeWindow:
    """Janela falsa: abre na hora; os nomes em ``broken`` falham."""

    def __init__(self, broken: set[str]) -> None:
        self.broken = broken
        self.opened: list[str] = []
        self.extracted: list[str] = []
        self._current = ""

    def load_archive(
        self,
        path: Path,
        then: Callable[[], None] | None = None,
        on_fail: Callable[[], None] | None = None,
    ) -> None:
        self.opened.append(path.name)
        if path.name in self.broken:
            assert on_fail is not None
            on_fail()
            return
        self._current = path.name
        assert then is not None
        then()

    def _extract_here(self, on_done: Callable[[], None] | None = None) -> None:
        self.extracted.append(self._current)
        assert on_done is not None
        on_done()


def _fake_app(window: object) -> SimpleNamespace:
    """Objeto com o estado e os métodos de fila da aplicação, sem GTK."""
    fake = SimpleNamespace(_extract_jobs=[], _extracting=False, _splash_shown=True)
    fake._main_window = lambda: window
    fake._present = lambda *_a, **_k: None
    fake._extract_next = MethodType(app.ArkivoApplication._extract_next, fake)
    fake.dispatch = MethodType(app.ArkivoApplication.dispatch, fake)
    return fake


class ExtractQueueTest(unittest.TestCase):
    def test_each_archive_is_extracted_once_in_order(self) -> None:
        window = _FakeWindow(broken={"ruim.zip"})
        _fake_app(window).dispatch(
            CliOptions(mode="extract_here", files=("/d/a.zip", "/d/ruim.zip", "/d/b.zip"))
        )
        self.assertEqual(window.opened, ["a.zip", "ruim.zip", "b.zip"])
        # Um arquivo que não abre não impede os seguintes.
        self.assertEqual(window.extracted, ["a.zip", "b.zip"])

    def test_commands_arriving_together_wait_their_turn(self) -> None:
        """Duas linhas de comando seguidas: a segunda espera a primeira."""
        window = _DeferredWindow()
        fake = _fake_app(window)
        fake.dispatch(CliOptions(mode="extract_here", files=("/d/a.zip",)))
        fake.dispatch(CliOptions(mode="extract_here", files=("/d/b.zip",)))
        self.assertEqual(window.opened, ["a.zip"])  # b.zip ainda não
        window.finish()
        self.assertEqual(window.opened, ["a.zip", "b.zip"])
        window.finish()
        self.assertEqual(window.extracted, ["a.zip", "b.zip"])
        self.assertFalse(fake._extracting)


class _DeferredWindow(_FakeWindow):
    """Abertura assíncrona: só termina quando o teste chama :meth:`finish`."""

    def __init__(self) -> None:
        super().__init__(broken=set())
        self._pending: Callable[[], None] | None = None

    def load_archive(self, path, then=None, on_fail=None) -> None:
        self.opened.append(path.name)

        def done() -> None:
            self._current = path.name
            assert then is not None
            then()

        self._pending = done

    def finish(self) -> None:
        pending, self._pending = self._pending, None
        assert pending is not None
        pending()


if __name__ == "__main__":
    unittest.main()
