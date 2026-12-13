# Manual do Usuário — Arkivo

Arkivo é um gerenciador de arquivos compactados para Linux com interface
inspirada no WinRAR. Abre, cria, lista, testa e extrai arquivos RAR, ZIP,
7z e tar.

![Tela inicial do Arkivo sem arquivo aberto](assets/manual/initial-screen.png)
_(captura de tela da janela principal sem nenhum arquivo aberto)_

![Arkivo com arquivo RAR aberto](assets/manual/opened-archive.png)
_(captura de tela da janela principal com um arquivo RAR aberto e itens listados)_

## Instalação

Execute `./install.sh` (não requer root). O Arkivo será instalado em
`~/.local/bin/arkivo` e integrado ao menu de aplicações e ao Nautilus.
Para instalar sem perguntas (scripts, CI), use `./install.sh --no-prompt`.

Alternativamente, gere e instale o pacote `.deb`:

```bash
./scripts/build-deb.sh
sudo apt install ./dist/arkivo_1.3.0_all.deb
```

O `.deb` instala em `/usr` e recomenda `python3-nautilus`, necessário para a
integração com o gerenciador de arquivos.

![Dialog de instalação](assets/manual/install-dialog.png)
_(captura de tela do assistente de instalação)_

## Primeiros passos

- Sem nenhum arquivo aberto, a janela mostra as pastas do computador, como o
  WinRAR (começa na sua pasta pessoal; itens ocultos ficam de fora).
  Duplo-clique entra numa pasta, abre um arquivo compactado no Arkivo ou
  qualquer outro arquivo no aplicativo padrão; `Backspace` ou ↑ sobe um
  nível. Selecione itens e use **Adicionar** (`Alt+A`) para compactá-los: o
  nome sugerido é o do item (ou o da pasta, se forem vários). Ao fechar um
  arquivo, a lista volta para a pasta dele.
- Abra um arquivo: `arkivo arquivo.rar` ou duplo-clique no gerenciador de arquivos.
- Crie um arquivo: clique em **Adicionar** (ou `Ctrl+N`).
- Adicione a um arquivo aberto: **Adicionar** (`Alt+A`) ou arraste arquivos e
  pastas para a janela. Eles vão para a pasta interna em que você está.
- Arraste itens da lista para uma pasta do gerenciador de arquivos (ou para a
  área de trabalho) para extraí-los ali.
- Arquivos com senha: se os nomes também estiverem criptografados, a senha é
  pedida ao abrir; senão, ao extrair, ver, testar ou arrastar um item
  protegido. Ela vale até você fechar o arquivo e nunca é gravada em disco.
- Extraia: selecione itens e clique em **Extrair para** (ou `Alt+E`). Escolha a
  pasta de destino e o que fazer com arquivos que já existem; por padrão o
  Arkivo pergunta antes de sobrescrever qualquer coisa.
- Teste integridade: **Testar** (ou `Alt+T`).
- Veja propriedades de um item: selecione **um** arquivo e use o menu de contexto → **Propriedades** (nome, tamanho, compactado, método, CRC32 e data em duas colunas).
- Navegue em pastas internas: duplo-clique para entrar, `Backspace` para subir.
  Um arquivo compactado dentro de outro também abre com duplo-clique; na raiz
  dele, `Backspace` volta ao arquivo externo.
- Abra um item no aplicativo padrão com duplo-clique ou **Ver** (`Alt+V`). Se
  você editar e salvar, ao voltar para o Arkivo ele pergunta se deve atualizar
  o arquivo compactado. As cópias temporárias são apagadas ao fechar o arquivo.

![Menu Arquivo → Abrir](assets/manual/file-menu-open.png)
 _(captura de tela do menu Arquivo → Abrir...)_

![Dialog de abertura de arquivo](assets/manual/open-file-dialog.png)
 _(captura de tela do diálogo de abertura de arquivos)_

## Preferências

**Opções → Preferências** (`Ctrl+,`) reúne o tamanho dos ícones, as colunas
da lista, se o navegador de pastas mostra itens ocultos e o idioma da
interface (do sistema, Português ou English). As mudanças valem na hora, menos
o idioma, que vale na próxima vez que o Arkivo for aberto. Tudo fica em
`~/.config/arkivo/config.json`; se esse arquivo estiver danificado, o Arkivo
usa os valores padrão em vez de deixar de abrir.

## Atalhos de teclado (WinRAR)

| Ação | Atalho |
|------|--------|
| Adicionar | `Ctrl+N` / `Alt+A` |
| Extrair para | `Alt+E` |
| Testar | `Alt+T` |
| Ver | `Alt+V` |
| Excluir | `Del` |
| Renomear | `F2` |
| Informações do arquivo | `Alt+I` |
| Proteger (registro de recuperação, RAR) | `Alt+P` |
| Bloquear (RAR; não tem volta) | `Alt+L` |
| Converter para outro formato | `Alt+Q` |
| Localizar | `Ctrl+F` |
| Assistente | `F1` |
| Abrir | `Ctrl+O` |
| Fechar | `Ctrl+W` |
| Sair | `Ctrl+Q` |
| Atualizar | `F5` |
| Subir pasta | `Backspace` |
| Entrar pasta | `Enter` |

![Atalho Ctrl+N para novo arquivo](assets/manual/shortcut-new.png)
 _(pressione `Ctrl+N` para abrir o diálogo de criação)_

![Atalho Alt+E para extrair](assets/manual/shortcut-extract.png)
 _(pressione `Alt+E` para extrair itens)_

## Formatos suportados

