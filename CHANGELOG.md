# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/)
e versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]

### Alterado

- O CI mede a cobertura dos testes e falha abaixo de 70%.
- O CI testa a leitura de RAR com o `unrar` oficial e arquivos de teste
  prontos, sem precisar (nem redistribuir) o `rar`.
- O CI instala o `.deb` num Ubuntu 24.04 limpo e abre o app, roda o
  `install.sh --no-prompt` num HOME vazio e valida o manifesto Flatpak.
- Os testes do instalador são conferidos por mutação: defeitos plantados numa
  cópia do `install.sh` precisam ser pegos.
- Os programas `rar`, `unrar` e `7z` são procurados uma vez por sessão, não a
  cada operação. Instalou um deles com o Arkivo aberto? `F5` procura de novo.

### Adicionado

- **Preferências** (`Ctrl+,`): tamanho dos ícones, colunas da lista, itens
  ocultos no navegador de pastas e idioma da interface (do sistema,
  Português ou English). Valem na hora e ficam gravadas; o idioma vale na
  próxima abertura.
- **Modo navegador de pastas**, como no WinRAR: sem nenhum arquivo aberto, a
  janela mostra as pastas do computador (começando na pasta pessoal). Duplo
  clique entra numa pasta, abre um arquivo compactado ou abre os demais no
  aplicativo padrão; `Backspace` sobe; `Alt+A` compacta os itens
  selecionados. Ao fechar um arquivo, a lista volta para a pasta dele.

### Corrigido

- **Histórico de tarefas corrompido impedia o app de abrir** (por exemplo,
  uma lista com itens que não são tarefas). Itens inválidos agora são
  ignorados, e o histórico é gravado de forma atômica.
- **Os itens "Coluna: …" do menu nunca funcionaram** (a ação não recebia o
  nome da coluna, e o GTK os deixava desativados). Agora mostram e escondem
  as colunas, e a escolha é lembrada.
- **Preferências com chaves estáveis**: as colunas eram guardadas pelo título
  em português; o arquivo de configuração passa à versão 2, e o da versão
  anterior é convertido sozinho, sem perder as escolhas.
- **Mensagens de erro em português com o sistema em inglês**: os erros do
  motor (arquivo não encontrado, arquivo bloqueado, senha, formato que não
  permite excluir...) agora seguem o idioma do sistema.
- **Trocar o idioma em execução não tinha efeito** nos módulos que já tinham
  importado a função de tradução.
- **Com o `unrar-free` (Debian/Ubuntu), extrair um RAR atual "dava certo"
  sem gravar nada**: ele não lê RAR5, pula os itens e sai sem erro. Agora o
  Arkivo o ignora e usa o `7z`; quando o `7z` da distribuição não consegue
  descomprimir RAR, a mensagem diz para instalar o pacote `unrar`. O
  comentário de um RAR também passa a ser lido pelo `7z`.
- **Senha errada ao extrair um RAR dava erro genérico** ("Extracting from …")
  com o `unrar` 7.x, que mudou a mensagem; agora o Arkivo pede a senha de novo.
- **Reparar, Comentário e Gerar SFX não mostravam o resultado**: o diálogo
  fechava ao clicar e o trabalho seguia escondido, sem progresso nem erro.
  Agora a operação aparece no painel de tarefas, o erro abre um diálogo e o
  sucesso aparece num aviso.
- **Reparar com volumes de recuperação (.rev) não reparava nada**: os `.rev`
  eram passados como se fossem o arquivo. Agora os volumes que faltam ou
  estão danificados são reconstruídos (`rar rc`); os `.rev` precisam estar
  na pasta do arquivo.
- **O arquivo reparado ia parar na pasta de onde o Arkivo foi aberto**; agora
  fica ao lado do original (`rebuilt.<nome>`), e o aviso diz o nome.
- **Gerar SFX falhava com mensagem do `rar` em inglês** quando o `rar` foi
  instalado sem o `default.sfx` ao lado (o `rar` só o procura em `/etc`,
  `/usr/lib`…). Agora o módulo é procurado também na pasta do `rar`, e a
  falta dele é explicada.

