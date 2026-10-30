"""Camada de acesso aos binários rar/unrar/7z.

Toda a lógica de arquivos vive aqui, sem depender de GTK, para poder ser
testada e reutilizada por uma futura CLI.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

UNRAR = "unrar"
RAR = "rar"
SEVENZIP = "7z"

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


_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def unsafe_entry_reason(name: str) -> str | None:
    """Retorna o motivo pelo qual ``name`` é inseguro, ou ``None`` se for seguro.

    A validação é feita sobre o nome interno do arquivo compactado, antes de
    qualquer extração. Trata ``/`` e ``\\`` como separadores, porque arquivos
    criados no Windows usam barra invertida.
    """
    if not name:
        return "nome vazio"
    if "\x00" in name:
        return "nome contém byte nulo"

    normalized = name.replace("\\", "/")
    if normalized.startswith("//"):
        return "caminho UNC absoluto"
    if normalized.startswith("/"):
        return "caminho absoluto"
    if _WINDOWS_DRIVE_RE.match(normalized):
        return "caminho absoluto de unidade"

    parts = [part for part in normalized.split("/") if part not in ("", ".")]
    if any(part == ".." for part in parts):
        return "referência ao diretório pai ('..')"
    return None


def is_safe_entry_name(name: str) -> bool:
    """``True`` quando o nome interno pode ser extraído com segurança."""
    return unsafe_entry_reason(name) is None


def validate_entry_names(names: Iterable[str]) -> None:
    """Levanta :class:`UnsafeEntryError` no primeiro nome inseguro encontrado."""
    for name in names:
        reason = unsafe_entry_reason(name)
        if reason is not None:
            raise UnsafeEntryError(f"Entrada recusada ({reason}): {name!r}")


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


@dataclass(frozen=True)
class Toolset:
    """Binários externos encontrados no PATH."""

    unrar: str | None
    rar: str | None
    sevenzip: str | None

    @property
    def can_extract(self) -> bool:
        return bool(self.unrar or self.sevenzip)

    @property
    def can_create_rar(self) -> bool:
        return bool(self.rar)

    @property
    def can_create_zip(self) -> bool:
        return bool(self.sevenzip)


def detect_tools() -> Toolset:
    return Toolset(
        unrar=shutil.which(UNRAR),
        rar=shutil.which(RAR),
        sevenzip=shutil.which(SEVENZIP),
    )


def list_entries(archive: str | os.PathLike[str], password: str | None = None) -> list[Entry]:
    """Lista o conteúdo de um arquivo compactado."""
    path = Path(archive).expanduser()
    if not path.is_file():
        raise ArchiveError(f"Arquivo não encontrado: {path}")

    tools = detect_tools()
    error = ""
    # unrar lê RAR nativamente; para os demais formatos o 7z é mais confiável.
    if tools.unrar and (is_rar(path) or not tools.sevenzip):
        cmd = [tools.unrar, "lt", "-c-"]
        cmd.append(f"-p{password}" if password else "-p-")
        cmd += ["--", str(path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if proc.returncode == 0:
            entries = _parse_lt(proc.stdout)
            if entries or not tools.sevenzip:
                return entries
        else:
            error = _last_error(proc)

    if tools.sevenzip:
        return _list_with_7z(tools.sevenzip, path, password)

    raise ArchiveError(error or "Instale 'unrar' ou '7z' para listar arquivos.")


def extract(
    archive: str | os.PathLike[str],
    destination: str | os.PathLike[str],
    *,
    password: str | None = None,
    members: Sequence[str] | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
    validate: bool = True,
) -> None:
    """Extrai ``archive`` para ``destination``, criando a pasta se preciso.

    Antes de executar os binários externos, os nomes internos são validados
    (anti zip-slip): entradas com caminho absoluto, ``..`` ou UNC são recusadas
    com :class:`UnsafeEntryError`. Use ``validate=False`` apenas em contextos
    controlados (por exemplo, listar um arquivo já auditado).
    """
    src = Path(archive).expanduser()
    dest = Path(destination).expanduser()
    if not src.is_file():
        raise ArchiveError(f"Arquivo não encontrado: {src}")

    if validate:
        if members:
            validate_entry_names(members)
        else:
            validate_entry_names(entry.name for entry in list_entries(src, password))

    dest.mkdir(parents=True, exist_ok=True)

    tools = detect_tools()
    unrar = tools.unrar
    use_unrar = unrar is not None and (is_rar(src) or not tools.sevenzip)
    if use_unrar and unrar is not None:
        cmd = [unrar, "x", "-o+", "-y"]
        cmd.append(f"-p{password}" if password else "-p-")
        cmd.append(str(src))
        if members:
            cmd.extend(members)
        cmd.append(str(dest) + os.sep)
    elif tools.sevenzip:
        cmd = [tools.sevenzip, "x", "-y", f"-o{dest}"]
        cmd.append(f"-p{password}" if password else "-p-")
        cmd.append(str(src))
        if members:
            cmd.extend(members)
    else:
        raise ArchiveError("Instale 'unrar' ou '7z' para extrair arquivos.")

    _run(cmd, on_progress=on_progress, cancel=cancel)


def create_archive(
    archive: str | os.PathLike[str],
    sources: Iterable[str | os.PathLike[str]],
    *,
    fmt: str = "rar",
    level: int = 3,
    password: str | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """Cria um arquivo RAR (via ``rar``) ou ZIP/7z/tar (via ``7z``).

    Cada origem é adicionada em uma chamada própria, com ``cwd`` na pasta dela.
    Isso evita o comportamento de máscara recursiva do ``rar -r`` (que, ao
    receber ``a.txt``, varreria subpastas atrás de outros ``a.txt``).
    """
    target = Path(archive).expanduser().resolve()
    items = [Path(s).expanduser().resolve() for s in sources]
    if not items:
        raise ArchiveError("Nenhum item informado para compactar.")

    tools = detect_tools()
    is_rar_format = fmt.lower() == "rar"
    if is_rar_format:
        if not tools.rar:
            raise ArchiveError("O binário 'rar' não está instalado (necessário para criar RAR).")
        binary = tools.rar
        switches = ["a", f"-m{level}"]
        if password:
            switches.append(f"-p{password}")
    else:
        if not tools.sevenzip:
            raise ArchiveError("O binário '7z' não está instalado.")
        binary = tools.sevenzip
        switches = ["a", "-y", f"-mx{level}"]
        if password:
            switches.append(f"-p{password}")

    for item in items:
        if not item.exists():
            raise ArchiveError(f"Item não encontrado: {item}")
        cmd = [binary, *switches]
        if item.is_dir() and is_rar_format:
            cmd.append("-r")
        cmd += ["--", str(target), item.name] if is_rar_format else [str(target), item.name]
        _run(cmd, on_progress=on_progress, cancel=cancel, cwd=str(item.parent))


def _run(
    cmd: list[str],
    *,
    on_progress: ProgressCallback | None,
    cancel: threading.Event | None,
    cwd: str | None = None,
) -> None:
    with subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        bufsize=1,
        cwd=cwd,
    ) as proc:
        buffers: list[str] = []
        assert proc.stdout is not None
        for line in proc.stdout:
            buffers.append(line.rstrip())
            if cancel is not None and cancel.is_set():
                proc.terminate()
                raise ArchiveError("Operação cancelada.")
            if on_progress is not None:
                on_progress(_percent(line), line.strip())
        code = proc.wait()

    if code != 0:
        tail = "\n".join(buffers[-8:]).strip()
        raise ArchiveError(tail or f"Comando falhou (código {code}).")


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
    cmd = [binary, "l", "-ba", "-slt"]
    cmd.append(f"-p{password}" if password else "-p-")
    cmd.append(str(path))
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if proc.returncode != 0:
        raise ArchiveError(_last_error(proc) or "Não foi possível abrir o arquivo.")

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
                        is_dir=current.get("Folder") == "+",
                        packed_size=_to_int(current.get("Packed Size")),
                        mtime=_normalize_time(current.get("Modified")),
                        crc=_normalize_crc(current.get("CRC")),
                        method=current.get("Method") or None,
                    )
                )
            current = {}
            continue
        if " = " in line:
            key, _, value = line.partition(" = ")
            current[key.strip()] = value.strip()
    return entries


def _last_error(proc: subprocess.CompletedProcess[str]) -> str:
    text = (proc.stdout or "") + (proc.stderr or "")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""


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
) -> None:
    """Repara um arquivo RAR danificado usando `rar r`.

    Se `recovery_volumes` for informado (lista de arquivos .rev), eles serão
    usados na recuperação.
    """
    src = Path(archive).expanduser()
    if not src.is_file():
        raise ArchiveError(f"Arquivo não encontrado: {src}")

    tools = detect_tools()
    if not tools.rar:
        raise ArchiveError("O binário 'rar' não está instalado (necessário para reparar).")

    cmd = [tools.rar, "r", "-o+", "-y"]
    if recovery_volumes:
        for rev in recovery_volumes:
            cmd.append(str(Path(rev).expanduser()))
    cmd += ["--", str(src)]

    _run(cmd, on_progress=on_progress, cancel=cancel)


def get_comment(archive: str | os.PathLike[str]) -> str:
    """Lê o comentário do arquivo RAR usando `rar c` (ou `rar v` para ver)."""
    src = Path(archive).expanduser()
    if not src.is_file():
        raise ArchiveError(f"Arquivo não encontrado: {src}")

    tools = detect_tools()
    if not tools.rar:
        raise ArchiveError("O binário 'rar' não está instalado.")

    # Use `rar v` to show archive info including comment
    cmd = [tools.rar, "v", str(src)]
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if proc.returncode != 0:
        raise ArchiveError(_last_error(proc) or "Não foi possível ler comentário.")

    # Parse comment from output (typically after "Comment:" or in a specific block)
    lines = proc.stdout.splitlines()
    in_comment = False
    comment_lines = []
    for line in lines:
        if line.strip().lower().startswith("comment"):
            in_comment = True
            # Extract comment after "Comment:" or "Comment ="
            if ":" in line:
                _, _, value = line.partition(":")
                comment_lines.append(value.strip())
            elif "=" in line:
                _, _, value = line.partition("=")
                comment_lines.append(value.strip())
            continue
        if in_comment and line.strip() and not line.startswith(" "):
            break
        if in_comment:
            comment_lines.append(line)

    return "\n".join(comment_lines).strip()


def set_comment(
    archive: str | os.PathLike[str],
    comment: str,
    *,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """Define o comentário do arquivo RAR usando `rar c -z<comment>`."""
    src = Path(archive).expanduser()
    if not src.is_file():
        raise ArchiveError(f"Arquivo não encontrado: {src}")

    tools = detect_tools()
    if not tools.rar:
        raise ArchiveError("O binário 'rar' não está instalado.")

    # rar c -z<comment> archive
    # Need to write comment to a temp file for -z@ to read from file
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as tf:
        tf.write(comment)
        temp_path = tf.name

    try:
        cmd = [tools.rar, "c", f"-z@{temp_path}", "--", str(src)]
        _run(cmd, on_progress=on_progress, cancel=cancel)
    finally:
        try:
            Path(temp_path).unlink()
        except OSError:
            pass


def add_to_archive(
    archive: str | os.PathLike[str],
    sources: Iterable[str | os.PathLike[str]],
    *,
    password: str | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """Adiciona arquivos/pastas a um RAR existente usando `rar a`."""
    target = Path(archive).expanduser().resolve()
    if not target.is_file():
        raise ArchiveError(f"Arquivo não encontrado: {target}")

    tools = detect_tools()
    if not tools.rar:
        raise ArchiveError("O binário 'rar' não está instalado.")

    items = [Path(s).expanduser().resolve() for s in sources]
    if not items:
        raise ArchiveError("Nenhum item informado para adicionar.")

    for item in items:
        if not item.exists():
            raise ArchiveError(f"Item não encontrado: {item}")

        cmd = [tools.rar, "a", "-m3"]
        if password:
            cmd.append(f"-p{password}")
        if item.is_dir():
            cmd.append("-r")
        cmd += ["--", str(target), item.name]
        _run(cmd, on_progress=on_progress, cancel=cancel, cwd=str(item.parent))


def remove_from_archive(
    archive: str | os.PathLike[str],
    members: Sequence[str],
    *,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> None:
    """Remove itens de um RAR existente usando `rar d`."""
    src = Path(archive).expanduser()
    if not src.is_file():
        raise ArchiveError(f"Arquivo não encontrado: {src}")

    tools = detect_tools()
    if not tools.rar:
        raise ArchiveError("O binário 'rar' não está instalado.")

    if not members:
        raise ArchiveError("Nenhum item especificado para remover.")

    cmd = [tools.rar, "d", "--", str(src), *members]
    _run(cmd, on_progress=on_progress, cancel=cancel)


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
        raise ArchiveError("Nenhum item informado para compactar.")

    tools = detect_tools()
    if not tools.rar:
        raise ArchiveError("O binário 'rar' não está instalado.")

    switches = ["a", f"-m{level}", f"-sfx{sfx_module}"]
    if password:
        switches.append(f"-p{password}")

    for item in items:
        if not item.exists():
            raise ArchiveError(f"Item não encontrado: {item}")
        cmd = [tools.rar, *switches]
        if item.is_dir():
            cmd.append("-r")
        cmd += ["--", str(target), item.name]
        _run(cmd, on_progress=on_progress, cancel=cancel, cwd=str(item.parent))
