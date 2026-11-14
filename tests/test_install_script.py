"""Testes comportamentais do instalador (``install.sh``).

O instalador é executado de verdade, em um ``HOME`` temporário e com um
``PATH`` que aponta para binários instrumentados. Assim é possível verificar
qual pacote é escolhido em cada distro e qual comando é realmente executado
— em vez de apenas procurar strings no texto do script, o que passaria
mesmo com os pacotes Debian e Fedora trocados de lugar.

Variáveis de ambiente usadas pelo instalador e controladas pelos testes:

- ``ARKIVO_OS_RELEASE``: caminho do arquivo no lugar de ``/etc/os-release``.
- ``ARKIVO_NAUTILUS_EXT_DIRS``: diretórios onde procurar o carregador
  Python do Nautilus (no lugar dos caminhos padrão do sistema).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALL_SH = ROOT / "install.sh"
BASH = shutil.which("bash") or "/bin/bash"

# Comandos reais de que o instalador precisa. O PATH dos testes contém
# **apenas** o diretório fake: assim o `sudo`/`doas`/`apt-get` do sistema não
# são encontrados por engano e cada distro é testada de forma hermética.
REAL_UTILITIES = (
    "basename",
    "cat",
    "chmod",
    "cp",
    "dirname",
    "grep",
    "head",
    "mkdir",
    "readlink",
    "rm",
    "sed",
    "tr",
)

# ---------------------------------------------------------------- binários falsos

_FAKE_PYTHON3 = """#!/bin/sh
# Consome o script lido de stdin e devolve o código definido pelo teste.
cat >/dev/null 2>&1 || true
if [ "$ARKIVO_FAKE_TYPELIB_OK" = "1" ]; then
    exit 0
fi
exit 1
"""

# Fakes de consulta de pacote. Cada um registra o pacote consultado e só
# responde "instalado" quando o nome bate com o esperado — assim uma consulta
# ao pacote errado (ex.: `nautilus-python` em vez de `python3-nautilus` no
# Debian) é detectada em vez de passar despercebida.
_FAKE_DPKG_QUERY = """#!/bin/sh
for pkg; do :; done
echo "dpkg-query $pkg" >>"$ARKIVO_FAKE_QUERY_LOG"
if [ "$ARKIVO_FAKE_PKG_INSTALLED" = "1" ] && [ "$pkg" = "$ARKIVO_FAKE_EXPECTED_PKG" ]; then
    echo "install ok installed"
    exit 0
fi
exit 1
"""

_FAKE_RPM = """#!/bin/sh
for pkg; do :; done
echo "rpm $pkg" >>"$ARKIVO_FAKE_QUERY_LOG"
if [ "$ARKIVO_FAKE_PKG_INSTALLED" = "1" ] && [ "$pkg" = "$ARKIVO_FAKE_EXPECTED_PKG" ]; then
    echo "$pkg"
    exit 0
fi
exit 1
"""

_FAKE_PACMAN = """#!/bin/sh
for pkg; do :; done
case "$1" in
    -Q)
        echo "pacman $pkg" >>"$ARKIVO_FAKE_QUERY_LOG"
        if [ "$ARKIVO_FAKE_PKG_INSTALLED" = "1" ] && [ "$pkg" = "$ARKIVO_FAKE_EXPECTED_PKG" ]; then
            echo "$pkg"
            exit 0
        fi
        exit 1
        ;;
esac
echo "pacman $*" >>"$ARKIVO_FAKE_LOG"
exit 0
"""

_FAKE_NOOP = """#!/bin/sh
exit 0
"""

# `id` fingido: o instalador decide root/sudo/doas a partir de `id -u`. Sem
# isto, a suíte passaria como usuário comum e falharia como root — o resultado
# dos testes não pode depender de quem os executa.
_FAKE_ID = """#!/bin/sh
if [ "$1" = "-u" ]; then
    echo "${ARKIVO_FAKE_UID:-1000}"
    exit 0
