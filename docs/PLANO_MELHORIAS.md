# Plano de Melhorias do Arkivo

> **Data:** 2026-11-13 · **Versão do projeto:** 1.2.1 (Fases 0–10 concluídas —
> 64/64; a Fase 11 já começou, com F11-1, F11-2 e F11-3 implementadas)
> **Escopo deste documento:** planejamento.
> **Estado:** as três primeiras tarefas da Fase 11 (F11-1, F11-2 e F11-3 —
> defeitos do instalador) foram **implementadas** depois da escrita deste
> plano; o restante continua apenas planejado. O status vive em
> [`TAREFAS.md`](../TAREFAS.md).
> **Abordagem escolhida:** B — Núcleo + dívida técnica (o usuário decide a ordem; os
> eixos de produto e distribuição continuam registrados, apenas em fases posteriores).

---

## 1. Como ler este plano

| Sigla | Significado |
| :--- | :--- |
| **P0** | Defeito ou risco que o usuário **já sente** ou que quebra a instalação. Corrigir primeiro. |
| **P1** | Dívida técnica que **impede** as próximas features de serem feitas direito. |
| **P2** | Melhora de produto/UX e distribuição. |
| **P3** | Acabamento documental. |

| Fase | Foco | Entrega |
| :--- | :--- | :--- |
| **11** | Robustez do núcleo | O app não trava, instala sem quebrar e trata senha/erro corretamente |
| **12** | Arquitetura e dívida técnica | `window.py` deixa de ser um monólito; preferências e i18n passam a funcionar |
| **13** | Testes e CI | O que hoje é testado só por busca de texto passa a ser testado por comportamento |
| **14** | UX e produto | Prévia, sobrescrita, filtros, multivolume, comparação, abas |
| **15** | Distribuição e docs | AppImage, Flatpak validado, release automatizado, documentação fiel |

**Ordem recomendada:** 11 → 12 → 13 → 14 → 15. As fases 11 e 13 podem ser
parcialmente paralelas; a 12 deve vir depois da 11 (refatorar um arquivo que
trava a UI é trabalho jogado fora).

> **Regra do projeto (AGENTS.md):** toda tarefa deste plano só é "concluída"
> quando o critério de aceite é verdadeiro, a suíte completa passa, a UI foi
> executada (ao menos `xvfb-run`) quando há mudança visual, e `TAREFAS.md` +
> `CHANGELOG.md` foram atualizados.

---

## 2. Diagnóstico (verificado no código, não por suposição)

### 2.1 P0 — defeitos e riscos

| # | Achado | Evidência | Impacto |
| :-- | :--- | :--- | :--- |
| D1 | `install.sh` detecta o **typelib** GObject, não o **runtime** que carrega a extensão | `install.sh:82-95` | Sistema com `gir1.2-nautilus-4.1` mas sem `python3-nautilus` → aviso falso, nada é oferecido, o menu nunca aparece |
| D2 | `install.sh --no-prompt` **aborta com código 1** quando as bindings faltam | `install.sh:128` + `set -euo pipefail` em `install.sh:5` (verificado: `exit=1`) | A instalação para no meio, sem traduções, sem caches e sem "Instalação concluída!" |
| D3 | Sem `sudo`, o instalador tenta o gerenciador de pacotes como usuário comum | `install.sh:121-133` | Falha silenciosa e mensagem manual também inútil |
| D4 | A detecção de distro depende da **ordem dos comandos** disponíveis | `install.sh:103-118` | Máquina com `apt-get` e `dnf` recebe o pacote Debian no Fedora |
| D5 | A extensão **falha em silêncio** quando as bindings não carregam | `data/arkivo-nautilus.py:38-41` | Exatamente o mecanismo do bug original: um `ValueError` futuro reaparece e ninguém sabe por quê |
| D6 | **A UI congela ao abrir um arquivo** — `list_entries()` roda na thread do GTK | `src/arkivo/window.py:1007` | Viola a regra do AGENTS.md; arquivo grande ou disco lento = app travado |
| D7 | **"Visualizar" também trava** — extração síncrona para temp | `src/arkivo/window.py:1153` | Congela ao abrir qualquer item |
| D8 | **Não há como abrir arquivo protegido** — o backend aceita `password`, a janela nunca envia | `backend.py:126` vs `window.py:1007` | Arquivo com senha só produz erro genérico; a senha só existe na *criação* |
| D9 | **Senha exposta na linha de comando** (`-p{senha}`) | `backend.py:137,188,195,234,241,391,572,624` | Qualquer usuário do sistema lê a senha em `ps` / `/proc/<pid>/cmdline` |
| D10 | **Cancelamento frágil** — `terminate()` sem escalada, sem grupo de processos | `backend.py:273-275` | `rar`/`7z` podem ignorar o sinal e continuar rodando após "cancelar" |
| D11 | A CLI **ignora opções desconhecidas** e abre só o primeiro arquivo | `src/arkivo/app.py:105-107,133-138` | Erro de digitação vira falha obscura; múltiplos arquivos são ignorados |
| D12 | `--extract-here` com N arquivos **relista o mesmo arquivo N vezes** | `src/arkivo/app.py:69-72` | Lento eTraits de D6 |

