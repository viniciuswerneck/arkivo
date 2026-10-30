# Manual do Usuário — Arkivo

Arkivo é um gerenciador de arquivos compactados para Linux com interface
inspirada no WinRAR. Abre, cria, lista, testa e extrai arquivos RAR, ZIP,
7z e tar.

## Instalação

Execute `./install.sh` (não requer root). O Arkivo será instalado em
`~/.local/bin/arkivo` e integrado ao menu de aplicações e ao Nautilus.

## Primeiros passos

- Abra um arquivo: `arkivo arquivo.rar` ou duplo-clique no gerenciador de arquivos.
- Crie um arquivo: clique em **Adicionar** (ou `Ctrl+N`).
- Extraia: selecione itens e clique em **Extrair para** (ou `Alt+E`).
- Teste integridade: **Testar** (ou `Alt+T`).
- Navegue em pastas internas: duplo-clique para entrar, `Backspace` para subir.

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

## Formatos suportados

RAR (abrir, criar, listar, extrair, reparar), ZIP, 7z, tar, gzip, bzip2, xz.
A criação de RAR requer o binário `rar` no sistema (trialware, não redistribuído).

## Integração com o Nautilus

Clique com o botão direito em arquivos/pastas para:
- Compactar com Arkivo
- Extrair aqui com Arkivo
- Extrair para… com Arkivo
- Abrir com Arkivo

## Suporte

Problemas e sugestões: https://github.com/viniciuswerneck/arkivo/issues
