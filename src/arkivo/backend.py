"""Camada de acesso aos binários rar/unrar/7z.

Toda a lógica de arquivos vive aqui, sem depender de GTK, para poder ser
testada e reutilizada por uma futura CLI.
"""

from __future__ import annotations

import fnmatch
import glob
import os
import queue
import re
import shutil
import signal
import subprocess
import tarfile
import tempfile
import threading
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from .i18n import _

UNRAR = "unrar"
RAR = "rar"
SEVENZIP = "7z"

# Nomes vindos do usuário ou de dentro do arquivo nunca podem virar opções:
# - 7z: "--" encerra switches e listas "@arquivo";
# - rar/unrar: "--" encerra switches, mas "@nome" continua sendo lido como
#   lista de arquivos; "-@" desliga isso.
NO_FILE_LISTS = "-@"

_PERCENT_RE = re.compile(r"(\d{1,3})%")
_LT_ROW_RE = re.compile(
    r"^\s*(?P<attr>\S{5,9})\s+"
    r"(?P<size>\d+)\s+"
    r"(?P<date>\d{4}-\d{2}-\d{2})\s+"
    r"(?P<time>\d{2}:\d{2})\s+"
    r"(?P<name>.+?)\s*$"
)

ProgressCallback = Callable[[float | None, str], None]


class ArchiveError(RuntimeError):
    """Falha ao executar uma operação de arquivo."""


class UnsafeEntryError(ArchiveError):
    """Entrada com caminho inseguro (zip-slip, absoluto ou fora do destino)."""


class CancelledError(ArchiveError):
    """O usuário cancelou a operação."""

    def __init__(self) -> None:
        super().__init__(_("Operação cancelada."))


class PasswordError(ArchiveError):
    """Senha ausente ou incorreta (a interface pede de novo)."""

    def __init__(self, detail: str = "") -> None:
        super().__init__(_("Senha incorreta ou ausente."))
        self.detail = detail


# Mensagens de senha do unrar ("Incorrect password for x"; ao extrair, o 7.x
# diz "The specified password is incorrect.") e do 7z ("Wrong password",
# "Cannot open encrypted archive. Wrong password?").
_PASSWORD_RE = re.compile(
    r"incorrect password|password is incorrect|wrong password|cannot open encrypted archive",
    re.I,
)


def _read_password(password: str | None) -> tuple[list[str], str | None]:
    """Switches e entrada padrão para ``unrar``/``7z`` lerem um arquivo.

    A senha nunca vai na linha de comando (``ps`` e ``/proc/<pid>/cmdline``
    são legíveis por qualquer usuário): sem ``-p``, os dois a pedem e, sem
    terminal (``start_new_session``), a leem da entrada padrão. Sem senha,
    ``-p-`` faz não perguntar nada.
    """
    if not password:
        return ["-p-"], None
    return [], _password_line(password)


def _write_password(password: str | None, switch: str = "-p") -> tuple[list[str], str | None]:
    """Switches e entrada padrão para ``rar a``/``7z a`` criarem com senha.

    ``-p`` (ou ``-hp``) sem valor faz o binário pedir a senha, que vai pela
    entrada padrão; sem terminal, ele não pede confirmação.
    """
    if not password:
        return [], None
    return [switch], _password_line(password)


def _sevenzip_write_password(password: str | None) -> tuple[list[str], str | None]:
    """Como :func:`_write_password`, para ``7z a``.

    Ao atualizar um 7z com nomes criptografados, o ``7z a -p`` pede a senha
    duas vezes (abrir o existente e cifrar os novos); com uma linha só, ele
    falhava ao criar com vários itens ou ao adicionar. A linha a mais é
    ignorada quando ele pergunta uma vez só.
    """
    secret, stdin_text = _write_password(password)
    return secret, stdin_text * 2 if stdin_text else None


def _password_line(password: str) -> str:
    if any(ch in password for ch in "\r\n\0"):
        raise ArchiveError(_("A senha não pode conter quebras de linha."))
    return password + "\n"


def _capture(cmd: list[str], stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
    """Roda e captura a saída, sem terminal e com a senha (se houver) na entrada."""
    if stdin_text is None:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            errors="replace",
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        errors="replace",
        input=stdin_text,
        start_new_session=True,
    )


def _failure(text: str, default: str) -> ArchiveError:
    """Erro de um binário externo, com :class:`PasswordError` quando for senha."""
    if _PASSWORD_RE.search(text):
        return PasswordError(text.strip().splitlines()[-1] if text.strip() else "")
    if "unsupported method" in text.lower():
        # 7z do Debian/Ubuntu: lista RAR, mas não traz o decodificador.
        return ArchiveError(
            _(
                "O 7z instalado não descomprime este arquivo (no Debian e no Ubuntu "
                "ele vem sem o decodificador de RAR). Instale o pacote 'unrar' e "
                "tente de novo."
            )
        )
    if "locked archive" in text.lower():
        return ArchiveError(
            _(
                "O arquivo está bloqueado e não pode mais ser alterado "
                "(só extraído, testado ou convertido)."
            )
        )
    return ArchiveError(default)


_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def unsafe_entry_reason(name: str) -> str | None:
    """Retorna o motivo pelo qual ``name`` é inseguro, ou ``None`` se for seguro.

    A validação é feita sobre o nome interno do arquivo compactado, antes de
    qualquer extração. Trata ``/`` e ``\\`` como separadores, porque arquivos
    criados no Windows usam barra invertida.
    """
    if not name:
        return _("nome vazio")
    if "\x00" in name:
        return _("nome contém byte nulo")

    normalized = name.replace("\\", "/")
    if normalized.startswith("//"):
        return _("caminho UNC absoluto")
    if normalized.startswith("/"):
        return _("caminho absoluto")
    if _WINDOWS_DRIVE_RE.match(normalized):
        return _("caminho absoluto de unidade")

    parts = [part for part in normalized.split("/") if part not in ("", ".")]
    if any(part == ".." for part in parts):
        return _("referência ao diretório pai ('..')")
    return None


def is_safe_entry_name(name: str) -> bool:
    """``True`` quando o nome interno pode ser extraído com segurança."""
    return unsafe_entry_reason(name) is None


def validate_entry_names(names: Iterable[str]) -> None:
    """Levanta :class:`UnsafeEntryError` no primeiro nome inseguro encontrado."""
    for name in names:
        reason = unsafe_entry_reason(name)
        if reason is not None:
            raise UnsafeEntryError(
                _("Entrada recusada ({reason}): {name}").format(reason=reason, name=repr(name))
            )


# Política de sobrescrita na extração (F16-2).
OVERWRITE_MODES = ("overwrite", "skip", "rename")
_UNRAR_OVERWRITE = {"overwrite": "-o+", "skip": "-o-", "rename": "-or"}
_SEVENZIP_OVERWRITE = {"overwrite": "-aoa", "skip": "-aos", "rename": "-aou"}


@dataclass(frozen=True)
class Entry:
    """Item contido em um arquivo compactado."""

    name: str
    size: int
    is_dir: bool
    packed_size: int | None = None
    mtime: str | None = None
    crc: str | None = None
    method: str | None = None
    encrypted: bool = False


@dataclass(frozen=True)
class Toolset:
    """Binários externos encontrados no PATH."""

    unrar: str | None
    rar: str | None
    sevenzip: str | None
    # ``unrar-free`` achado no lugar do ``unrar`` e posto de lado (F11-15).
    unrar_free: str | None = None

    @property
    def can_extract(self) -> bool:
        return bool(self.unrar or self.sevenzip)

    @property
    def can_create_rar(self) -> bool:
        return bool(self.rar)

    @property
    def can_create_zip(self) -> bool:
        return bool(self.sevenzip)


_tools: Toolset | None = None
_tools_lock = threading.Lock()


def detect_tools(*, refresh: bool = False) -> Toolset:
    """Binários encontrados no ``PATH``, procurados uma vez por sessão (F12-4).

    Cada operação consultava o ``PATH`` de novo (três ``shutil.which`` por
    chamada). ``refresh=True`` procura outra vez — por exemplo, depois que o
    usuário instala o ``rar`` com o app aberto.
    """
    global _tools
    with _tools_lock:
        if _tools is None or refresh:
            unrar = shutil.which(UNRAR)
            unrar_free = unrar if unrar and _is_unrar_free(unrar) else None
            _tools = Toolset(
                unrar=None if unrar_free else unrar,
                rar=shutil.which(RAR),
                sevenzip=shutil.which(SEVENZIP),
                unrar_free=unrar_free,
            )
        return _tools


def _is_unrar_free(path: str) -> bool:
    """O ``unrar`` é, na verdade, o ``unrar-free`` (Debian/Ubuntu)?

    O ``unrar-free`` não lê RAR5, o formato do ``rar`` desde 2013: pula cada
    item ("Skipping") e ainda sai com código 0 — extrair "dava certo" sem
    gravar nada. No Debian ``/usr/bin/unrar`` é um link (alternatives) para
    ``unrar-free``; seguir o link basta, sem executar nada.
    """
    return Path(path).resolve().name.startswith("unrar-free")