## [1.3.0] — 2026-12-13

Versão de paridade com o WinRAR e de robustez do núcleo (Fases 11 e 16).

### Adicionado

- **Proteger (`Alt+P`), Bloquear (`Alt+L`) e Converter (`Alt+Q`)**, como no
  WinRAR. Proteger acrescenta registro de recuperação a um RAR; Bloquear
  impede alterações (pede confirmação e mantém o registro de recuperação);
  Converter cria uma cópia em outro formato ao lado do original, com a mesma
  senha. `Alt+F` também abre a busca.
- **Informações do arquivo (`Alt+I`)**: formato e versão, sólido, registro de
  recuperação, bloqueio, nomes criptografados, número de arquivos e pastas,
  tamanho original e compactado (somando os volumes) e taxa.
- **Renomear dentro do arquivo (`F2`)** em RAR, ZIP, 7z e tar: pastas levam o
  conteúdo junto, e um nome que já existe na pasta é recusado.
- **Excluir (`Del`) em ZIP, 7z e tar**, não só em RAR. Também funciona em
  arquivos com nomes protegidos por senha.
- **Arquivos protegidos por senha**: o Arkivo pede a senha ao abrir um arquivo
  com nomes criptografados, ou ao extrair, ver, testar ou arrastar itens
  criptografados. A senha é conferida na hora ("Senha incorreta" pergunta de
  novo) e fica só na memória, até fechar o arquivo. Antes, esses arquivos
  não abriam ou a extração falhava sem explicação.
- **Opções de criação como no WinRAR** no "Novo arquivo": dividir em volumes,
  arquivo sólido, registro de recuperação, criptografar nomes de arquivos,
  testar após compactar e excluir os originais após compactar (só depois de
  o arquivo passar no teste). Cada opção aparece só nos formatos que a
  suportam.
- **Arrastar itens da lista para o gerenciador de arquivos** extrai esses
  itens onde forem soltos, como arrastar do WinRAR para o Explorer. A extração
  só acontece ao soltar (em segundo plano), e só os itens arrastados chegam ao
  destino, sem as pastas de cima.
- **Abrir um arquivo compactado que está dentro de outro**, como no WinRAR:
  duplo clique num `.zip`/`.rar`/`.7z` interno o abre na própria janela, com
  o endereço `externo.zip › pasta/interno.zip`. Subir (ou `Backspace`) na raiz
  volta ao externo; se o interno foi alterado, o Arkivo oferece gravá-lo de
  volta. Extrair a partir dele usa a pasta do arquivo externo.
- **Editar um item aberto com "Ver" e gravar de volta no arquivo**, como no
  WinRAR. Ao voltar para o Arkivo, fechar o arquivo ou sair, ele pergunta
  "Atualizar <arquivo>?" com os itens modificados; "Atualizar" grava no mesmo
  caminho interno (RAR, ZIP, 7z).
- **"Extrair para “nome/”"**, o atalho mais usado do WinRAR: extrai numa
  pasta com o nome do arquivo, ao lado dele. Está no menu Comandos, no menu
  de contexto (com o nome do arquivo aberto), no Nautilus e na linha de
  comando (`arkivo --extract-to-folder arquivo.zip`). Se a pasta já existe,
  extrai dentro dela e pergunta antes de sobrescrever.
- **Diálogo "Caminho e opções de extração" (`Alt+E`)**, como no WinRAR:
  pasta de destino (padrão: pasta com o nome do arquivo, ao lado dele) e o que
  fazer com arquivos existentes — Perguntar (padrão), Sobrescrever, Pular ou
  Renomear.
- **Adicionar ao arquivo aberto, como no WinRAR.** Com um arquivo aberto,
  `Alt+A` (ou o botão Adicionar) escolhe arquivos ou pastas e os grava no
  arquivo; soltar itens na janela faz o mesmo, após confirmação. Os itens vão
  para a pasta interna em que você está, e a lista recarrega sem sair dela.
  Funciona em RAR (exige `rar`), ZIP e 7z. Sem arquivo aberto, soltar itens
  que não são um arquivo compactado abre "Novo arquivo" já com eles.

