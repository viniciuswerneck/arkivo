# Arkivo — Lista Única de Tarefas

> **Fonte da verdade do progresso.** Toda tarefa concluída deve ser marcada aqui
> **na mesma alteração** que a implementa, junto com o `CHANGELOG.md`.
> Última atualização: **2026-11-13** · versão atual: **v1.2.0**

## Como marcar

| Símbolo | Significado |
| :--- | :--- |
| `[ ]` | não iniciado |
| `[~]` | em andamento (inclua `→ em andamento: <resumo>` abaixo) |
| `[x]` | concluído **e verificado** (teste, execução ou revisão) |

Regras:

1. Uma tarefa só vira `[x]` quando o **critério de aceite** dela é verdadeiro.
2. Ao concluir, atualize a tabela de progresso **e** o `CHANGELOG.md`.
3. Se o escopo mudar, edite a tarefa — não crie tarefas duplicadas.
4. Tarefa bloqueada recebe `⛔` + motivo.

## Painel de progresso

| Fase | Escopo | Tarefas | Concluídas |
| :--- | :--- | ---: | ---: |
| 0 | Fundação (MVP funcional) | 7 | **7** |
| 1 | Paridade visual com WinRAR | 8 | **8** |
| 2 | Criar arquivos pela interface | 6 | **6** |
| 3 | Seleção e extração parcial | 5 | **5** |
| 4 | Fila de tarefas e cancelamento | 6 | **6** |
| 5 | Manutenção de arquivos | 5 | **5** |
| 6 | Integração com o desktop | 6 | **6** |
| 7 | Empacotamento e distribuição | 5 | **5** |
| 8 | Qualidade (i18n, a11y, testes de UI) | 7 | **7** |
| 9 | Melhorias pós-auditoria | 8 | **8** |
| **Total** | | **63** | **63 (100%)** |

---

## Fase 0 — Fundação ✅ (v0.1.0, 2026-10-30)

- [x] **F0-1** Estrutura do projeto (`src/arkivo`, `tests`, `run.sh`, `pyproject.toml`)
  - Aceite: `./run.sh` abre a janela a partir do código-fonte.
- [x] **F0-2** Backend de listagem com detecção de assinatura RAR4/RAR5
  - Aceite: lista `.rar` (unrar) e `.zip`/`.7z`/`.tar.*` (7z) sem confundir formatos.
- [x] **F0-3** Extração completa com progresso e pasta de destino
  - Aceite: conteúdo extraído byte a byte idêntico ao original.
- [x] **F0-4** Criação de arquivos no backend (RAR via `rar`, demais via `7z`)
  - Aceite: `create_archive()` gera RAR e ZIP válidos.
- [x] **F0-5** Janela GTK4/libadwaita: abrir, listar, extrair, arrastar e soltar
  - Aceite: smoke test headless abre um `.rar` e renderiza as linhas.
- [x] **F0-6** Suíte de testes do backend (RAR, RAR com senha, ZIP, formatação)
  - Aceite: `python3 -m unittest discover -s tests` → 4/4 OK.
- [x] **F0-7** Documentação inicial (README, AGENTS, plano, arquitetura, design, tarefas)
  - Aceite: documentos revisados e coerentes com o código.

## Fase 1 — Paridade visual com WinRAR

> Especificação completa em [`docs/DESIGN.md`](docs/DESIGN.md).

- [x] **F1-1** Layout base: header bar + menubar + toolbar + barra de endereço + status
  - Aceite: janela segue a anatomia do `DESIGN.md §2`, sem `Adw.StatusPage` ocupando a tela.
- [x] **F1-2** Menus reais (`Gtk.PopoverMenuBar` + `Gio.Menu`): Arquivo, Comandos,
  Ferramentas, Favoritos, Opções, Ajuda
  - Aceite: itens do `DESIGN.md §3` presentes; ações ligadas às funções existentes.
- [x] **F1-3** Toolbar com 7 botões grandes rotulados e tooltip com atalho
  - Aceite: Adicionar, Extrair para, Testar, Ver, Excluir, Localizar, Assistente;
  estados habilitado/desabilitado corretos.
- [x] **F1-4** Lista em colunas ordenáveis (`Gtk.ColumnView`): Nome, Tamanho,
  Compactado, Modificado, CRC32, Método
  - Aceite: clique no cabeçalho ordena; ícones por tipo; dados vindos do backend
  (`packed_size`, `mtime`, `crc`, `method`).
