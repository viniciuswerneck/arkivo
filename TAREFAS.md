# Arkivo — Lista Única de Tarefas

> **Fonte da verdade do progresso.** Toda tarefa concluída deve ser marcada aqui
> **na mesma alteração** que a implementa, junto com o `CHANGELOG.md`.
> Última atualização: **2026-12-13** · versão atual: **v1.3.0**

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
| 10 | Correções pós-1.2.0 | 2 | **2** |
| 11 | Robustez do núcleo (P0) | 15 | **15** |
| 12 | Arquitetura e dívida técnica (P1) | 8 | **8** ✅ |
| 13 | Testes e CI (P1) | 7 | **7** ✅ |
| 16 | Paridade de fluxo com o WinRAR (P1) | 12 | **11** |
| **Total** | | **107** | **106 (99%)** |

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

## Fase 10 — Correções pós-1.2.0

- [x] **F10-1** Corrigir a extensão do Nautilus para a API 4.x (Nautilus 43+)
  - Aceite: a extensão carrega com `Nautilus 4.x` **e** `3.x`; o menu de contexto
    mostra "Extrair aqui com Arkivo"; `install.sh` instala o pacote correto
    (`python3-nautilus` no Debian/Ubuntu, `nautilus-python` no Fedora/Arch).
  - ✅ Diagnóstico: `gi.require_version("Nautilus", "3.0")` levantava `ValueError`
    porque o módulo C do `nautilus-python` já fixa o namespace em 4.0/4.1 antes
    de carregar o `.py` — a extensão caía no fallback inerte.
  - ✅ Versão da API descoberta automaticamente (4.1 → 4.0 → 3.0); assinaturas
    dos providers aceitam `(files)` e `(window, files)`.
  - ✅ `install.sh` detecta 4.1/4.0/3.0 e instala o pacote correto por distro,
    com `sudo` quando necessário.
  - ✅ 12 testes de regressão; menu e flags de CLI validados com as bindings
    reais do Nautilus 4.1.
  - ✅ **Validado em runtime real**: `python3-nautilus` instalado, log do
    Nautilus 50.2.2 confirmando `nautilus_python_load_file: arkivo-nautilus`
    e `nautilus_python_object_get_type: ArkivoExtension` — o menu de contexto
    com "Extrair aqui com Arkivo" está ativo.
- [x] **F10-2** Criar, listar e extrair `.tar.gz`/`.tar.bz2`/`.tar.xz`
  - Aceite: arquivo criado pelo diálogo abre mostrando o conteúdo do tar e
    extrai idêntico ao original; cancelar não deixa arquivo parcial
  - ✅ `tarfile` da biblioteca padrão no lugar do `7z` (que falhava com
    `E_INVALIDARG` ao criar e listava só `x.tar` ao abrir); 6 testes em
    `tests/test_backend.py::CompressedTarTest`

---

## Fase 11 — Robustez do núcleo (P0)

> Especificação completa em [`docs/PLANO_MELHORIAS.md`](docs/PLANO_MELHORIAS.md) §3.
> Defeitos e riscos verificados no código; nenhum item aqui é especulativo.

- [x] **F11-1** Detectar o runtime do Nautilus, não apenas o typelib
  - Aceite: com o typelib presente mas sem `libnautilus-python.so`, o
    instalador avisa e oferece o pacote correto; com o runtime presente, não avisa
  - ✅ O instalador agora procura o carregador Python do Nautilus
    (`libnautilus-python.so`) nos diretórios de extensão, com o gerenciador de
    pacotes como segunda fonte de verdade. O typelib sozinho **não** basta —
    `gir1.2-nautilus-4.1` e `python3-nautilus` são pacotes separados.
  - ✅ Coberto por `tests/test_install_script.py` (execução real do instalador)
- [x] **F11-2** `--no-prompt` não pode abortar a instalação
  - Aceite: `install.sh --no-prompt` em `HOME` temporário termina com código 0
    e imprime "Instalação concluída!", mesmo sem as bindings presentes
  - ✅ A opção é lida **antes** de qualquer pergunta e todo `read` é tolerante
    a EOF (`read ... || REPLY=n`). Antes, `install.sh --no-prompt` terminava
    com **código 1** no meio da instalação quando as bindings faltavam.