### Corrigido

- **Configuração corrompida impedia o app de abrir**: um `config.json` com
  tipos errados (por exemplo `"window_width": "abc"`, ou uma lista no lugar
  do objeto) derrubava a janela na inicialização, sem mensagem. Agora cada
  valor inválido volta ao padrão, e a gravação é atômica (uma queda no meio
  não deixa o arquivo pela metade).
- **Interface em inglês quase toda em português**: o catálogo `po/en.po`
  tinha 254 de 272 frases copiadas do português, porque o script só
  traduzia entradas vazias. Todas as frases têm tradução agora, e um teste
  falha se alguma ficar sem tradução ou com placeholder diferente.
- **7z com vários itens não ficava sólido** (comprimia pior): cada item era
  adicionado numa chamada separada. 7z e ZIP agora são criados de uma vez.
- **Excluir um item com `*` ou `?` no nome apagava outros**: excluir
  `a*b.txt` levava junto `aXb.txt`. No ZIP/7z/tar o nome agora é literal; no
  RAR, onde não há como evitar, a exclusão é recusada com explicação.
- **Pastas sumidas em alguns ZIPs**: quando o ZIP não guarda uma entrada
  para a pasta (só `pasta/a.txt`), ela não aparecia na janela.
- **7z com nomes criptografados e vários itens** falhava ao criar ou ao
  adicionar itens.
- Excluir o último item de um RAR (que o `rar` apaga) dava erro ao
  recarregar; agora o arquivo é fechado.
- **Menu do Arkivo sumia do Nautilus sem explicação**: sem as bindings do
  Nautilus, sem o comando `arkivo` ou com falha ao iniciá-lo, a extensão
  ficava calada. Agora avisa o motivo no terminal/journal do Nautilus
  (detalhes com `NAUTILUS_PYTHON_DEBUG=misc`).
- **Linha de comando e Nautilus com vários arquivos**: `--extract-here a.zip
  b.zip` só tratava bem o primeiro; agora extrai todos, um de cada vez, e
  pula os que não abrem. Com o Arkivo já aberto, "Extrair aqui" pelo
  Nautilus não fazia nada (a instância aberta recebia só o nome do arquivo,
  sem a opção); agora funciona. Opção inválida mostra o uso e sai com erro,
  em vez de ser ignorada. Novas opções `--help` e `--version`.
- **Cancelar nem sempre parava a operação**: o pedido só era notado quando o
  `7z`/`unrar` imprimia uma linha, então uma extração "calada" seguia até o
  fim. Agora cancelar encerra o processo em até 2 segundos (à força, se
  preciso) e a próxima tarefa da fila começa.
- **Abrir ou recarregar um arquivo grande travava a janela** até a listagem
  terminar. Agora a lista é lida em segundo plano ("Abrindo nome…") e, se a
  abertura falhar, o arquivo que estava aberto continua funcionando.
- **A senha aparecia na linha de comando** do `rar`/`unrar`/`7z` (`-psenha`),
  legível por qualquer usuário do computador com `ps` enquanto a operação
  rodava. Agora ela vai pela entrada padrão, e os binários rodam sem terminal
  (também não podem mais travar perguntando algo no terminal de onde o
  Arkivo foi aberto).
- **Abrir um RAR dividido mostrava só os arquivos do primeiro volume**; agora
  lista todos os volumes, com cada arquivo uma vez só.
- **Extrair uma pasta de um RAR podia extrair o arquivo inteiro**: o `unrar`
  tratava o nome como pasta de destino quando ele terminava em `/` ou
  coincidia com uma pasta do diretório atual (por exemplo, `Documentos` com o
  app aberto na pasta pessoal). Pelo mesmo motivo, excluir `pasta/` de um RAR
  apagava todos os itens e o próprio arquivo.
