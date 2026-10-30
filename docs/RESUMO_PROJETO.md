# Arkivo — Resumo do Projeto

> **Status atual:** v0.6.0 (Fase 4 iniciada — 28/55 tarefas = 51%)
> **Última atualização:** 2026-10-30
> **Repositório:** https://github.com/viniciuswerneck/arkivo

---

## Visão Geral

**Arkivo** é um frontend gráfico (GTK4 + libadwaita) para gerenciar arquivos compactados no Linux — um "WinRAR" de código aberto que orquestra os binários `rar`, `unrar` e `7z` como motor de compressão/descompressão.

**Desenvolvido por [WerneckLab](https://lab.werneck.dev.br/)**

---

## Funcionalidades Implementadas

### ✅ Fase 0 — Fundação (7/7)
- Backend sem GTK para listar, extrair, criar (`rar`, `unrar`, `7z`)
- Detecção de assinatura RAR4/RAR5 e roteamento por formato
- Extração com pasta de destino, progresso e cancelamento
- Criação de RAR (via `rar`) e ZIP/7z/tar (via `7z`)
- Janela GTK4/libadwaita: abrir, listar, extrair, drag & drop
- Testes de integração (RAR, RAR c/ senha, ZIP)
- Documentação base (README, AGENTS, PLANO, ARQUITETURA, DESIGN, TAREFAS)

### ✅ Fase 1 — Paridade Visual WinRAR (8/8)
- Menus clássicos: Arquivo, Comandos, Ferramentas, Favoritos, Opções, Ajuda
- Toolbar 7 botões: Adicionar, Extrair para, Testar, Ver, Excluir, Localizar, Assistente
- `Gtk.ColumnView` com 6 colunas ordenáveis (Nome, Tamanho, Compactado, Modificado, CRC32, Método)
- Barra de status: itens, tamanho, seleção, taxa, progresso inline
- Menu contexto (botão direito): 9 ações
- Atalhos WinRAR: `Alt+A/E/T/V/W`, `Del`, `Ctrl+F`, `F5`, `Ctrl+O/N/W/Q`, `Backspace`, `Enter`
- Preferências persistentes (JSON `~/.config/arkivo/config.json`): ícones, colunas, geometria

### ✅ Fase 2 — Criar Arquivos (6/6)
- Diálogo "Novo arquivo" (`Ctrl+N`) com `Adw.MessageDialog`
- Formatos: RAR/ZIP/7z/tar.gz/tar.bz2/tar.xz, nível 0–5, extensão automática
- Lista de origens com checkboxes (Adicionar arquivo/pasta, Remover selecionado)
- Senha opcional + confirmação, aviso se RAR sem `rar`
- Progresso no diálogo com barra de status
- Validações: sobrescrita (aviso), permissão de escrita, senhas coincidentes

### ✅ Fase 3 — Seleção e Extração Parcial (5/5)
- Seleção múltipla (`Gtk.MultiSelection`)
- Extrair só selecionados (`backend.extract(members=...)`)
- Navegação pastas: duplo clique/Enter entra, Backspace sobe, barra endereço mostra caminho
- Busca `Ctrl+F` (`Gtk.SearchEntry` + `Gtk.FilterListModel` tempo real)
- "Ver" arquivo (`Alt+V`): extrai para temp + `xdg-open`

### 🔄 Fase 4 — Fila de Tarefas (2/6)
- ✅ **F4-1** Modelo `Task` (GObject) + `TaskQueue` sequencial com callbacks
- ✅ **F4-2** Botão "Cancelar" individual + "Cancelar todas" no painel
- 🔄 **F4-3** Painel retrátil existe; falta persistir histórico JSON
- ✅ **F4-4** Execução sequencial em thread dedicada, UI não bloqueia
- ⏳ **F4-5** Persistir histórico em `~/.local/state/arkivo/tarefas.json`
- ⏳ **F4-6** Notificação sistema (`notify-send`/`libnotify`)

---

## Arquitetura

```
src/arkivo/
├── app.py           # Adw.Application, HANDLES_OPEN, splash screen
├── window.py        # Janela principal, UI, navegação, fila de tarefas
├── backend.py       # subprocess rar/unrar/7z (sem GTK, testável)
├── items.py         # EntryItem (GObject para ColumnView)
├── prefs.py         # Persistência JSON (~/.config/arkivo/config.json)
├── create_dialog.py # Diálogo criação arquivo (Adw.MessageDialog)
├── task_queue.py    # Task + TaskQueue (GObject, execução sequencial)
└── splash.py        # Splash screen com splash.jpeg
```

**Princípio:** `backend.py` **não importa GTK** — permite testes sem display e reuso por CLI futura.

---

## Instalação e Execução

```bash
# Clonar e instalar
git clone https://github.com/viniciuswerneck/arkivo.git
cd arkivo
./install.sh    # instala em ~/.local/bin, ícones, .desktop, MIME

# Ou rodar direto do source
./run.sh                    # abre janela
./run.sh arquivo.rar        # abre com arquivo
```

**Requisitos:**
- Python ≥ 3.11 + PyGObject (já no Ubuntu 24.04+)
- GTK 4 + libadwaita (já no Ubuntu 24.04+)
- `unrar` ou `7z` para extrair; `rar` para criar RAR

---

## Atalhos Principais

| Atalho | Ação |
|--------|------|
| `Ctrl+O` | Abrir arquivo |
| `Ctrl+N` | Novo arquivo |
| `Ctrl+W` | Fechar arquivo |
| `Ctrl+Q` | Sair |
| `Alt+E` / `Ctrl+E` | Extrair para… |
| `Alt+A` | Adicionar ao arquivo |
| `Alt+T` | Testar integridade |
| `Alt+V` | Ver arquivo |
| `Del` | Excluir |
| `Ctrl+F` | Localizar/Buscar |
| `Ctrl+A` | Selecionar tudo |
| `F5` | Atualizar |
| `Backspace` | Subir nível (no arquivo) |
| `Enter` / Duplo clique | Entrar pasta / Ver arquivo |
| `↑` (botão barra) | Subir nível (mouse) |

---

## Estrutura de Pastas do Projeto

```
arkivo/
├── .gitignore
├── AGENTS.md              # Instruções para agentes IA
├── CHANGELOG.md           # Histórico de versões
├── CONTRIBUTING.md        # Guia de contribuição
├── LICENSE                # (a definir — sugestão GPL-3.0)
├── README.md              # Documentação principal
├── SECURITY.md            # Modelo de segurança
├── TAREFAS.md             # Lista única de tarefas + progresso
├── arkivo.desktop         # Arquivo .desktop
├── config.schema.json     # Schema de preferências
├── icone.png              # Ícone 652x671
├── splash.jpeg            # Splash 1408x768
├── install.sh             # Script de instalação local
├── pyproject.toml         # Configuração setuptools
├── run.sh                 # Launcher direto
├── docs/
│   ├── ARQUITETURA.md     # Camadas, API, concorrência
│   ├── DESIGN.md          # Interface estilo WinRAR
│   ├── PLANO_DE_ACAO.md   # Visão, fases, riscos, ADRs
│   └── RESUMO_PROJETO.md  # Este arquivo
├── src/arkivo/
│   ├── __init__.py
│   ├── __main__.py
│   ├── app.py
│   ├── window.py
│   ├── backend.py
│   ├── items.py
│   ├── prefs.py
│   ├── create_dialog.py
│   ├── task_queue.py
│   └── splash.py
└── tests/
    └── test_backend.py    # Testes integração (RAR, senha, ZIP)
```

---

## Próximos Passos (Roadmap)

### Imediato (Fase 4 restante)
- [ ] **F4-3** Persistir histórico sessão (`~/.local/state/arkivo/tarefas.json`)
- [ ] **F4-6** Notificação sistema (`notify-send` / `libnotify`)

### Curto Prazo
- **Fase 5** Manutenção: `rar t` (testar), `rar r` (reparar), comentários, add/remove em RAR, SFX
- **Fase 6** Integração desktop: ícone SVG, handler padrão, extensão Nautilus ("Extrair aqui"), i18n pt-BR/en
- **Fase 7** Empacotamento: licença, Flatpak/AppImage, CI GitHub Actions (lint + testes + smoke Xvfb)

### Médio Prazo
- **Fase 8** Qualidade: testes UI (Xvfb), performance 10k+, acessibilidade, `ruff`/`mypy`, UTF-8/zip-slip, manual usuário

---

## Contribuição

Veja [`CONTRIBUTING.md`](CONTRIBUTING.md) para:
- Ambiente de desenvolvimento
- Estilo de código (inglês no código, pt-BR na UI/docs)
- Commits Conventional Commits
- Checklist de PR

---

## Licença

**Pendente** — sugestão: **GPL-3.0-or-later** (compatível com uso dos binários `unrar`/`7z` livres, isola o `rar` trialware como dependência externa do usuário).

---

## Créditos

**Desenvolvido por [WerneckLab](https://lab.werneck.dev.br/)** — Vinícius Werneck

Binários de compressão:
- **RAR/UnRAR** — Alexander Roshal (RARLAB) — trialware/freeware
- **7-Zip** — Igor Pavlov — LGPL-2.1-or-later

Framework: GTK4, libadwaita, PyGObject (GNOME Foundation)