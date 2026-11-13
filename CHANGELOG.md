# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/)
e versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]

## [1.2.0] — 2026-11-13

### Adicionado

- **Diálogo de Propriedades em 2 colunas** ao selecionar um item (nome, tamanho,
  compactado, método, CRC32 e data de modificação).
- **Testes de CLI** (`tests/test_cli.py`): 5 casos cobrindo `--create`,
  `--destination`, `--extract-here`, `--extract` e abertura normal.
- **Testes da extensão Nautilus** (`tests/test_nautilus.py`): 9 casos com
  bindings simuladas, sem depender de `nautilus-python`.
- **Testes de remoção de origens** (`CreateArchiveDialogSourceTest`): 4 casos
  cobrindo checkboxes, remoção múltipla e sincronização `_sources`/`_store`.
- **Testes do diálogo de propriedades** (`PropertiesDialogTest`): 5 casos.
- Relatório `AUDIT_RESIDUAL_UNKNOWNS.md` com o estado das incógnitas residuais.

### Corrigido

- **"Remover selecionado" no diálogo de criação** detectava o checkbox via
  `get_first_child()` (que retorna o `Gtk.Box` de prefixos), removendo sempre o
  último item. Agora usa `get_activatable_widget()`; sem marcação, nada é
  removido.
- **Diálogo de propriedades** usava `add_button`/`set_body` inexistentes no
  `Adw.AlertDialog`; corrigido para `set_extra_child`,
  `add_response`/`set_close_response`.
- **Integração com o Nautilus:** a CLI agora parseia `--destination` e o
  diálogo de criação é pré-preenchido com destino e origens.
- **i18n em desenvolvimento:** os `.mo` passam a ser compilados no layout
  `po/<lang>/LC_MESSAGES/arkivo.mo`, carregado por `i18n.py`.
- **Instalador:** o comentário do `arkivo-wrapper` não é mais reescrito pelo
  `sed` do `install.sh`.

### Alterado

- Diálogos migrados de `Adw.MessageDialog` (depreciado) para `Adw.AlertDialog`;
  fechamento por `close()` e apresentação com `present(parent)`.
- Ícones de `Adw.ActionRow` via `add_prefix(Gtk.Image...)` e CSS via
  `Gtk.CssProvider.load_from_string` — sem avisos de depreciação.
- `scripts/update_po.py` usa a versão do `pyproject.toml` no cabeçalho do
  `.pot` e regenera os catálogos.
- Empacotamento (`.deb` e Flatpak) não inclui mais `.bak`, `.orig` ou
  `__pycache__`.
- Documentação sincronizada: `TAREFAS.md` em 63/63, `RESUMO_PROJETO.md` em
  v1.2.0 e manual do usuário atualizado.

### Qualidade

- Instalação limpa validada em `HOME` temporário (`install.sh --no-prompt`).
- `.deb` construído e inspecionado; AppStream, `.desktop`, Flatpak (estático) e
  catálogos `.po` validados.
- 50 testes passando, `ruff` e `mypy` limpos.

## [1.1.0] — 2026-10-30

### Adicionado

- **Fase 8 — Qualidade (7/7):**
  - Testes de UI headless com Xvfb (abrir, listar, extrair, criar).
  - Teste de 10k+ entradas e performance da `ColumnView` (< 5s).
  - Acessibilidade: `accessible-label`, navegação por teclado e foco visível.
  - `ruff` + `mypy` no CI e pré-commit.
  - Nomes não-UTF-8 e caminhos com espaços/acentos.
  - Manual do usuário (`docs/MANUAL.md`).
  - Validação anti zip-slip (`../` e caminhos absolutos).

## [1.0.0] — 2026-10-30

### Adicionado

- **Fase 7 — Empacotamento e distribuição (5/5):**
  - `.gitattributes`, `LICENSE` (GPL-3.0-or-later), manifesto Flatpak
    (`io.github.arkivo.yml`, sem empacotar `rar`).
  - Script de release `.deb` (`scripts/build-deb.sh`).
  - CI GitHub Actions: lint, testes em Xvfb, smoke test e build do `.deb`.
- **Fase 6 — Integração com o desktop (6/6):**
  - `.desktop`, ícone SVG, MIME types, wrapper CLI e handler padrão.
  - Extensão Nautilus ("Compactar", "Extrair aqui", "Extrair para…", "Abrir").
  - Internacionalização gettext pt_BR/en.
- **Fase 5 — Manutenção de arquivos (5/5):**
  - Teste de integridade, reparação com `.rev`, comentários, add/remove em RAR
    e criação de SFX.
- **Fase 4 — Fila de tarefas e cancelamento (6/6):**
  - Modelo `Task`, `TaskQueue` sequencial, painel retrátil, histórico JSON e
    notificações via libnotify.
- **Fase 3 — Seleção e extração parcial (5/5):**
  - Navegação em pastas, busca `Ctrl+F`, visualização (`Alt+V`), seleção
    múltipla e extração parcial.
- **Fase 2 — Criar arquivos pela interface (6/6):**
  - Diálogo "Novo arquivo", formatos RAR/ZIP/7z/tar, níveis 0–5, senha,
    lista de origens com checkboxes e validações.
- **Fase 1 — Paridade visual com WinRAR (8/8):**
  - Menus, toolbar, `ColumnView` ordenável, barra de status, menu de contexto,
    atalhos e preferências persistentes.
- **Extras:** splash screen, ícone hicolor, associações MIME, créditos
  WerneckLab e `install.sh`.
- **Documentação:** `AGENTS.md`, `TAREFAS.md`, `docs/PLANO_DE_ACAO.md`,
  `docs/ARQUITETURA.md`, `docs/DESIGN.md`, `CONTRIBUTING.md`, `SECURITY.md`.

## [0.1.0] — 2026-10-30

### Adicionado

- Backend sem GTK para listar, extrair e criar arquivos com `rar`, `unrar` e `7z`.
- Detecção de assinatura RAR4/RAR5 e roteamento por formato.
- Extração com pasta de destino, progresso e cancelamento por `threading.Event`.
- Criação de RAR (via `rar`) e ZIP/7z/tar (via `7z`), com nível e senha.
- Janela GTK4/libadwaita: abrir, listar, extrair, arrastar e soltar,
  atalhos `Ctrl+O`/`Ctrl+E`.
- Suíte de testes de integração com arquivos reais (RAR, RAR com senha, ZIP).

### Corrigido

- Parser de `unrar lt` atualizado para o formato de blocos `Chave: valor` da
  série 7.x, com fallback para o formato antigo de colunas.
- ZIPs não são mais listados pelo `unrar` (que retornava sucesso com entradas
  incompletas); agora usam `7z`.