### 2.2 P1 — arquitetura

| # | Achado | Evidência |
| :-- | :--- | :--- |
| A1 | `window.py` é um monólito: **1518 linhas / 77 métodos**, misturando UI, filtros, estado e todas as operações | `src/arkivo/window.py` |
| A2 | A UI chama uma **API privada** do backend (`backend._run`) | `src/arkivo/window.py:1255` |
| A3 | `TaskQueue(max_concurrent=1)` **guarda o parâmetro e nunca o usa** — a fila é sempre sequencial | `src/arkivo/task_queue.py:127-130` |
| A4 | `detect_tools()` é chamado em **15 call sites** (9 no backend, 4 nos diálogos, 2 na janela), cada um com 3 `shutil.which` | `backend.py`, `window.py`, `create_dialog.py:79`, `sfx_dialog.py:35`, `repair_dialog.py:31`, `comment_dialog.py:31` |
| A5 | `prefs.py` grava o JSON **sem escrita atômica**, sem migração de esquema, e usa **chaves em português literal** (`"Nome"`, `"Tamanho"`) | `src/arkivo/prefs.py:15-22,47-49` |
| A6 | `config.schema.json` existe mas **ninguém o usa** | `config.schema.json` vs `prefs.py` |
| A7 | `set_language()` está **morto e não funcionaria** — ninguém chama e, como os módulos fazem `from .i18n import _`, reatribuir o global não alcança quem já importou | `src/arkivo/i18n.py:98-124`, `window.py:23`, `task_queue.py:16` |
| A8 | Não existe **diálogo de Preferências** — só "alternar ícones" e o menu de colunas | `src/arkivo/window.py:1440-1461` |

### 2.3 P1 — testes e CI

| # | Achado | Evidência |
| :-- | :--- | :--- |
| T1 | **Zero testes unitários** para `task_queue.py`, `prefs.py`, `i18n.py`, `sfx_dialog.py`, `repair_dialog.py`, `comment_dialog.py` | `tests/` — só `backend`, `paths`, `security`, `nautilus`, `cli`, `ui` |
| T2 | **O caminho RAR nunca é exercitado no CI**: `rar` é trialware e não está no CI → os round-trips RAR são *skip* | `tests/test_backend.py:20` + `.github/workflows/ci.yml:36-43` |
| T3 | Os testes do instalador só **buscam strings** no script — passariam mesmo com os pacotes trocados de lugar | `tests/test_nautilus.py:303-326` |
| T4 | Sem **medição de cobertura** e sem piso | `pyproject.toml`, CI |
| T5 | O CI não executa `install.sh` em HOME limpo, nem **instala o `.deb` que gera** | `.github/workflows/ci.yml:63-77` |

### 2.4 P2/P3 — produto, distribuição e docs

