"""Testes da extensão do Nautilus com bindings simuladas.

O ambiente de CI pode não ter ``nautilus-python`` instalado. Este teste carrega
``data/arkivo-nautilus.py`` com um ``gi.repository`` falso, exercitando a
construção dos menus e dos comandos sem precisar do Nautilus real.
"""

from __future__ import annotations

import contextlib
import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

EXTENSION_PATH = Path(__file__).resolve().parent.parent / "data" / "arkivo-nautilus.py"
MODULE_NAME = "arkivo_nautilus_under_test"


class FakeMenuItem:
    """MenuItem mínimo: guarda kwargs e o callback de ``activate``."""

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        self.callbacks: dict[str, tuple[object, tuple]] = {}

    def connect(self, signal: str, callback, *args) -> None:
        self.callbacks[signal] = (callback, args)


class FakeFileInfo:
    def __init__(self, uri: str) -> None:
        self._uri = uri

    def get_uri(self) -> str:
        return self._uri


@contextlib.contextmanager
def _fake_nautilus():
    """Injeta bindings falsas, importa a extensão e restaura ``sys.modules``."""
    saved = {name: sys.modules.get(name) for name in ("gi", "gi.repository")}

    class _MenuProvider:
        pass

    class _GObject:
        pass

    fake_gi = types.ModuleType("gi")
    fake_gi.require_version = lambda *_args, **_kwargs: None  # type: ignore[attr-defined]
    fake_repository = types.ModuleType("gi.repository")
    fake_repository.Nautilus = types.SimpleNamespace(  # type: ignore[attr-defined]
        MenuProvider=_MenuProvider,
        MenuItem=FakeMenuItem,
    )
    fake_repository.GObject = types.SimpleNamespace(GObject=_GObject)  # type: ignore[attr-defined]
    fake_gi.repository = fake_repository  # type: ignore[attr-defined]

    sys.modules["gi"] = fake_gi
    sys.modules["gi.repository"] = fake_repository
    try:
        spec = importlib.util.spec_from_file_location(MODULE_NAME, EXTENSION_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[MODULE_NAME] = module
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.modules.pop(MODULE_NAME, None)
        for name, previous in saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous


class NautilusExtensionTest(unittest.TestCase):
    def setUp(self) -> None:
        self._ctx = _fake_nautilus()
        self.extension_module = self._ctx.__enter__()
        self.extension = self.extension_module.ArkivoExtension()
        self._tmp = tempfile.TemporaryDirectory(prefix="arkivo-nautilus-")
        self.tmpdir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()
        self._ctx.__exit__(None, None, None)

    def _file_items(self, uri: str) -> list[FakeMenuItem]:
        return self.extension.get_file_items([FakeFileInfo(uri)])

    def test_archive_selection_shows_all_actions(self) -> None:
        items = self._file_items("file:///tmp/amostra.rar")
        names = [item.kwargs["name"] for item in items]
        self.assertEqual(
            names,
            ["Arkivo::ExtractHere", "Arkivo::ExtractTo", "Arkivo::Compress", "Arkivo::Open"],
        )

    def test_non_archive_selection_only_compresses(self) -> None:
        items = self._file_items("file:///tmp/nota.txt")
        self.assertEqual([item.kwargs["name"] for item in items], ["Arkivo::Compress"])

    def test_compound_extension_is_detected_as_archive(self) -> None:
        items = self._file_items("file:///tmp/backup.tar.gz")
        names = [item.kwargs["name"] for item in items]
        self.assertIn("Arkivo::ExtractHere", names)
        self.assertIn("Arkivo::Open", names)

    def test_url_encoded_uri_is_decoded(self) -> None:
        paths = self.extension._get_selected_paths(
            [FakeFileInfo("file:///tmp/pasta%20com%20espa%C3%A7o/a%20b.txt")]
        )
        self.assertEqual(paths, ["/tmp/pasta com espaço/a b.txt"])

    def test_non_file_uri_is_ignored(self) -> None:
        paths = self.extension._get_selected_paths([FakeFileInfo("smb://servidor/a.txt")])
        self.assertEqual(paths, [])

    def test_background_item_opens_empty_create_dialog(self) -> None:
        items = self.extension.get_background_items(FakeFileInfo("file:///tmp"))
        self.assertEqual([item.kwargs["name"] for item in items], ["Arkivo::CompressNew"])

        with (
            mock.patch.object(self.extension, "_get_arkivo_cmd", return_value=["arkivo"]),
            mock.patch("subprocess.Popen") as popen,
        ):
            callback, _ = items[0].callbacks["activate"]
            callback(items[0])

        popen.assert_called_once_with(["arkivo", "--create"], start_new_session=True)

    def test_compress_builds_destination_from_selection(self) -> None:
        source = self.tmpdir / "relatorio.txt"
        source.write_text("conteúdo", encoding="utf-8")
        items = self._file_items(source.as_uri())
        compress = next(i for i in items if i.kwargs["name"] == "Arkivo::Compress")

        with (
            mock.patch.object(self.extension, "_get_arkivo_cmd", return_value=["arkivo"]),
            mock.patch("subprocess.Popen") as popen,
        ):
            callback, args = compress.callbacks["activate"]
            callback(compress, *args)

        popen.assert_called_once_with(
            [
                "arkivo",
                "--create",
                "--destination",
                str(self.tmpdir / "relatorio.rar"),
                str(source),
            ],
            start_new_session=True,
        )

    def test_extract_here_and_extract_to_use_expected_flags(self) -> None:
        items = self._file_items("file:///tmp/amostra.zip")
        by_name = {item.kwargs["name"]: item for item in items}

        with (
            mock.patch.object(self.extension, "_get_arkivo_cmd", return_value=["arkivo"]),
            mock.patch("subprocess.Popen") as popen,
        ):
            callback, args = by_name["Arkivo::ExtractHere"].callbacks["activate"]
            callback(by_name["Arkivo::ExtractHere"], *args)
            callback, args = by_name["Arkivo::ExtractTo"].callbacks["activate"]
            callback(by_name["Arkivo::ExtractTo"], *args)

        self.assertEqual(
            popen.call_args_list,
            [
                mock.call(["arkivo", "--extract-here", "/tmp/amostra.zip"], start_new_session=True),
                mock.call(["arkivo", "--extract", "/tmp/amostra.zip"], start_new_session=True),
            ],
        )

    def test_empty_selection_returns_no_items(self) -> None:
        self.assertEqual(self.extension.get_file_items([]), [])


if __name__ == "__main__":
    unittest.main()
