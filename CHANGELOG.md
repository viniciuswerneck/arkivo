# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/)
e versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]

### Adicionado

- **Fase 4 — Fila de tarefas e cancelamento (iniciada):**
  - Modelo `Task` (GObject) com propriedades: id, tipo, status, progresso, mensagem.
  - `TaskQueue` com execução sequencial, callbacks para UI.
  - Extração de arquivos agora usa a fila de tarefas.
  - Painel retrátil de tarefas (mostra/oculta automaticamente) com barra de progresso por tarefa.
  - Cancelamento de tarefa individual e "Cancelar todas".
  - Limpeza de tarefas concluídas.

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