- Sem painel de prévia (o WinRAR tem).
- Sem política de sobrescrita na extração (sobrescrever / perguntar / pular).
- Sem volumes multivolume (`rar -v`) e sem backup recorrente.
- Sem filtros para `.iso`, `.cab`, `.lzh` (já funcionam via `7z`).
- Sem comparar dois arquivos e sem benchmark de compressão.
- Sem abas (abrir vários arquivos ao mesmo tempo).
- Sem integração com Dolphin/Thunar.
- Flatpak (`io.github.arkivo.yml`) existe mas **não é validado no CI**; não há AppImage; não há release automatizado, assinatura ou checksums.
- `docs/DESIGN.md` §9 tem o checklist de aceite visual **todo desmarcado**, embora a Fase 1 esteja concluída.
- `AUDIT_RESIDUAL_UNKNOWNS.md` e `docs/RESUMO_PROJETO.md` ficaram com estados contraditórios sobre o runtime do Nautilus.

---

## 3. Fase 11 — Robustez do núcleo (P0)

> Objetivo: **o aplicativo instala, abre, extrai e cancela sem travar, falhar
> em silêncio ou expor a senha.**

### F11-1 — Detectar o runtime do Nautilus, não apenas o typelib

- **Arquivos:** `install.sh`, `tests/test_nautilus.py`
- **O que fazer:** a verificação atual importa `gi.repository.Nautilus`, o que
  prova apenas que existe um *typelib* GObject. O carregador real da extensão
  é o `libnautilus-python.so`, entregue pelo pacote `python3-nautilus` /
  `nautilus-python` — que é um pacote **separado** do typelib. Passar a
  verificar a presença do `.so` nos diretórios de extensão do Nautilus e/ou
  consultar o gerenciador de pacotes. "Runtime ausente" deve ser motivo
  suficiente para oferecer a instalação, **mesmo que** o typelib importe.
- **Critério de aceite:** com um `PATH` simulado em que o `import gi` funciona
  mas o runtime não existe, o instalador **avisa e oferece o pacote correto**;
  com o runtime presente, não avisa.

### F11-2 — `--no-prompt` não pode abortar a instalação

- **Arquivos:** `install.sh`
- **O que fazer:** analisar a opção `--no-prompt` **antes** de qualquer
  pergunta (hoje ela só é lida na linha 160, depois do bloco do Nautilus).
  Tornar toda leitura tolerante a EOF (`read` devolvendo status 1 não pode
  derrubar o script sob `set -e`). Em modo `--no-prompt`, apenas imprimir o
  comando exato a ser executado manualmente e seguir.
- **Critério de aceite:** `install.sh --no-prompt` em `HOME` temporário termina
  com **código 0**, com e sem as bindings presentes, e imprime
  "Instalação concluída!".

### F11-3 — Privilégios e detecção de distro

- **Arquivos:** `install.sh`
- **O que fazer:** ler `ID`/`ID_LIKE` de `/etc/os-release` **antes** de
  inferir pelo gerenciador disponível (mantendo a inferência como reserva).
  Diferenciar **root**, **sudo** e **doas**. Sem auxiliar de privilégio, não
  tentar o comando privilegiado — imprimir a instrução manual correta.
  Usar arrays no lugar da expansão por divisão de palavras de
  `$SUDO $PKG_MGR`.
- **Critério de aceite:** um teste por família (Debian/Ubuntu, Fedora, Arch,
  openSUSE) confirma o pacote e o auxiliar de privilégio escolhidos; no caso
  "sem auxiliar", nenhuma tentativa privilegiada é feita.

### F11-4 — A extensão não pode mais falhar em silêncio

- **Arquivos:** `data/arkivo-nautilus.py`, `tests/test_nautilus.py`
- **O que fazer:** no caminho de fallback (bindings indisponíveis), emitir um
  aviso via `logging` — honrando `NAUTILUS_PYTHON_DEBUG` — em vez de apenas
  cair na classe inerte. O fallback inerte continua, mas agora é visível.
- **Critério de aceite:** um teste garante que o aviso é emitido quando as
  bindings faltam e que o módulo ainda importa sem quebrar o Nautilus.

### F11-5 — Abrir e recarregar arquivo sem travar a UI

- **Arquivos:** `src/arkivo/window.py`, novo `src/arkivo/async_ops.py`,
  `tests/test_ui.py`
- **O que fazer:** criar **um único** ponto de apoio para operações longas
  (worker em thread + retorno via `GLib.idle_add`) e usá-lo em `load_archive`,
  `_reload` e `_view_file`. Mostrar estado "carregando…" na barra de status
  e tratar erro no thread da UI. Nenhuma chamada a `backend.list_entries` ou
  `backend.extract` pode ficar na thread do GTK.
