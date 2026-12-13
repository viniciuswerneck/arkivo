# Design — Interface estilo WinRAR

> Objetivo: **familiaridade imediata** para quem vem do Windows, sem copiar
> marca, ícones ou assets do WinRAR. Referência funcional: WinRAR 6.x/7.x em
> modo clássico (não o tema "Windows 11").

## 1. Princípios

1. **Parecido, não igual.** Estrutura, vocabulário e atalhos iguais; identidade
   visual própria (cores, ícones e nome do Arkivo).
2. **Denso, não apertado.** WinRAR mostra muita informação por tela: linhas de
   ~28 px, colunas alinhadas, sem cartões arredondados gigantes.
3. **Tudo visível.** As 7 ações principais ficam na toolbar, não escondidas em
   menu hambúrguer.
4. **Teclado primeiro.** Todo atalho do WinRAR tem equivalente.
5. **Nada bloqueia.** Progresso sempre visível na barra de status e em diálogo.

## 2. Anatomia da janela

```
┌──────────────────────────────────────────────────────────────────────┐
│  Arkivo — backup.rar                                         [_][□][X]│  título
├──────────────────────────────────────────────────────────────────────┤
│ Arquivo  Comandos  Ferramentas  Favoritos  Opções  Ajuda              │  menu
├──────────────────────────────────────────────────────────────────────┤
│  ┌────┐ ┌────┐ ┌────┐ ┌────┐ ┌────┐ ┌────┐ ┌────┐                    │
│  │ ＋ │ │ ⇩  │ │ ✓  │ │ 👁 │ │ 🗑 │ │ 🔍 │ │ ✨ │                    │  toolbar
│  │Add │ │Extr│ │Test│ │View│ │Del │ │Find│ │Wiz │                    │
│  └────┘ └────┘ └────┘ └────┘ └────┘ └────┘ └────┘                    │
├──────────────────────────────────────────────────────────────────────┤
│ 📁 /home/vinicius/Downloads/backup.rar                          [↻]  │  endereço
├──────────────────────────────────────────────────────────────────────┤
│ Nome                    │ Tamanho │ Compact. │ Modificado │ CRC32     │  cabeçalho
│ 📄 documento.pdf        │ 1,2 MB  │  1,1 MB  │ 29/10 22:14│ A1B2C3D4  │
│ 📁 fotos/               │       0 │        0 │ 28/10 09:02│           │
│ 📄 fotos/IMG_001.jpg    │ 3,4 MB  │  3,3 MB  │ 28/10 09:02│ 99AA88BB  │
├──────────────────────────────────────────────────────────────────────┤
│ 3 itens, 4,6 MB (selecionados: 0)          Taxa: 96%   [▓▓▓ 45%]      │  status
└──────────────────────────────────────────────────────────────────────┘
```

### Mapeamento de widgets

| Elemento | Widget GTK4 | Observações |
| :--- | :--- | :--- |
| Título | `Adw.WindowTitle` no `Gtk.HeaderBar` | mostra nome do arquivo + contagem |
| Menu | `Gtk.PopoverMenuBar` + `Gio.Menu` | visual plano, altura ~32 px |
| Toolbar | `Gtk.Box` + `ToolButton` custom | ícone 24 px acima do rótulo 11 px |
| Endereço | `Gtk.Entry` somente leitura + botão subir | mostra caminho do arquivo aberto |
| Lista | `Gtk.ColumnView` + `Gtk.SingleSelection` | `Gio.ListStore` de `EntryItem` |
| Status | `Gtk.Box` + `Gtk.Label` + `Gtk.ProgressBar` | progresso inline, não diálogo |
| Contexto | `Gtk.PopoverMenu` + `Gtk.GestureClick` (botão 3) | mesmas ações da toolbar |

## 3. Menus (equivalência WinRAR)

| Menu | Itens mínimos |
| :--- | :--- |
| **Arquivo** | Abrir… (`Ctrl+O`), Novo arquivo… (`Ctrl+N`), Fechar (`Ctrl+W`), Sair (`Ctrl+Q`) |
| **Comandos** | Adicionar (`Alt+A`), Extrair para… (`Alt+E`), Testar (`Alt+T`), Ver (`Alt+V`), Excluir (`Del`), Localizar (`Ctrl+F`), Assistente (`Alt+W`) |
| **Ferramentas** | Mostrar informações, Reparar, Gerar SFX, Comparar arquivos |
| **Favoritos** | Pastas favoritas, Adicionar aos favoritos |
| **Opções** | Ícones grandes/pequenos, Mostrar colunas, Senha padrão, Configurações |
| **Ajuda** | Manual (`F1`), Atalhos, Sobre o Arkivo |

## 4. Toolbar

Sete botões, nesta ordem (padrão WinRAR):

