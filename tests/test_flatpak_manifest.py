"""Validação do manifesto Flatpak sem construir (F13-6).

Construir de verdade exige o runtime GNOME (gigabytes); aqui conferimos o
que costuma quebrar sem ninguém notar: arquivos citados que mudaram de
lugar, app-id divergente do ``.desktop``/metainfo, comando inexistente e
fontes externas sem checksum.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - CI instala python3-yaml
    yaml = None

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "io.github.arkivo.yml"


@unittest.skipIf(yaml is None, "PyYAML ausente")
class FlatpakManifestTest(unittest.TestCase):
    manifest: dict

    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))

    def _module(self, name: str) -> dict:
        return next(m for m in self.manifest["modules"] if m["name"] == name)

    def test_required_keys(self) -> None:
        for key in ("app-id", "runtime", "runtime-version", "sdk", "command", "modules"):
            self.assertIn(key, self.manifest)
        self.assertEqual(self.manifest["app-id"], "io.github.arkivo")
        self.assertEqual(self.manifest["runtime"], "org.gnome.Platform")
        self.assertEqual(self.manifest["sdk"], "org.gnome.Sdk")
        self.assertIsInstance(self.manifest["runtime-version"], str)  # "50", não 50

    def test_app_id_matches_desktop_and_metainfo(self) -> None:
        app_id = self.manifest["app-id"]
        self.assertTrue((ROOT / "data" / f"{app_id}.desktop").is_file())
        metainfo = (ROOT / "data" / f"{app_id}.metainfo.xml").read_text(encoding="utf-8")
        self.assertIn(f"<id>{app_id}</id>", metainfo)
        self.assertIn(f'<launchable type="desktop-id">{app_id}.desktop</launchable>', metainfo)

    def test_command_is_installed(self) -> None:
        commands = "\n".join(self._module("arkivo")["build-commands"])
        self.assertIn(f"/app/bin/{self.manifest['command']}", commands)

    def test_every_local_file_it_copies_exists(self) -> None:
        commands = "\n".join(self._module("arkivo")["build-commands"])
        # install -Dm644 <origem> <destino>, e "cp -r a b c /app/...".
        sources = re.findall(r"install -Dm\d+ (\S+) /app/", commands)
        copied = re.search(r"cp -r (.+?) /app/", commands)
        self.assertIsNotNone(copied)
        assert copied is not None
        sources += copied.group(1).split()
        self.assertGreater(len(sources), 5)
        for source in sources:
            with self.subTest(source):
                self.assertTrue((ROOT / source).exists(), f"{source} não existe")
        self.assertTrue(list((ROOT / "po").glob("*.po")))

    def test_wrapper_runs_the_app_module(self) -> None:
        wrapper = (ROOT / "packaging" / "arkivo-flatpak.sh").read_text(encoding="utf-8")
        self.assertTrue(wrapper.startswith("#!"))
        self.assertIn("/app/lib/arkivo", wrapper)
        self.assertIn("arkivo", wrapper)

    def test_remote_sources_are_pinned(self) -> None:
        for module in self.manifest["modules"]:
            for source in module.get("sources", []):
                if source.get("type") in ("archive", "file"):
                    with self.subTest(module=module["name"]):
                        self.assertTrue(source["url"].startswith("https://"))
                        self.assertRegex(source.get("sha256", ""), r"^[0-9a-f]{64}$")

    def test_rar_is_not_bundled(self) -> None:
        """O ``rar`` é trialware: não pode entrar no pacote."""
        text = MANIFEST.read_text(encoding="utf-8").lower()
        self.assertNotIn("rarlab", text)
        self.assertNotIn("rarlinux", text)


if __name__ == "__main__":
    unittest.main()