- **Critério de aceite:** com um backend lento simulado, `load_archive` retorna
  imediatamente, a janela continua respondendo e a lista é preenchida quando a
  thread termina.

### F11-6 — Abrir arquivo protegido (pedido de senha)

- **Arquivos:** novo `src/arkivo/password_dialog.py`, `src/arkivo/window.py`,
  `src/arkivo/backend.py`, `tests/test_ui.py`
- **O que fazer:** quando a listagem falhar por senha requerida, abrir um
  diálogo de senha (`Adw.PasswordEntryRow`), repetir a listagem e **guardar a
  senha apenas na sessão**, para que a extração seguinte a utilize. Nunca
  persistir a senha em disco nem nas preferências. Senha errada → nova
  tentativa, sem perder o contexto.
- **Critério de aceite:** abrir um `.zip` cifrado pede a senha, lista o
  conteúdo com a senha correta, falha de forma clara com a errada, e a
  extração subsequente usa a senha da sessão.

### F11-7 — Senha fora da linha de comando

- **Arquivos:** `src/arkivo/backend.py`, `tests/test_security.py`
- **O que fazer:** hoje a senha vai em `-p{senha}` em 8 lugares. Antes de
  escolher a solução, **verificar empiricamente** para cada binário (`rar`,
  `unrar`, `7z`) qual mecanismo ele aceita fora do `argv` (entrada padrão,
  variável de ambiente ou arquivo). Adotar o mecanismo suportado por cada
  ferramenta e registrar o risco residual caso algum binário não ofereça
  alternativa.
- **Critério de aceite:** durante uma extração de arquivo cifrado, a saída de
  `ps` **não contém a senha**.

### F11-8 — Cancelamento robusto

- **Arquivos:** `src/arkivo/backend.py`, `tests/test_backend.py`
- **O que fazer:** executar o processo filho em sessão própria (grupo de
  processos). Ao cancelar: `terminate` → período de carência → `kill` do
  grupo → aguardar a saída real antes de propagar o cancelamento.
- **Critério de aceite:** cancelar um `7z x` longo faz o processo desaparecer
  dentro do período de carência, a tarefa passa a "cancelada" e a próxima
  tarefa da fila inicia.

### F11-9 — CLI: todos os arquivos e opções inválidas

- **Arquivos:** `src/arkivo/app.py`, `tests/test_cli.py`
- **O que fazer:** incluir `--help` com as opções suportadas; opção
  desconhecida → mensagem clara e código de saída diferente de zero (em vez
  de ser repassada ao GTK); abrir **todos** os arquivos recebidos; e fazer
  `--extract-here` / `--extract` processar cada arquivo **uma única vez**,
  sem relistar o mesmo arquivo.
- **Critério de aceite:** `arkivo --extract-here a.zip b.zip` extrai os dois,
  uma vez cada; `arkivo --opção-inválida` imprime o uso e sai com código ≠ 0.

---

## 4. Fase 12 — Arquitetura e dívida técnica (P1)

> Objetivo: **deixar de Crescer no mesmo arquivo e fazer as preferências e o
> idioma funcionarem de verdade.**

### F12-1 — Dividir `window.py` em módulos com responsabilidade única

- **Arquivos:** `src/arkivo/window.py`, novos `src/arkivo/list_view.py`,
  `src/arkivo/task_panel.py`, `src/arkivo/addressbar.py`,
  `src/arkivo/operations.py`
- **O que fazer:** extrair, sem mudar comportamento: a lista e suas colunas /
  fábricas / filtros / seleção; o painel de tarefas; a barra de endereço; e a
  orquestração das operações (extrair, criar, manter). `window.py` fica como
  Coordinateor. Alvo: `window.py` ≤ 600 linhas e nenhum módulo novo > 400.
- **Critério de aceite:** todos os testes existentes continuam passando sem
  alteração, e cada módulo novo tem seu próprio teste unitário.

### F12-2 — Acabar com o uso de API privada do backend

- **Arquivos:** `src/arkivo/backend.py`, `src/arkivo/window.py`
- **O que fazer:** a janela chama `backend._run` para "testar" o arquivo.
  Expor a operação como API pública (`test_archive`) e manter `_run` interno
  ao backend.
