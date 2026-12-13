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
    # Acrescentadas para a 1.3.0 (F11 e F16).
    "Sim": "Yes",
    "Não": "No",
    "Pasta": "Folder",
    "Volumes": "Volumes",
    "Sólido": "Solid",
    "Registro de recuperação": "Recovery record",
    "Bloqueado": "Locked",
    "Nomes criptografados": "Encrypted names",
    "Itens protegidos por senha": "Password-protected items",
    "Conteúdo": "Contents",
    "{files} arquivo(s), {folders} pasta(s)": "{files} file(s), {folders} folder(s)",
    "Tamanho original": "Original size",
    "Tamanho compactado": "Packed size",
    "Taxa": "Ratio",
    "{percent:.0%}": "{percent:.0%}",
    "Informações do arquivo": "Archive information",
    "Não dividir": "Do not split",
    "100 MB": "100 MB",
    "700 MB (CD)": "700 MB (CD)",
    "4095 MB (FAT32)": "4095 MB (FAT32)",
    "4481 MB (DVD)": "4481 MB (DVD)",
    "Personalizado…": "Custom…",
    "Volumes, sólido, recuperação, testar, excluir": "Volumes, solid, recovery, test, delete",
    "Dividir em volumes": "Split into volumes",
    "Tamanho do volume (MB)": "Volume size (MB)",
    "Criar arquivo sólido": "Create solid archive",
    "Compacta melhor muitos arquivos pequenos": "Compresses many small files better",
    "Adicionar registro de recuperação": "Add recovery record",
    "{percent}% a mais, para reparar o arquivo se ele for danificado": "{percent}% larger, to repair the archive if it gets damaged",
    "Criptografar nomes de arquivos": "Encrypt file names",
    "Sem a senha, nem a lista aparece": "Without the password, not even the file list is shown",
    "Testar arquivos compactados": "Test archived files",
    "Verifica o arquivo criado": "Checks the created archive",
    "Excluir arquivos após compactar": "Delete files after archiving",
    "Apaga as origens só se o teste do arquivo passar": "Deletes the originals only if the archive test passes",
    "Perguntar": "Ask",
    "Sobrescrever": "Overwrite",
    "Pular": "Skip",
    "Renomear": "Rename",
    "Caminho e opções de extração": "Extraction path and options",
    "Extrair {count} item(ns) selecionado(s) de {name}": "Extract {count} selected item(s) from {name}",
    "Extrair todo o conteúdo de {name}": "Extract all contents of {name}",
    "Pasta de destino": "Destination folder",
    "Escolher pasta": "Choose folder",
    "Arquivos existentes": "Existing files",
    "Extrair": "Extract",
    "Adicionando {count} itens a {archive}": "Adding {count} items to {archive}",
    "Proteger…": "Protect…",
    "Bloquear…": "Lock…",
    "Renomear…": "Rename…",
    "Converter arquivo…": "Convert archive…",
    "Informações do arquivo (Alt+I)": "Archive information (Alt+I)",
    "Abrindo {name}…": "Opening {name}…",
    "Senha incorreta. Digite novamente a senha de {name}.": "Wrong password. Enter the password for {name} again.",
    "Digite a senha de {name}.": "Enter the password for {name}.",
    "Arquivo protegido por senha": "Password-protected archive",
    "Senha": "Password",
    "Conferindo a senha…": "Checking the password…",
    "Senha incorreta ou ausente.": "Wrong or missing password.",
    "… e mais {count}": "… and {count} more",
    "Atualizar {name}?": "Update {name}?",
    "Este item foi modificado:": "This item was modified:",
    "Estes itens foram modificados:": "These items were modified:",
    "Descartar alterações": "Discard changes",
    "Não é possível atualizar {name} (formato ou ferramenta). A cópia editada está em:\n{path}\nCopie-a antes de fechar o arquivo.": "{name} cannot be updated (format or tool). The edited copy is at:\n{path}\nCopy it before closing the archive.",
    "Lendo informações…": "Reading information…",
    "Não foi possível ler as informações.": "Could not read the information.",
    "Protegendo {name}": "Protecting {name}",
    "Registro de recuperação adicionado.": "Recovery record added.",
    "Bloquear arquivo": "Lock archive",
    "Depois de bloqueado, {name} não pode mais ser alterado: não será possível adicionar, excluir, renomear, comentar nem proteger. Isso não pode ser desfeito.": "Once locked, {name} can no longer be changed: you will not be able to add, delete, rename, comment or protect. This cannot be undone.",
    "Bloquear": "Lock",
    "Bloqueando {name}": "Locking {name}",
    "Arquivo bloqueado.": "Archive locked.",
    "Será criado: {name}": "Will be created: {name}",
    "Já existe {name}.": "{name} already exists.",
    "Converter arquivo": "Convert archive",
    "Converter {name} para:": "Convert {name} to:",
    "Converter": "Convert",
    "Convertendo {name} → {dest}": "Converting {name} → {dest}",
    "Criado {name}.": "Created {name}.",
    "Senha aceita. Arraste os itens de novo.": "Password accepted. Drag the items again.",
    "Extraindo itens arrastados…": "Extracting dragged items…",
    "Erro ao extrair: {error}": "Extraction error: {error}",
    "Não é possível adicionar itens a {name}.": "Items cannot be added to {name}.",
    "Adicionar a {name}": "Add to {name}",
    "Os itens serão gravados em “{folder}”.": "The items will be stored in “{folder}”.",
    "Pastas…": "Folders…",
    "Arquivos…": "Files…",
    "Escolher arquivos para adicionar": "Choose files to add",
    "Escolher pastas para adicionar": "Choose folders to add",
    "Adicionar {count} item(ns) a {name}, em “{folder}”?": "Add {count} item(s) to {name}, in “{folder}”?",
    "Adicionando…": "Adding…",
    "Extrair para a pasta do arquivo": "Extract to the archive's folder",
    "Extrair para “{name}/”": "Extract to “{name}/”",
    "1 arquivo já existe no destino": "1 file already exists at the destination",
    "{count} arquivos já existem no destino": "{count} files already exist at the destination",
    "Novo nome": "New name",
    "Novo nome para “{name}”:": "New name for “{name}”:",
    "Renomeando {old} → {new}": "Renaming {old} → {new}",
    "Renomeando…": "Renaming…",
    "{name} ficou vazio e foi removido.": "{name} became empty and was removed.",
    "Erro: {error}": "Error: {error}",
    "Arquivo já existe": "File already exists",
    "default.sfx ou caminho para módulo personalizado": "default.sfx or path to a custom module",
    "{name} aberto": "{name} opened",
    "Erro ao abrir: {error}": "Error opening: {error}",
    # Mensagens de erro do backend (F12-8).
    "Não foi possível abrir a pasta {name}: {error}": "Could not open the folder {name}: {error}",
    "Operação cancelada.": "Operation cancelled.",
    "A senha não pode conter quebras de linha.": "The password cannot contain line breaks.",
    "O arquivo está bloqueado e não pode mais ser alterado (só extraído, testado ou convertido).": "The archive is locked and can no longer be changed (only extracted, tested or converted).",
    "nome vazio": "empty name",
    "nome contém byte nulo": "name contains a null byte",
    "caminho UNC absoluto": "absolute UNC path",
    "caminho absoluto": "absolute path",
    "caminho absoluto de unidade": "absolute drive path",
    "referência ao diretório pai ('..')": "reference to the parent folder ('..')",
    "Entrada recusada ({reason}): {name}": "Entry refused ({reason}): {name}",
    "Arquivo não encontrado: {path}": "File not found: {path}",
    "Instale 'unrar' ou '7z' para listar arquivos.": "Install 'unrar' or '7z' to list archives.",
    "Instale 'unrar' ou '7z' para extrair arquivos.": "Install 'unrar' or '7z' to extract archives.",
    "Nenhum item informado para compactar.": "No items given to archive.",
    "Item não encontrado: {item}": "Item not found: {item}",
    "O arquivo seria criado dentro de {name}, que vai ser apagada. Escolha outro destino.": "The archive would be created inside {name}, which is going to be deleted. Choose another destination.",
    "O formato tar não suporta senha. Use 7z, ZIP ou RAR.": "The tar format does not support passwords. Use 7z, ZIP or RAR.",
    "O formato tar não pode ser dividido em volumes.": "The tar format cannot be split into volumes.",
    "O tamanho do volume precisa ser maior que zero.": "The volume size must be greater than zero.",
    "Arquivo sólido só se aplica a RAR (o 7z já é sólido).": "Solid archives only apply to RAR (7z is already solid).",
    "O binário 'rar' não está instalado (necessário para criar RAR).": "The 'rar' program is not installed (needed to create RAR).",
    "O binário '7z' não está instalado.": "The '7z' program is not installed.",
    "Há itens com o mesmo nome em pastas diferentes; renomeie um deles ou crie o arquivo em duas etapas.": "There are items with the same name in different folders; rename one of them or create the archive in two steps.",
    "Instale 'unrar' ou '7z' para testar arquivos.": "Install 'unrar' or '7z' to test archives.",
    "Comando falhou (código {code}).": "Command failed (code {code}).",
    "O binário 'rar' não está instalado (necessário para reparar).": "The 'rar' program is not installed (needed to repair).",
    "Instale 'rar' ou 'unrar' para ler comentários.": "Install 'rar' or 'unrar' to read comments.",
    "Nenhum item informado para adicionar.": "No items given to add.",
    "O binário 'rar' não está instalado (necessário para alterar RAR).": "The 'rar' program is not installed (needed to change RAR).",
    "Nenhum item especificado para remover.": "No items given to remove.",
    "Este formato não permite excluir itens (só ZIP, 7z, tar e RAR).": "This format does not allow deleting items (only ZIP, 7z, tar and RAR).",
    "Não é possível renomear “{pattern}” num RAR sem alcançar também “{hit}”: o rar trata * e ? como curinga.": "“{pattern}” cannot be renamed in a RAR without also affecting “{hit}”: rar treats * and ? as wildcards.",
    "Não é possível excluir “{pattern}” num RAR sem alcançar também “{hit}”: o rar trata * e ? como curinga.": "“{pattern}” cannot be deleted from a RAR without also affecting “{hit}”: rar treats * and ? as wildcards.",
    "Informe um nome.": "Enter a name.",
    "O nome não pode conter “/” ou “\\”.": "The name cannot contain “/” or “\\”.",
    "Nenhum item especificado para renomear.": "No item given to rename.",
    "Este formato não permite renomear itens (só ZIP, 7z, tar e RAR).": "This format does not allow renaming items (only ZIP, 7z, tar and RAR).",
    "“{name}” não está no arquivo.": "“{name}” is not in the archive.",
    "Já existe um item chamado “{name}” nesta pasta.": "An item named “{name}” already exists in this folder.",
    "Num RAR, o novo nome não pode ter * ou ? (o rar os trata como curinga).": "In a RAR, the new name cannot contain * or ? (rar treats them as wildcards).",
    "Só arquivos RAR podem ser protegidos ou bloqueados.": "Only RAR archives can be protected or locked.",
    "Formato desconhecido: {fmt}": "Unknown format: {fmt}",
    "O destino é o próprio arquivo.": "The destination is the archive itself.",
    "O arquivo tem senha e o formato tar não suporta senha. Escolha 7z, ZIP ou RAR.": "The archive has a password and the tar format does not support passwords. Choose 7z, ZIP or RAR.",
    "Não foi possível achar um nome livre para {name}": "Could not find a free name for {name}",
    "Registro de recuperação só existe em RAR.": "Recovery records only exist in RAR.",
    "O registro de recuperação vai de 1% a 100%.": "The recovery record goes from 1% to 100%.",
    "Só RAR e 7z criptografam os nomes dos arquivos.": "Only RAR and 7z encrypt file names.",
    "Criptografar os nomes exige uma senha.": "Encrypting names requires a password.",
    "Arquivo corrompido: {error}": "Corrupted archive: {error}",
    "Não foi possível abrir o arquivo: {error}": "Could not open the archive: {error}",
    "Arquivo tar corrompido: {error}": "Corrupted tar archive: {error}",
    "Falha ao extrair: {error}": "Extraction failed: {error}",
    "Falha ao criar o arquivo: {error}": "Could not create the archive: {error}",
    "Não foi possível abrir o arquivo.": "Could not open the archive.",
    "Não foi possível ler o comentário.": "Could not read the comment.",
    "O binário 'rar' não está instalado.": "The 'rar' program is not installed.",
    "Não é possível adicionar itens a um tar comprimido. Crie um novo arquivo.": "Items cannot be added to a compressed tar. Create a new archive.",
    "Não é possível adicionar um arquivo a ele mesmo.": "An archive cannot be added to itself.",
    "Item repetido: {name}": "Duplicate item: {name}",
    "Já existe {name}. Escolha outro nome.": "{name} already exists. Choose another name.",
    "O arquivo está vazio.": "The archive is empty.",
    # Preferências (F12-7).
    "Idioma do sistema": "System language",
    "Geral": "General",
    "Aparência": "Appearance",
    "Botões maiores na barra de ferramentas": "Larger buttons on the toolbar",
    "Colunas": "Columns",
    "O que aparece na lista de itens": "What the item list shows",
    "Navegador de pastas": "Folder browser",
    "A lista mostrada quando nenhum arquivo está aberto": "The list shown when no archive is open",
    "Mostrar itens ocultos": "Show hidden items",
    "Arquivos e pastas cujo nome começa com ponto": "Files and folders whose name starts with a dot",
    "Idioma": "Language",
    "Idioma da interface": "Interface language",
    "Vale na próxima vez que o Arkivo for aberto": "Takes effect the next time Arkivo is opened",
    "O idioma muda na próxima vez que o Arkivo for aberto.": "The language changes the next time Arkivo is opened.",
    "Arquivo reparado: {name}": "Archive repaired: {name}",
    "Criando {name}": "Creating {name}",
    "Reparando {name}": "Repairing {name}",
    "Salvando comentário de {name}": "Saving comment of {name}",
    "SFX criado: {name}": "SFX created: {name}",
    "Os volumes de recuperação precisam estar na mesma pasta do arquivo: {names}": "Recovery volumes must be in the same folder as the archive: {names}",
    "Módulo SFX não encontrado: {module}. Ele vem no pacote do rar (rarlinux), junto do binário; deixe-o na mesma pasta do rar.": "SFX module not found: {module}. It ships in the rar package (rarlinux), next to the binary; keep it in the same folder as rar.",
    "Volumes de recuperação (.rev) — opcional; precisam estar na mesma pasta do arquivo. Com eles, os volumes que faltam são reconstruídos.": "Recovery volumes (.rev) — optional; they must be in the same folder as the archive. With them, missing volumes are rebuilt.",
    "O 7z instalado não descomprime este arquivo (no Debian e no Ubuntu ele vem sem o decodificador de RAR). Instale o pacote 'unrar' e tente de novo.": "The installed 7z cannot decompress this archive (on Debian and Ubuntu it ships without the RAR decoder). Install the 'unrar' package and try again.",
    "Instale 'rar', 'unrar' ou '7z' para ler comentários.": "Install 'rar', 'unrar' or '7z' to read comments.",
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
            # msgstr igual ao msgid é cópia do português, não tradução.
            if (not msgstr or fuzzy or msgstr == msgid) and msgid in translations:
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

    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]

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