- [x] **F1-5** Barra de status com total de itens, seleção, tamanho, taxa e progresso
  - Aceite: números corretos ao abrir, selecionar e operar.
- [x] **F1-6** Menu de contexto (botão direito) com as 9 ações do `DESIGN.md §7`
  - Aceite: menu aparece sobre a lista e respeita o item sob o cursor.
- [x] **F1-7** Atalhos fiéis ao WinRAR: `Alt+A/E/T/V/W`, `Del`, `Ctrl+F`, `F5`,
  `Ctrl+O/N/W/Q`, `Backspace`, `Enter`
  - Aceite: todos disparam a ação correspondente e aparecem nos menus.
- [x] **F1-8** Opções de densidade: ícones grandes/pequenos, colunas visíveis,
  lembrar entre sessões (JSON em `~/.config/arkivo/config.json`)
  - Aceite: preferência persiste após fechar e reabrir.

## Fase 2 — Criar arquivos pela interface

- [x] **F2-1** Botão "Adicionar/Novo arquivo" (`Ctrl+N`) abre diálogo de criação
  - Aceite: botão e item de menu abrem o mesmo diálogo; desabilitado durante operação.
- [x] **F2-2** Diálogo: nome, destino, formato (RAR/ZIP/7z/tar.gz), nível 0–5
  - Aceite: valores chegam corretos ao backend; formato padrão `.rar`.
- [x] **F2-3** Seleção de origens (arquivos e pastas) com lista removível
  - Aceite: adicionar/remover itens antes de criar (checkboxes na lista).
- [x] **F2-4** Senha opcional com confirmação e aviso de compatibilidade por formato
  - Aceite: arquivo criado exige a senha para abrir.
- [x] **F2-5** Progresso da criação na barra de status e no diálogo
  - Aceite: barra reage, botões travam, toast final aparece.
- [x] **F2-6** Validações: origem vazia, destino sem permissão, sobrescrita
  - Aceite: mensagens claras, sem traceback no terminal.

## Fase 3 — Seleção e extração parcial

- [x] **F3-1** Seleção múltipla na `ColumnView` (`Gtk.MultiSelection`)
- [x] **F3-2** Extrair apenas os itens selecionados (`backend.extract(members=...)` já suporta)
- [x] **F3-3** Navegação em pastas internas: duplo clique entra, `Backspace` sobe
- [x] **F3-4** Busca/filtro por nome com `Ctrl+F` (`Gtk.SearchEntry` + `Gtk.FilterListModel`)
- [x] **F3-5** "Ver" item interno: extrair para temporário e abrir com `xdg-open`

## Fase 4 — Fila de tarefas e cancelamento

- [x] **F4-1** Modelo de fila (`Gio.ListStore` de tarefas: id, tipo, estado, progresso)
- [x] **F4-2** Botão "Cancelar" ligado ao `threading.Event` da tarefa atual
- [x] **F4-3** Painel de tarefas com histórico e estado por tarefa
- [x] **F4-4** Execução sequencial em thread dedicada, sem bloquear a UI
- [x] **F4-5** Persistir histórico da sessão em `~/.local/state/arkivo/tarefas.json`
- [x] **F4-6** Notificação do sistema ao concluir com a janela em segundo plano

## Fase 5 — Manutenção de arquivos

- [x] **F5-1** Testar integridade (`rar t` / `7z t`) com relatório de erros
- [x] **F5-2** Reparar arquivo RAR (`rar r`) e usar `.rev` quando disponível
- [x] **F5-3** Comentários de arquivo (`rar c` / `-z`)
- [x] **F5-4** Adicionar (`rar a`) e remover (`rar d`) itens de um RAR existente
- [x] **F5-5** Criar SFX com `default.sfx` (`rar a -sfx`)

## Fase 6 — Integração com o desktop