- **Critério de aceite:** nenhuma chamada a `_run`/parseadores privados fora de
  `backend.py`; existe teste público para `test_archive`.

### F12-3 — `TaskQueue`: implementar de verdade a concorrência

- **Arquivos:** `src/arkivo/task_queue.py`, `tests/test_task_queue.py`
- **O que fazer:** o parâmetro `max_concurrent` existe e é ignorado — a fila é
  estritamente sequencial. Implementar concorrência com limite (padrão 2),
  preservando o modo sequencial quando o limite é 1 e expondo o limite como
  preferência. Manter o cancelamento e o histórico JSON válidos.
- **Critério de aceite:** 3 tarefas com limite 2 rodam 2 em paralelo (teste de
  tempo com worker simulado); cancelar uma não afeta as outras; o histórico
  continua legível.

### F12-4 — Resolver as ferramentas uma vez por sessão

- **Arquivos:** `src/arkivo/backend.py`, `src/arkivo/window.py`,
  `src/arkivo/create_dialog.py`, `src/arkivo/sfx_dialog.py`,
  `src/arkivo/repair_dialog.py`, `src/arkivo/comment_dialog.py`
- **O que fazer:** hoje `detect_tools()` roda 15 vezes, cada uma com 3
  `shutil.which`. Resolver o conjunto de ferramentas uma vez no arranque e
  repassá-lo, com uma ação explícita de "reverificar ferramentas" para o caso
  do usuário instalar o `rar` depois.
- **Critério de aceite:** `shutil.which` é chamado no máximo uma vez por
  ferramenta por sessão (teste com contador); o aviso de ferramenta ausente
  continua correto.

### F12-5 — `prefs.py`: escrita atômica, esquema e chaves estáveis

- **Arquivos:** `src/arkivo/prefs.py`, `config.schema.json`,
  `tests/test_prefs.py`
- **O que fazer:** gravar em arquivo temporário e renomear (substituição
  atômica), para que uma queda no meio não corrompa as preferências. Adicionar
  migração por `version`. Trocar as chaves de coluna ("Nome", "Tamanho") por
  identificadores estáveis (name, size, packed, mtime, crc, method), mantendo
  o rótulo em português apenas na UI. Decidir e registrar o destino de
  `config.schema.json`: validado pelo código, ou removido em favor de um
  esquema único no próprio módulo.
- **Critério de aceite:** um `config.json` corrompido não derruba o app; uma
  configuração de versão antiga é migrada; renomear uma coluna na tradução não
  perde a preferência do usuário.

### F12-6 — Fazer o idioma realmente mudar

- **Arquivos:** `src/arkivo/i18n.py`, `src/arkivo/app.py`,
  `tests/test_i18n.py`
- **O que fazer:** `set_language()` não é chamado por ninguém e, mesmo se
  fosse, não funcionaria: os módulos fazem `from .i18n import _`, o que congela
  a função no momento do import — reatribuir o global do módulo não alcança
  quem já importou. Adotar um mecanismo em que a tradução atual seja consultada
  **no momento da chamada** (mantendo `from .i18n import _` funcionando), ou
  remover a API morta se o idioma não for selecionável. Passar a respeitar
  `LANGUAGE`/`LC_ALL`/`LC_MESSAGES` antes de `LANG`.
- **Critério de aceite:** um teste troca o idioma em tempo de execução e
  verifica que uma string **já importada** por outro módulo passa a ser
  traduzida; ou a API morta é removida e não resta nenhum chamador.

### F12-7 — Diálogo de Preferências

- **Arquivos:** `src/arkivo/prefs.py`, `src/arkivo/window.py`, novo
  `src/arkivo/preferences_dialog.py`, `tests/test_ui.py`
- **O que fazer:** um diálogo (`Adw.PreferencesWindow`/`Adw.PreferencesPage`)
  com idioma, tamanho dos ícones, colunas visíveis, política padrão de
  sobrescrita e limite de concorrência da fila. Aberto pelo menu, com efeito
  imediato na janela e persistência imediata.
- **Critério de aceite:** o diálogo abre pelo menu, as mudanças persistem
  entre execuções e a janela reflete a mudança sem reiniciar.