- **"Ver" apagava a cópia temporária em 30 segundos**, mesmo com o programa
  ainda lendo o arquivo, e travava a janela durante a extração. Agora extrai
  em segundo plano e só apaga ao fechar o arquivo ou o app.
- **`Ctrl+Q` encerrava o app sem passar pelo fechamento da janela** (e, com
  isso, sem salvar o tamanho da janela). Agora "Sair" fecha a janela.
- **Extrair sobrescrevia arquivos existentes sem perguntar** (inclusive
  "Extrair aqui" pela janela, linha de comando e Nautilus). Agora, se algo já
  existe no destino, o Arkivo lista os conflitos e pergunta uma vez: Pular
  (padrão), Renomear, Sobrescrever ou Cancelar.
- Os testes de interface gravavam tarefas no histórico real do usuário
  (`~/.local/state/arkivo/tarefas.json`); agora usam um arquivo temporário.
- **Pastas de arquivos `.7z` apareciam como arquivos** e não dava para
  entrar nelas: o `7z` não informa `Folder` para esse formato, só o atributo
  `D`, que agora também é considerado.
- **Botões e menus sempre desabilitados.** Adicionar (`Alt+A`), Ver
  (`Alt+V`), Localizar (`Ctrl+F`), "Ícones grandes" e "Coluna: …" ficavam
  cinza em qualquer situação, e selecionar uma linha não habilitava Ver,
  Excluir nem Propriedades. Os estados agora seguem o arquivo aberto e a
  seleção. Por enquanto, Adicionar abre "Novo arquivo".
- **Comentário de arquivo RAR não funcionava.** Salvar falhava sempre
  (`rar c -z@<arquivo>` procurava um arquivo com `@` no nome) e ler devolvia
  vazio (o parser não reconhecia "Archive comment:"). Agora a gravação usa
  `-z<arquivo>` e a leitura usa `rar cw`, preservando acentos e linhas em
  branco; só com o `unrar` o comentário pode ser lido (a gravação exige o
  `rar`). Gravar um comentário vazio o remove.
- **Segurança: nomes de arquivo viravam opções dos binários.** Um item cujo
  nome começa com `-` era lido como switch: compactar um arquivo chamado
  `-sdel` com 7z **apagava a origem**, e extrair seletivamente um item como
  `-spf` desligaria a proteção do 7z contra caminhos absolutos. Agora todo
  comando do `7z` usa `--` e todo comando do `rar`/`unrar` usa `-@` (no
  `unrar`, `@nome` era lido como lista de arquivos mesmo depois de `--`).
- **Cancelar uma tarefa podia deixar duas rodando ao mesmo tempo.** A fila
  iniciava a próxima antes de o processo cancelado terminar, e o aviso tardio
  do worker trocava o estado de "cancelada" para "erro" e puxava mais uma
  tarefa. A fila agora só avança quando o worker termina, ignora avisos
  repetidos, e a janela garante esse aviso mesmo se o worker falhar com uma
  exceção inesperada.
- **Criar `.tar.gz`, `.tar.bz2` e `.tar.xz` falhava** com `E_INVALIDARG`: o
  `7z` não cria tar e compressão num passo só. A criação agora usa o módulo
  `tarfile` da biblioteca padrão, com o nível 0–5 da interface mapeado para o
  do compressor, progresso por item e cancelamento sem deixar arquivo parcial
  (grava em `.<nome>.part` e só então renomeia).
- **Abrir um tar comprimido mostrava só um `x.tar`** em vez do conteúdo (o `7z`
  enxerga apenas a camada gzip/bzip2/xz). Listar e extrair `.tar.gz`/`.tgz`,
  `.tar.bz2`/`.tbz2` e `.tar.xz`/`.txz` agora também passam pelo `tarfile`,
  com o filtro `data` (PEP 706) somado à validação anti zip-slip existente.
- Pedir senha para um tar agora falha com mensagem clara (o formato não
  suporta senha).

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
