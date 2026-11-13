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

![Dialog de instalação](assets/manual/install-dialog.png)
_(captura de tela do assistente de instalação)_

## Primeiros passos

- Abra um arquivo: `arkivo arquivo.rar` ou duplo-clique no gerenciador de arquivos.
- Crie um arquivo: clique em **Adicionar** (ou `Ctrl+N`).
- Extraia: selecione itens e clique em **Extrair para** (ou `Alt+E`).
- Teste integridade: **Testar** (ou `Alt+T`).
- Veja propriedades de um item: selecione **um** arquivo e use o menu de contexto → **Propriedades** (nome, tamanho, compactado, método, CRC32 e data em duas colunas).
- Navegue em pastas internas: duplo-clique para entrar, `Backspace` para subir.

![Menu Arquivo → Abrir](assets/manual/file-menu-open.png)
 _(captura de tela do menu Arquivo → Abrir...)_

![Dialog de abertura de arquivo](assets/manual/open-file-dialog.png)
 _(captura de tela do diálogo de abertura de arquivos)_

## Atalhos de teclado (WinRAR)

| Ação | Atalho |
|------|--------|
| Adicionar | `Ctrl+N` / `Alt+A` |
| Extrair para | `Alt+E` |
| Testar | `Alt+T` |
| Ver | `Alt+V` |
| Excluir | `Del` |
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

![Dialog de criação de arquivo com formato RAR selecionado](assets/manual/create-dialog.png)
 _(captura de tela do diálogo "Novo arquivo" com formato RAR)_

## Integração com o Nautilus

Clique com o botão direito em arquivos/pastas para:
- Compactar com Arkivo
- Extrair aqui com Arkivo
- Extrair para… com Arkivo
- Abrir com Arkivo

![Menu de contexto Nautilus "Extrair aqui com Arkivo"](assets/manual/nautilus-extract-here.png)
 _(clique direito → "Extrair aqui com Arkivo")_

![Menu de contexto Nautilus "Compactar com Arkivo"](assets/manual/nautilus-pack.png)
 _(clique direito → "Compactar com Arkivo")_

## Suporte

Problemas e sugestões: https://github.com/viniciuswerneck/arkivo/issues