---

## 5. Fase 13 — Testes e CI (P1)

> Objetivo: **o que hoje só é verificado por busca de texto passa a ser
> verificado por comportamento**, e o caminho RAR deixa de ficar sem cobertura.

### F13-1 — Testes unitários da fila de tarefas

- **Arquivos:** novo `tests/test_task_queue.py`
- **O que fazer:** cobrir ordem de execução, cancelamento individual e em
  lote, sinalização do evento de cancelamento, persistência e truncamento do
  histórico, e a concorrência introduzida em F12-3.
- **Critério de aceite:** o módulo sai de zero testes diretos para uma suíte
  própria, sem depender de GTK.

### F13-2 — Testes de preferências e de i18n

- **Arquivos:** novo `tests/test_prefs.py`, novo `tests/test_i18n.py`
- **O que fazer:** cobrir merge com defaults, arquivo corrompido, escrita
  atômica (o arquivo antigo nunca fica truncado), migração de esquema, chaves
  de coluna; e cobrir locale, fallback, troca de idioma e tradução de string já
  importada.
- **Critério de aceite:** ambos os módulos têm suíte própria e a suíte falha
  se a atomicidade ou a migração forem quebradas.

### F13-3 — Testes headless dos diálogos de manutenção

- **Arquivos:** novo `tests/test_dialogs.py`
- **O que fazer:** cobrir SFX, reparo e comentário — coleta de configuração,
  validação (senhas diferentes, campos obrigatórios) e propagação de erro —
  no mesmo padrão headless já usado em `tests/test_ui.py`.
- **Critério de aceite:** os três diálogos têm cobertura automatizada.

### F13-4 — Cobertura medida, com piso

- **Arquivos:** `pyproject.toml`, `.github/workflows/ci.yml`
- **O que fazer:** medir cobertura com `coverage` sobre `unittest`, publicar o
  relatório no CI e definir um piso explícito (proposta: 70% de linhas),
  separado por `src/arkivo`.
- **Critério de aceite:** o CI falha quando a cobertura fica abaixo do piso.

### F13-5 — Testes comportamentais do instalador

- **Arquivos:** `tests/test_nautilus.py`, `install.sh`
- **O que fazer:** hoje os testes do instalador apenas procuram strings no
  script — passariam mesmo com os pacotes Debian e Fedora trocados de lugar.
  Substituir por execução real: `HOME` temporário + `PATH` com `python3`,
  gerenciador de pacotes e auxiliar de privilégio instrumentados, verificando
  o pacote escolhido e o comando executado em cada distro, além dos casos
  `--no-prompt`, "sem auxiliar de privilégio" e "typelib presente / runtime
  ausente".
- **Critério de aceite:** trocar os pacotes de lugar no script **quebra** o
  teste.

### F13-6 — CI mais próximo do usuário real

- **Arquivos:** `.github/workflows/ci.yml`, `scripts/build-deb.sh`
- **O que fazer:** acrescentar um job que **instala o `.deb` gerado** num
  contêiner e executa o app; validar o manifesto Flatpak (lint e, se viável,
  build); rodar `install.sh --no-prompt` em `HOME` limpo.
- **Critério de aceite:** o CI prova que o pacote gerado é instalável e que o
  instalador não aborta.

### F13-7 — Cobrir o caminho RAR sem redistribuir `rar`

- **Arquivos:** `tests/fixtures/`, `tests/test_backend.py`,
  `.github/workflows/ci.yml`
- **O que fazer:** `rar` é trialware e não pode ser distribuído; por isso os
  round-trips RAR são *skip* no CI e o caminho RAR fica sem cobertura
  automática. Versionar **fixtures RAR pequenas** (somente leitura) para
  exercitar listagem e extração com `unrar`, que está disponível no CI;
  manter a **escrita** RAR como teste opcional local, com o motivo do `skip`
  documentado.
- **Critério de aceite:** o log do CI mostra os testes de leitura RAR
  **executando**, não pulados.

---

## 6. Fase 14 — UX e produto (P2)

> Fora da primeira entrega. Especificado aqui para não se perder.

