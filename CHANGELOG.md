

- **Fase 8 — Qualidade (concluída 7/7):**
  - Testes de UI headless com Xvfb (abrir, listar, extrair, criar) via `test_ui.py` — 27 testes passam em ambiente headless
  - Teste de 10k+ entradas e performance da `ColumnView` — `test_fill_list_ten_thousand_items` confirma < 5s para 10.000 itens
  - Acessibilidade: `accessible-label`, navegação por teclado e foco visível — testes de papel acessível e atalho Escape
  - `ruff` + `mypy` no CI e pré-commit — lint e type checking configurados e passando
  - Nomes não-UTF-8 e caminhos com espaços/acetos — suporte completo com testes integrados
  - Manual do usuário (`docs/MANUAL.md`) com estrutura completa e lugar para capturas de tela
  - Validar entradas contra traversal zip-slip — defesa contra `../` e caminhos absolutos em extração

# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/)
e versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]

- **Fase 8 — Qualidade (concluída 7/7):**
  - Testes de UI headless com Xvfb (abrir, listar, extrair, criar) via `test_ui.py` — 27 testes passam em ambiente headless
  - Teste de 10k+ entradas e performance da `ColumnView` — `test_fill_list_ten_thousand_items` confirma < 5s para 10.000 itens
  - Acessibilidade: `accessible-label`, navegação por teclado e foco visível — testes de papel acessível e atalho Escape
  - `ruff` + `mypy` no CI e pré-commit — lint e type checking configurados e passando
  - Nomes não-UTF-8 e caminhos com espaços/acetos — suporte completo com testes integrados
  - Manual do usuário (`docs/MANUAL.md`) com estrutura completa e lugar para capturas de tela
  - Validar entradas contra traversal zip-slip — defesa contra `../` e caminhos absolutos em extração



### Adicionado

- **Fase 6 — Integração com o desktop (concluída 6/6):**
  - Arquivo `.desktop` (`data/arkivo.desktop`) com `MimeType` para RAR, ZIP, 7z, tar, gzip, bzip2, xz, lzma, compress.
  - Ícone SVG próprio (`data/arkivo.svg`) instalado em `~/.local/share/icons/hicolor/scalable/apps/`.
  - Wrapper script `arkivo` instalado em `~/.local/bin/` para execução via CLI e `.desktop`.
  - Arquivo MIME package (`arkivo.xml`) registra tipos e magic bytes; `update-mime-database` atualiza cache.
  - `xdg-mime` define Arkivo como handler padrão para `application/vnd.rar`, `application/zip`, `application/x-7z-compressed`, `application/x-tar`.
  - Integração GTK: `Gio.ApplicationFlags.HANDLES_OPEN` já implementado; `do_open()` carrega arquivo passado por argumento.
  - **Extensão Nautilus** (`data/arkivo-nautilus.py`) instalada em `~/.local/share/nautilus-python/extensions/`:
    - "Compactar com Arkivo" — cria novo arquivo com itens selecionados (arquivos/pastas).
    - "Extrair aqui com Arkivo" — extrai arquivos na pasta atual.
    - "Extrair para… com Arkivo" — escolhe pasta de destino.
    - "Abrir com Arkivo" — abre arquivo no Arkivo para visualizar.
    - Funciona em arquivos, pastas e clique no fundo da janela.
  - **Internacionalização (i18n) completa** com gettext:
    - Infraestrutura `src/arkivo/i18n.py` com suporte a pt_BR/en.
    - Todas as strings da UI marcadas com `_()` (menus, toolbar, diálogos, status, notificações).
    - Arquivos `.po`/`mo` para pt_BR e en instalados em `~/.local/share/locale/`.
    - Detecção automática de idioma via `LANG` / `locale`.

- **Fase 5 — Manutenção de arquivos (concluída):**
  - Teste de integridade (`rar t` / `7z t`) via fila de tarefas com relatório de progresso.
  - Reparação de arquivos RAR (`rar r`) com suporte a volumes de recuperação `.rev`.
  - Visualização e edição de comentários de arquivo (`rar c` / `-z` via arquivo temporário).
  - Adição (`rar a`) e remoção (`rar d`) de itens em arquivos RAR existentes.
  - Criação de arquivos auto-extraíveis (SFX) com `rar a -sfx[module]`.
  - Diálogos dedicados: Reparar, Comentário, Criar SFX; confirmação para exclusão.
  - Integração na UI: menus, toolbar (ícones: Reparar, SFX), atalhos (Alt+R, Alt+C, Alt+S), menu de contexto.

