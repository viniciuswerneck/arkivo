# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/)
e versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [1.2.1] — 2026-11-14

### Documentação

- **Plano de melhorias do Arkivo** (`docs/PLANO_MELHORIAS.md`): diagnóstico
  verificado no código e plano priorizado em cinco fases — 11 (robustez do
  núcleo), 12 (arquitetura e dívida técnica), 13 (testes e CI), 14 (UX e
  produto) e 15 (distribuição e docs). As Fases 11–13 foram registradas em
  `TAREFAS.md` (23 tarefas planejadas).
- Documentação sincronizada: comandos de instalação por distro no manual
  (`pacman` para Arch, `zypper` para openSUSE) e estados coerentes sobre o
  runtime do Nautilus em `AUDIT_RESIDUAL_UNKNOWNS.md` e
  `docs/RESUMO_PROJETO.md`.
- O manual agora separa as duas verificações do Nautilus: o **runtime**
  (`libnautilus-python.so`, o que carrega a extensão) e as **bindings**
  (typelib GObject) — conferir só o typelib dava um falso positivo, que era
  exatamente o defeito corrigido nesta entrega.

### Corrigido

- **`install.sh --no-prompt` abortava a instalação** (regressão): as perguntas
  eram feitas antes de a opção ser lida, e o `read` devolvia erro em EOF — o
  `set -euo pipefail` encerrava o script com **código 1** no meio da instalação,
  sem gerar traduções, sem atualizar os caches e sem imprimir "Instalação
  concluída!". A opção agora é lida antes de qualquer pergunta e toda leitura
  é tolerante a EOF.
- **O instalador detectava o typelib, não o runtime do Nautilus**: um sistema
  com `gir1.2-nautilus-4.1` mas sem `python3-nautilus` (pacotes separados)
  passava pelo teste, não recebia aviso e continuava sem a extensão carregar —
  o menu de contexto nunca aparecia. Agora o instalador procura o carregador
  Python (`libnautilus-python.so`) nos diretórios de extensão do Nautilus,
  usando o gerenciador de pacotes como segunda fonte de verdade.
- **O instalador tentava instalar pacotes sem privilégios**: sem `sudo`, o
  gerenciador de pacotes era executado como usuário comum e a instrução
  manual também saía inútil. Agora root, `sudo` e `doas` são reconhecidos e,
  sem auxiliar disponível, o instalador apenas orienta o usuário a executar o
  comando **como root** — em vez de imprimir uma receita que falha com
  "permissão negada".
- **A distro era inferida pela ordem dos comandos disponíveis**: uma máquina
  com `apt-get` e `dnf` recebia o pacote Debian no Fedora. Agora a distro vem
  de `ID`/`ID_LIKE` em `/etc/os-release`, com a inferência como reserva.
- **As instruções sem gerenciador de pacotes citavam `sudo` incondicionalmente**:
  em um sistema sem `sudo` (mas com `doas`) ou já executando como root, a
  receita apontava para um auxiliar inexistente. Agora as alternativas seguem o
  privilégio disponível e, sem auxiliar, pedem execução **como root**.
- **A entrada do menu de aplicativos usava `Exec=arkivo`**: com um
  `XDG_BIN_HOME` customizado — ou sem `~/.local/bin` no `PATH` da sessão — o
  `TryExec=arkivo` escondia a entrada. O instalador voltou a gravar o caminho
  absoluto (`Exec=<dir>/arkivo %F`) e a remover a entrada legada
  `arkivo.desktop`, que duplicava o item ao atualizar uma instalação antiga.
- **A extensão do Nautilus não achava o Arkivo em instalação de sistema**: o
  launcher só procurava `~/.local/bin/arkivo` e caía em `python3 -m arkivo` —
  que o `.deb` não torna importável. Em uma instalação via `.deb` (wrapper em
  `/usr/bin/arkivo`), as quatro ações do menu falhavam. Agora a resolução
  considera a instalação por usuário, o `PATH` e `/usr/bin/arkivo`.
- **O fallback do `MenuItem` da extensão mascarava erros reais**: qualquer
  `TypeError` do construtor era tratado como recusa de `tip`/`icon` e
  reexecutado com menos argumentos — escondendo um erro sem relação com
  essas propriedades. Agora só a recusa de `tip`/`icon` (que o PyGObject
  nomeia na mensagem) dispara o fallback; o resto é propagado.

- **Extensão do Nautilus não aparecia no menu de contexto** (regressão crítica):
  a extensão exigia a API `3.0` do GObject Introspection, mas o módulo C do
  `nautilus-python` já fixa o namespace em `4.0`/`4.1` **antes** de carregar
  o `.py` da extensão. Exigir `3.0` levantava `ValueError`, engolido pelo
  `except`, e deixava a extensão inerte — nenhum item de menu aparecia no
  Nautilus 43+ (Ubuntu 24.04+). Agora a versão da API é descoberta
  automaticamente (`4.1` → `4.0` → `3.0`) e as assinaturas dos providers
  aceitam tanto `(files)` (API 4.x) quanto `(window, files)` (API 3.x).
  O item **"Extrair aqui com Arkivo"** passa a aparecer como esperado.

### Alterado

- `install.sh`: a detecção das bindings do Nautilus aceita as APIs 4.1, 4.0 e
  3.0 (antes só testava 3.0, o que gerava aviso falso em sistemas modernos) e
  instala o pacote correto por distro — `python3-nautilus` no Debian/Ubuntu,
  `nautilus-python` no Fedora/Arch/openSUSE — usando `sudo` quando necessário.
- `install.sh`: a mensagem final orienta a reiniciar o **Nautilus**
  (`nautilus -q`) em vez do Shell GNOME, pois é o próprio Nautilus que
  constrói o menu de contexto.
- `scripts/build-deb.sh`: o `.deb` declara `python3-nautilus` em `Recommends`,
  para que a extensão funcione em uma instalação funcional do pacote.
- Extensão do Nautilus: `tip` e `icon` do `MenuItem` (descontinuados na API
  4.x) são aplicados apenas quando suportados.

### Qualidade

- 24 novos testes comportamentais em `tests/test_install_script.py`: o
  instalador é executado de verdade, em um `HOME` temporário e com um `PATH`
  hermético de binários instrumentados, o que permite verificar qual pacote
  é escolhido em cada distro e qual comando é executado — em vez de apenas
  procurar strings no texto do script. O `id` também é instrumentado, para
  que a suíte tenha o mesmo resultado executada por root ou por usuário
  comum, e as consultas de pacote validam **qual** pacote foi consultado.
- 12 testes de regressão em `tests/test_nautilus.py` cobrindo a compatibilidade
  da extensão com a API 3.x e 4.x do Nautilus e a detecção de dependências do
  instalador.
- 4 testes novos cobrem a resolução do executável do Arkivo (instalação por
  usuário, pelo `PATH` e sistema) e o fallback do `MenuItem` da extensão.
- Validação em runtime real: com `python3-nautilus` instalado, o log do
  Nautilus 50.2.2 confirma o carregamento da extensão
  (`nautilus_python_load_file: arkivo-nautilus`) e o registro de
  `ArkivoExtension` como `MenuProvider`.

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