| ID | Item | Descrição resumida |
| :--- | :--- | :--- |
| F14-1 | Painel de prévia | Exibir texto/imagem do item selecionado sem extrair (paridade com o WinRAR) |
| F14-2 | Política de sobrescrita | Absorvida pela **F16-2** (diálogo de extração, ver `TAREFAS.md` Fase 16) |
| F14-3 | Filtros de formato | Expor `.iso`, `.cab`, `.lzh` (já funcionam via `7z`) |
| F14-4 | Volumes multivolume | Criar e extrair volumes com `rar -v` |
| F14-5 | Comparar arquivos | Comparar conteúdo de dois arquivos compactados |
| F14-6 | Benchmark | Comparar níveis de compressão, tamanho e tempo |
| F14-7 | Abas | Abrir vários arquivos na mesma janela |
| F14-8 | Outros gerenciadores | Dolphin e Thunar, além do Nautilus |

---

## 7. Fase 15 — Distribuição e documentação (P2/P3)

| ID | Item | Descrição resumida |
| :--- | :--- | :--- |
| F15-1 | AppImage | Empacotamento autocontido, como alternativa ao `.deb` |
| F15-2 | Flatpak validado | Manifesto conferido no CI (hoje existe mas não é verificado) |
| F15-3 | Release automatizado | Tag → `.deb` + AppImage + checksums + notas de versão |
| F15-4 | Documentação fiel | `docs/DESIGN.md` §9, `AUDIT_RESIDUAL_UNKNOWNS.md` e `docs/RESUMO_PROJETO.md` com estados e contagens coerentes com o código |
| F15-5 | Capturas reais | O manual ainda aponta para imagens placeholder |

---

## 8. Backlog repriorizado

| Item antigo | Destino |
| :--- | :--- |
| Suporte explícito a `.iso`, `.cab`, `.lzh` | F14-3 |
| Comparar dois arquivos compactados | F14-5 |
| Assistente de backup recorrente | F14-4 (junto com multivolume) |
| Integração com Dolphin/Thunar | F14-8 |
| Modo "benchmark" de compressão | F14-6 |
| Temas de ícones alternativos | F14-1 (junto com a prévia) |

---

## 9. Riscos e decisões em aberto

| Item | Risco | Como tratar |
| :--- | :--- | :--- |
| Concorrência na fila (F12-3) | Disco com exigência de I/O e cancelamento mais complexo | Limite padrão 2; sequencial como fallback; testes de tempo |
| Senha fora do `argv` (F11-7) | Nem todo binário aceita alternativa | Verificar empiricamente por binário e registrar o risco residual |
| Dividir `window.py` (F12-1) | Regressão em UI durante a movimentação | Cada extração é um commit isolado, com a suíte existente como rede |
| Trocar as chaves de coluna (F12-5) | Usuários existentes perdem a preferência | Migração do formato antigo para o novo |
| Concorrência entre F11 e F12 | Refatorar enquanto o app ainda trava é retrabalho | Ordem obrigatória: 11 antes de 12 |

**Decisões que ainda precisam do usuário:** limite padrão de concorrência
(F12-3), se o idioma deve ser selecionável pelo usuário ou fixo no sistema
(F12-6), e se `config.schema.json` deve ser validado ou removido (F12-5).

---

## 10. O que fica de fora (deliberadamente)

- **Reimplementar o algoritmo do RAR** — fora de questão; o motor são os binários.
- **Redistribuir `rar`** — é trialware; o app apenas detecta e orienta.
- **Rede, telemetria ou contas online** — o app é local por princípio.
- **Portar para outras interfaces além do Nautilus** — fica em F14-8.
- **Reescrever a UI do zero** — F12-1 é extração de responsabilidades, não
  redesenho.

---

## 11. Definição de pronto (global)

Uma tarefa só entra no quadro como concluída quando:

1. o critério de aceite descrito acima for **verdadeiro**;
2. `PYTHONPATH=src python3 -m unittest discover -s tests` passar **inteira**;
3. `ruff check .` e `mypy` passarem sem erros;
4. a UI tiver sido executada (ao menos `xvfb-run -a ./run.sh`) quando a mudança
   for visual;
5. `TAREFAS.md` (checkbox, painel e registro de datas) e `CHANGELOG.md`
   estiverem atualizados.