- **Fase 4 — Fila de tarefas e cancelamento (concluída):**
  - Modelo `Task` (GObject) com propriedades: id, tipo, status, progresso, mensagem, timestamp.
  - `TaskQueue` com execução sequencial, callbacks para UI, persistência de histórico em JSON.
  - Extração, criação e teste de integridade agora usam a fila de tarefas.
  - Painel retrátil de tarefas (mostra/oculta automaticamente) com barra de progresso por tarefa.
  - Cancelamento de tarefa individual e "Cancelar todas" com sinalização para thread worker.
  - Limpeza de tarefas concluídas.
  - Histórico de tarefas persistido em `~/.local/state/arkivo/tarefas.json` (máx. 100 entradas).
  - Notificação do sistema (libnotify) ao concluir tarefas com janela em segundo plano.

- **Fase 3 — Seleção e extração parcial:**
  - Navegação em pastas (duplo clique/Enter entra, Backspace sobe).
  - Busca `Ctrl+F` com `Gtk.SearchEntry` + `Gtk.FilterListModel`.
  - Visualizar arquivo (`Alt+V`): extrai para temporário e abre com `xdg-open`.
  - Seleção múltipla + extração parcial via `backend.extract(members=...)`.

- **Fase 2 — Criar arquivos pela interface:**
  - Diálogo "Novo arquivo" (`Ctrl+N`) com `Adw.MessageDialog`.
  - Formato (RAR/ZIP/7z/tar.gz/tar.bz2/tar.xz), nível 0–5, extensão automática.
  - Lista de origens com checkboxes (Adicionar arquivo/pasta, Remover selecionado).
  - Senha opcional com confirmação e aviso se RAR sem binário `rar`.
  - Progresso no diálogo com barra de status.
  - Validações: arquivo existente (aviso sobrescrita), permissão de escrita, senhas coincidentes.

- **Fase 1 — Paridade visual com WinRAR:**
  - Menus clássicos (Arquivo, Comandos, Ferramentas, Favoritos, Opções, Ajuda).
  - Toolbar com 7 botões grandes rotulados (Adicionar, Extrair para, Testar, Ver, Excluir, Localizar, Assistente).
  - Lista em `Gtk.ColumnView` com 6 colunas ordenáveis (Nome, Tamanho, Compactado, Modificado, CRC32, Método).
  - Barra de status com contagem de itens, tamanho total, seleção, taxa e progresso inline.
  - Menu de contexto (botão direito) com 9 ações.
  - Atalhos fiéis ao WinRAR: `Alt+A/E/T/V/W`, `Del`, `Ctrl+F`, `F5`, `Ctrl+O/N/W/Q`, `Backspace`, `Enter`.
  - Preferências persistentes (JSON em `~/.config/arkivo/config.json`): ícones grandes/pequenos, colunas visíveis, geometria da janela.

- **Extras:**
  - Splash screen com `splash.jpeg` (1.8s na inicialização).
  - Ícone personalizado instalado no tema hicolor (16–512px).
  - `.desktop` + associações MIME (RAR, ZIP, 7z, tar, gzip, bzip2, xz).
  - Créditos **WerneckLab** no AboutDialog e README.
  - Script `install.sh` para instalação local.

- Documentação: `AGENTS.md`, `TAREFAS.md`, `docs/PLANO_DE_ACAO.md`, `docs/ARQUITETURA.md`, `docs/DESIGN.md`, `CONTRIBUTING.md`, `SECURITY.md`.

- **Fase 7 — Empacotamento e distribuição (concluída 5/5):**
  - `.gitattributes` na raiz do repositório (regras de exportação para arquivos de release).
  - `LICENSE` (GPL-3.0-or-later) já presente no repositório.
  - Manifesto Flatpak `io.github.arkivo.yml` (sem empacotar `rar`, trialware).
  - Script de release `.deb`: `scripts/build-deb.sh` (gera `dist/arkivo_<versão>_all.deb`).
  - CI GitHub Actions (`.github/workflows/ci.yml`): lint (ruff + mypy), testes backend em Xvfb, smoke test da janela, build do `.deb` e upload do artefato.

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