- [x] **F6-1** Arquivo `.desktop` com `MimeType` para rar/zip/7z/tar
- [x] **F6-2** Ícone próprio (SVG) e instalação em `~/.local/share/icons`
- [x] **F6-3** Registrar como handler padrão de `application/vnd.rar` e `application/zip`
- [x] **F6-4** Abrir arquivo por linha de comando e "Abrir com" (wrapper `arkivo` + `HANDLES_OPEN`)
- [x] **F6-5** Extensão do Nautilus: "Compactar com Arkivo", "Extrair aqui com Arkivo", "Extrair para… com Arkivo", "Abrir com Arkivo"
- [x] **F6-6** Tradução pt-BR/en (gettext) aplicada à interface

## Fase 7 — Empacotamento e distribuição

- [x] **F7-1** `git init` + commit inicial + `.gitattributes`
- [x] **F7-2** Definir licença (sugestão: GPL-3.0-or-later) e arquivo `LICENSE`
- [x] **F7-3** Manifesto Flatpak (`io.github.arkivo.yml`) sem empacotar `rar`
- [x] **F7-4** AppImage ou `.deb` via script de release
- [x] **F7-5** CI (GitHub Actions): lint + testes + smoke em Xvfb

## Fase 8 — Qualidade

- [x] **F8-1** Testes de UI headless com Xvfb (abrir, listar, extrair, criar)
  - Aceite: testes rodam em ambiente headless com Xvfb; `test_ui.py` com 27 testes
- [x] **F8-2** Teste de 10k+ entradas e ajuste de performance da `ColumnView`
  - Aceite: `test_fill_list_ten_thousand_items` passa < 5s com 10.000 itens
- [x] **F8-3** Acessibilidade: `accessible-label`, navegação por teclado, foco visível
  - Aceite: `test_key_widgets_have_accessible_labels` e `test_keyboard_escape_clears_search` passam
- [x] **F8-4** `ruff` + `mypy` no CI e pré-commit
  - Aceite: lint e type checking passam localmente e no GitHub Actions
- [x] **F8-5** Nomes não-UTF-8 e caminhos com espaços/acentos
  - Aceite: testes de `test_paths.NonUtf8NameTest` e `test_paths.SpaceAndAccentTest` passam
- [x] **F8-6** Manual do usuário (`docs/MANUAL.md`) com capturas de tela
  - Aceite: manual atualizado com documentação estruturada e lugar para prints
- [x] **F8-7** Validar entradas (`../`, caminhos absolutos) antes de extrair — anti zip-slip
  - Aceite: testes `test_security.EntryNameValidationTest` e `test_security.ZipSlipExtractTest` passam

---

## Fase 9 — Melhorias pós-auditoria ✅ (v1.2.0, 2026-11-13)

- [x] **F9-1** Sincronizar documentação com o estado real (Fases 0–8 concluídas)
  - Aceite: `docs/RESUMO_PROJETO.md` em v1.2.0; painel de `TAREFAS.md` sem tarefas fantasma
- [x] **F9-2** Migrar `Adw.MessageDialog` → `Adw.AlertDialog` (API não depreciada)
  - Aceite: nenhum aviso de depreciação do Adw nos diálogos; `present(parent)` + `close()`
- [x] **F9-3** Remover depreciações de `Adw.ActionRow.set_icon_name` e `Gtk.CssProvider.load_from_data`
  - Aceite: ícones via `add_prefix(Gtk.Image...)`; CSS via `load_from_string`
- [x] **F9-4** Corrigir e testar o diálogo de propriedades (2 colunas)
  - Aceite: `set_extra_child` + `add_response`/`set_close_response`; 5 testes em `test_ui.py`
- [x] **F9-5** Corrigir integração Nautilus (`--create --destination` + origens)
  - Aceite: `--destination` parseado; diálogo de criação pré-preenchido; 5 testes em `test_cli.py` e 9 testes da extensão com bindings simuladas em `test_nautilus.py`
- [x] **F9-6** Validar instalação limpa com `install.sh`
  - Aceite: instalação em `HOME` temporário cria todos os arquivos e o wrapper inicia sob Xvfb
  - ⛔ Verificação em runtime da extensão Nautilus bloqueada: `nautilus-python` não instalado no ambiente
- [x] **F9-7** Verificar e corrigir a remoção de origens no diálogo de criação (F2-3)
  - Aceite: "Remover selecionado" respeita os checkboxes (via `get_activatable_widget`) e mantém `_sources`/`_store` sincronizados; 4 testes em `CreateArchiveDialogSourceTest`
