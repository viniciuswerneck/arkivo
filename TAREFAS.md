# Arkivo — Lista Única de Tarefas

> **Fonte da verdade do progresso.** Toda tarefa concluída deve ser marcada aqui
> **na mesma alteração** que a implementa, junto com o `CHANGELOG.md`.
> Última atualização: **2026-11-14** · versão atual: **v1.2.1**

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
| 10 | Correções pós-1.2.0 | 1 | **1** |
| 11 | Robustez do núcleo (P0) | 9 | **3** |
| 12 | Arquitetura e dívida técnica (P1) | 7 | 0 |
| 13 | Testes e CI (P1) | 7 | 0 |
| **Total** | | **87** | **67 (77%)** |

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
- [ ] **F11-4** A extensão não pode mais falhar em silêncio
  - Aceite: aviso via `logging` no caminho de fallback, honrando
    `NAUTILUS_PYTHON_DEBUG`; o módulo ainda importa
- [ ] **F11-5** Abrir e recarregar arquivo sem travar a UI
  - Aceite: `list_entries`/`extract` nunca rodam na thread do GTK; com backend
    lento simulado, `load_archive` retorna imediatamente e a lista é preenchida
    quando a thread termina
- [ ] **F11-6** Abrir arquivo protegido (pedido de senha)
  - Aceite: arquivo cifrado pede a senha, lista com a senha correta, falha de
    forma clara com a errada; a senha fica só na sessão
- [ ] **F11-7** Senha fora da linha de comando
  - Aceite: durante extração de arquivo cifrado, `ps` não contém a senha
- [ ] **F11-8** Cancelamento robusto
  - Aceite: cancelar um `7z x` longo encerra o processo dentro do período de
    carência, marca a tarefa como cancelada e inicia a próxima
- [ ] **F11-9** CLI: todos os arquivos e opções inválidas
  - Aceite: `arkivo --extract-here a.zip b.zip` extrai os dois uma vez cada;
    opção inválida imprime o uso e sai com código ≠ 0

---

## Fase 12 — Arquitetura e dívida técnica (P1)

> Especificação completa em [`docs/PLANO_MELHORIAS.md`](docs/PLANO_MELHORIAS.md) §4.
> Depende da Fase 11 concluída (não refatorar um arquivo que ainda trava a UI).

- [ ] **F12-1** Dividir `window.py` em módulos com responsabilidade única
  - Aceite: `window.py` ≤ 600 linhas, nenhum módulo novo > 400; todos os
    testes existentes passam sem alteração; cada módulo novo tem teste próprio
- [ ] **F12-2** Acabar com o uso de API privada do backend
  - Aceite: nenhuma chamada a `_run`/parseadores privados fora de `backend.py`;
    existe API pública `test_archive` com teste
- [ ] **F12-3** `TaskQueue`: implementar de verdade a concorrência
  - Aceite: 3 tarefas com limite 2 rodam 2 em paralelo; cancelar uma não
    afeta as outras; o histórico JSON continua válido
- [ ] **F12-4** Resolver as ferramentas uma vez por sessão
  - Aceite: `shutil.which` no máximo uma vez por ferramenta por sessão
    (teste com contador); o aviso de ferramenta ausente continua correto
- [ ] **F12-5** `prefs.py`: escrita atômica, esquema e chaves estáveis
  - Aceite: config corrompido não derruba o app; config antigo é migrado;
    renomear uma coluna na tradução não perde a preferência
- [ ] **F12-6** Fazer o idioma realmente mudar
  - Aceite: um teste troca o idioma em tempo de execução e verifica que uma
    string já importada por outro módulo passa a ser traduzida — ou a API morta
    é removida e não resta chamador
- [ ] **F12-7** Diálogo de Preferências
  - Aceite: abre pelo menu, persiste entre execuções e a janela reflete a
    mudança sem reiniciar

---

## Fase 13 — Testes e CI (P1)

> Especificação completa em [`docs/PLANO_MELHORIAS.md`](docs/PLANO_MELHORIAS.md) §5.

- [ ] **F13-1** Testes unitários da fila de tarefas
  - Aceite: `tests/test_task_queue.py` cobre ordem, cancelamento, sinalização,
    histórico e concorrência — sem depender de GTK
- [ ] **F13-2** Testes de preferências e de i18n
  - Aceite: `tests/test_prefs.py` e `tests/test_i18n.py` existem; a suíte falha
    se a atomicidade ou a migração forem quebradas
- [ ] **F13-3** Testes headless dos diálogos de manutenção
  - Aceite: SFX, reparo e comentário têm cobertura automatizada
- [ ] **F13-4** Cobertura medida, com piso
  - Aceite: o CI mede a cobertura e falha abaixo do piso definido (proposta: 70%)
- [ ] **F13-5** Testes comportamentais do instalador
  - Aceite: trocar os pacotes Debian/Fedora de lugar no script **quebra** o
    teste; casos `--no-prompt`, "sem auxiliar" e "typelib presente / runtime
    ausente" cobertos
- [ ] **F13-6** CI mais próximo do usuário real
  - Aceite: o CI instala o `.deb` gerado num contêiner e executa o app;
    valida o manifesto Flatpak; roda `install.sh --no-prompt` em HOME limpo
- [ ] **F13-7** Cobrir o caminho RAR sem redistribuir `rar`
  - Aceite: o log do CI mostra os testes de leitura RAR **executando**, não pulados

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