def list_entries(archive: str | os.PathLike[str], password: str | None = None) -> list[Entry]:
    """Lista o conteúdo de um arquivo compactado."""
    path = Path(archive).expanduser()
    if not path.is_file():
        raise ArchiveError(_("Arquivo não encontrado: {path}").format(path=path))

    if _tar_compression(path):
        return _list_tar(path)

    tools = detect_tools()
    error = ""
    # unrar lê RAR nativamente; para os demais formatos o 7z é mais confiável.
    if tools.unrar and (is_rar(path) or not tools.sevenzip):
        # -v: num RAR dividido, lista todos os volumes (sem ele, só o primeiro).
        secret, stdin_text = _read_password(password)
        cmd = [tools.unrar, "lt", "-v", "-c-", NO_FILE_LISTS, *secret, "--", str(path)]
        proc = _capture(cmd, stdin_text)
        if proc.returncode == 0:
            entries = _merge_split_entries(_parse_lt(proc.stdout))
            if entries or not tools.sevenzip:
                return entries
        else:
            error = _last_error(proc)
            # Nomes criptografados: o 7z não ajudaria, e a interface precisa
            # saber que é a senha (para pedir), não um arquivo quebrado.
            failure = _failure(proc.stdout + proc.stderr, error)
            if isinstance(failure, PasswordError):
                raise failure

    if tools.sevenzip:
        return _list_with_7z(tools.sevenzip, path, password)

    raise ArchiveError(error or _("Instale 'unrar' ou '7z' para listar arquivos."))


def extract(
    archive: str | os.PathLike[str],
    destination: str | os.PathLike[str],
    *,
    password: str | None = None,
    members: Sequence[str] | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
    validate: bool = True,
    overwrite: str = "overwrite",
) -> None:
    """Extrai ``archive`` para ``destination``, criando a pasta se preciso.

    ``overwrite`` decide o que fazer com arquivos que já existem no destino:
    ``"overwrite"`` (substituir), ``"skip"`` (manter o existente) ou
    ``"rename"`` (gravar o extraído com outro nome). "Perguntar" é feito pela
    interface antes de chamar esta função, com :func:`find_conflicts`.

    Antes de executar os binários externos, os nomes internos são validados
    (anti zip-slip): entradas com caminho absoluto, ``..`` ou UNC são recusadas
    com :class:`UnsafeEntryError`. Use ``validate=False`` apenas em contextos
    controlados (por exemplo, listar um arquivo já auditado).
    """
    if overwrite not in OVERWRITE_MODES:
        raise ValueError(f"modo de sobrescrita inválido: {overwrite!r}")
    src = Path(archive).expanduser()
    dest = Path(destination).expanduser()
    if not src.is_file():
        raise ArchiveError(_("Arquivo não encontrado: {path}").format(path=src))

    if validate:
        if members:
            validate_entry_names(members)
        else:
            validate_entry_names(entry.name for entry in list_entries(src, password))

    dest.mkdir(parents=True, exist_ok=True)

    if _tar_compression(src):
        _extract_tar(
            src, dest, members=members, on_progress=on_progress, cancel=cancel, overwrite=overwrite
        )
        return

    tools = detect_tools()
    unrar = tools.unrar
    use_unrar = unrar is not None and (is_rar(src) or not tools.sevenzip)
    if use_unrar and unrar is not None:
        secret, stdin_text = _read_password(password)
        cmd = [unrar, "x", _UNRAR_OVERWRITE[overwrite], "-y", NO_FILE_LISTS, *secret]
        cmd += ["--", str(src.absolute())]
        if members:
            # O unrar lê como pasta de destino um nome terminado em "/" OU que
            # coincida com uma pasta existente no diretório atual; nos dois
            # casos extraía o arquivo inteiro. Daí a barra removida aqui e a
            # execução a partir de uma pasta vazia, logo abaixo.
            cmd.extend(_without_trailing_slash(members))
        cmd.append(str(dest.absolute()) + os.sep)
        with tempfile.TemporaryDirectory(prefix="arkivo-unrar-") as empty_cwd:
            _run(cmd, on_progress=on_progress, cancel=cancel, cwd=empty_cwd, stdin_text=stdin_text)
        return
    elif tools.sevenzip:
        secret, stdin_text = _read_password(password)
        cmd = [tools.sevenzip, "x", "-y", _SEVENZIP_OVERWRITE[overwrite], f"-o{dest}", *secret]
        # No 7z, "--" encerra tanto os switches quanto as listas "@arquivo".
        cmd += ["--", str(src)]
        if members:
            cmd.extend(members)
    else:
        raise ArchiveError(_("Instale 'unrar' ou '7z' para extrair arquivos."))

    _run(cmd, on_progress=on_progress, cancel=cancel, stdin_text=stdin_text)


_ARCHIVE_SUFFIXES = (
    ".tar.gz",
    ".tar.bz2",
    ".tar.xz",
    ".tgz",
    ".tbz2",
    ".tbz",
    ".txz",
    ".rar",
    ".zip",
    ".7z",
    ".tar",
    ".gz",
    ".bz2",
    ".xz",
)
_PART_RE = re.compile(r"\.part\d+$", re.IGNORECASE)


_VOLUME_RE = re.compile(r"\.(r\d{2}|\d{3})$", re.IGNORECASE)


def looks_like_archive(path: str | os.PathLike[str]) -> bool:
    """``True`` para nomes de arquivo compactado (ou um RAR pela assinatura).

    Usado pelo modo navegador (F16-12) para decidir se o duplo clique abre o
    item no Arkivo ou no aplicativo padrão.
    """
    target = Path(path)
    lowered = target.name.lower()
    if lowered.endswith(_ARCHIVE_SUFFIXES) or _VOLUME_RE.search(lowered):
        return True
    try:
        return target.is_file() and is_rar(target)
    except OSError:
        return False


def list_directory(folder: str | os.PathLike[str], *, show_hidden: bool = False) -> list[Entry]:
    """Conteúdo de uma pasta do disco, no mesmo formato dos itens de arquivo.

    Modo navegador (F16-12): sem arquivo aberto, a lista mostra a pasta atual,
    como no WinRAR. Itens ocultos (``.nome``) ficam de fora por padrão; itens
    que não dá para ler (link quebrado, sem permissão) são ignorados.
    """
    path = Path(folder).expanduser()
    try:
        scanner = os.scandir(path)
    except OSError as exc:
        raise ArchiveError(
            _("Não foi possível abrir a pasta {name}: {error}").format(
                name=path, error=exc.strerror or exc
            )
        ) from exc
    entries: list[Entry] = []
    with scanner:
        for item in scanner:
            if not show_hidden and item.name.startswith("."):
                continue
            try:
                info = item.stat()
                is_dir = item.is_dir()
            except OSError:
                continue
            entries.append(
                Entry(
                    name=item.name,
                    size=0 if is_dir else info.st_size,
                    is_dir=is_dir,
                    mtime=datetime.fromtimestamp(info.st_mtime).strftime("%Y-%m-%d %H:%M"),
                )
            )
    return entries


def default_extract_dir(archive: str | os.PathLike[str]) -> Path:
    """Pasta padrão de extração: ao lado do arquivo, com o nome dele.

    ``backup.rar`` → ``backup/``; ``fotos.tar.gz`` → ``fotos/``;
    ``filme.part1.rar`` → ``filme/``. Sem extensão conhecida, acrescenta
    ``_extraido`` para não colidir com o próprio arquivo.
    """
    path = Path(archive).expanduser().absolute()
    name = path.name
    lowered = name.lower()
    for suffix in _ARCHIVE_SUFFIXES:
        if lowered.endswith(suffix) and len(name) > len(suffix):
            stem = _PART_RE.sub("", name[: -len(suffix)])
            return path.with_name(stem)
    return path.with_name(f"{name}_extraido")


def with_implied_dirs(entries: Sequence[Entry]) -> list[Entry]:
    """Acrescenta as pastas que só existem no caminho dos itens.

    Muitos ZIPs (e tars) guardam ``pasta/a.txt`` sem uma entrada ``pasta``;
    sem isto a pasta não aparecia na janela. Os binários aceitam o nome dessas
    pastas para extrair, testar e excluir, como se a entrada existisse.
    """
    known = {e.name.rstrip("/") for e in entries}
    implied: dict[str, None] = {}
    for entry in entries:
        parts = entry.name.rstrip("/").split("/")[:-1]
        for depth in range(1, len(parts) + 1):
            folder = "/".join(parts[:depth])
            if folder and folder not in known:
                implied[folder] = None
    if not implied:
        return list(entries)
    return [*entries, *(Entry(name=name, size=0, is_dir=True) for name in implied)]


def _without_trailing_slash(members: Sequence[str]) -> list[str]:
    """Nomes internos sem a barra final de pasta (rar/unrar a interpretam mal)."""
    names = [m.rstrip("/\\") for m in members]
    return [name for name in names if name]


def _selected_entries(entries: Iterable[Entry], members: Sequence[str] | None) -> list[Entry]:
    """Entradas que uma extração de ``members`` (ou de tudo) vai gravar."""
    if not members:
        return list(entries)
    wanted = [m.replace("\\", "/").rstrip("/") for m in members]
    return [e for e in entries if any(e.name == w or e.name.startswith(w + "/") for w in wanted)]


def find_conflicts(
    entries: Iterable[Entry],
    destination: str | os.PathLike[str],
    members: Sequence[str] | None = None,
) -> list[str]:
    """Nomes internos de arquivos que já existem em ``destination``.

    Usa a listagem já carregada (sem chamar binários), para a interface poder
    perguntar antes de extrair. Pastas não contam como conflito.
    """
    dest = Path(destination).expanduser()
    if not dest.is_dir():
        return []
    conflicts: list[str] = []
    for entry in _selected_entries(entries, members):
        if entry.is_dir or not is_safe_entry_name(entry.name):
            continue
        target = dest / entry.name.replace("\\", "/")
        if target.exists() or target.is_symlink():
            conflicts.append(entry.name)
    return conflicts