RAR (abrir, criar, listar, extrair, reparar), ZIP, 7z, tar, gzip, bzip2, xz.
A criação de RAR requer o binário `rar` no sistema (trialware, não redistribuído).

**Adicionar** (`Alt+A`), **Excluir** (`Del`) e **Renomear** (`F2`) alteram o arquivo aberto em RAR
(com o `rar`), ZIP, 7z e tar sem compressão (com o `7z`). Tar comprimido
(`.tar.gz` etc.) e formatos só de leitura não podem ser alterados: crie um
novo arquivo. Ao excluir o último item, o `rar` apaga o próprio arquivo e o
Arkivo o fecha. Um nome com `*` ou `?` não pode ser excluído de um RAR se
alcançar outros itens (o `rar` trata esses caracteres como curinga).

**Proteger** (`Alt+P`) acrescenta um registro de recuperação de 3% a um RAR,
como o WinRAR; com ele, **Reparar** (`Alt+R`) consegue recuperar danos. O
reparo cria uma cópia, `rebuilt.<nome>`, ao lado do original, que não muda.
Num RAR dividido em volumes, informe os volumes de recuperação (`.rev`, na
mesma pasta) para reconstruir os volumes que faltam. **Gerar SFX** precisa
do módulo `default.sfx`, que vem no pacote do `rar`: deixe-o na pasta do
binário. **Bloquear**
(`Alt+L`) impede para sempre qualquer alteração no RAR (o registro de
recuperação é mantido). **Converter** (`Alt+Q`) cria, ao lado do original, uma
cópia em outro formato; se o original tem senha, a cópia fica com a mesma.

No "Novo arquivo", o grupo **Opções** traz o que o WinRAR oferece na criação:
dividir em volumes (100 MB, CD, FAT32, DVD ou um tamanho em MB), arquivo
sólido e registro de recuperação (RAR), criptografar nomes de arquivos (RAR e
7z, com senha), testar após compactar e excluir os originais após compactar.
Os originais só são apagados se o arquivo criado passar no teste.

![Dialog de criação de arquivo com formato RAR selecionado](assets/manual/create-dialog.png)
 _(captura de tela do diálogo "Novo arquivo" com formato RAR)_

## Integração com o Nautilus

Clique com o botão direito em arquivos/pastas para:
- Compactar com Arkivo
- Extrair aqui com Arkivo
- Extrair para “nome/” (pasta com o nome do arquivo, ao lado dele)
- Extrair para… com Arkivo
- Abrir com Arkivo

![Menu de contexto Nautilus "Extrair aqui com Arkivo"](assets/manual/nautilus-extract-here.png)
 _(clique direito → "Extrair aqui com Arkivo")_

![Menu de contexto Nautilus "Compactar com Arkivo"](assets/manual/nautilus-pack.png)
 _(clique direito → "Compactar com Arkivo")_

### Requisitos

A integração usa as extensões Python do Nautilus. São **duas** coisas
distintas, e ambas precisam estar presentes:

| Componente | Para que serve | Como verificar |
| :--- | :--- | :--- |
| **Runtime** (`libnautilus-python.so`) | O carregador que o Nautilus usa para carregar a extensão `.py` | `ls /usr/lib/*/nautilus/extensions-4/libnautilus-python.so` |
| **Bindings** (typelib GObject) | As classes `Nautilus.*` usadas pelo código Python | `python3 -c "from gi.repository import Nautilus; print('ok')"` |

> Atenção: `gir1.2-nautilus-4.1` e `python3-nautilus` são **pacotes
> separados**. Ter as bindings não garante que a extensão carregue — o
> verificador do instalador exige o runtime.

```bash
# runtime (o que realmente carrega a extensão)
ls /usr/lib/*/nautilus/extensions-4/libnautilus-python.so

# bindings
python3 -c "from gi.repository import Nautilus; print('ok')"
```

Se faltar, instale conforme a distro:

```bash
sudo apt-get install python3-nautilus   # Debian/Ubuntu
sudo dnf install nautilus-python        # Fedora
sudo pacman -S nautilus-python          # Arch
sudo zypper install nautilus-python     # openSUSE
```

Depois de instalar ou atualizar, reinicie o Nautilus para que a extensão seja
recarregada:

```bash
nautilus -q
```

O menu de contexto é construído pelo processo do próprio Nautilus — reiniciar
apenas o Shell GNOME (Alt+F2, `r`) não recarrega a extensão.

**O menu não aparece ou não faz nada?** Rode o Nautilus pelo terminal: a
extensão avisa o motivo (bindings ausentes, comando `arkivo` não encontrado,
falha ao iniciar o Arkivo). Para ver também os detalhes:

```bash
nautilus -q
NAUTILUS_PYTHON_DEBUG=misc nautilus
```

## Linha de comando

```bash
arkivo                                  # janela vazia
arkivo a.rar b.zip                      # cada arquivo na sua janela
arkivo --extract-here a.zip b.7z        # extrai cada um na própria pasta
arkivo --extract-to-folder a.zip b.7z   # extrai cada um em "nome/"
arkivo --extract a.zip                  # pergunta o destino
arkivo --create --destination x.rar item1 pasta2
arkivo --help
```

Com vários arquivos, eles são abertos e extraídos **um de cada vez, na
ordem**; um arquivo que não abre (ou cuja senha você cancela) é pulado e os
outros seguem. Se o Arkivo já estiver aberto, o comando vai para a janela
existente. Opção desconhecida mostra o uso e sai com código 2. Use `--`
antes de nomes que comecem com hífen.

## Suporte

Problemas e sugestões: https://github.com/viniciuswerneck/arkivo/issues