fi
echo "uid=${ARKIVO_FAKE_UID:-1000}(arkivo) gid=1000(arkivo) groups=1000(arkivo)"
"""

# Casos de distro: (ID do os-release, gerenciador, pacote esperado)
DISTROS = {
    "ubuntu": ("ubuntu", "apt-get", "python3-nautilus"),
    "debian": ("debian", "apt-get", "python3-nautilus"),
    "fedora": ("fedora", "dnf", "nautilus-python"),
    "arch": ("arch", "pacman", "nautilus-python"),
    "opensuse": ("opensuse", "zypper", "nautilus-python"),
}


class InstallerTestCase(unittest.TestCase):
    """Base com um ambiente controlado para rodar o instalador."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="arkivo-install-")
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "calls.log"
        self.query_log = self.tmp / "queries.log"
        self.os_release = self.tmp / "os-release"
        self.ext_dirs = self.tmp / "nautilus-ext"
        self.ext_dirs.mkdir()

        # Estado padrão: typelib presente, runtime ausente.
        self.typelib_ok = True
        self.package_installed = False
        # uid fingido: o instalador decide root/sudo/doas a partir de `id -u`,
        # e o resultado dos testes não pode depender de quem os executa.
        self.fake_uid = "1000"
        # Pacote esperado na consulta — muda com a distro.
        self.expected_package = DISTROS["ubuntu"][2]

        self._write_fake("python3", _FAKE_PYTHON3)
        self._write_fake("dpkg-query", _FAKE_DPKG_QUERY)
        self._write_fake("rpm", _FAKE_RPM)
        self._write_fake("id", _FAKE_ID)
        for name in ("update-desktop-database", "gtk-update-icon-cache", "update-mime-database"):
            self._write_fake(name, _FAKE_NOOP)
        self._write_fake("xdg-mime", _FAKE_NOOP)
        # Todos os gerenciadores presentes ao mesmo tempo: é assim que uma
        # máquina real se parece, e é o que distingue a detecção por distro
        # da detecção por "qual comando existe primeiro".
        for manager in ("apt-get", "dnf", "pacman", "zypper"):
            self._write_fake_cmd(manager)
        self.set_os_release("ubuntu")

        # Utilitários reais necessários pelo instalador.
        for name in REAL_UTILITIES:
            target = shutil.which(name)
            if target is None:
                continue
            link = self.bin / name
            if not link.exists():
                link.symlink_to(target)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # ------------------------------------------------------------------ helpers
    def _write_fake(self, name: str, body: str) -> None:
        path = self.bin / name
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)

    def _write_fake_cmd(self, name: str) -> None:
        """Gerenciador de pacotes que registra a chamada e termina com sucesso."""
        if name == "pacman":
            # O pacman também é consultado (-Q) na verificação do runtime.
            self._write_fake(name, _FAKE_PACMAN)
            return
        self._write_fake(
            name,
            f'#!/bin/sh\necho "{name} $*" >>"$ARKIVO_FAKE_LOG"\nexit 0\n',
        )

    def _write_fake_privilege(self, name: str) -> None:
        """``sudo``/``doas`` que registra a chamada e executa o restante."""
        self._write_fake(
            name,
            f'#!/bin/sh\necho "{name} $*" >>"$ARKIVO_FAKE_LOG"\nshift\nexec "$@"\n',
        )

    def set_os_release(self, distro: str) -> None:
        families = {
            "ubuntu": "ID=ubuntu\nID_LIKE=debian\n",
            "debian": "ID=debian\n",
            "fedora": "ID=fedora\nID_LIKE=rhel centos fedora\n",
            "arch": "ID=arch\n",
            "opensuse": 'ID="opensuse"\nID_LIKE="suse opensuse"\n',
        }[distro]
        self.os_release.write_text(families, encoding="utf-8")
        self.expected_package = DISTROS[distro][2]

    def install_runtime_library(self) -> None:
        """Simula o carregador Python do Nautilus instalado."""
        (self.ext_dirs / "libnautilus-python.so").write_text("", encoding="utf-8")

    def calls(self) -> list[str]:
        if not self.log.is_file():
            return []
        return [line for line in self.log.read_text(encoding="utf-8").splitlines() if line]

    def queries(self) -> list[str]:
        """Pacotes consultados nos gerenciadores (fallback de runtime)."""
        if not self.query_log.is_file():
            return []
        return [line for line in self.query_log.read_text(encoding="utf-8").splitlines() if line]

    def run_installer(self, *args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["HOME"] = str(self.home)
        # PATH hermético: apenas o diretório fake (utilitários reais + fakes).
        env["PATH"] = str(self.bin)
        env["ARKIVO_FAKE_LOG"] = str(self.log)
        env["ARKIVO_FAKE_QUERY_LOG"] = str(self.query_log)
        env["ARKIVO_FAKE_EXPECTED_PKG"] = self.expected_package
        env["ARKIVO_FAKE_TYPELIB_OK"] = "1" if self.typelib_ok else "0"
        env["ARKIVO_FAKE_PKG_INSTALLED"] = "1" if self.package_installed else "0"
        env["ARKIVO_FAKE_UID"] = self.fake_uid
        env["ARKIVO_OS_RELEASE"] = str(self.os_release)
        env["ARKIVO_NAUTILUS_EXT_DIRS"] = str(self.ext_dirs)
        return subprocess.run(
            [BASH, str(INSTALL_SH), *args],
            input=stdin,
            capture_output=True,
            text=True,
            env=env,
            timeout=120,
            check=False,
        )


class RuntimeDetectionTest(InstallerTestCase):
    """F11-1 — o instalador precisa do runtime, não apenas do typelib."""

    def test_missing_runtime_is_reported_even_when_typelib_imports(self) -> None:
        """Com o typelib presente e o runtime ausente, o aviso é obrigatório."""
        self.typelib_ok = True
        self.package_installed = False

        result = self.run_installer("--no-prompt")

        combined = result.stdout + result.stderr
        self.assertIn("python3-nautilus", combined)
        self.assertIn("Instalação concluída!", result.stdout)

    def test_installed_runtime_produces_no_warning(self) -> None:
        """Com o runtime presente, nada é oferecido."""
        self.install_runtime_library()

        result = self.run_installer("--no-prompt")

        combined = result.stdout + result.stderr
        self.assertNotIn("python3-nautilus", combined)
        self.assertIn("Instalação concluída!", result.stdout)

    def test_package_manager_reporting_installed_counts_as_runtime(self) -> None:
        """O gerenciador de pacotes é uma segunda fonte de verdade."""
        self.typelib_ok = True
        self.package_installed = True

        result = self.run_installer("--no-prompt")

        combined = result.stdout + result.stderr
        self.assertNotIn("python3-nautilus", combined)

    def test_runtime_fallback_queries_the_right_package_per_distro(self) -> None:
        """A consulta precisa ser pelo pacote da distro — consultar o nome
        errado passaria despercebido."""
        for distro in ("ubuntu", "debian", "fedora", "arch", "opensuse"):
            with self.subTest(distro=distro):
                self.set_os_release(distro)
                self.package_installed = True
                self.query_log.unlink(missing_ok=True)

                result = self.run_installer("--no-prompt")

                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertTrue(self.queries(), f"nenhuma consulta em {distro}")
                self.assertTrue(
                    all(DISTROS[distro][2] in query for query in self.queries()),
                    f"consulta errada em {distro}: {self.queries()}",
                )


class NoPromptTest(InstallerTestCase):
    """F11-2 — ``--no-prompt`` jamais pode abortar a instalação."""

    def test_no_prompt_succeeds_when_runtime_is_missing(self) -> None:
        self.typelib_ok = False
        self.package_installed = False

        result = self.run_installer("--no-prompt")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Instalação concluída!", result.stdout)

    def test_no_prompt_succeeds_when_typelib_is_missing(self) -> None:
        self.typelib_ok = False

        result = self.run_installer("--no-prompt")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Instalação concluída!", result.stdout)

    def test_no_prompt_prints_manual_command_instead_of_asking(self) -> None:
        self.typelib_ok = False

        result = self.run_installer("--no-prompt")

        combined = result.stdout + result.stderr
        self.assertNotIn("Deseja instalar", combined)
        self.assertIn("apt-get install -y python3-nautilus", combined)

    def test_install_without_stdin_still_completes(self) -> None:
        """Sem entrada no terminal, nenhuma pergunta pode abortar o script."""
        self.typelib_ok = False

        result = self.run_installer(stdin="")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Instalação concluída!", result.stdout)


class PackageSelectionTest(InstallerTestCase):
    """F11-3 — distro, gerenciador e privilégios corretos."""

    def _install_for(self, distro: str) -> subprocess.CompletedProcess[str]:
        _os_id, manager, package = DISTROS[distro]
        self.set_os_release(distro)
        self._write_fake_privilege("sudo")
        result = self.run_installer(stdin="s\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(
            f"sudo {manager} install -y {package}"
            if manager != "pacman"
            else f"sudo pacman -S --noconfirm {package}",
            self.calls(),
        )
        return result

    def test_ubuntu_installs_python3_nautilus(self) -> None:
        self._install_for("ubuntu")

    def test_debian_installs_python3_nautilus(self) -> None:
        self._install_for("debian")

    def test_fedora_installs_nautilus_python(self) -> None:
        self._install_for("fedora")

    def test_arch_installs_nautilus_python(self) -> None:
        self._install_for("arch")

    def test_opensuse_installs_nautilus_python(self) -> None:
        self._install_for("opensuse")

    def test_doas_is_used_when_sudo_is_absent(self) -> None:
        self.set_os_release("ubuntu")
        self._write_fake_privilege("doas")

        result = self.run_installer(stdin="s\n")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("doas apt-get install -y python3-nautilus", self.calls())

    def test_without_privilege_helper_nothing_is_run_as_unprivileged(self) -> None:
        """Sem sudo/doas, o instalador não pode tentar o comando privilegiado."""
        self.set_os_release("ubuntu")

        result = self.run_installer(stdin="s\n")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls(), [])
        combined = result.stdout + result.stderr
        self.assertIn("apt-get install -y python3-nautilus", combined)

    def test_without_privilege_helper_instruction_says_to_run_as_root(self) -> None:
        """A receita manual precisa ser executável: como root, não sem privilégio."""
        self.set_os_release("ubuntu")

        result = self.run_installer(stdin="s\n")

        combined = result.stdout + result.stderr
        self.assertIn("como root", combined)
        # O comando não pode vir colado ao rótulo como se fosse executável
        # diretamente — sem privilégio, ele falha com "permissão negada".
        self.assertNotIn("Instale manualmente: apt-get install", combined)

    def test_installed_runtime_is_not_offered_again(self) -> None:
        self.install_runtime_library()
        self.set_os_release("ubuntu")
        self._write_fake_privilege("sudo")

        result = self.run_installer(stdin="n\n")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls(), [])

    def test_as_root_the_package_manager_runs_without_privilege_prefix(self) -> None:
        """Como root, não há prefixo de privilégio — e o teste não pode depender
        do uid de quem executa a suíte."""
        self.fake_uid = "0"
        self.set_os_release("ubuntu")
        self._write_fake_privilege("sudo")

        result = self.run_installer(stdin="s\n")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("apt-get install -y python3-nautilus", self.calls())
        self.assertNotIn("sudo apt-get install -y python3-nautilus", self.calls())