- [x] **F11-3** Privilégios (root/sudo/doas) e detecção de distro por `/etc/os-release`
  - Aceite: teste por família (Debian/Ubuntu, Fedora, Arch, openSUSE) confirma
    pacote e auxiliar de privilégio; sem auxiliar, nenhuma tentativa privilegiada
  - ✅ A distro vem de `ID`/`ID_LIKE` (com a detecção por comando como
    reserva); root, `sudo` e `doas` são suportados e, sem auxiliar, o
    instalador apenas instrui o usuário a executar o comando **como root**
    em vez de tentar o comando privilegiado (que falharia com "permissão
    negada").
  - ✅ A entrada do menu de aplicativos usa o caminho absoluto do wrapper
    (`Exec=<dir>/arkivo %F`) e a entrada legada `arkivo.desktop` é removida,
    evitando que o `TryExec` esconda o item ou que a atualização duplique a
    entrada.
  - ✅ A extensão do Nautilus resolve o executável em qualquer instalação:
    por usuário (`~/.local/bin`), pelo `PATH` (onde o `.deb` instala
    `/usr/bin/arkivo`) ou, em último caso, pelo módulo Python.
- [x] **F11-4** A extensão não pode mais falhar em silêncio
  - Aceite: aviso via `logging` no caminho de fallback, honrando
    `NAUTILUS_PYTHON_DEBUG`; o módulo ainda importa
  - ✅ Sem bindings (ou sem `gi`), a extensão continua importando e inerte,
    mas registra um aviso no logger `arkivo-nautilus` com o motivo e os
    pacotes a instalar. Com `NAUTILUS_PYTHON_DEBUG` definido, o logger passa
    a DEBUG com handler próprio e o aviso traz o traceback. Também viraram
    aviso: o comando `arkivo` não encontrado (caindo em `python3 -m arkivo`)
    e falha ao iniciar o Arkivo (antes, exceção engolida pelo Nautilus).
    Manual com a receita para diagnosticar.
- [x] **F11-5** Abrir e recarregar arquivo sem travar a UI
  - Aceite: `list_entries`/`extract` nunca rodam na thread do GTK; com backend
    lento simulado, `load_archive` retorna imediatamente e a lista é preenchida
    quando a thread termina
  - ✅ `load_archive` lista numa thread e mostra "Abrindo nome…"; recarregar
    (F5, depois de adicionar ou gravar) usa o mesmo caminho e restaura a
    pasta atual ao terminar. Uma abertura superada por outra, ou pelo
    fechamento do arquivo, é descartada. Se abrir falhar, o arquivo anterior
    continua usável (antes, as cópias de "Ver" e a senha dele já tinham sido
    apagadas). "Ver", aninhados, conferir senha e arrastar já rodavam em
    thread; extrair, testar e criar vão pela fila. Em vez do `async_ops.py`
    sugerido no plano, o padrão ficou no próprio método (marcador + `idle_add`).
- [x] **F11-6** Abrir arquivo protegido (pedido de senha)
  - Aceite: arquivo cifrado pede a senha, lista com a senha correta, falha de
    forma clara com a errada; a senha fica só na sessão
  - ✅ Nomes criptografados (RAR `-hp`, 7z `-mhe`): a senha é pedida ao abrir.
    Só o conteúdo cifrado (RAR, ZIP, 7z): a lista abre e a senha é pedida ao
    extrair, ver, testar ou arrastar um item cifrado, e é conferida na hora
    testando o menor item cifrado. Senha errada diz "Senha incorreta" e
    pergunta de novo; cancelar não faz nada. A senha fica em memória, por
    arquivo (o externo e um aninhado têm cada um a sua), e é esquecida ao
    fechar ou trocar de arquivo, ou se uma operação falhar por senha. Novos
    `backend.PasswordError`, `Entry.encrypted`, `needs_password` e
    `check_password`. A CLI (`--extract-here`, `--extract-to-folder`,
    `--extract`) espera a senha antes de extrair.
- [x] **F11-7** Senha fora da linha de comando
  - Aceite: durante extração de arquivo cifrado, `ps` não contém a senha
  - ✅ Verificado por binário: `unrar` e `7z` sem `-p` leem a senha da
    entrada padrão (listar, extrair, testar); `rar a -p`/`-hp` e `7z a -p`
    sem valor também, sem pedir confirmação quando não há terminal. A
    variável `RAR` não funciona no `unrar` 7.x. Todos os binários rodam numa
    sessão nova (`start_new_session`), sem terminal, então nada pergunta no
    terminal de onde o app foi aberto; sem senha, `-p-` (nunca perguntar) e
    entrada vazia. Senha com quebra de linha é recusada. Sem risco residual
    conhecido. `test_ps_does_not_show_password_during_extraction` varre
    `/proc/*/cmdline` durante uma extração real.
- [x] **F11-8** Cancelamento robusto
  - Aceite: cancelar um `7z x` longo encerra o processo dentro do período de
    carência, marca a tarefa como cancelada e inicia a próxima
  - ✅ O cancelamento só era visto quando o binário imprimia uma linha: um
    processo calado (o `7z x` passa longos trechos sem quebrar linha) rodava
    até o fim e a operação terminava "com sucesso"; um que ignorasse SIGTERM
    prendia a fila. Agora a saída é lida numa thread, o pedido é verificado a
    cada 0,1 s e o grupo de processos recebe SIGTERM, 2 s de carência e
    SIGKILL; a função só retorna depois que o processo saiu. Novo
    `backend.CancelledError`. Testes com processo calado, com processo que
    ignora SIGTERM e cria filho, e na fila da janela (cancelada → próxima).
- [x] **F11-9** CLI: todos os arquivos e opções inválidas
  - Aceite: `arkivo --extract-here a.zip b.zip` extrai os dois uma vez cada;
    opção inválida imprime o uso e sai com código ≠ 0
  - ✅ `parse_args` valida tudo antes do GTK (opção inválida, duas ações,
    `--destination` sem valor ou sem `--create`, extrair sem arquivo → uso
    + código 2); `--help`, `--version` e `--`. Com o Arkivo já aberto, a
    linha de comando inteira chega à instância (`HANDLES_COMMAND_LINE`),
    com caminhos relativos ao diretório de quem chamou; antes só os arquivos
    passavam e "Extrair aqui" pelo Nautilus, com o app aberto, não extraía.
    Extrações vão para uma fila na aplicação: um arquivo por vez, o próximo
    só depois que o pedido do anterior terminou (`on_done`) ou ele não abriu
    (`on_fail` novo em `load_archive`); a senha conferida vai com a tarefa.
    Sem opção, cada arquivo abre na sua janela. A extensão do Nautilus manda
    todos os arquivos numa chamada só (antes, um processo por arquivo, ao
    mesmo tempo).
- [x] **F11-10** Fila de tarefas consistente ao cancelar
  - Aceite: cancelar a tarefa em execução não inicia a próxima antes de o
    worker terminar; a tarefa continua `cancelled` (não vira `error`); nunca
    há duas tarefas `running` com limite 1; `cancel_all` não inicia nada depois
  - ✅ Só `finish_task` libera a fila; avisos atrasados são ignorados e a
    janela garante `finish_task` mesmo se o worker levantar outra exceção.
    Coberto por `tests/test_task_queue.py`. O processo cancelado ainda só
    para na próxima linha de saída (resolver em F11-8).
- [x] **F11-11** Nomes internos não podem virar opções dos binários
  - Aceite: extrair seletivamente itens chamados `-oX` e `@lista` de um ZIP e
    de um RAR grava os dois no destino; compactar um arquivo chamado `-sdel`
    o inclui no arquivo e não apaga a origem
  - ✅ Antes, compactar um arquivo chamado `-sdel` com 7z **apagava a
    origem**. Agora todo comando do 7z usa `--` e todo comando do rar/unrar
    usa `-@` (no unrar, `@nome` é lido como lista mesmo depois de `--`).
- [x] **F11-12** Comentário de arquivo RAR funcionando
  - Aceite: `set_comment` seguido de `get_comment` devolve o texto gravado,
    com teste; hoje `rar c -z@<tmp>` procura um arquivo chamado `@<tmp>` e falha
  - ✅ Gravar usa `-z<arquivo>`; ler usa `rar cw` (texto exato, UTF-8) ou,
    só com `unrar`, o bloco "Archive comment:" de `unrar lt`. Antes a leitura
    sempre vinha vazia. Coberto por `RarCommentTest` (acentos, linhas em
    branco, substituição e modo só-`unrar`).
- [x] **F11-13** Ações principais habilitadas quando aplicáveis
  - Aceite: teste de UI verifica, sem arquivo e com arquivo aberto + seleção,
    o estado de Adicionar, Ver, Localizar, Ícones grandes e Coluna: …; nenhuma
    ação real é substituída por placeholder de `FUTURE_ACTIONS`
  - ✅ Adicionar, Ver, Localizar, Ícones grandes e Coluna: … ficavam sempre
    cinza ("add" era sobrescrita pelo placeholder e as demais caíam num
    padrão `False`). Mudar a seleção também não recalculava os estados, então
    Ver/Excluir/Propriedades não reagiam ao clique. Coberto por
    `test_action_states_*` em `tests/test_ui.py`. Adicionar ainda abre
    "Novo arquivo"; adicionar ao arquivo aberto é a F16-1.
- [x] **F11-14** Extrair uma pasta de um RAR não pode extrair o arquivo inteiro
  - Aceite: extrair só `pasta` ou `pasta/` grava apenas essa pasta, mesmo com
    uma pasta de mesmo nome no diretório atual; `rar d … pasta/` não apaga o resto
  - ✅ Achado na F16-6. O `unrar x` lê como pasta de destino um nome terminado
    em `/` ou igual a uma pasta existente no diretório atual (com o app aberto
    na pasta pessoal, extrair `Documentos` de um RAR extraía tudo). Agora o
    unrar roda numa pasta vazia, com caminhos absolutos, e os nomes vão sem a
    barra final; o `rar d` também (com `pasta/` ele apagava todos os itens e o
    próprio `.rar`). Coberto por `FolderMemberSlashTest` e
    `test_folder_member_with_trailing_slash`.
- [x] **F11-15** Funcionar com o `unrar-free` (Debian/Ubuntu)
  - Aceite: com só `unrar-free` + `7z`, os testes de `tests/fixtures/rar`
    passam ou a interface explica o que instalar; o comentário de um RAR é
    lido também pelo `7z`
  - Achado na F13-7: o `unrar-free` não lê RAR5 (lista "Skipping" com nome
    ilegível). Listar e extrair sem senha funcionam porque o backend cai no
    `7z`, mas o `7z` do Ubuntu não decifra RAR ("Unsupported Method") e
    `get_comment` só usa `rar`/`unrar`. Hoje: senha dá erro genérico e o
    comentário vem vazio.
  - Pior que o previsto: com RAR5 comprimido, o `unrar-free` pula tudo e
    sai com código 0 — "extraía" sem gravar nada. Feito: `detect_tools`
    reconhece o `unrar-free` pelo destino do link (sem executá-lo) e o põe
    de lado (`Toolset.unrar_free`); o "Unsupported Method" do `7z` vira
    "instale o pacote 'unrar'"; o comentário é lido também pelo `7z`
    (`7z l -slt`). Cobertos por `UnrarFreeTest`, `SevenZipOnlyTest` e
    `SevenZipCommentParserTest`; no cenário só `unrar-free` + `7z`, os
    testes de `tests/fixtures/rar` passam (o de senha é pulado e o caso é
    conferido pela mensagem).

---

## Fase 12 — Arquitetura e dívida técnica (P1)

> Especificação completa em [`docs/PLANO_MELHORIAS.md`](docs/PLANO_MELHORIAS.md) §4.
> Depende da Fase 11 concluída (não refatorar um arquivo que ainda trava a UI).

- [x] **F12-1** Dividir `window.py` em módulos com responsabilidade única
  - Aceite: `window.py` ≤ 600 linhas, nenhum módulo novo > 400; todos os
    testes existentes passam sem alteração; cada módulo novo tem teste próprio
  - Feito: 3003 → 541 linhas. Dez mixins (`window_layout`, `_list`,
    `_tasks`, `_open`, `_navigation`, `_views`, `_commands`, `_dnd`,
    `_extract`, `_options`; o maior com 384 linhas), mais `window_common`
    (45) e `window_base` (204). A divisão foi feita pela árvore sintática,
    copiando cada método sem mudar o texto. Ficaram no `window.py` os
    métodos que usam nomes que os testes substituem
    (`_launch_default_app`, `ArchiveInfoDialog`, `ExtractDialog`), e por
    isso os 308 testes passaram **sem nenhuma alteração**. Tipos: anotar
    `self: ArkivoWindow` não é aceito pelo mypy (subclasse); os mixins
    herdam de `window_base.WindowBase` só em `TYPE_CHECKING` (em execução,
    `object`). Conferido plantando um erro num mixin (o mypy acusa).
    `tests/test_window_parts.py` tem um teste por módulo novo, incluindo
    um que garante que tudo que a base declara existe na janela real.
- [x] **F12-2** Acabar com o uso de API privada do backend
  - Aceite: nenhuma chamada a `_run`/parseadores privados fora de `backend.py`;
    existe API pública `test_archive` com teste
  - Feito: já não havia uso de `backend._*` fora do backend (o teste de
    integridade já usa `backend.test_archive`, coberto por `TestArchiveTest`).
    `tests/test_architecture.py` passa a garantir isso pela árvore sintática,
    junto com "backend/i18n/prefs não importam GTK" e "nada de
    `shell=True`".
- [x] **F12-3** `TaskQueue`: implementar de verdade a concorrência
  - Aceite: 3 tarefas com limite 2 rodam 2 em paralelo; cancelar uma não
    afeta as outras; o histórico JSON continua válido
  - Feito: `max_concurrent` era ignorado (uma tarefa por vez sempre). Agora
    `_fill_slots` começa pendentes, na ordem, enquanto houver vaga; uma
    cancelada ocupa a vaga até o worker terminar. A janela continua com
    limite 1 de propósito (mesmo arquivo). Histórico gravado de forma
    atômica; `get_task` público (a janela usava `_find_task`).
- [x] **F12-4** Resolver as ferramentas uma vez por sessão
  - Aceite: `shutil.which` no máximo uma vez por ferramenta por sessão
    (teste com contador); o aviso de ferramenta ausente continua correto
  - Feito: `detect_tools()` guarda o resultado (com trava, pois roda em
    threads); `refresh=True` procura de novo, e o `F5` da janela usa isso —
    quem instala o `rar` com o app aberto não precisa reiniciar. Teste com
    contador: 5 consultas → 3 `which`.
- [x] **F12-5** `prefs.py`: escrita atômica, esquema e chaves estáveis
  - Aceite: config corrompido não derruba o app; config antigo é migrado;
    renomear uma coluna na tradução não perde a preferência
  - Feito: valores inválidos voltam ao padrão (1.3.0); gravação atômica
    (temporário + `os.replace`); esquema versão 2 (`SCHEMA_VERSION`) com
    `_migrate` — a v1 guardava as colunas pelo título em português ("Tamanho")
    e agora usa ids estáveis (`size`, `crc`...); config de versão mais nova
    aproveita o que reconhece. Achado: a ação `show-column` era registrada
    sem parâmetro, então os itens "Coluna: …" do menu **nunca funcionaram**;
    corrigido, e o aviso mostra o título traduzido, não a chave. Os testes de
    interface também passaram a usar um config temporário (antes podiam
    gravar no `~/.config/arkivo` real).
- [x] **F12-6** Fazer o idioma realmente mudar
  - Aceite: um teste troca o idioma em tempo de execução e verifica que uma
    string já importada por outro módulo passa a ser traduzida — ou a API morta
    é removida e não resta chamador
  - Feito: `i18n._` e `ngettext` viraram funções que consultam a tradução em
    vigor na hora da chamada (antes eram o `gettext` do idioma carregado na
    importação). `RuntimeLanguageTest` troca en ↔ pt_BR e confere frases de
    `archive_info_dialog` e do backend. Textos já desenhados em widgets só
    mudam ao recriar a janela (fica para o diálogo de Preferências, F12-7).
- [x] **F12-8** Mensagens de erro do backend traduzíveis
  - Achado na 1.3.0: a interface em inglês está completa, mas as ~70
    mensagens de erro de `backend.py` (senha incorreta, arquivo bloqueado...)
    continuam só em português, porque o backend não usa `_()`.
  - Aceite: com o sistema em inglês, um erro do backend aparece em inglês;
    `backend.py` continua sem importar GTK
  - Feito: 62 mensagens do `backend.py` passaram por `_()` (f-strings viraram
    `_("… {path}").format(...)`; o "excluir/renomear" de curinga virou duas
    frases completas, para traduzir direito), incluindo os motivos de entrada
    insegura e as classes `CancelledError`/`PasswordError`. Tradução em
    inglês de todas; catálogo com 334 frases. Teste confere que, em inglês,
    `check_new_name("")` diz "Enter a name.". A saída crua do `rar`/`7z`
    continua como o binário escreve.
- [x] **F12-7** Diálogo de Preferências
  - Aceite: abre pelo menu, persiste entre execuções e a janela reflete a
    mudança sem reiniciar
  - Feito: `preferences_dialog.py` (`Adw.PreferencesDialog`), em Opções →
    Preferências e `Ctrl+,`: ícones grandes, colunas, itens ocultos no
    navegador (novo, `show_hidden`) e idioma (`language`: sistema, pt_BR, en).
    Ícones, colunas e ocultos mudam na hora; o idioma é aplicado por
    `i18n.apply_language` no início (`app.main`), antes de qualquer texto —
    o diálogo avisa que vale na próxima abertura. Teste: abre pela ação,
    muda cada opção, confere a janela, o config gravado e uma janela nova.

---

## Fase 13 — Testes e CI (P1)

> Especificação completa em [`docs/PLANO_MELHORIAS.md`](docs/PLANO_MELHORIAS.md) §5.

- [x] **F13-1** Testes unitários da fila de tarefas
  - Aceite: `tests/test_task_queue.py` cobre ordem, cancelamento, sinalização,
    histórico e concorrência — sem depender de GTK
  - Feito: 14 testes (só GObject): ordem e sequência exata de sinais,
    progresso, limite inválido, histórico (só encerradas, ida e volta,
    limite de 100, sem temporários), limpar concluídas, 3 tarefas com
    limite 2, cancelar uma sem afetar as outras e workers em threads de
    verdade (barreira). Achado: um histórico com itens que não são objetos
    (`[1, 2]`) **impedia o app de abrir** — agora são ignorados.
- [x] **F13-2** Testes de preferências e de i18n
  - Aceite: `tests/test_prefs.py` e `tests/test_i18n.py` existem; a suíte falha
    se a atomicidade ou a migração forem quebradas
  - Feito: `test_prefs.py` (12 testes) e `test_i18n.py` (troca em execução,
    preferência de idioma, erros do backend, diretório de locale).
    Conferido por mutação: gravar sem temporário → 2 erros; tirar a
    migração → 1 falha.
- [x] **F13-3** Testes headless dos diálogos de manutenção
  - Aceite: SFX, reparo e comentário têm cobertura automatizada
  - Feito: `tests/test_maintenance.py` (10 testes) clica nos botões de
    verdade e confere o resultado no disco. Os testes acharam quatro
    defeitos, corrigidos: (1) o `Adw.AlertDialog` fecha ao clicar, e o
    trabalho rodava dentro do diálogo já fechado — progresso, sucesso e erro
    nunca apareciam; agora o diálogo só coleta as opções e a operação vai
    para a fila de tarefas, com erro em diálogo e sucesso em toast;
    (2) com `.rev`, o reparo passava os volumes de recuperação como se fossem
    o arquivo a reparar e nada era reparado; agora usa `rar rc`, que
    reconstrói os volumes que faltam; (3) `rebuilt.<nome>` ia para a pasta
    de onde o Arkivo foi aberto, não para a do arquivo; (4) com o `rar`
    copiado sem o `default.sfx`, gerar SFX falhava com a saída crua do
    `rar`; agora o módulo é procurado também ao lado do binário, e a falta
    dele tem mensagem própria.
- [x] **F13-4** Cobertura medida, com piso
  - Aceite: o CI mede a cobertura e falha abaixo do piso definido (proposta: 70%)
  - Feito: o CI roda a suíte com `coverage` (pacote `python3-coverage`) e
    falha abaixo de 70% (`fail_under` no `pyproject.toml`); o relatório vai
    para o resumo da execução. Medido: 79% com `rar`, **71% sem** (como no
    CI, onde 33 testes são pulados) — folga pequena; a F13-7 deve aumentá-la.
    Medir a cobertura revelou um teste instável (~1 em 8): ele procurava a
    senha "pw" nos argumentos, e o nome aleatório da pasta temporária às
    vezes contém "pw". Corrigido com uma senha que não pode aparecer ali.
- [x] **F13-5** Testes comportamentais do instalador
  - Aceite: trocar os pacotes Debian/Fedora de lugar no script **quebra** o
    teste; casos `--no-prompt`, "sem auxiliar" e "typelib presente / runtime
    ausente" cobertos
  - Feito: os casos já existiam em `tests/test_install_script.py` (F11-3,
    PATH hermético com `apt-get`/`sudo` falsos). Faltava provar que eles
    pegam defeitos: `tests/test_install_mutations.py` planta cinco defeitos
    numa cópia do `install.sh` (Debian/Fedora trocados, `--no-prompt`
    ignorado, `--no-prompt` que ainda pergunta, sem auxiliar fingindo
    `sudo`, typelib bastando sem runtime) e exige que a classe certa falhe;
    um controle confere que a cópia sem defeito passa.
- [x] **F13-6** CI mais próximo do usuário real
  - Aceite: o CI instala o `.deb` gerado num contêiner e executa o app;
    valida o manifesto Flatpak; roda `install.sh --no-prompt` em HOME limpo
  - Feito: o job do pacote instala o `.deb` num `ubuntu:24.04` limpo (só
    com as dependências que o `control` declara) e abre a janela em Xvfb; a
    API mais nova que o app usa é da libadwaita 1.5, a do 24.04. O job de
    testes roda `install.sh --no-prompt` num HOME vazio, valida o `.desktop`
    instalado, confere metainfo, MIME e tradução e abre o app instalado.
    `tests/test_flatpak_manifest.py` valida o manifesto sem construir:
    chaves, app-id igual ao do `.desktop`/metainfo, comando instalado, todo
    arquivo copiado existe, fontes externas com `sha256` e nada do `rar`.
    De quebra: o gatilho de push apontava para `main` (o ramo é `master`) e
    a falta de cota de artefatos da conta deixava o CI vermelho; o envio do
    artefato agora não reprova o job.
- [x] **F13-7** Cobrir o caminho RAR sem redistribuir `rar`
  - Aceite: o log do CI mostra os testes de leitura RAR **executando**, não pulados
  - Feito: `tests/fixtures/rar/` traz RAR5 pequenos (84 KB no total;
    simples com pasta e comentário, com senha, com nomes cifrados e em três
    volumes), gerados uma vez com o `rar` e documentados no README da pasta.
    `tests/test_rar_fixtures.py` lista, extrai, testa e lê o comentário
    deles só com o leitor. O CI troca o `unrar-free` pelo `unrar`
    (multiverse), mostra a versão no log e define
    `ARKIVO_REQUIRE_RAR_READ=1`, que faz esses testes **falharem** em vez de
    pular se o leitor sumir. Achados: o `unrar` 7.x diz "The specified
    password is incorrect." ao extrair, que não era reconhecido como senha
    errada (o usuário via "Extracting from …"); corrigido. O `unrar-free`
    virou a F11-15.

---

## Fase 16 — Paridade de fluxo com o WinRAR (P1)

> Origem: análise de 2026-12-11. O visual já segue o WinRAR; faltam os fluxos
> que quem vem dele repete todo dia. Absorve F14-2 (política de sobrescrita).
> Senha ao abrir/extrair/testar é a F11-6; multivolume é a F14-4.

- [x] **F16-1** Adicionar ao arquivo aberto
  - Aceite: com um arquivo aberto, `Alt+A` e soltar arquivos na janela
    adicionam ao arquivo (RAR via `rar a`, ZIP/7z via `7z a`) e recarregam a
    lista; sem arquivo aberto, soltar um arquivo compactado continua abrindo-o
  - ✅ `Alt+A` pergunta "Arquivos…" ou "Pastas…"; soltar na janela pede
    confirmação. Os itens vão para a **pasta interna atual** (`rar -ap`; no
    7z, links simbólicos num diretório temporário) e recarregar mantém a
    pasta. Sem arquivo aberto, soltar outra coisa abre "Novo arquivo" com os
    itens. Tar comprimido não aceita acréscimo (ação desabilitada). Achado no
    caminho: pastas de `.7z` eram listadas como arquivos — corrigido.
- [x] **F16-2** Diálogo "Caminho e opções de extração"
  - Aceite: `Alt+E` mostra destino + sobrescrita (perguntar, sobrescrever,
    pular, renomear); o padrão é **perguntar**; nenhum arquivo existente é
    sobrescrito sem confirmação
  - ✅ Novo `extract_dialog.py`: destino padrão `<pasta do arquivo>/<nome>`
    e "Arquivos existentes" (Perguntar/Sobrescrever/Pular/Renomear).
    "Perguntar" calcula os conflitos pela listagem já carregada e pergunta
    uma vez para todos ("Pular" é o padrão); sem conflito, extrai em modo
    pular. "Extrair aqui" (janela, CLI e Nautilus) também pergunta. Backend:
    `extract(..., overwrite=)` (`unrar -o+/-o-/-or`, `7z -aoa/-aos/-aou`,
    tar manual) e `find_conflicts`. Os testes de UI deixaram de gravar no
    histórico real de tarefas do usuário.
- [x] **F16-3** "Extrair para `<nome>/`"
  - Aceite: na janela, no menu de contexto e no Nautilus; cria a pasta com o
    nome do arquivo sem extensão; se a pasta já existe, extrai dentro dela
    (como o WinRAR) e nenhum arquivo é sobrescrito sem confirmação
  - ✅ Menu Comandos e menu de contexto mostram "Extrair para “nome/”" com o
    nome do arquivo aberto; `--extract-to-folder` na CLI; no Nautilus o item
    vem logo após "Extrair aqui" ("Extrair cada um para sua pasta" com
    vários). Conflitos usam a pergunta da F16-2. Teste garante que o nome da
    pasta no Nautilus é o mesmo de `default_extract_dir`.
- [x] **F16-4** Ver/abrir item sem perder edições
  - Aceite: extração em thread; o temporário só é apagado ao fechar o arquivo
    ou o app; se o item foi modificado, pergunta se deve atualizar o arquivo
  - ✅ Novo `viewer.py` (`ViewSession`, sem GTK): cópias por (arquivo, item),
    reabrir reaproveita a cópia, edição detectada por mtime+tamanho e gravada
    de volta no mesmo caminho interno via `add_to_archive`. A janela pergunta
    ao voltar o foco, ao fechar/trocar de arquivo e ao fechar a janela
    (segura o fechamento até a resposta). Abre com `Gio.AppInfo` em vez de
    `xdg-open`. Achado no caminho: `Ctrl+Q` encerrava o app sem passar pelo
    fechamento da janela — agora fecha a janela. Tar não pode ser atualizado:
    o usuário recebe o caminho da cópia editada.
- [x] **F16-5** Abrir arquivo compactado dentro de outro
  - Aceite: duplo clique em um `.zip`/`.rar` interno o abre na janela, com
    "subir" voltando ao arquivo externo
  - ✅ Duplo clique/Ver num `.zip`/`.rar`/`.7z`/tar interno abre na janela
    (extração em thread, cópia da sessão de "Ver"); o endereço mostra
    `externo.zip › pasta/interno.zip`; subir/Backspace na raiz do interno
    volta à pasta de onde ele foi aberto. Se o interno foi alterado, ao voltar
    o Arkivo oferece gravá-lo no externo. Fechar, abrir outro arquivo ou sair
    desfazem os níveis um a um. Extrair aqui/para “nome/” a partir de um
    aninhado usa a pasta do arquivo externo, nunca a cópia temporária.
- [x] **F16-6** Arrastar da lista para o gerenciador de arquivos
  - Aceite: soltar itens numa pasta do Nautilus extrai os itens ali
  - Arrastar oferece `text/uri-list` com extração preguiçosa: nada é extraído
    ao começar a arrastar; quando o destino pede os dados (ao soltar), os itens
    são extraídos numa thread para a pasta da sessão e o gerenciador copia só
    eles, sem as pastas de cima. Soltar de volta na própria janela é ignorado.
  - ✅ Confirmado arrastando para o Nautilus.
- [x] **F16-7** Parâmetros de criação como no WinRAR
  - Aceite: volumes (`-v`), sólido (`-s`), registro de recuperação (`-rr`),
    criptografar nomes (`-hp`), excluir originais após compactar e testar
    após compactar, cada um com teste do comando gerado
  - ✅ Grupo "Opções" no "Novo arquivo": dividir em volumes (lista do WinRAR
    ou tamanho em MB), sólido e registro de recuperação de 3% (RAR),
    criptografar nomes (RAR `-hp`, 7z `-mhe=on`; exige senha), testar e
    excluir após compactar. Cada opção só fica ativa nos formatos que a
    suportam e o backend recusa combinações inválidas. Com volumes tudo vai
    numa chamada só (volumes não aceitam atualização), com links simbólicos
    quando as origens estão em pastas diferentes. Excluir sempre testa antes e
    não apaga nada se o teste falhar, nem se o arquivo for criado dentro de
    uma origem. Novo `backend.test_archive`, usado também pelo "Testar".
    Achado no caminho: abrir um `.part1.rar` listava só o primeiro volume
    (agora `unrar lt -v`, juntando as partes de cada item).
- [x] **F16-8** Excluir e adicionar em ZIP e 7z
  - Aceite: `Del` e Adicionar funcionam em ZIP/7z via `7z d`/`7z a`
  - ✅ Adicionar já usava `7z a`. `Del` agora vale para ZIP, 7z e tar sem
    compressão (`7z d -spd`; `backend.can_remove_from`), com a senha pela
    entrada padrão quando os nomes são cifrados (também no RAR, que antes
    falhava). Desligado em arquivo aninhado (a cópia temporária seria
    alterada e perdida). Corrigidos no caminho: (1) o `7z d` e o `rar d`
    tratavam o nome como curinga — excluir `a*b.txt` apagava também
    `aXb.txt`; no 7z o `-spd` resolve, no RAR (sem opção equivalente) a
    exclusão é recusada quando o nome alcançaria outros itens; (2) criar 7z
    com nomes cifrados e vários itens, ou adicionar a ele, travava: o
    `7z a` pergunta a senha duas vezes ao atualizar; (3) pastas que só
    existem no caminho dos itens (ZIPs sem entrada de pasta) não apareciam
    na janela — `with_implied_dirs`; (4) ao excluir o último item, o `rar`
    apaga o arquivo e a janela agora o fecha em vez de dar erro ao recarregar.
- [x] **F16-9** Renomear dentro do arquivo (`F2`)
  - Aceite: RAR via `rar rn`, ZIP/7z via `7z rn`; a lista reflete o novo nome
  - ✅ `backend.rename_in_archive` (mesma pasta; pastas levam o conteúdo,
    inclusive as implícitas) com `rar rn` e `7z rn -spd` (também tar), senha
    pela entrada padrão. Os binários aceitam um nome que já existe e deixam
    dois itens iguais: o nome é conferido antes e recusado. No RAR, nome com
    `*`/`?` que alcançaria outros itens (o `rar rn` renomeou `a*b.txt` e
    `aXb.txt` para o mesmo nome) é recusado, e o novo nome não pode tê-los.
    Ação "Renomear…" (F2) no menu Comandos e no menu de contexto, com um item
    selecionado, fora de arquivo aninhado; diálogo com o nome atual
    selecionado e o botão só ativo quando o nome muda. A seleção só do nome
    sem extensão ficou de fora: o diálogo reseleciona tudo ao receber o foco
    e não foi possível verificar uma correção sem sessão gráfica.
- [x] **F16-10** Informações do arquivo compactado (`Alt+I`)
  - Aceite: mostra formato/versão, sólido, registro de recuperação, bloqueio,
    nº de arquivos, tamanho total e taxa — do arquivo, não só do item
  - ✅ `backend.archive_info` → `ArchiveInfo`: RAR pela linha `Details:` do
    `unrar` (com a senha pela entrada padrão; sem ela, nomes cifrados ocultam
    os demais atributos), demais formatos pelo cabeçalho do `7z l -slt`
    (nomes cifrados detectados listando sem senha), tar pela extensão.
    Contagens e tamanho original vêm da listagem; o compactado é o tamanho em
    disco somando todos os volumes, e a taxa é compactado/original.
    `ArchiveInfoDialog` (novo módulo) mostra só o que se aplica ao formato.
    `Alt+I`, botão "Informações" na barra e Ferramentas → Informações do
    arquivo (antes esse item abria as propriedades do item selecionado, que
    continuam em "Propriedades" no menu de contexto). Lido numa thread.
    Achado no caminho: 7z com vários itens não ficava sólido (uma chamada
    `7z a` por item); 7z e ZIP agora são criados numa chamada só.
- [~] **F16-11** Atalhos e comandos restantes do WinRAR
  - Aceite: `Alt+F` também localiza; Converter (`Alt+Q`), Proteger (`Alt+P`) e
    Bloquear (`Alt+L`) existem para RAR; atalhos conferidos numa instalação real
  - → em andamento: **falta conferir os atalhos numa instalação real do
    WinRAR** (não há uma disponível no ambiente de desenvolvimento; nenhum
    atalho foi incluído "de memória"). Roteiro pronto em
    `docs/CONFERENCIA_ATALHOS.md`: os 23 atalhos, gerados do código, com
    coluna para anotar o que o WinRAR faz; `tests/test_shortcut_checklist.py`
    falha se o código e o roteiro divergirem.
  - Feito: `Alt+F` localiza (além de `Ctrl+F`). `backend.protect_archive`
    (`rar rr3%`), `lock_archive` (`rar k`) e `convert_archive` (extrai numa
    pasta temporária ao lado do destino, cria, testa e apaga a pasta; o
    original não muda; com senha, a cópia fica com a mesma senha e, em
    RAR/7z, com os nomes cifrados se o original os tinha; tar com senha é
    recusado; falha não deixa arquivo pela metade). Achado: o `rar k`
    descarta um registro de recuperação acrescentado depois com `rr` (622 →
    261 bytes) — o bloqueio o refaz com `-rr`. O "Locked archive" do rar
    virou mensagem em português. Proteger e Bloquear no menu Comandos (só
    RAR, fora de aninhado; Bloquear pede confirmação), Converter em
    Ferramentas, com formatos conforme as ferramentas instaladas. Teste
    garante que nenhum atalho se repete entre ações.
- [x] **F16-12** Modo navegador de pastas
  - Aceite: sem arquivo aberto, a lista mostra a pasta atual; dá para subir de
    nível e "Adicionar" com a seleção
  - Decisão (2026-12-13): fazer, como no WinRAR.
  - Feito: `backend.list_directory` (sem ocultos nem itens ilegíveis; erro
    vira `ArchiveError`) e `looks_like_archive` (extensão, volumes `.r01`/
    `.001` ou assinatura RAR). A janela começa na pasta pessoal; a listagem
    roda numa thread com marcador, e um resultado atrasado nunca cobre um
    arquivo aberto ou abrindo. Duplo clique/Enter entra na pasta, abre o
    compactado no Arkivo ou o resto no aplicativo padrão; `Backspace`/↑ sobe
    marcando a pasta de onde veio; `F5` relê; a busca filtra a pasta.
    "Adicionar" com seleção abre o "Novo arquivo" já com os itens e o nome
    (`relatorio.rar`, ou o nome da pasta para vários). Fechar um arquivo
    volta para a pasta dele, com ele marcado. Ajuste no caminho: o rótulo
    de seleção da barra de status contava pelas posições do modelo errado.

---

## Backlog (repriorizado — ver `docs/PLANO_MELHORIAS.md` §8)

- [ ] Suporte explícito a `.iso`, `.cab`, `.lzh` via 7z (já funciona, falta expor filtros) → **F14-3**
- [ ] Comparar dois arquivos compactados → **F14-5**
- [ ] Assistente de backup recorrente (agendar `rar a`) → **F14-4**
- [ ] Integração com Dolphin/Thunar além do Nautilus → **F14-8**
- [ ] Modo "benchmark" de compressão (comparar níveis e tempo) → **F14-6**
- [ ] Temas de ícones alternativos para a toolbar → **F14-1**

> Fases 14 (UX e produto) e 15 (distribuição e docs) estão especificadas em
> [`docs/PLANO_MELHORIAS.md`](docs/PLANO_MELHORIAS.md) §6 e §7, fora da
> primeira entrega.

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
| 2026-11-13 | — | **Fase 10 (1/1)**: extensão do Nautilus corrigida para a API 4.x — o menu de contexto ("Extrair aqui com Arkivo") ficava invisível em Nautilus 43+ porque a extensão exigia a API 3.0 e desativava-se em silêncio; `install.sh` passou a detectar e instalar o pacote correto por distro. |
| 2026-11-13 | — | **Fases 11–13 criadas (23 tarefas, planejadas)**: `docs/PLANO_MELHORIAS.md` registra o diagnóstico verificado no código e o plano de melhorias — robustez do núcleo (instalador, thread da UI, senha, cancelamento, CLI), arquitetura (`window.py` de 1518 linhas, preferências, i18n) e cobertura de testes/CI. Nenhuma implementação acompanha esta entrada. |
| 2026-11-13 | — | **F11-1, F11-2 e F11-3 concluídas (3/9 da Fase 11)**: o instalador passou a detectar o runtime do Nautilus (`libnautilus-python.so`) em vez de apenas o typelib, deixou de abortar em modo `--no-prompt` (antes terminava com código 1) e passou a escolher o pacote pela distro e o auxiliar de privilégio (`sudo`/`doas`) corretamente. 24 novos testes comportamentais em `tests/test_install_script.py` executam o instalador de verdade em um ambiente hermético. |
| 2026-11-14 | 1.2.1 | **Release de correções**: publica as Fases 10 e 11 (F11-1–F11-3) — extensão do Nautilus no menu de contexto, instalador robusto (runtime, `--no-prompt`, distro e privilégio), `.desktop` com caminho absoluto e launcher do `.deb`. 90 testes, `ruff` e `mypy` limpos; pacote `.deb` anexado ao release. |
| 2026-12-11 | — | **F10-2**: criação, listagem e extração de tar comprimido (`.tar.gz`/`.tar.bz2`/`.tar.xz`) passam a usar `tarfile`; antes a criação falhava e a abertura mostrava só o `.tar` interno. 96 testes. |
| 2026-12-11 | — | **F11-10 e F11-11**: cancelar uma tarefa não inicia mais a próxima antes de o worker terminar (antes duas podiam rodar juntas e a cancelada virava erro); nomes começando com `-` ou `@` não viram mais opções do 7z/rar/unrar (antes compactar um arquivo `-sdel` o apagava). Registrada F11-12 (comentário RAR quebrado). 103 testes. |
| 2026-12-11 | — | **F11-12**: gravar e ler o comentário de RAR voltou a funcionar (a gravação passava `-z@<arquivo>` e a leitura nunca achava o bloco). A ação também fica disponível só com o `unrar`, em modo leitura. 107 testes. |
| 2026-12-11 | — | **F11-13**: Adicionar, Ver, Localizar e as opções de exibição deixaram de ficar sempre desabilitados, e a seleção passou a atualizar os estados. Criada a **Fase 16** (paridade de fluxo com o WinRAR, 12 tarefas) a partir da análise comparativa. 109 testes. |
| 2026-12-11 | — | **F16-1**: `Alt+A` e arrastar para a janela adicionam ao arquivo aberto (RAR, ZIP, 7z), na pasta interna atual. Pastas de `.7z` passam a ser listadas como pastas. 121 testes. |
| 2026-12-11 | — | **F16-2**: `Alt+E` abre "Caminho e opções de extração" e nenhuma extração pela interface sobrescreve arquivos sem perguntar (antes era sempre `-o+`/`-y`). 133 testes. |
| 2026-12-11 | — | **F16-3**: "Extrair para “nome/”" na barra de menus, no menu de contexto, na CLI (`--extract-to-folder`) e no Nautilus. 139 testes. |
| 2026-12-11 | — | **F16-4**: "Ver" extrai em thread, mantém a cópia até fechar o arquivo e oferece gravar edições de volta no arquivo (antes apagava em 30 s e travava a janela). `Ctrl+Q` passa pela confirmação. 154 testes. |
| 2026-12-11 | — | **F16-5**: arquivos compactados dentro de outros abrem na própria janela, com subir voltando ao externo e oferta de gravar alterações nele. 162 testes. |
| 2026-12-11 | — | **F11-14**: extrair uma pasta de um RAR extraía o arquivo inteiro quando havia uma pasta de mesmo nome no diretório atual, e `rar d` com `pasta/` apagava todos os itens. Achado na F16-6. 173 testes. |
| 2026-12-11 | — | **F16-6**: arrastar itens da lista para o gerenciador de arquivos extrai esses itens no destino, só ao soltar e em segundo plano. Confirmado no Nautilus. 173 testes. |
| 2026-12-11 | — | **F16-7**: opções de criação do WinRAR (volumes, sólido, recuperação, nomes criptografados, testar e excluir após compactar). RAR dividido passa a listar todos os volumes. 191 testes. |
| 2026-12-11 | — | **F11-6**: arquivos protegidos por senha abrem: a senha é pedida ao abrir (nomes cifrados) ou ao extrair/ver/testar/arrastar (conteúdo cifrado), conferida na hora e guardada só na sessão. 202 testes. |
| 2026-12-11 | — | **F11-7**: a senha passa pela entrada padrão do `rar`/`unrar`/`7z`, nunca pela linha de comando (não aparece no `ps`), e os binários rodam sem terminal. 206 testes. |
| 2026-12-11 | — | **F11-5**: abrir e recarregar listam numa thread; a janela não trava com arquivos grandes, aberturas superadas são descartadas e uma abertura que falha não estraga o arquivo anterior. 210 testes. |
| 2026-12-11 | — | **F11-8**: cancelar encerra o processo em até 2 s (SIGTERM, carência, SIGKILL no grupo), mesmo calado ou ignorando o sinal; a fila marca "cancelada" e segue. 214 testes. |
| 2026-12-11 | — | **F11-9**: CLI valida opções (uso + código 2), processa todos os arquivos um por vez e funciona com o Arkivo já aberto; Nautilus manda a seleção numa chamada só. 224 testes. |
| 2026-12-11 | — | **F11-4**: a extensão do Nautilus avisa (logging, `NAUTILUS_PYTHON_DEBUG`) quando fica inerte ou não acha/inicia o Arkivo. **Fase 11 concluída.** 229 testes. |
| 2026-12-11 | — | **F16-8**: `Del` em ZIP/7z/tar; nomes com curinga não apagam itens vizinhos; 7z com nomes cifrados aceita vários itens e acréscimos; pastas implícitas aparecem na janela. 243 testes. |
| 2026-12-11 | — | **F16-9**: `F2` renomeia em RAR/ZIP/7z/tar; nomes repetidos e curingas no RAR são recusados. 252 testes. |
| 2026-12-11 | — | **F16-10**: `Alt+I` mostra as informações do arquivo inteiro; 7z com vários itens volta a ser sólido. 257 testes. |
| 2026-12-11 | — | **F16-11** (em andamento): `Alt+F`, Proteger (`Alt+P`), Bloquear (`Alt+L`, mantendo o registro de recuperação) e Converter (`Alt+Q`, mantendo a senha). Falta conferir os atalhos numa instalação real do WinRAR. 267 testes. |
| 2026-12-13 | 1.3.0 | **Preparação da 1.3.0**: configuração corrompida não derruba mais o app (F12-5 parcial); catálogo em inglês completo (254 de 272 frases eram cópias do português; o script só traduzia entradas vazias), com teste; versão, CHANGELOG e metainfo. Nova tarefa F12-8 (erros do backend em inglês). 278 testes. |
| 2026-12-13 | — | **F12-8** e **F12-6**: erros do backend traduzíveis (62 mensagens, todas em inglês) e `_()` que segue o idioma em vigor na hora da chamada. 280 testes. |
| 2026-12-13 | — | **F12-5**: esquema de preferências v2 com migração e ids estáveis de coluna; corrigido o menu "Coluna: …", que nunca funcionou (ação sem parâmetro). 283 testes. |
| 2026-12-13 | — | **F16-12**: modo navegador de pastas (sem arquivo aberto, a lista mostra o disco; entrar, subir, abrir, compactar a seleção; fechar volta à pasta do arquivo). 289 testes. |
| 2026-12-13 | — | **F12-2** e **F12-4**: teste de arquitetura (API privada, GTK fora do backend, `shell=True`) e binários procurados uma vez por sessão (F5 procura de novo). 294 testes. |
| 2026-12-13 | — | **F12-3** e **F13-1**: concorrência real na fila (limite respeitado; janela segue com 1), histórico atômico; 14 testes da fila; histórico com itens inválidos não derruba mais o app. 304 testes. |
| 2026-12-13 | — | **F12-7** e **F13-2**: diálogo de Preferências (`Ctrl+,`; ícones, colunas, ocultos, idioma), `test_i18n.py`; testes de preferências conferidos por mutação. 308 testes. |
| 2026-12-13 | — | **F12-1**: `window.py` de 3003 para 541 linhas, em dez mixins (≤ 384 linhas); testes existentes sem alteração; um teste por módulo novo. Fase 12 concluída. 323 testes. |
| 2026-12-13 | — | **F13-3**: testes dos diálogos de reparo, comentário e SFX, clicando nos botões; corrigidos o trabalho que rodava em diálogo fechado, o reparo com `.rev`, a pasta do `rebuilt.*` e a falta do `default.sfx`. 333 testes. |
| 2026-12-13 | — | **F13-4**: cobertura no CI com piso de 70% (71% sem `rar`, 79% com); corrigido teste instável de senha. |
| 2026-12-13 | — | **F13-5**: teste de mutação do instalador — cinco defeitos plantados, todos pegos. 335 testes. |
| 2026-12-13 | — | **F13-7**: RAR de teste em `tests/fixtures/rar`, `unrar` oficial no CI e falha se forem pulados; senha errada do `unrar` 7.x reconhecida. Nova **F11-15** (`unrar-free`). 343 testes. |
| 2026-12-13 | — | **F13-6**: `.deb` instalado e aberto em `ubuntu:24.04`, `install.sh --no-prompt` em HOME limpo, manifesto Flatpak validado; gatilho de push corrigido para `master`. Fase 13 concluída. 350 testes. |
| 2026-12-13 | — | **F11-15**: `unrar-free` posto de lado (extraía RAR5 "com sucesso" sem gravar nada); 7z sem decodificador RAR explica o que instalar; comentário lido pelo 7z. 357 testes. |
| 2026-12-13 | — | **F16-11** (em andamento): roteiro `docs/CONFERENCIA_ATALHOS.md` com os 23 atalhos, gerado do código e mantido em sincronia por teste; falta só a conferência no WinRAR. 358 testes. |
| 2026-12-13 | 1.3.0 | **Release**: paridade com o WinRAR (Fase 16, 11/12), robustez do núcleo (Fase 11), divisão da janela e preferências (Fase 12) e CI endurecido (Fase 13). As entradas que estavam em "Não lançado" entraram na 1.3.0, que ainda não tinha sido publicada. 358 testes, `ruff` e `mypy` limpos. |