def _free_name(path: Path) -> Path:
    """``a.txt`` → ``a(1).txt``, ``a(2).txt``… (mesmo padrão do ``unrar -or``)."""
    suffix = "".join(path.suffixes[-1:])
    stem = path.name[: len(path.name) - len(suffix)] if suffix else path.name
    for index in range(1, 10_000):
        candidate = path.with_name(f"{stem}({index}){suffix}")
        if not candidate.exists() and not candidate.is_symlink():
            return candidate
    raise ArchiveError(_("Não foi possível achar um nome livre para {name}").format(name=path.name))


def create_archive(
    archive: str | os.PathLike[str],
    sources: Iterable[str | os.PathLike[str]],
    *,
    fmt: str = "rar",
    level: int = 3,
    password: str | None = None,
    volume_size: int | None = None,
    solid: bool = False,
    recovery_percent: int = 0,
    encrypt_names: bool = False,
    test_after: bool = False,
    delete_sources: bool = False,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """Cria um arquivo RAR (via ``rar``) ou ZIP/7z/tar (via ``7z``/tarfile).

    Parâmetros como os da aba "Geral" do WinRAR (F16-7):

    - ``volume_size``: dividir em volumes deste tamanho, em bytes (RAR, ZIP, 7z);
    - ``solid``: arquivo sólido (só RAR; o 7z já é sólido por padrão);
    - ``recovery_percent``: registro de recuperação, em % (só RAR);
    - ``encrypt_names``: criptografar também os nomes (RAR e 7z; exige senha);
    - ``test_after``: testar o arquivo criado;
    - ``delete_sources``: apagar as origens depois de criar. O arquivo é sempre
      testado antes, e nada é apagado se o teste falhar.

    No RAR sem volumes, cada origem é adicionada em uma chamada própria, com
    ``cwd`` na pasta dela. Isso evita o comportamento de máscara recursiva do
    ``rar -r`` (que, ao receber ``a.txt``, varreria subpastas atrás de outros
    ``a.txt``). Com volumes (que não podem ser atualizados depois) e nos
    formatos do 7z (onde cada chamada vira um bloco e o arquivo deixaria de
    ser sólido), tudo vai numa chamada só.
    """
    target = Path(archive).expanduser().resolve()
    items = [Path(s).expanduser().resolve() for s in sources]
    if not items:
        raise ArchiveError(_("Nenhum item informado para compactar."))
    fmt = fmt.lower()
    _check_create_options(
        fmt,
        password=password,
        volume_size=volume_size,
        solid=solid,
        recovery_percent=recovery_percent,
        encrypt_names=encrypt_names,
    )
    for item in items:
        if not item.exists():
            raise ArchiveError(_("Item não encontrado: {item}").format(item=item))
    if delete_sources:
        for item in items:
            if item.is_dir() and target.is_relative_to(item):
                raise ArchiveError(
                    _(
                        "O arquivo seria criado dentro de {name}, que vai ser apagada. "
                        "Escolha outro destino."
                    ).format(name=item.name)
                )

    tar_compression = _TAR_FORMATS.get(fmt)
    if tar_compression:
        _create_tar(target, items, tar_compression, level, on_progress, cancel)
    else:
        binary, switches, stdin_text = _create_command(
            fmt,
            level=level,
            password=password,
            volume_size=volume_size,
            solid=solid,
            recovery_percent=recovery_percent,
            encrypt_names=encrypt_names,
        )
        # Volumes não podem ser atualizados depois; e no 7z cada chamada vira
        # um bloco à parte (um 7z de vários itens não ficava sólido).
        if volume_size or fmt != "rar":
            _create_in_one_call(binary, switches, target, items, on_progress, cancel, stdin_text)
        else:
            for item in items:
                cmd = [binary, *switches]
                if item.is_dir() and fmt == "rar":
                    cmd.append("-r")
                cmd += ["--", str(target), item.name]
                _run(
                    cmd,
                    on_progress=on_progress,
                    cancel=cancel,
                    cwd=str(item.parent),
                    stdin_text=stdin_text,
                )

    if test_after or delete_sources:
        test_archive(_first_volume(target, fmt, volume_size), password=password, cancel=cancel)
    if delete_sources:
        for item in items:
            if item.is_dir() and not item.is_symlink():
                shutil.rmtree(item)
            else:
                item.unlink()


def _check_create_options(
    fmt: str,
    *,
    password: str | None,
    volume_size: int | None,
    solid: bool,
    recovery_percent: int,
    encrypt_names: bool,
) -> None:
    """Recusa combinações que o formato não suporta (melhor do que ignorar)."""
    is_tar = fmt in _TAR_FORMATS
    if is_tar and password:
        raise ArchiveError(_("O formato tar não suporta senha. Use 7z, ZIP ou RAR."))
    if volume_size is not None:
        if is_tar:
            raise ArchiveError(_("O formato tar não pode ser dividido em volumes."))
        if volume_size < 1:
            raise ArchiveError(_("O tamanho do volume precisa ser maior que zero."))
    if solid and fmt != "rar":
        raise ArchiveError(_("Arquivo sólido só se aplica a RAR (o 7z já é sólido)."))
    if recovery_percent:
        if fmt != "rar":
            raise ArchiveError(_("Registro de recuperação só existe em RAR."))
        if not 1 <= recovery_percent <= 100:
            raise ArchiveError(_("O registro de recuperação vai de 1% a 100%."))
    if encrypt_names:
        if fmt not in ("rar", "7z"):
            raise ArchiveError(_("Só RAR e 7z criptografam os nomes dos arquivos."))
        if not password:
            raise ArchiveError(_("Criptografar os nomes exige uma senha."))


def _create_command(
    fmt: str,
    *,
    level: int,
    password: str | None,
    volume_size: int | None,
    solid: bool,
    recovery_percent: int,
    encrypt_names: bool,
) -> tuple[str, list[str], str | None]:
    """Binário, switches de ``rar a`` / ``7z a`` (sem destino nem origens) e
    o que mandar na entrada padrão (a senha, que não vai na linha de comando)."""
    tools = detect_tools()
    if fmt == "rar":
        if not tools.rar:
            raise ArchiveError(_("O binário 'rar' não está instalado (necessário para criar RAR)."))
        switches = ["a", f"-m{level}", NO_FILE_LISTS]
        # -hp também criptografa os nomes (a listagem passa a pedir senha).
        secret, stdin_text = _write_password(password, "-hp" if encrypt_names else "-p")
        switches += secret
        if solid:
            switches.append("-s")
        if recovery_percent:
            switches.append(f"-rr{recovery_percent}%")
        if volume_size:
            switches.append(f"-v{volume_size}b")
        return tools.rar, switches, stdin_text

    if not tools.sevenzip:
        raise ArchiveError(_("O binário '7z' não está instalado."))
    switches = ["a", "-y", f"-mx{level}"]
    secret, stdin_text = _sevenzip_write_password(password)
    switches += secret
    if password and encrypt_names:
        switches.append("-mhe=on")
    if volume_size:
        switches.append(f"-v{volume_size}b")
    return tools.sevenzip, switches, stdin_text


def _create_in_one_call(
    binary: str,
    switches: list[str],
    target: Path,
    items: list[Path],
    on_progress: ProgressCallback | None,
    cancel: threading.Event | None,
    stdin_text: str | None = None,
) -> None:
    """Uma chamada só, com os itens pelo nome (sem os caminhos de cima).

    Itens da mesma pasta são passados a partir dela. De pastas diferentes,
    entram por links simbólicos numa pasta temporária (rar e 7z seguem links
    ao compactar). Sem ``-r``: o rar já inclui pastas inteiras e assim não
    procura ``a.txt`` dentro das subpastas.
    """
    names = [item.name for item in items]
    if len(set(names)) != len(names):
        raise ArchiveError(
            _(
                "Há itens com o mesmo nome em pastas diferentes; renomeie um deles ou crie "
                "o arquivo em duas etapas."
            )
        )
    parents = {item.parent for item in items}
    if len(parents) == 1:
        cmd = [binary, *switches, "--", str(target), *names]
        _run(
            cmd,
            on_progress=on_progress,
            cancel=cancel,
            cwd=str(parents.pop()),
            stdin_text=stdin_text,
        )
        return
    with tempfile.TemporaryDirectory(prefix="arkivo-stage-") as stage:
        for item in items:
            (Path(stage) / item.name).symlink_to(item, target_is_directory=item.is_dir())
        cmd = [binary, *switches, "--", str(target), *names]
        _run(cmd, on_progress=on_progress, cancel=cancel, cwd=stage, stdin_text=stdin_text)


def _first_volume(target: Path, fmt: str, volume_size: int | None) -> Path:
    """Caminho por onde abrir/testar o arquivo recém-criado."""
    if not volume_size:
        return target
    if fmt == "rar":
        stem = target.name[:-4] if target.name.lower().endswith(".rar") else target.name
        parts = sorted(target.parent.glob(glob.escape(stem) + ".part*.rar"))
        if parts:
            return parts[0]
        return target  # coube num volume só
    first = target.with_name(target.name + ".001")
    return first if first.exists() else target


def test_archive(
    archive: str | os.PathLike[str],
    *,
    password: str | None = None,
    members: Sequence[str] | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """Testa a integridade (``unrar t`` / ``7z t``; tar é lido por inteiro).

    ``members`` limita o teste a alguns itens (usado para conferir a senha).
    """
    src = Path(archive).expanduser()
    if not src.is_file():
        raise ArchiveError(_("Arquivo não encontrado: {path}").format(path=src))
    if _tar_compression(src):
        try:
            with _open_tar(src) as tar:
                for member in tar:
                    if cancel is not None and cancel.is_set():
                        raise CancelledError()
                    if member.isfile():
                        handle = tar.extractfile(member)
                        if handle is not None:
                            while handle.read(1 << 20):
                                pass
        except (tarfile.TarError, OSError, EOFError) as exc:
            raise ArchiveError(_("Arquivo corrompido: {error}").format(error=exc)) from exc
        return
    tools = detect_tools()
    secret, stdin_text = _read_password(password)
    names = _without_trailing_slash(members or [])
    if tools.unrar and (is_rar(src) or not tools.sevenzip):
        cmd = [tools.unrar, "t", NO_FILE_LISTS, *secret, "--", str(src.absolute()), *names]
    elif tools.sevenzip:
        cmd = [tools.sevenzip, "t", "-y", *secret, "--", str(src.absolute()), *names]
    else:
        raise ArchiveError(_("Instale 'unrar' ou '7z' para testar arquivos."))
    # Pasta vazia: o unrar não confunde um nome com uma pasta existente.
    with tempfile.TemporaryDirectory(prefix="arkivo-test-") as empty_cwd:
        _run(cmd, on_progress=on_progress, cancel=cancel, cwd=empty_cwd, stdin_text=stdin_text)


def needs_password(entries: Iterable[Entry], members: Sequence[str] | None = None) -> bool:
    """Algum item (dos ``members``, ou de todo o arquivo) está criptografado?"""
    return any(e.encrypted for e in _selected_entries(entries, members))


def check_password(
    archive: str | os.PathLike[str], password: str, entries: Iterable[Entry]
) -> None:
    """Confere a senha testando o menor item criptografado.

    Quando só o conteúdo é criptografado, a listagem funciona com qualquer
    senha; testar um item é o jeito de dizer na hora que ela está errada.
    Levanta :class:`PasswordError` se estiver.
    """
    encrypted = [e for e in entries if e.encrypted and not e.is_dir]
    if not encrypted:
        return
    smallest = min(encrypted, key=lambda e: e.packed_size or e.size)
    try:
        test_archive(archive, password=password, members=[smallest.name])
    except PasswordError:
        raise
    except ArchiveError as exc:
        # O 7z às vezes só diz "Data Error" com a senha errada num item cifrado.
        raise PasswordError(str(exc)) from exc


# --- tar comprimido (tar.gz/tar.bz2/tar.xz) -----------------------------------
#
# O 7z só enxerga a camada gzip/bzip2/xz desses arquivos: lista um único
# "x.tar" e não cria tar e compressão num passo só (E_INVALIDARG). O módulo
# tarfile da biblioteca padrão faz as três operações sem depender de binário.

_TAR_FORMATS = {"tar.gz": "gz", "tar.bz2": "bz2", "tar.xz": "xz"}
_TAR_SUFFIXES = (
    (".tar.gz", "gz"),
    (".tgz", "gz"),
    (".tar.bz2", "bz2"),
    (".tbz2", "bz2"),
    (".tbz", "bz2"),
    (".tar.xz", "xz"),
    (".txz", "xz"),
)
# Nível da interface (0–5) → nível do compressor (1–9).
_TAR_LEVELS = {0: 1, 1: 1, 2: 3, 3: 6, 4: 7, 5: 9}


def _tar_compression(path: Path) -> str | None:
    name = path.name.lower()
    for suffix, compression in _TAR_SUFFIXES:
        if name.endswith(suffix):
            return compression
    return None


def _open_tar(path: Path) -> tarfile.TarFile:
    try:
        return tarfile.open(path, "r:*")
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise ArchiveError(
            _("Não foi possível abrir o arquivo: {error}").format(error=exc)
        ) from exc


def _tar_name(member: tarfile.TarInfo) -> str:
    return member.name.removeprefix("./").rstrip("/")


def _list_tar(path: Path) -> list[Entry]:
    compression = _tar_compression(path)
    with _open_tar(path) as tar:
        try:
            members = tar.getmembers()
        except (tarfile.TarError, OSError, EOFError) as exc:
            raise ArchiveError(_("Arquivo tar corrompido: {error}").format(error=exc)) from exc
    entries: list[Entry] = []
    for member in members:
        name = _tar_name(member)
        if not name:
            continue
        entries.append(
            Entry(
                name=name,
                size=member.size if member.isfile() else 0,
                is_dir=member.isdir(),
                mtime=datetime.fromtimestamp(member.mtime).strftime("%Y-%m-%d %H:%M"),
                method=compression,
            )
        )
    return entries


def _extract_tar(
    src: Path,
    dest: Path,
    *,
    members: Sequence[str] | None,
    on_progress: ProgressCallback | None,
    cancel: threading.Event | None,
    overwrite: str = "overwrite",
) -> None:
    with _open_tar(src) as tar:
        try:
            selected = [m for m in tar.getmembers() if _tar_name(m)]
            if members:
                wanted = {name.removeprefix("./").rstrip("/") for name in members}
                selected = [
                    m
                    for m in selected
                    if _tar_name(m) in wanted
                    or any(_tar_name(m).startswith(w + "/") for w in wanted)
                ]
            total = len(selected) or 1
            for index, member in enumerate(selected, start=1):
                if cancel is not None and cancel.is_set():
                    raise CancelledError()
                # O filtro "data" recusa caminhos absolutos, "..", links para
                # fora do destino e arquivos de dispositivo (PEP 706).
                target = dest / _tar_name(member)
                if not member.isdir() and (target.exists() or target.is_symlink()):
                    if overwrite == "skip":
                        continue
                    if overwrite == "rename":
                        free = _free_name(target)
                        member = member.replace(name=str(free.relative_to(dest)), deep=False)
                tar.extract(member, dest, filter="data")
                if on_progress is not None:
                    on_progress(index / total, member.name)
        except tarfile.FilterError as exc:
            raise UnsafeEntryError(str(exc)) from exc
        except (tarfile.TarError, OSError, EOFError) as exc:
            raise ArchiveError(_("Falha ao extrair: {error}").format(error=exc)) from exc


def _create_tar(
    target: Path,
    items: list[Path],
    compression: str,
    level: int,
    on_progress: ProgressCallback | None,
    cancel: threading.Event | None,
) -> None:
    for item in items:
        if not item.exists():
            raise ArchiveError(_("Item não encontrado: {item}").format(item=item))

    total = sum(
        1 + (sum(1 for _entry in item.rglob("*")) if item.is_dir() else 0) for item in items
    )
    done = 0

    def track(info: tarfile.TarInfo) -> tarfile.TarInfo:
        nonlocal done
        if cancel is not None and cancel.is_set():
            raise CancelledError()
        done += 1
        if on_progress is not None:
            on_progress(min(done / (total or 1), 1.0), info.name)
        return info

    strength = _TAR_LEVELS.get(level, 6)
    options = {"preset": strength} if compression == "xz" else {"compresslevel": strength}
    # Escreve num arquivo temporário ao lado do destino: cancelar ou falhar
    # não deixa um .tar.gz pela metade nem destrói um arquivo existente.
    partial = target.with_name(f".{target.name}.part")
    try:
        with tarfile.open(partial, f"w:{compression}", **options) as tar:  # type: ignore[call-overload]
            for item in items:
                tar.add(item, arcname=item.name, filter=track)
        os.replace(partial, target)
    except (tarfile.TarError, OSError) as exc:
        raise ArchiveError(_("Falha ao criar o arquivo: {error}").format(error=exc)) from exc
    finally:
        partial.unlink(missing_ok=True)


# Depois do SIGTERM, quanto esperar antes do SIGKILL (F11-8).
CANCEL_GRACE = 2.0
_POLL = 0.1


def _run(
    cmd: list[str],
    *,
    on_progress: ProgressCallback | None,
    cancel: threading.Event | None,
    cwd: str | None = None,
    stdin_text: str | None = None,
) -> None:
    """Executa um binário externo acompanhando a saída.

    Sempre numa sessão nova, sem terminal: assim nenhum binário pergunta nada
    no terminal de onde o Arkivo foi aberto (e trava esperando). A senha, se
    houver, vai por ``stdin_text`` (veja :func:`_read_password`).

    A saída é lida numa thread à parte, e o pedido de cancelamento é
    verificado a cada décimo de segundo, mesmo que o binário fique calado
    (o ``7z x`` passa longos trechos sem quebrar linha). Cancelar encerra o
    grupo de processos e só retorna depois que ele saiu de fato.
    """
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        bufsize=1,
        cwd=cwd,
        start_new_session=True,
    )
    lines: queue.Queue[str | None] = queue.Queue()

    def reader() -> None:
        assert proc.stdout is not None
        try:
            for line in proc.stdout:
                lines.put(line)
        finally:
            lines.put(None)

    reader_thread = threading.Thread(target=reader, daemon=True)
    reader_thread.start()
    try:
        if stdin_text is not None and proc.stdin is not None:
            try:
                proc.stdin.write(stdin_text)
                proc.stdin.close()
            except BrokenPipeError:
                pass  # terminou sem ler (ex.: arquivo sem senha)
        buffers: list[str] = []
        while True:
            if cancel is not None and cancel.is_set():
                _stop(proc)
                raise CancelledError()
            try:
                line = lines.get(timeout=_POLL)
            except queue.Empty:
                continue
            if line is None:
                break
            buffers.append(line.rstrip())
            if on_progress is not None:
                on_progress(_percent(line), line.strip())
        code = proc.wait()
    finally:
        if proc.poll() is None:  # exceção inesperada: não deixar órfão
            _stop(proc)
        reader_thread.join(timeout=1)
        if proc.stdout is not None:
            proc.stdout.close()

    if cancel is not None and cancel.is_set():
        raise CancelledError()
    if code != 0:
        tail = "\n".join(buffers[-8:]).strip()
        raise _failure(
            "\n".join(buffers), tail or _("Comando falhou (código {code}).").format(code=code)
        )


def _stop(proc: subprocess.Popen[str]) -> None:
    """SIGTERM no grupo, carência de :data:`CANCEL_GRACE` s, depois SIGKILL.

    O binário roda em sessão própria (``start_new_session``), então o grupo
    tem o mesmo número do processo e inclui filhos que ele tenha criado.
    """
    for sig, wait in ((signal.SIGTERM, CANCEL_GRACE), (signal.SIGKILL, None)):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            break
        try:
            proc.wait(timeout=wait)
            break
        except subprocess.TimeoutExpired:
            continue


def _percent(line: str) -> float | None:
    match = _PERCENT_RE.search(line)
    if not match:
        return None
    value = int(match.group(1))
    if 0 <= value <= 100:
        return value / 100
    return None


_METHOD_RE = re.compile(r"-m(\d)")


def _to_int(value: str | None) -> int | None:
    if value is None or not value.strip():
        return None
    try:
        return int(value.strip())
    except ValueError:
        return None


def _normalize_time(value: str | None) -> str | None:
    """Reduz '2026-10-30 00:04:48,911' a '2026-10-30 00:04'."""
    if not value:
        return None
    text = value.split(",")[0].split(".")[0].strip()
    return text[:16] or None


def _normalize_crc(value: str | None) -> str | None:
    text = (value or "").strip().upper()
    return text or None


def _normalize_method(value: str | None) -> str | None:
    text = (value or "").strip()
    if not text:
        return None
    match = _METHOD_RE.search(text)
    if match:
        return f"-m{match.group(1)}"
    return text


def _merge_split_entries(entries: list[Entry]) -> list[Entry]:
    """Junta as partes de um item que atravessa volumes (``unrar lt -v``).

    Cada volume repete o item com o pedaço que contém: soma o tamanho
    compactado e fica com o CRC32 que aparecer (só a última parte o traz).
    """
    merged: dict[str, Entry] = {}
    for entry in entries:
        first = merged.get(entry.name)
        if first is None:
            merged[entry.name] = entry
            continue
        packed = (
            None
            if first.packed_size is None and entry.packed_size is None
            else (first.packed_size or 0) + (entry.packed_size or 0)
        )
        merged[entry.name] = replace(first, packed_size=packed, crc=first.crc or entry.crc)
    return list(merged.values())


def _parse_lt(output: str) -> list[Entry]:
    """Interpreta a saída de ``unrar lt`` (blocos chave: valor)."""
    entries: list[Entry] = []
    current: dict[str, str] = {}

    for line in [*output.splitlines(), ""]:
        if not line.strip():
            name = current.get("Name")
            if name:
                entries.append(
                    Entry(
                        name=name,
                        size=_to_int(current.get("Size")) or 0,
                        is_dir=current.get("Type", "").strip().lower() == "directory",
                        packed_size=_to_int(current.get("Packed size")),
                        mtime=_normalize_time(current.get("mtime")),
                        crc=_normalize_crc(current.get("CRC32")),
                        method=_normalize_method(current.get("Compression")),
                        encrypted="encrypted" in current.get("Flags", "").lower(),
                    )
                )
            current = {}
            continue
        key, sep, value = line.partition(":")
        if sep:
            current[key.strip()] = value.strip()

    if not entries:
        entries = _parse_lt_legacy(output)
    return entries


def _parse_lt_legacy(output: str) -> list[Entry]:
    """Formato antigo de colunas fixas, usado por versões anteriores do unrar."""
    entries: list[Entry] = []
    for line in output.splitlines():
        match = _LT_ROW_RE.match(line)
        if not match:
            continue
        attr = match.group("attr")
        entries.append(
            Entry(
                name=match.group("name"),
                size=int(match.group("size")),
                is_dir=attr[1:2].upper() == "D",
            )
        )
    return entries


def is_rar(path: Path) -> bool:
    """Detecta a assinatura RAR4/RAR5 em vez de confiar na extensão."""
    try:
        with path.open("rb") as handle:
            head = handle.read(8)
    except OSError:
        return False
    return head.startswith(b"Rar!\x1a\x07\x00") or head.startswith(b"Rar!\x1a\x07\x01\x00")


def _list_with_7z(binary: str, path: Path, password: str | None) -> list[Entry]:
    secret, stdin_text = _read_password(password)
    cmd = [binary, "l", "-ba", "-slt", *secret, "--", str(path)]
    proc = _capture(cmd, stdin_text)
    if proc.returncode != 0:
        raise _failure(
            proc.stdout + proc.stderr, _last_error(proc) or _("Não foi possível abrir o arquivo.")
        )

    entries: list[Entry] = []
    current: dict[str, str] = {}
    for line in [*proc.stdout.splitlines(), ""]:
        if not line.strip():
            item_path = current.get("Path")
            if item_path and item_path != str(path):
                entries.append(
                    Entry(
                        name=item_path,
                        size=_to_int(current.get("Size")) or 0,
                        # ZIP informa "Folder = +"; .7z só "Attributes = D ...".
                        is_dir=current.get("Folder") == "+"
                        or current.get("Attributes", "").startswith("D"),
                        packed_size=_to_int(current.get("Packed Size")),
                        mtime=_normalize_time(current.get("Modified")),
                        crc=_normalize_crc(current.get("CRC")),
                        method=current.get("Method") or None,
                        encrypted=current.get("Encrypted") == "+",
                    )
                )
            current = {}
            continue
        if " = " in line:
            key, _sep, value = line.partition(" = ")
            current[key.strip()] = value.strip()
    return entries


def _last_error(proc: subprocess.CompletedProcess[str]) -> str:
    text = (proc.stdout or "") + (proc.stderr or "")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""


@dataclass(frozen=True)
class ArchiveInfo:
    """Informações do arquivo compactado inteiro (``Alt+I`` do WinRAR).

    ``None`` = não se aplica ao formato ou não foi possível saber.
    """

    path: Path
    format: str
    volumes: list[Path]
    files: int
    folders: int
    size: int  # soma dos tamanhos originais
    packed: int  # tamanho em disco, somando os volumes
    method: str | None = None
    solid: bool | None = None
    recovery: bool | None = None
    locked: bool | None = None
    encrypted_names: bool | None = None
    encrypted_items: bool = False

    @property
    def ratio(self) -> float | None:
        """Tamanho compactado / original (como a "Taxa" do WinRAR)."""
        return self.packed / self.size if self.size else None


_SEVENZIP_TYPES = {"zip": "ZIP", "rar": "RAR 4", "rar5": "RAR 5", "gzip": "gzip", "bzip2": "bzip2"}


def archive_info(
    archive: str | os.PathLike[str],
    entries: Sequence[Entry],
    *,
    password: str | None = None,
) -> ArchiveInfo:
    """Reúne as informações de ``archive``; ``entries`` é a listagem já feita.

    O cabeçalho vem da linha ``Details:`` do ``unrar`` (RAR) ou do bloco do
    arquivo no ``7z l -slt``; contagens e tamanhos, da listagem.
    """
    path = Path(archive).expanduser()
    if not path.is_file():
        raise ArchiveError(_("Arquivo não encontrado: {path}").format(path=path))
    all_entries = with_implied_dirs(entries)
    volumes = _volumes_of(path)
    fields: dict[str, object] = {
        "path": path,
        "format": "",
        "volumes": volumes,
        "files": sum(1 for e in all_entries if not e.is_dir),
        "folders": sum(1 for e in all_entries if e.is_dir),
        "size": sum(e.size for e in all_entries if not e.is_dir),
        "packed": sum(v.stat().st_size for v in volumes),
        "encrypted_items": any(e.encrypted for e in entries),
    }
    tools = detect_tools()
    compression = _tar_compression(path)
    if compression:
        fields["format"] = f"tar ({compression})"
    elif is_rar(path) and tools.unrar:
        fields.update(_rar_details(tools.unrar, path, password))
    elif tools.sevenzip:
        fields.update(_sevenzip_details(tools.sevenzip, path, password))
    else:
        fields["format"] = path.suffix.lstrip(".").upper() or "?"
    return ArchiveInfo(**fields)  # type: ignore[arg-type]


def _volumes_of(path: Path) -> list[Path]:
    """Todos os volumes de ``nome.partN.rar`` ou ``nome.7z.001``; senão, só ele."""
    stem, suffix = path.stem, path.suffix
    if suffix.lower() == ".rar" and _PART_RE.search(stem):
        base = _PART_RE.sub("", stem)
        parts = sorted(path.parent.glob(glob.escape(base) + ".part*.rar"))
        return [p for p in parts if _PART_RE.search(p.stem)] or [path]
    if re.fullmatch(r"\.\d{3}", suffix):
        parts = sorted(path.parent.glob(glob.escape(stem) + ".[0-9][0-9][0-9]"))
        return parts or [path]
    return [path]


def _rar_details(unrar: str, path: Path, password: str | None) -> dict[str, object]:
    """``Details: RAR 5, solid, recovery record, lock, encrypted headers``.

    Com nomes criptografados e sem a senha, só ``encrypted headers`` aparece
    (os demais atributos ficam ocultos); com ela, a linha vem completa.
    """
    secret, stdin_text = _read_password(password)
    result = _capture([unrar, "l", *secret, "-c-", NO_FILE_LISTS, "--", str(path)], stdin_text)
    details = ""
    for line in result.stdout.splitlines():
        if line.strip().lower().startswith("details:"):
            details = line.split(":", 1)[1].strip()
            break
    parts = [part.strip().lower() for part in details.split(",")]
    version = details.split(",", 1)[0].strip() or "RAR"
    return {
        "format": version,
        "solid": "solid" in parts,
        "recovery": "recovery record" in parts,
        "locked": "lock" in parts,
        "encrypted_names": "encrypted headers" in parts,
    }


def _sevenzip_details(sevenzip: str, path: Path, password: str | None) -> dict[str, object]:
    """Bloco do arquivo no ``7z l -slt`` (antes da linha ``----------``)."""
    cmd = [sevenzip, "l", "-slt"]
    result = _capture([*cmd, "-p-", "--", str(path)])
    # Sem senha, só um 7z com nomes criptografados recusa até a listagem.
    names_locked = bool(_PASSWORD_RE.search(result.stdout + result.stderr))
    if names_locked and password:
        secret, stdin_text = _read_password(password)
        result = _capture([*cmd, *secret, "--", str(path)], stdin_text)
    header: dict[str, str] = {}
    started = False
    for line in result.stdout.splitlines():
        if line.strip() == "--":
            started = True
            continue
        if not started:
            continue
        if line.startswith("----------"):
            break
        key, sep, value = line.partition(" = ")
        if sep:
            header[key.strip()] = value.strip()
    kind = header.get("Type", "")
    flags = header.get("Characteristics", "").split()
    details: dict[str, object] = {
        "format": _SEVENZIP_TYPES.get(kind.lower(), kind or path.suffix.lstrip(".").upper()),
        "method": header.get("Method") or None,
    }
    if "Solid" in header:
        details["solid"] = header["Solid"] == "+"
    elif kind.lower() == "zip":
        details["solid"] = False  # ZIP nunca é sólido
    if kind.lower().startswith("rar"):
        details["solid"] = "Solid" in flags or header.get("Solid") == "+"
        details["recovery"] = "Recovery" in flags
        details["locked"] = "Lock" in flags
    if kind.lower() == "7z" or names_locked:
        details["encrypted_names"] = names_locked
    if not kind and names_locked:
        details["format"] = "7z"
    return details


def format_size(size: int) -> str:
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


# =============================================================================
# Fase 5 — Manutenção de arquivos (apenas RAR via binário `rar`)
# =============================================================================


def repair_archive(
    archive: str | os.PathLike[str],
    *,
    recovery_volumes: list[str] | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> Path | None:
    """Repara um RAR danificado; devolve o arquivo reparado.

    Sem ``recovery_volumes``: ``rar r`` grava ``rebuilt.<nome>`` (RAR 5) ou
    ``fixed.<nome>`` (RAR 4) **na pasta de trabalho** — por isso roda na pasta
    do arquivo, e não onde o Arkivo foi aberto. O original não muda.

    Com volumes de recuperação (``.rev``): ``rar rc`` reconstrói os volumes
    que faltam ou estão danificados, no lugar; o ``rar`` procura os ``.rev``
    ao lado do arquivo, então eles precisam estar na mesma pasta. Devolve
    ``None`` (não há arquivo novo). Antes, os ``.rev`` iam como se fossem o
    arquivo a reparar, e nada era reparado.
    """
    src = Path(archive).expanduser().resolve()
    if not src.is_file():
        raise ArchiveError(_("Arquivo não encontrado: {path}").format(path=src))

    tools = detect_tools()
    if not tools.rar:
        raise ArchiveError(_("O binário 'rar' não está instalado (necessário para reparar)."))

    if recovery_volumes:
        outside = [
            Path(rev).name
            for rev in recovery_volumes
            if Path(rev).expanduser().resolve().parent != src.parent
        ]
        if outside:
            raise ArchiveError(
                _(
                    "Os volumes de recuperação precisam estar na mesma pasta do arquivo: {names}"
                ).format(names=", ".join(outside))
            )
        _run(
            [tools.rar, "rc", "-y", "--", str(src)],
            on_progress=on_progress,
            cancel=cancel,
            cwd=str(src.parent),
        )
        return None

    candidates = [src.with_name(f"{prefix}.{src.name}") for prefix in ("rebuilt", "fixed")]
    before = {path: path.stat().st_mtime_ns for path in candidates if path.exists()}
    _run(
        [tools.rar, "r", "-o+", "-y", "--", str(src)],
        on_progress=on_progress,
        cancel=cancel,
        cwd=str(src.parent),
    )
    for path in candidates:
        if path.exists() and before.get(path) != path.stat().st_mtime_ns:
            return path
    return None


def get_comment(archive: str | os.PathLike[str]) -> str:
    """Lê o comentário de um arquivo RAR (``""`` quando não há).

    Com o ``rar``, usa ``rar cw``, que exporta o comentário exatamente como foi
    gravado. Só com o ``unrar``, extrai o bloco "Archive comment:" da saída de
    ``unrar lt``.
    """
    src = Path(archive).expanduser()
    if not src.is_file():
        raise ArchiveError(_("Arquivo não encontrado: {path}").format(path=src))

    tools = detect_tools()
    if tools.rar:
        with tempfile.TemporaryDirectory(prefix="arkivo-comment-") as tmp:
            out = Path(tmp) / "comentario.txt"
            cmd = [tools.rar, "cw", "-idq", "-y", NO_FILE_LISTS, "--", str(src), str(out)]
            proc = _capture(cmd)
            if proc.returncode != 0:
                raise ArchiveError(_last_error(proc) or _("Não foi possível ler o comentário."))
            # Sem comentário, o rar não cria o arquivo de saída.
            if not out.is_file():
                return ""
            return out.read_text(encoding="utf-8", errors="replace")

    if tools.unrar:
        cmd = [tools.unrar, "lt", NO_FILE_LISTS, "-p-", "--", str(src)]
        proc = _capture(cmd)
        if proc.returncode != 0:
            raise ArchiveError(_last_error(proc) or _("Não foi possível ler o comentário."))
        return _parse_comment(proc.stdout)

    if tools.sevenzip:
        cmd = [tools.sevenzip, "l", "-slt", "-p-", "--", str(src)]
        proc = _capture(cmd)
        if proc.returncode != 0:
            raise ArchiveError(_last_error(proc) or _("Não foi possível ler o comentário."))
        return _parse_sevenzip_comment(proc.stdout)

    raise ArchiveError(_("Instale 'rar', 'unrar' ou '7z' para ler comentários."))


def _parse_sevenzip_comment(output: str) -> str:
    """Comentário da saída de ``7z l -slt``: o bloco entre chaves após ``Comment =``.

    Só o cabeçalho do arquivo (antes da linha de traços que abre a lista de
    itens) é considerado.
    """
    header = output.split("\n----------\n", 1)[0]
    lines = header.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("Comment ="):
            value = line[len("Comment =") :].strip()
            if value != "" or index + 1 >= len(lines) or lines[index + 1] != "{":
                return value
            body = lines[index + 2 :]
            for end in range(len(body) - 1, -1, -1):
                if body[end] == "}":
                    return "\n".join(body[:end]).strip("\n")
            return "\n".join(body).strip("\n")
    return ""


def _parse_comment(output: str) -> str:
    """Extrai o comentário da saída de ``unrar lt``/``v``.

    O bloco começa na linha "Archive comment:" e termina antes da última linha
    "Archive: <nome>" (o cabeçalho da listagem), o que preserva linhas em
    branco dentro do comentário.
    """
    lines = output.splitlines()
    try:
        first = lines.index("Archive comment:") + 1
    except ValueError:
        return ""
    last = len(lines)
    for index in range(len(lines) - 1, first - 1, -1):
        if lines[index].startswith("Archive: "):
            last = index
            break
    return "\n".join(lines[first:last]).strip("\n")


def set_comment(
    archive: str | os.PathLike[str],
    comment: str,
    *,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """Define (ou substitui) o comentário do arquivo RAR com ``rar c -z<arquivo>``."""
    src = Path(archive).expanduser()
    if not src.is_file():
        raise ArchiveError(_("Arquivo não encontrado: {path}").format(path=src))

    tools = detect_tools()
    if not tools.rar:
        raise ArchiveError(_("O binário 'rar' não está instalado."))

    # O comentário vai por arquivo: "-z<arquivo>" (sem "@"; "-z@x" procuraria
    # um arquivo chamado "@x").
    with tempfile.TemporaryDirectory(prefix="arkivo-comment-") as tmp:
        comment_file = Path(tmp) / "comentario.txt"
        comment_file.write_text(comment, encoding="utf-8")
        cmd = [tools.rar, "c", "-y", NO_FILE_LISTS, f"-z{comment_file}", "--", str(src)]
        _run(cmd, on_progress=on_progress, cancel=cancel)


def can_add_to(archive: str | os.PathLike[str], tools: Toolset | None = None) -> bool:
    """``True`` quando dá para adicionar itens a ``archive`` com as ferramentas atuais.

    RAR exige o ``rar``; tar comprimido não aceita acréscimo; os demais
    formatos usam o ``7z``.
    """
    path = Path(archive).expanduser()
    tools = tools or detect_tools()
    if _tar_compression(path):
        return False
    if is_rar(path) or path.suffix.lower() == ".rar":
        return bool(tools.rar)
    return bool(tools.sevenzip)


def add_to_archive(
    archive: str | os.PathLike[str],
    sources: Iterable[str | os.PathLike[str]],
    *,
    folder: str = "",
    password: str | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """Adiciona arquivos/pastas a um arquivo existente (como o "Adicionar" do WinRAR).

    ``folder`` é a pasta de destino *dentro* do arquivo (``""`` = raiz). Itens
    com o mesmo nome são substituídos. RAR usa ``rar a -ap<pasta>``; ZIP/7z e
    demais formatos do 7z usam ``7z a``, montando a pasta interna com links
    simbólicos num diretório temporário (o 7z segue links ao compactar).
    """
    target = Path(archive).expanduser().resolve()
    if not target.is_file():
        raise ArchiveError(_("Arquivo não encontrado: {path}").format(path=target))
    if _tar_compression(target):
        raise ArchiveError(
            _("Não é possível adicionar itens a um tar comprimido. Crie um novo arquivo.")
        )

    items = [Path(s).expanduser().resolve() for s in sources]
    if not items:
        raise ArchiveError(_("Nenhum item informado para adicionar."))
    for item in items:
        if not item.exists():
            raise ArchiveError(_("Item não encontrado: {item}").format(item=item))
        if item == target:
            raise ArchiveError(_("Não é possível adicionar um arquivo a ele mesmo."))

    inner = folder.replace("\\", "/").rstrip("/")
    if inner:
        validate_entry_names([inner])

    tools = detect_tools()
    if is_rar(target) or target.suffix.lower() == ".rar":
        if not tools.rar:
            raise ArchiveError(
                _("O binário 'rar' não está instalado (necessário para alterar RAR).")
            )
        secret, stdin_text = _write_password(password)
        for item in items:
            cmd = [tools.rar, "a", "-m3", NO_FILE_LISTS, *secret]
            if inner:
                cmd.append(f"-ap{inner}")
            if item.is_dir():
                cmd.append("-r")
            cmd += ["--", str(target), item.name]
            _run(
                cmd,
                on_progress=on_progress,
                cancel=cancel,
                cwd=str(item.parent),
                stdin_text=stdin_text,
            )
        return

    if not tools.sevenzip:
        raise ArchiveError(_("O binário '7z' não está instalado."))
    secret, stdin_text = _sevenzip_write_password(password)
    switches = [tools.sevenzip, "a", "-y", *secret]

    if not inner:
        for item in items:
            cmd = [*switches, "--", str(target), item.name]
            _run(
                cmd,
                on_progress=on_progress,
                cancel=cancel,
                cwd=str(item.parent),
                stdin_text=stdin_text,
            )
        return

    with tempfile.TemporaryDirectory(prefix="arkivo-add-") as tmp:
        stage = Path(tmp)
        dest = stage / inner
        dest.mkdir(parents=True)
        for item in items:
            link = dest / item.name
            if link.exists() or link.is_symlink():
                raise ArchiveError(_("Item repetido: {name}").format(name=item.name))
            link.symlink_to(item, target_is_directory=item.is_dir())
        top = inner.split("/", 1)[0]
        cmd = [*switches, "--", str(target), top]
        _run(cmd, on_progress=on_progress, cancel=cancel, cwd=str(stage), stdin_text=stdin_text)


# Formatos que o ``7z`` sabe alterar (excluir itens). Os demais que ele lê
# (iso, cab, gz sozinho...) são só leitura.
_SEVENZIP_UPDATABLE = (".zip", ".7z", ".tar")


def can_remove_from(archive: str | os.PathLike[str], tools: Toolset | None = None) -> bool:
    """``True`` quando dá para excluir itens de ``archive`` (``Del`` do WinRAR).

    RAR usa ``rar d``; ZIP, 7z e tar sem compressão usam ``7z d``.
    """
    path = Path(archive).expanduser()
    tools = tools or detect_tools()
    if is_rar(path) or path.suffix.lower() == ".rar":
        return bool(tools.rar)
    if _tar_compression(path):
        return False
    return path.suffix.lower() in _SEVENZIP_UPDATABLE and bool(tools.sevenzip)


def remove_from_archive(
    archive: str | os.PathLike[str],
    members: Sequence[str],
    *,
    password: str | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """Remove itens (pastas com todo o conteúdo) de um arquivo existente.

    RAR usa ``rar d``; ZIP, 7z e tar usam ``7z d -spd``. A senha só é
    necessária com nomes criptografados e vai pela entrada padrão. Ao remover
    o último item, o ``rar`` apaga o próprio arquivo; o ``7z`` deixa-o vazio.
    """
    src = Path(archive).expanduser()
    if not src.is_file():
        raise ArchiveError(_("Arquivo não encontrado: {path}").format(path=src))
    if not members:
        raise ArchiveError(_("Nenhum item especificado para remover."))
    # "rar d arq.rar pasta/" apaga TODOS os itens (e o próprio arquivo, que
    # fica vazio): o nome terminado em "/" é lido como caminho, não como item.
    names = _without_trailing_slash(members)
    if not names:
        raise ArchiveError(_("Nenhum item especificado para remover."))

    tools = detect_tools()
    if is_rar(src) or src.suffix.lower() == ".rar":
        if not tools.rar:
            raise ArchiveError(_("O binário 'rar' não está instalado."))
        _refuse_rar_wildcards(src, names, password)
        secret, stdin_text = _write_password(password)
        cmd = [tools.rar, "d", NO_FILE_LISTS, *(secret or ["-p-"]), "--", str(src), *names]
        _run(cmd, on_progress=on_progress, cancel=cancel, stdin_text=stdin_text)
        return

    if not can_remove_from(src, tools):
        if not tools.sevenzip:
            raise ArchiveError(_("O binário '7z' não está instalado."))
        raise ArchiveError(_("Este formato não permite excluir itens (só ZIP, 7z, tar e RAR)."))
    assert tools.sevenzip is not None  # garantido por can_remove_from
    secret, stdin_text = _read_password(password)
    # -spd: nome literal. Sem ele, excluir "a*b.txt" apaga também "aXb.txt".
    cmd = [tools.sevenzip, "d", "-y", "-spd", *secret, "--", str(src), *names]
    _run(cmd, on_progress=on_progress, cancel=cancel, stdin_text=stdin_text)


def _refuse_rar_wildcards(
    archive: Path,
    names: Sequence[str],
    password: str | None,
    *,
    verb: str = "excluir",
    entries: Sequence[Entry] | None = None,
) -> None:
    """O ``rar`` sempre trata ``*`` e ``?`` como curinga, sem opção para
    desligar: excluir (ou renomear) ``a*b.txt`` alcançaria também
    ``aXb.txt``. Recusa quando um nome assim alcançaria outros itens além dos
    escolhidos."""
    patterns = [name for name in names if "*" in name or "?" in name]
    if not patterns:
        return
    chosen = set(names)

    def is_chosen(name: str) -> bool:
        return name in chosen or any(name.startswith(f"{c}/") for c in chosen)

    if entries is None:
        entries = list_entries(archive, password=password)
    others = [e.name.rstrip("/") for e in entries if not is_chosen(e.name.rstrip("/"))]
    for pattern in patterns:
        hit = next((o for o in others if fnmatch.fnmatchcase(o, pattern)), None)
        if hit is not None:
            message = (
                _(
                    "Não é possível renomear “{pattern}” num RAR sem alcançar também "
                    "“{hit}”: o rar trata * e ? como curinga."
                )
                if verb == "renomear"
                else _(
                    "Não é possível excluir “{pattern}” num RAR sem alcançar também "
                    "“{hit}”: o rar trata * e ? como curinga."
                )
            )
            raise ArchiveError(message.format(pattern=pattern, hit=hit))


def check_new_name(new_name: str) -> str:
    """Valida o novo nome de um item (só o nome, sem pasta); devolve-o limpo."""
    name = new_name.strip()
    if not name or name in (".", ".."):
        raise ArchiveError(_("Informe um nome."))
    if any(ch in name for ch in "/\\\0"):
        raise ArchiveError(_("O nome não pode conter “/” ou “\\”."))
    return name


def rename_in_archive(
    archive: str | os.PathLike[str],
    member: str,
    new_name: str,
    *,
    password: str | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> str:
    """Renomeia um item (``F2`` do WinRAR), na mesma pasta; devolve o novo
    caminho interno. Pastas levam o conteúdo junto.

    RAR usa ``rar rn``; ZIP, 7z e tar usam ``7z rn -spd``. Os binários
    aceitariam sem reclamar um nome que já existe (ficariam dois itens
    iguais), por isso o nome é conferido antes.
    """
    src = Path(archive).expanduser()
    if not src.is_file():
        raise ArchiveError(_("Arquivo não encontrado: {path}").format(path=src))
    old = member.replace("\\", "/").rstrip("/")
    if not old:
        raise ArchiveError(_("Nenhum item especificado para renomear."))
    name = check_new_name(new_name)
    folder, _sep, _base = old.rpartition("/")
    new = f"{folder}/{name}" if folder else name
    if new == old:
        return new

    tools = detect_tools()
    rar = is_rar(src) or src.suffix.lower() == ".rar"
    if not can_remove_from(src, tools):
        if rar and not tools.rar:
            raise ArchiveError(_("O binário 'rar' não está instalado."))
        if not rar and not tools.sevenzip:
            raise ArchiveError(_("O binário '7z' não está instalado."))
        raise ArchiveError(_("Este formato não permite renomear itens (só ZIP, 7z, tar e RAR)."))

    entries = with_implied_dirs(list_entries(src, password=password))
    names = {e.name.rstrip("/") for e in entries}
    if old not in names:
        raise ArchiveError(_("“{name}” não está no arquivo.").format(name=old))
    taken = new in names or any(n.startswith(f"{new}/") for n in names)
    # Só mudar maiúsculas/minúsculas do próprio item não é conflito.
    if taken and new.lower() != old.lower():
        raise ArchiveError(_("Já existe um item chamado “{name}” nesta pasta.").format(name=name))

    if rar:
        assert tools.rar is not None
        if "*" in name or "?" in name:
            raise ArchiveError(
                _("Num RAR, o novo nome não pode ter * ou ? (o rar os trata como curinga).")
            )
        _refuse_rar_wildcards(src, [old], password, verb="renomear", entries=entries)
        secret, stdin_text = _write_password(password)
        cmd = [tools.rar, "rn", NO_FILE_LISTS, *(secret or ["-p-"]), "--", str(src), old, new]
    else:
        assert tools.sevenzip is not None
        secret, stdin_text = _read_password(password)
        cmd = [tools.sevenzip, "rn", "-y", "-spd", *secret, "--", str(src), old, new]
    _run(cmd, on_progress=on_progress, cancel=cancel, stdin_text=stdin_text)
    return new


RECOVERY_PERCENT = 3  # padrão do WinRAR


def _rar_tool(archive: str | os.PathLike[str]) -> tuple[str, Path]:
    src = Path(archive).expanduser()
    if not src.is_file():
        raise ArchiveError(_("Arquivo não encontrado: {path}").format(path=src))
    if not (is_rar(src) or src.suffix.lower() == ".rar"):
        raise ArchiveError(_("Só arquivos RAR podem ser protegidos ou bloqueados."))
    rar = detect_tools().rar
    if not rar:
        raise ArchiveError(_("O binário 'rar' não está instalado."))
    return rar, src


def protect_archive(
    archive: str | os.PathLike[str],
    *,
    percent: int = RECOVERY_PERCENT,
    password: str | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """ "Proteger" (``Alt+P``): acrescenta registro de recuperação (``rar rr``)."""
    if not 1 <= percent <= 100:
        raise ArchiveError(_("O registro de recuperação vai de 1% a 100%."))
    rar, src = _rar_tool(archive)
    secret, stdin_text = _write_password(password)
    cmd = [rar, f"rr{percent}%", NO_FILE_LISTS, *(secret or ["-p-"]), "--", str(src)]
    _run(cmd, on_progress=on_progress, cancel=cancel, stdin_text=stdin_text)


def lock_archive(
    archive: str | os.PathLike[str],
    *,
    password: str | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """ "Bloquear" (``Alt+L``): ``rar k``. Não tem volta: o RAR não aceita
    mais alterações (adicionar, excluir, renomear, comentar, proteger).

    O ``rar k`` descarta um registro de recuperação acrescentado depois da
    criação; quando há um, ele é refeito na mesma chamada (``-rr``).
    """
    rar, src = _rar_tool(archive)
    details = _rar_details(detect_tools().unrar or rar, src, password)
    secret, stdin_text = _write_password(password)
    keep = [f"-rr{RECOVERY_PERCENT}%"] if details.get("recovery") else []
    cmd = [rar, "k", NO_FILE_LISTS, *keep, *(secret or ["-p-"]), "--", str(src)]
    _run(cmd, on_progress=on_progress, cancel=cancel, stdin_text=stdin_text)


CONVERT_FORMATS = ("rar", "zip", "7z", "tar.gz", "tar.bz2", "tar.xz")


def convert_archive(
    archive: str | os.PathLike[str],
    target: str | os.PathLike[str],
    fmt: str,
    *,
    password: str | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """ "Converter" (``Alt+Q``): recria ``archive`` como ``target`` em ``fmt``.

    Extrai numa pasta temporária ao lado do destino (mesmo disco; o /tmp pode
    ser pequeno), cria o novo arquivo, testa e apaga a pasta. O original não
    muda. Com senha, o novo arquivo fica com a mesma senha (e nomes
    criptografados, se o original os tinha e o formato permitir): converter
    não pode tirar a proteção sem que se perceba.
    """
    src = Path(archive).expanduser().resolve()
    dest = Path(target).expanduser().resolve()
    fmt = fmt.lower()
    if fmt not in CONVERT_FORMATS:
        raise ArchiveError(_("Formato desconhecido: {fmt}").format(fmt=fmt))
    if dest == src:
        raise ArchiveError(_("O destino é o próprio arquivo."))
    if dest.exists():
        raise ArchiveError(_("Já existe {name}. Escolha outro nome.").format(name=dest.name))
    entries = list_entries(src, password=password)
    if not any(not e.is_dir for e in entries):
        raise ArchiveError(_("O arquivo está vazio."))
    encrypted = password is not None and any(e.encrypted for e in entries)
    names_hidden = (
        password is not None and archive_info(src, entries, password=password).encrypted_names
    )
    if (encrypted or names_hidden) and fmt in _TAR_FORMATS:
        raise ArchiveError(
            _("O arquivo tem senha e o formato tar não suporta senha. Escolha 7z, ZIP ou RAR.")
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".arkivo-convert-", dir=dest.parent))
    try:
        extract(src, stage, password=password, on_progress=on_progress, cancel=cancel)
        sources = sorted(stage.iterdir())
        try:
            create_archive(
                dest,
                sources,
                fmt=fmt,
                password=password if (encrypted or names_hidden) else None,
                encrypt_names=bool(names_hidden and fmt in ("rar", "7z")),
                test_after=True,
                on_progress=on_progress,
                cancel=cancel,
            )
        except BaseException:
            dest.unlink(missing_ok=True)  # não deixar um arquivo pela metade
            raise
    finally:
        shutil.rmtree(stage, ignore_errors=True)


# Onde o ``rar`` do Linux procura módulos SFX quando não recebe caminho.
SFX_DIRS = ("/etc", "/usr/lib", "/usr/local/lib", "/usr/local/etc")


def find_sfx_module(module: str = "default.sfx", rar: str | None = None) -> Path | None:
    """Localiza o módulo SFX; ``None`` se não houver.

    O pacote oficial (rarlinux) traz ``default.sfx`` ao lado do binário, mas
    o ``rar`` só o procura nas pastas de ``SFX_DIRS`` — por isso, ao copiar
    só o binário para ``~/.local/bin``, criar SFX falhava com a saída crua
    do ``rar``. Procuramos também ao lado do binário (e do alvo do link).
    """
    candidate = Path(module).expanduser()
    if candidate.is_absolute() or os.sep in module:
        return candidate.resolve() if candidate.is_file() else None
    folders: list[Path] = []
    if rar:
        binary = Path(rar)
        folders += [binary.parent, binary.resolve().parent]
    folders += [Path(d) for d in SFX_DIRS]
    for folder in folders:
        path = folder / module
        if path.is_file():
            return path.resolve()
    return None


def create_sfx(
    archive: str | os.PathLike[str],
    sources: Iterable[str | os.PathLike[str]],
    *,
    sfx_module: str = "default.sfx",
    level: int = 3,
    password: str | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """Cria um arquivo auto-extraível (SFX) usando `rar a -sfx[module]`."""
    target = Path(archive).expanduser().resolve()
    items = [Path(s).expanduser().resolve() for s in sources]
    if not items:
        raise ArchiveError(_("Nenhum item informado para compactar."))

    tools = detect_tools()
    if not tools.rar:
        raise ArchiveError(_("O binário 'rar' não está instalado."))

    module = find_sfx_module(sfx_module, tools.rar)
    if module is None:
        raise ArchiveError(
            _(
                "Módulo SFX não encontrado: {module}. Ele vem no pacote do rar "
                "(rarlinux), junto do binário; deixe-o na mesma pasta do rar."
            ).format(module=sfx_module)
        )

    secret, stdin_text = _write_password(password)
    switches = ["a", f"-m{level}", f"-sfx{module}", NO_FILE_LISTS, *secret]

    for item in items:
        if not item.exists():
            raise ArchiveError(_("Item não encontrado: {item}").format(item=item))
        cmd = [tools.rar, *switches]
        if item.is_dir():
            cmd.append("-r")
        cmd += ["--", str(target), item.name]
        _run(
            cmd,
            on_progress=on_progress,
            cancel=cancel,
            cwd=str(item.parent),
            stdin_text=stdin_text,
        )