class DesktopEntryTest(InstallerTestCase):
    """O ``.desktop`` precisa de caminhos absolutos e não pode duplicar entradas."""

    def test_desktop_entry_uses_absolute_wrapper_path(self) -> None:
        """``TryExec=arkivo`` esconde a entrada se ``~/.local/bin`` não estiver
        no PATH da sessão — o caminho absoluto não tem esse problema."""
        result = self.run_installer("--no-prompt")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        desktop = self.home / ".local/share/applications/io.github.arkivo.desktop"
        content = desktop.read_text(encoding="utf-8")
        wrapper = self.home / ".local/bin/arkivo"
        self.assertIn(f"Exec={wrapper} %F", content)
        self.assertIn(f"TryExec={wrapper}", content)

    def test_legacy_desktop_entry_is_removed(self) -> None:
        """Atualizar uma instalação antiga não pode deixar duas entradas no menu."""
        apps = self.home / ".local/share/applications"
        apps.mkdir(parents=True)
        legacy = apps / "arkivo.desktop"
        legacy.write_text("[Desktop Entry]\n", encoding="utf-8")

        result = self.run_installer("--no-prompt")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(legacy.exists())


class OsReleaseParsingTest(InstallerTestCase):
    """A leitura do ``os-release`` não pode derrubar a instalação."""

    def test_many_duplicate_keys_do_not_abort_the_installer(self) -> None:
        """``sed | head`` devolve 141 (SIGPIPE) sob ``pipefail`` quando o
        arquivo tem muitas linhas repetidas."""
        self.os_release.write_text("ID=ubuntu\n" + "ID=x\n" * 50000, encoding="utf-8")

        result = self.run_installer("--no-prompt")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Instalação concluída!", result.stdout)

    def test_first_value_wins(self) -> None:
        self.os_release.write_text("ID=ubuntu\nID=debian\n", encoding="utf-8")

        result = self.run_installer("--no-prompt")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        # Ubuntu -> python3-nautilus (Debian também usaria o mesmo pacote,
        # mas o Fedora usaria outro — a primeira linha tem de prevalecer).
        self.assertIn("python3-nautilus", result.stdout + result.stderr)


class NoPackageManagerTest(InstallerTestCase):
    """Sem gerenciador de pacotes, as instruções precisam ser executáveis."""

    def _remove_package_managers(self) -> None:
        self.os_release.unlink()
        for manager in ("apt-get", "dnf", "pacman", "zypper"):
            (self.bin / manager).unlink()

    def test_instructions_without_helper_ask_for_root(self) -> None:
        self._remove_package_managers()

        result = self.run_installer("--no-prompt")

        combined = result.stdout + result.stderr
        self.assertIn("apt-get install", combined)
        self.assertIn("como root", combined)
        # Não pode sugerir um `sudo` que não existe no sistema.
        self.assertNotIn("sudo apt-get install", combined)

    def test_instructions_with_sudo_use_the_helper(self) -> None:
        self._remove_package_managers()
        self._write_fake_privilege("sudo")

        result = self.run_installer("--no-prompt")

        combined = result.stdout + result.stderr
        self.assertIn("sudo apt-get install", combined)
        self.assertIn("sudo zypper install", combined)
