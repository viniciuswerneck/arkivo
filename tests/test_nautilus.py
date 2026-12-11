"""Testes da extensão do Nautilus com bindings simuladas.

O ambiente de CI pode não ter ``nautilus-python`` instalado. Este teste carrega
``data/arkivo-nautilus.py`` com um ``gi.repository`` falso, exercitando a
construção dos menus e dos comandos sem precisar do Nautilus real.

O falso ``gi`` reproduz a semântica real de *version pinning* do
GObject Introspection: exigir uma versão diferente da já fixada levanta
``ValueError``. É isso que torna a extensão inerte em Nautilus 43+.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import logging
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

EXTENSION_PATH = Path(__file__).resolve().parent.parent / "data" / "arkivo-nautilus.py"
MODULE_NAME = "arkivo_nautilus_under_test"

# Versões da API do Nautilus suportadas, da mais nova para a mais antiga.
NAUTILUS_API_VERSIONS = ("4.1", "4.0", "3.0")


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


class FakeGI:
    """``gi`` falso com a mesma semântica de version pinning do real."""

    def __init__(self, *, available: tuple[str, ...], pinned: str | None = None) -> None:
        self.available = available
        self.pinned = pinned
        self.requested: list[str] = []

    def require_version(self, namespace: str, version: str) -> None:
        if namespace != "Nautilus":
            return
        self.requested.append(version)
        if self.pinned is not None and self.pinned != version:
            raise ValueError(f"Namespace {namespace} already requires version {self.pinned}")
        if version not in self.available:
            raise ValueError(f"Namespace {namespace} not available for version {version}")
        self.pinned = version


@contextlib.contextmanager
def _fake_nautilus(
    *,
    available: tuple[str, ...] = NAUTILUS_API_VERSIONS,
    pinned: str | None = None,
):
    """Injeta bindings falsas, importa a extensão e restaura ``sys.modules``.

    ``available`` lista as versões da API disponíveis; ``pinned`` simula o
    namespace já fixado pelo módulo C do ``nautilus-python`` antes do import.
    """
    saved = {name: sys.modules.get(name) for name in ("gi", "gi.repository")}

    class _MenuProvider:
        pass

    class _GObject:
        pass

    fake_gi = types.ModuleType("gi")
    fake_gi_impl = FakeGI(available=available, pinned=pinned)
    fake_gi.require_version = fake_gi_impl.require_version  # type: ignore[attr-defined]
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
            [
                "Arkivo::ExtractHere",
                "Arkivo::ExtractToFolder",
                "Arkivo::ExtractTo",
                "Arkivo::Compress",
                "Arkivo::Open",
            ],
        )

    def test_extract_to_folder_label_and_command(self) -> None:
        """F16-3: "Extrair para “nome/”" com o nome do arquivo, como no WinRAR."""
        cases = {
            "file:///tmp/backup.rar": "Extrair para “backup/”",
            "file:///tmp/fotos.tar.gz": "Extrair para “fotos/”",
            "file:///tmp/filme.part1.rar": "Extrair para “filme/”",
        }
        for uri, label in cases.items():
            with self.subTest(uri=uri):
                item = next(
                    i
                    for i in self._file_items(uri)
                    if i.kwargs["name"] == "Arkivo::ExtractToFolder"
                )
                self.assertEqual(item.kwargs["label"], label)

        two = self.extension.get_file_items(
            [FakeFileInfo("file:///tmp/a.zip"), FakeFileInfo("file:///tmp/b.7z")]
        )
        item = next(i for i in two if i.kwargs["name"] == "Arkivo::ExtractToFolder")
        self.assertEqual(item.kwargs["label"], "Extrair cada um para sua pasta")
        with (
            mock.patch.object(self.extension, "_get_arkivo_cmd", return_value=["arkivo"]),
            mock.patch("subprocess.Popen") as popen,
        ):
            callback, args = item.callbacks["activate"]
            callback(item, *args)
        # Uma chamada só, com os dois arquivos (F11-9).
        popen.assert_called_once_with(
            ["arkivo", "--extract-to-folder", "--", "/tmp/a.zip", "/tmp/b.7z"],
            start_new_session=True,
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
                "--",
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
                mock.call(
                    ["arkivo", "--extract-here", "--", "/tmp/amostra.zip"], start_new_session=True
                ),
                mock.call(
                    ["arkivo", "--extract", "--", "/tmp/amostra.zip"], start_new_session=True
                ),
            ],
        )

    def test_empty_selection_returns_no_items(self) -> None:
        self.assertEqual(self.extension.get_file_items([]), [])


class NautilusApiCompatibilityTest(unittest.TestCase):
    """Regressão: a extensão não pode ficar inerte em Nautilus 43+ (API 4.x).

    O módulo C do ``nautilus-python`` fixa o namespace do GObject Introspection
    (``gi.require_version('Nautilus', '4.1')``) ANTES de carregar o ``.py`` da
    extensão. Exigir ``3.0`` depois disso levanta ``ValueError`` e deixava a
    extensão inerte — nenhum item de menu aparecia no Nautilus.
    """

    def _load(self, **kwargs) -> object:
        ctx = _fake_nautilus(**kwargs)
        module = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        return module

    def test_extension_stays_active_when_namespace_pinned_to_4_1(self) -> None:
        module = self._load(available=("4.1",), pinned="4.1")
        self.assertIsNotNone(module.Nautilus)
        self.assertTrue(hasattr(module.ArkivoExtension, "get_file_items"))

    def test_extension_stays_active_when_only_3_0_is_available(self) -> None:
        module = self._load(available=("3.0",))
        self.assertIsNotNone(module.Nautilus)
        self.assertTrue(hasattr(module.ArkivoExtension, "get_file_items"))

    def test_extension_stays_active_when_only_4_0_is_available(self) -> None:
        module = self._load(available=("4.0",))
        self.assertIsNotNone(module.Nautilus)

    def test_extension_builds_menu_when_namespace_pinned_to_4_1(self) -> None:
        module = self._load(available=("4.1",), pinned="4.1")
        extension = module.ArkivoExtension()
        items = extension.get_file_items([FakeFileInfo("file:///tmp/amostra.rar")])
        names = [item.kwargs["name"] for item in items]
        self.assertIn("Arkivo::ExtractHere", names)
        self.assertIn("Arkivo::ExtractTo", names)

    def test_file_items_accepts_legacy_window_argument(self) -> None:
        """API 3.x chama ``get_file_items(window, files)``."""
        module = self._load(available=("3.0",))
        extension = module.ArkivoExtension()
        items = extension.get_file_items(object(), [FakeFileInfo("file:///tmp/a.rar")])
        self.assertIn("Arkivo::ExtractHere", [item.kwargs["name"] for item in items])

    def test_background_items_accepts_legacy_window_argument(self) -> None:
        """API 3.x chama ``get_background_items(window, current_folder)``."""
        module = self._load(available=("3.0",))
        extension = module.ArkivoExtension()
        items = extension.get_background_items(object(), FakeFileInfo("file:///tmp"))
        self.assertEqual([item.kwargs["name"] for item in items], ["Arkivo::CompressNew"])

    def test_menu_item_always_has_name_and_label(self) -> None:
        """Todo item do menu precisa de ``name`` e ``label``.

        O comportamento de *não passar* ``tip``/``icon`` quando a API os
        recusa é verificado por
        ``test_menu_item_falls_back_when_tip_and_icon_are_rejected``.
        """
        module = self._load(available=("4.1",), pinned="4.1")
        extension = module.ArkivoExtension()
        items = extension.get_file_items([FakeFileInfo("file:///tmp/amostra.rar")])
        for item in items:
            self.assertIn("name", item.kwargs)
            self.assertIn("label", item.kwargs)

    def test_menu_item_falls_back_when_tip_and_icon_are_rejected(self) -> None:
        """Se ``MenuItem`` recusar ``tip``/``icon``, o item ainda deve ser criado."""
        module = self._load(available=("4.1",), pinned="4.1")

        class StrictMenuItem(FakeMenuItem):
            def __init__(self, **kwargs) -> None:
                unsupported = {"tip", "icon"} & set(kwargs)
                if unsupported:
                    raise TypeError(f"unexpected keyword argument {sorted(unsupported)[0]}")
                super().__init__(**kwargs)

        module.Nautilus.MenuItem = StrictMenuItem
        extension = module.ArkivoExtension()
        items = extension.get_file_items([FakeFileInfo("file:///tmp/amostra.rar")])
        self.assertIn("Arkivo::ExtractHere", [item.kwargs["name"] for item in items])
        for item in items:
            self.assertNotIn("tip", item.kwargs)
            self.assertNotIn("icon", item.kwargs)

    def test_menu_item_does_not_mask_an_unrelated_type_error(self) -> None:
        """Um erro de construtor que não seja sobre ``tip``/``icon`` não pode
        ser engolido pelo fallback."""
        module = self._load(available=("4.1",), pinned="4.1")

        class BrokenMenuItem(FakeMenuItem):
            def __init__(self, **kwargs) -> None:
                # Erro sem relação com tip/icon: o construtor aceitaria a
                # forma mínima, então o fallback esconderia a falha real.
                if "tip" in kwargs or "icon" in kwargs:
                    raise TypeError("label is not a valid property")
                super().__init__(**kwargs)

        module.Nautilus.MenuItem = BrokenMenuItem
        extension = module.ArkivoExtension()
        with self.assertRaises(TypeError):
            extension.get_file_items([FakeFileInfo("file:///tmp/amostra.rar")])


class SilentFailureTest(unittest.TestCase):
    """F11-4: sem bindings ou sem o Arkivo, a extensão avisa em vez de calar."""

    def setUp(self) -> None:
        # O logger é global: não deixar handlers de um teste no outro.
        logger = logging.getLogger("arkivo-nautilus")
        saved = (logger.handlers[:], logger.level)
        self.addCleanup(lambda: (setattr(logger, "handlers", saved[0]), logger.setLevel(saved[1])))
        logger.handlers = []

    def _load(self, **kwargs) -> object:
        ctx = _fake_nautilus(**kwargs)
        module = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        return module

    def test_missing_nautilus_bindings_warn_and_still_import(self) -> None:
        with self.assertLogs("arkivo-nautilus", "WARNING") as logs:
            module = self._load(available=())
        self.assertIsNone(module.Nautilus)
        module.ArkivoExtension()  # inerte, mas não quebra o Nautilus
        self.assertIn("menu do Arkivo desativado", logs.output[0])
        self.assertIn("nautilus-python", logs.output[0])

    def test_missing_gi_warns_and_still_imports(self) -> None:
        saved = {name: sys.modules.get(name) for name in ("gi", "gi.repository")}
        sys.modules["gi"] = None  # type: ignore[assignment]  # força ImportError
        sys.modules.pop("gi.repository", None)
        try:
            spec = importlib.util.spec_from_file_location(MODULE_NAME, EXTENSION_PATH)
            assert spec is not None and spec.loader is not None
            module = importlib.util.module_from_spec(spec)
            with self.assertLogs("arkivo-nautilus", "WARNING"):
                spec.loader.exec_module(module)
        finally:
            for name, previous in saved.items():
                if previous is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = previous
        self.assertIsNone(module.Nautilus)

    def test_bindings_present_log_nothing(self) -> None:
        with mock.patch.object(logging.getLogger("arkivo-nautilus"), "warning") as warn:
            self._load(available=("4.1",), pinned="4.1")
        warn.assert_not_called()

    def test_nautilus_python_debug_shows_details(self) -> None:
        stream = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"NAUTILUS_PYTHON_DEBUG": "misc"}),
            mock.patch("sys.stderr", stream),
        ):
            module = self._load(available=())
        logger = logging.getLogger("arkivo-nautilus")
        self.assertEqual(logger.level, logging.DEBUG)
        self.assertTrue(logger.handlers)
        self.assertIsNone(module.Nautilus)
        output = stream.getvalue()
        self.assertIn("menu do Arkivo desativado", output)
        self.assertIn("Traceback", output)  # detalhes só com a depuração ligada

    def test_launch_failure_is_logged_not_raised(self) -> None:
        extension = self._load(available=("4.1",), pinned="4.1").ArkivoExtension()
        with (
            mock.patch.object(extension, "_get_arkivo_cmd", return_value=["/nao/existe"]),
            mock.patch("subprocess.Popen", side_effect=FileNotFoundError("sem arquivo")),
            self.assertLogs("arkivo-nautilus", "WARNING") as logs,
        ):
            extension._launch(["--extract-here"], ["/tmp/a.zip"])
        self.assertIn("não foi possível iniciar o Arkivo", logs.output[0])


class LauncherResolutionTest(unittest.TestCase):
    """A extensão precisa encontrar o executável do Arkivo em qualquer instalação.

    O ``.deb`` instala o wrapper em ``/usr/bin/arkivo``; a instalação por
    usuário o põe em ``~/.local/bin/arkivo``. Procurar só um deles deixa o
    menu do Nautilus sem efeito em metade das instalações.
    """

    def _extension(self, **kwargs) -> object:
        ctx = _fake_nautilus(**kwargs)
        module = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        return module.ArkivoExtension()

    def _home(self) -> Path:
        home = Path(tempfile.mkdtemp(prefix="arkivo-home-"))
        self.addCleanup(shutil.rmtree, home, True)
        return home

    def test_per_user_wrapper_has_priority(self) -> None:
        extension = self._extension(available=("4.1",), pinned="4.1")
        home = self._home()
        wrapper = home / ".local" / "bin" / "arkivo"
        wrapper.parent.mkdir(parents=True)
        wrapper.write_text("#!/bin/sh\n", encoding="utf-8")

        with (
            mock.patch.object(Path, "home", return_value=home),
            mock.patch("shutil.which", return_value="/usr/bin/arkivo"),
        ):
            self.assertEqual(extension._get_arkivo_cmd(), [str(wrapper)])

    def test_system_wrapper_is_found_through_the_path(self) -> None:
        """Sem instalação por usuário, o ``/usr/bin/arkivo`` do ``.deb`` serve."""
        extension = self._extension(available=("4.1",), pinned="4.1")
        home = self._home()

        with (
            mock.patch.object(Path, "home", return_value=home),
            mock.patch("shutil.which", return_value="/usr/bin/arkivo"),
        ):
            self.assertEqual(extension._get_arkivo_cmd(), ["/usr/bin/arkivo"])

    def test_python_module_is_the_last_resort(self) -> None:
        extension = self._extension(available=("4.1",), pinned="4.1")
        home = self._home()

        with (
            mock.patch.object(Path, "home", return_value=home),
            mock.patch("shutil.which", return_value=None),
            mock.patch.object(Path, "is_file", return_value=False),
            self.assertLogs("arkivo-nautilus", "WARNING") as logs,
        ):
            self.assertEqual(extension._get_arkivo_cmd(), ["python3", "-m", "arkivo"])
        self.assertIn("não encontrado", logs.output[0])


class NautilusInstallScriptTest(unittest.TestCase):
    """Verificações grossas do conteúdo do ``install.sh``.

    São apenas guardas de sanidade: procuram strings no script e não provam
    comportamento. A cobertura real do instalador — qual pacote é escolhido
    em cada distro, qual auxiliar de privilégio é usado, e se o ``--no-prompt``
    aborta — está em ``tests/test_install_script.py``, que executa o
    instalador de verdade.
    """

    ROOT = Path(__file__).resolve().parent.parent

    def setUp(self) -> None:
        self.script = (self.ROOT / "install.sh").read_text(encoding="utf-8")

    def test_detects_modern_nautilus_api_versions(self) -> None:
        for version in ("4.1", "4.0", "3.0"):
            self.assertIn(f"'{version}'", self.script)

    def test_mentions_debian_ubuntu_package_name(self) -> None:
        self.assertIn("python3-nautilus", self.script)

    def test_mentions_fedora_arch_package_name(self) -> None:
        self.assertIn("nautilus-python", self.script)

    def test_does_not_hardcode_only_api_3_0(self) -> None:
        """A detecção não pode ficar presa à API 3.0."""
        self.assertNotIn(
            "gi.require_version('Nautilus', '3.0')",
            self.script,
        )


if __name__ == "__main__":
    unittest.main()


class FolderNameParityTest(unittest.TestCase):
    """O nome no menu do Nautilus tem de ser a pasta que o Arkivo cria."""

    def test_matches_backend(self) -> None:
        from arkivo import backend

        with _fake_nautilus() as module:
            for name in (
                "backup.rar",
                "fotos.tar.gz",
                "a.b.zip",
                "docs.tgz",
                "sem_extensao",
                "filme.part1.rar",
                "Filme.Part12.RAR",
                "x.7z",
                "y.tar.xz",
                ".rar",
            ):
                with self.subTest(name=name):
                    self.assertEqual(
                        module._folder_name(f"/tmp/{name}"),
                        backend.default_extract_dir(f"/tmp/{name}").name,
                    )