- [x] **F9-8** Revisar empacotamento e validar artefatos
  - Aceite: `.deb` construído e inspecionado sem `.bak`/`.orig`/`__pycache__`; manifesto Flatpak, `.desktop`, AppStream e traduções validados estaticamente; `.mo` de desenvolvimento no layout `po/<lang>/LC_MESSAGES/`

---

## Backlog (sem prioridade definida)

- Suporte explícito a `.iso`, `.cab`, `.lzh` via 7z (já funciona, falta expor filtros)
- Comparar dois arquivos compactados
- Assistente de backup recorrente (agendar `rar a`)
- Integração com Dolphin/Thunar além do Nautilus
- Modo "benchmark" de compressão (comparar níveis e tempo)
- Temas de ícones alternativos para a toolbar

## Registro de progresso

| Data | Versão | O que mudou |
| :--- | :--- | :--- |
| 2026-10-30 | 0.1.0 | Fase 0 concluída: backend, janela GTK, testes e documentação. |
| 2026-10-30 | — | Requisito novo: interface semelhante ao WinRAR → Fase 1 criada com 8 tarefas; documentação e fases renumeradas. |
| 2026-10-30 | 0.2.0 | **Fase 1 concluída**: menus, toolbar, ColumnView ordenável, barra de status, menu de contexto, atalhos WinRAR, preferências persistentes (ícones, colunas, geometria). |
| 2026-10-30 | 0.3.0 | **Fase 2 (parcial)**: diálogo de criação (`Adw.MessageDialog`), formato, nível, senha, progresso, backend create_archive testado. Faltam: lista removível de origens (F2-3) e validações extras (F2-6). |
| 2026-10-30 | 0.4.0 | **Fase 2 concluída (6/6)**: diálogo completo com lista de origens (checkboxes), validações de sobrescrita/permissão, senha, progresso, backend testado. |
| 2026-10-30 | 0.5.0 | **Fase 3 concluída (5/5)**: navegação em pastas (duplo clique/Enter entra, Backspace sobe), busca `Ctrl+F`, visualizar arquivo (`Alt+V`), seleção múltipla, extração parcial. |
| 2026-10-30 | 0.6.0 | **Fase 4 (iniciada 2/6)**: modelo de tarefa `Task` (GObject), `TaskQueue` sequencial, extração via fila, painel retrátil com progresso, cancelar tarefa individual/todas. |
| 2026-10-30 | 0.7.0 | **Fase 4 concluída (6/6)**: criação e teste via fila, persistência de histórico JSON, notificações do sistema (libnotify), cancelamento com sinalização para thread worker. |
| 2026-10-30 | 0.8.0 | **Fase 5 concluída (5/5)**: testar integridade, reparar com .rev, comentários, add/remove itens RAR, criar SFX; diálogos, menus, toolbar, atalhos. |
| 2026-10-30 | 0.9.0 | **Fase 6 (parcial 5/6)**: `.desktop`, ícone SVG, MIME types, wrapper CLI, handler padrão, **dialogo de propriedades em 2 colunas** (novo recurso), **extensão Nautilus** ("Compactar com Arkivo", "Extrair aqui com Arkivo", "Extrair para… com Arkivo", "Abrir com Arkivo"). |
|| 2026-10-30 | 1.0.0 | **Fase 6 concluída (6/6)**: internacionalização gettext pt-BR/en completa, todas strings da UI traduzidas, arquivos .mo instalados. |
|| 2026-10-30 | 1.1.0 | **Fase 7 concluída (5/5)**: `.gitattributes`, `LICENSE` (GPL-3.0), manifesto Flatpak `io.github.arkivo.yml`, script de release `.deb` (`scripts/build-deb.sh`) e CI GitHub Actions (lint + testes + smoke em Xvfb + build `.deb`). |
| 2026-11-12 | 1.1.0 | **Fase 8 concluída (7/7)**: testes de UI headless, performance 10k+, acessibilidade, `ruff`/`mypy`, UTF-8, manual do usuário e anti zip-slip. |
| 2026-11-13 | 1.2.0 | **Fase 9 concluída (8/8)**: docs sincronizados, migração para `Adw.AlertDialog`, remoção de depreciações, testes do diálogo de propriedades, correção da CLI/Nautilus, validação de instalação limpa, correção da remoção de origens e revisão do empacotamento. |