| Botão | Ação | Atalho | Estado |
| :--- | :--- | :--- | :--- |
| Adicionar | sem arquivo: criar; com arquivo: adicionar na pasta atual (também ao soltar itens) | `Alt+A` | F16-1 |
| Extrair para | diálogo de destino + sobrescrita (perguntar por padrão) | `Alt+E` | ✅ F16-2 |
| Testar | verificar integridade | `Alt+T` | F5 |
| Ver | abrir item selecionado | `Alt+V` | F3 |
| Excluir | remover do arquivo | `Del` | F5 |
| Renomear | renomear dentro do arquivo | `F2` | F16-9 |
| Informações | informações do arquivo compactado | `Alt+I` | F16-10 |
| Proteger / Bloquear | registro de recuperação / impedir alterações (RAR) | `Alt+P` / `Alt+L` | F16-11 |
| Converter | recriar em outro formato | `Alt+Q` | F16-11 |
| Navegador de pastas | sem arquivo aberto, a lista mostra o disco | `Backspace` sobe | F16-12 |
| Localizar | filtrar/buscar | `Ctrl+F` | F3 |
| Assistente | fluxo guiado | `Alt+W` | F1 (placeholder) |

Regras: botão desabilitado quando não aplicável (estados recalculados a cada
mudança de seleção; coberto por `tests/test_ui.py`); tooltip sempre com
`"Extrair para (Alt+E)"`; separador visual entre grupos; tamanho configurável
(ícones grandes padrão, pequenos em `Opções`).

## 5. Colunas da lista

| Coluna | Fonte (backend) | Largura | Ordenável |
| :--- | :--- | ---: | :--- |
| Nome | `Entry.name` | flexível | ✅ |
| Tamanho | `Entry.size` | 90 px | ✅ |
| Compactado | `Entry.packed_size` | 90 px | ✅ |
| Modificado | `Entry.mtime` | 130 px | ✅ |
| CRC32 | `Entry.crc` | 90 px | ✅ |
| Método | `Entry.method` | 90 px (oculta) | ✅ |

- Ícone por tipo à esquerda do nome (`folder` para diretórios).
- Clique no cabeçalho alterna asc/desc com indicador.
- Duplo clique: pasta → navegar; arquivo compactado → abrir na janela (subir na
  raiz volta ao externo); outro arquivo → "Ver".
- `Enter` = duplo clique; `Backspace` = subir um nível dentro do arquivo.
- Arrastar da lista para fora = extrair os itens no destino (extração só ao
  soltar); soltar de volta na própria janela é ignorado.

## 6. Barra de status

Da esquerda para a direita:

1. `"3 itens, 4,6 MB"` ou `"1 de 7 selecionado, 1,2 MB"`.
2. `"Taxa: 96%"` (só quando aplicável).
3. Área de mensagem transitória ("Extraindo 45%…").
4. `Gtk.ProgressBar` fina, oculta em repouso.

## 7. Menu de contexto (botão direito)

Extrair para… · Extrair aqui · Extrair para “nome/” · Ver · Abrir com… · Testar · Excluir · Propriedades
· Selecionar tudo · Atualizar

## 8. Diferenças conscientes

| WinRAR | Arkivo | Motivo |
| :--- | :--- | :--- |
| Ícones 3D coloridos | ícones simbólicos GTK | identidade e tema claro/escuro |
| Barra de título clássica | header bar GNOME | integração com o desktop |
| "Assistente" em 8 passos | diálogo simplificado | escopo inicial |
| Toolbar com 12+ botões | 7 principais + menu | reduzir ruído |

## 9. Checklist de aceite visual (Fase 1)

- [ ] 6 menus com os itens da §3.
- [ ] 7 botões na toolbar, com ícone + rótulo + tooltip com atalho.
- [ ] Lista com 5 colunas ordenáveis e ícones por tipo.
- [ ] Duplo clique e `Enter` abrem o item; `Backspace` sobe um nível.
- [ ] Menu de contexto com as 9 ações da §7.
- [ ] Barra de status com contagem, tamanho e progresso inline.
- [ ] Atalhos `Alt+A/E/T/V`, `Del`, `Ctrl+F`, `F5`, `Ctrl+O` funcionando.
- [ ] Nenhum asset, ícone ou nome do WinRAR no pacote.
- [ ] Layout íntegro em 1280×720 e 1920×1080, tema claro e escuro.

## 10. Notas de implementação

- `Gtk.ColumnView` exige objetos GObject: criar `EntryItem(GObject.Object)` com
  `GObject.Property` para cada campo ordenável.
- Ordenação por coluna: usar `Gtk.ColumnViewColumn` + `Gtk.SortListModel` com
  `Gtk.CustomSorter`, não reordenar a lista manualmente.
- `Gtk.PopoverMenuBar` substitui `Gtk.MenuBar` (deprecado no GTK4).
- Não usar `Gtk.ListBox` na lista principal: sem virtualização, 10k itens travam.
- Ícones: usar `Adw.ButtonContent` ou `Gtk.Box` vertical dentro do `Gtk.Button`.
- Acessibilidade: cada botão precisa de `accessible-label`; a lista deve expor
  nome/tamanho via `Gtk.ColumnViewColumn` (já acessível por padrão).
