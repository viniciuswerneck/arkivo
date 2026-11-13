#!/usr/bin/env python3
"""Atualiza os arquivos .po do Arkivo.

Uso:
    python3 scripts/update_po.py

O script:
1. regenera ``po/arkivo.pot`` com xgettext;
2. mescla o template nos ``.po`` existentes;
3. preenche o pt_BR com o próprio texto (o idioma-fonte é português);
4. aplica traduções conhecidas de inglês e remove a marca ``fuzzy``.

Requer ``xgettext``/``msgmerge`` do pacote gettext.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PO_DIR = ROOT / "po"
POT = PO_DIR / "arkivo.pot"
SOURCES = sorted((ROOT / "src" / "arkivo").glob("*.py"))

# Traduções usadas para inglês. Chaves devem ser idênticas ao msgid do POT.
ENGLISH = {
    "Arquivo": "File",
    "Arquivo SFX": "SFX file",
    "Arquivo já existe — será sobrescrito": "File already exists — it will be overwritten",
    "Arquivo: {name}": "File: {name}",
    "Arquivos a adicionar": "Files to add",
    "Arquivos compactados": "Archive files",
    "Arraste um arquivo compactado para esta janela ou use Arquivo → Abrir…": (
        "Drag an archive into this window or use File → Open…"
    ),
    "Assistente": "Wizard",
    "Atalhos de teclado": "Keyboard shortcuts",
    "Atualizar": "Refresh",
    "Atualizar (F5)": "Refresh (F5)",
    "Abrir arquivo": "Open file",
    "Abrir arquivo compactado": "Open archive",
    "Abrir com…": "Open with…",
    "Abrir…": "Open…",
    "Adicionar": "Add",
    "Adicionar .rev…": "Add .rev…",
    "Adicionar ao arquivo": "Add to archive",
    "Adicionar ao arquivo (Alt+A)": "Add to archive (Alt+A)",
    "Adicionar aos favoritos": "Add to favorites",
    "Adicionar arquivo…": "Add file…",
    "Adicionar pasta…": "Add folder…",
    "Adicionar…": "Add…",
    "Ajuda": "Help",
    "Apoiar o projeto": "Support the project",
    "Assistente (Alt+W)": "Wizard (Alt+W)",
    "Buscar (Ctrl+F)": "Search (Ctrl+F)",
    "Buscar no arquivo compactado": "Search the archive",
    "Cancelado": "Cancelled",
    "Cancelar": "Cancel",
    "Cancelar esta tarefa": "Cancel this task",
    "Cancelar todas": "Cancel all",
    "Caminho do arquivo aberto": "Open archive path",
    "Coluna {name} {state}": "Column {name} {state}",
    "Coluna: CRC32": "Column: CRC32",
    "Coluna: Compactado": "Column: Packed",
    "Coluna: Modificado": "Column: Modified",
    "Coluna: Método": "Column: Method",
    "Coluna: Tamanho": "Column: Size",
    "Comandos": "Commands",
    "Comentário do arquivo": "File comment",
    "Comentário salvo": "Comment saved",
    "Comentário…": "Comment…",
    "Comparar arquivos": "Compare archives",
    "Compactar com Arkivo": "Compress with Arkivo",
    "Compactado": "Packed",
    "Concluído": "Done",
    "Confirmar senha": "Confirm password",
    "Configure o arquivo SFX a ser criado": "Configure the SFX to be created",
    "Configure o arquivo a ser criado": "Configure the archive to be created",
    "Conteúdo do arquivo compactado": "Archive contents",
    "CRC32": "CRC32",
    "Criar": "Create",
    "Criar SFX": "Create SFX",
    "Criar SFX (Alt+S)": "Create SFX (Alt+S)",
    "Criar arquivo auto-extraível (SFX)": "Create self-extracting archive (SFX)",
    "Criação de SFX requer binário 'rar' instalado": "SFX creation requires the 'rar' binary",
    "Criando SFX…": "Creating SFX…",
    "Criando {archive} com {count} itens": "Creating {archive} with {count} items",
    "Criando…": "Creating…",
    "Criando… {message}": "Creating… {message}",
    "Criando… {percent:.0%} {message}": "Creating… {percent:.0%} {message}",
    "Escolha a pasta de destino": "Choose the destination folder",
    "Escolha o formato do arquivo": "Choose the archive format",
    "Escolher arquivos": "Choose files",
    "Escolher pasta de destino": "Choose destination folder",
    "Escolher pastas": "Choose folders",
    "Escolher volumes de recuperação (.rev)": "Choose recovery volumes (.rev)",
    "Esta ajuda": "This help",
    "Excluir": "Delete",
    "Excluir do arquivo (Del)": "Delete from archive (Del)",
    "Excluir itens do arquivo": "Delete items from archive",
    "Excluindo…": "Deleting…",
    "Extraindo {archive} → {destination}": "Extracting {archive} → {destination}",
    "Extraindo…": "Extracting…",
    "Extrair aqui": "Extract here",
    "Extrair aqui com Arkivo": "Extract here with Arkivo",
    "Extrair para": "Extract to",
    "Extrair para com Arkivo": "Extract to… with Arkivo",
    "Extrair para…": "Extract to…",
    "Extrair para… (Alt+E)": "Extract to… (Alt+E)",
    "Favoritos": "Favorites",
    "Fechar": "Close",
    "Fechar arquivo": "Close archive",
    "Ferramentas": "Tools",
    "Fila de tarefas": "Task queue",
    "Filtra os itens pelo nome. Esc limpa e fecha a busca.": (
        "Filters items by name. Esc clears and closes the search."
    ),
    "Formato": "Format",
    "Formato RAR requer binário 'rar' instalado": "RAR format requires the 'rar' binary",
    "Frontend gráfico para rar, unrar e 7z no Linux.\nDesenvolvido por WerneckLab — https://lab.werneck.dev.br/": (
        "Graphical frontend for rar, unrar and 7z on Linux.\n"
        "Developed by WerneckLab — https://lab.werneck.dev.br/"
    ),
    "Gerar SFX…": "Generate SFX…",
    "Ícones grandes": "Large icons",
    "Ícones {size}": "Icons {size}",
    "Informações": "Information",
    "Limpar concluídas": "Clear finished",
    "Localizar": "Find",
    "Localizar (Ctrl+F)": "Find (Ctrl+F)",
    "Localizar…": "Find…",
    "Método": "Method",
    "Modificado": "Modified",
    "Marque os itens que deseja remover": "Check the items you want to remove",
    "Módulo SFX": "SFX module",
    "Não foi possível abrir o arquivo": "Could not open the file",
    "Não foi possível concluir": "Could not complete",
    "Nenhum arquivo aberto": "No archive open",
    "Nome": "Name",
    "Nível de compressão": "Compression level",
    "Novo arquivo": "New archive",
    "Novo arquivo compactado": "New archive",
    "Novo arquivo…": "New archive…",
    "OK": "OK",
    "Opções": "Options",
    "Preferências": "Preferences",
    "Progresso da tarefa": "Task progress",
    "Progresso da tarefa atual": "Current task progress",
    "Propriedades": "Properties",
    "Propriedades do arquivo": "File properties",
    "Recarregar arquivo (F5)": "Reload archive (F5)",
    "Recarrega o arquivo aberto (F5)": "Reloads the open archive (F5)",
    "Remover selecionado": "Remove selected",
    "Remover {count} item(s) de {name}?": "Remove {count} item(s) from {name}?",
    "Removendo {count} itens de {name}": "Removing {count} items from {name}",
    "Reparando…": "Repairing…",
    "Reparando… {message}": "Repairing… {message}",
    "Reparando… {percent:.0%} {message}": "Repairing… {percent:.0%} {message}",
    "Reparação concluída": "Repair completed",
    "Reparar": "Repair",
    "Reparar arquivo (Alt+R)": "Repair archive (Alt+R)",
    "Reparar arquivo RAR": "Repair RAR archive",
    "Salvar": "Save",
    "Salvar arquivo SFX como": "Save SFX file as",
    "Salvar arquivo compactado como": "Save archive as",
    "Salvando comentário…": "Saving comment…",
    "Salvando… {message}": "Saving… {message}",
    "Salvando… {percent:.0%} {message}": "Saving… {percent:.0%} {message}",
    "Sem permissão para escrever no destino": "No permission to write to the destination",
    "Senha (opcional)": "Password (optional)",
    "Senhas não coincidem": "Passwords do not match",
    "SFX": "SFX",
    "SFX criado com sucesso": "SFX created successfully",
    "Sair": "Quit",
    "Selecionar tudo": "Select all",
    "Sobre o Arkivo": "About Arkivo",
    "Subir um nível": "Go up one level",
    "Subir um nível (Backspace)": "Go up one level (Backspace)",
    "Tamanho": "Size",
    "Tarefas de extração, criação, teste e manutenção em andamento.": (
        "Extraction, creation, test and maintenance tasks in progress."
    ),
    "Taxa: {percent:.0%}": "Ratio: {percent:.0%}",
    "Testando integridade de {archive}": "Testing integrity of {archive}",
    "Testar": "Test",
    "Testar integridade (Alt+T)": "Test integrity (Alt+T)",
    "Todos os arquivos": "All files",
    "Todas as tarefas canceladas": "All tasks cancelled",
    "Todas as tarefas concluídas": "All tasks completed",
    "Usar .rev": "Use .rev",
    "Use as setas para navegar, Enter para abrir, Backspace para subir de pasta e Ctrl+A para selecionar tudo.": (
        "Use the arrow keys to navigate, Enter to open, Backspace to go up a "
        "folder and Ctrl+A to select all."
    ),
    "Ver": "View",
    "Ver item (Alt+V)": "View item (Alt+V)",
    "Visitar o site": "Visit website",
    "Volta para a pasta anterior dentro do arquivo (Backspace)": (
        "Returns to the previous folder inside the archive (Backspace)"
    ),
    "Volumes de recuperação": "Recovery volumes",
    "Volumes de recuperação (.rev) — opcional:": "Recovery volumes (.rev) — optional:",
    "arquivo": "file",
    "arquivos": "files",
    "grandes": "large",
    "item": "item",
    "itens": "items",
    "oculta": "hidden",
    "pequenos": "small",
    "visível": "visible",
    "0 = armazenar, 5 = máximo": "0 = store, 5 = maximum",
    "{count} selecionado(s), {size}": "{count} selected, {size}",
    "—": "—",
}

_QUOTED = re.compile(r'^\s*"((?:[^"\\]|\\.)*)"\s*$')


def _unescape(value: str) -> str:
    def replace(match: re.Match[str]) -> str:
        char = match.group(1)
        return {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}.get(char, char)

    return re.sub(r"\\(.)", replace, value)


def _parse_quoted(line: str) -> str:
    stripped = line.strip()
    if not stripped.startswith('"') or not stripped.endswith('"'):
        return ""
    return _unescape(stripped[1:-1])


def _field(lines: list[str], key: str) -> str:
    parts: list[str] = []
    found = False
    for line in lines:
        stripped = line.strip()
        if not found:
            if stripped.startswith(key + " "):
                found = True
                parts.append(_parse_quoted(stripped[len(key) + 1 :]))
            continue
        if _QUOTED.match(stripped):
            parts.append(_parse_quoted(stripped))
        else:
            break
    return "".join(parts)


def _set_field(lines: list[str], key: str, value: str) -> list[str]:
    """Substitui o campo (possivelmente multilinha) por uma linha só."""
    start = None
    end = None
    for index, line in enumerate(lines):
        stripped = line.strip()
        if start is None and stripped.startswith(key + " "):
            start = index
            continue
        if start is not None and _QUOTED.match(stripped):
            end = index
            continue
        if start is not None:
            break
    if start is None:
        return lines
    end = end if end is not None else start
    replacement = f"{key} {json.dumps(value, ensure_ascii=False)}"
    return [*lines[:start], replacement, *lines[end + 1 :]]


def _drop_fuzzy(lines: list[str]) -> list[str]:
    result: list[str] = []
    for line in lines:
        if line.startswith("#,") and "fuzzy" in line:
            flags = [flag.strip() for flag in line[2:].split(",") if flag.strip()]
            flags = [flag for flag in flags if flag != "fuzzy"]
            if flags:
                result.append("#, " + ", ".join(flags))
            continue
        result.append(line)
    return result


def update_po(path: Path, language: str, translations: dict[str, str]) -> int:
    blocks = path.read_text(encoding="utf-8").split("\n\n")
    changed = 0
    output: list[str] = []

    for block in blocks:
        lines = block.split("\n")
        # Cabeçalho, entradas obsoletas e plurais não são tratados aqui.
        if not lines or any(line.startswith("#~") for line in lines):
            output.append(block)
            continue
        if _field(lines, "msgid") == "":
            output.append(block)
            continue
        if any(line.startswith("msgid_plural ") for line in lines):
            output.append(block)
            continue

        msgid = _field(lines, "msgid")
        msgstr = _field(lines, "msgstr")
        new_value: str | None = None

        if language == "pt_BR":
            if not msgstr or any("fuzzy" in line for line in lines if line.startswith("#,")):
                new_value = msgid
        else:
            fuzzy = any("fuzzy" in line for line in lines if line.startswith("#,"))
            if (not msgstr or fuzzy) and msgid in translations:
                new_value = translations[msgid]

        if new_value is not None:
            lines = _set_field(lines, "msgstr", new_value)
            lines = _drop_fuzzy(lines)
            changed += 1

        output.append("\n".join(lines))

    path.write_text("\n\n".join(output), encoding="utf-8")
    return changed


def run(command: list[str]) -> None:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        sys.stderr.write(result.stdout + result.stderr)
        raise SystemExit(f"falhou: {' '.join(command)}")


def main() -> int:
    if not shutil.which("xgettext") or not shutil.which("msgmerge"):
        print("gettext não encontrado (instale o pacote gettext).", file=sys.stderr)
        return 1

    version = tomllib.loads(
        (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]["version"]

    run(
        [
            "xgettext",
            "--language=Python",
            "--keyword=_",
            "--keyword=N_",
            "--package-name=Arkivo",
            f"--package-version={version}",
            "--msgid-bugs-address=https://github.com/viniciuswerneck/arkivo/issues",
            "--output=po/arkivo.pot",
            *[str(path.relative_to(ROOT)) for path in SOURCES],
        ]
    )

    for po in sorted(PO_DIR.glob("*.po")):
        run(["msgmerge", "--update", "--backup=none", "--quiet", str(po), str(POT)])

    for po in sorted(PO_DIR.glob("*.po")):
        language = po.stem
        changed = update_po(po, language, ENGLISH)
        print(f"{po.name}: {changed} entrada(s) atualizada(s)")

    # Compila os .mo no layout esperado por i18n.py (po/<lang>/LC_MESSAGES/).
    for po in sorted(PO_DIR.glob("*.po")):
        language = po.stem
        target = PO_DIR / language / "LC_MESSAGES" / "arkivo.mo"
        target.parent.mkdir(parents=True, exist_ok=True)
        run(["msgfmt", "-o", str(target), str(po)])

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
