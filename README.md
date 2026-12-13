<div align="center">

# 📦 Arkivo

**Frontend gráfico nativo para Linux** — cria, abre, lista, testa e extrai arquivos compactados  
Um *"WinRAR"* de código aberto, feito com **GTK4 + libadwaita**, que orquestra `rar`, `unrar` e `7z` como motor.

[![Licença: GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-blue.svg)](LICENSE)
[![Python: ≥3.11](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://python.org)
[![GTK: 4](https://img.shields.io/badge/GTK-4-green.svg)](https://gtk.org)
[![libadwaita: 1](https://img.shields.io/badge/libadwaita-1-orange.svg)](https://gnome.pages.gitlab.gnome.org/libadwaita/)
[![Status: v1.2.1](https://img.shields.io/badge/Status-v1.2.1-brightgreen.svg)](CHANGELOG.md)
[![Repo: GitHub](https://img.shields.io/badge/Repo-GitHub-black.svg)](https://github.com/viniciuswerneck/arkivo)

**Desenvolvido por [WerneckLab](https://lab.werneck.dev.br/)**

</div>

---

## 🎯 Por que o Arkivo?

| ✅ O que faz | ❌ O que **não** faz |
|-------------|---------------------|
| Abre, lista, extrai, cria, testa arquivos | **Não** reimplementa o algoritmo RAR (proprietário) |
| Interface estilo **WinRAR** (menus, toolbar, colunas, atalhos) | **Não** redistribui o binário `rar` (trialware) |
| Usa `unrar`/`7z` livres para extração; `rar` opcional para criação | **Não** é um gerenciador de arquivos completo |
| 100% nativo GTK4 + libadwaita (sem Electron, sem WebView) | **Não** requer internet, telemetria, contas |

> **Legal:** O formato RAR é proprietário (Alexander Roshal / RARLAB). O Arkivo orquestra as ferramentas oficiais — você instala o `rar` se quiser **criar** `.rar`; para **extrair** basta o `unrar` (gratuito) ou o `7z`.

---

## ✨ Funcionalidades

| Área | Status | Detalhes |
|------|--------|----------|
| 📂 **Abrir / Listar** | ✅ | RAR, ZIP, 7z, tar, tar.gz, tar.bz2, tar.xz — drag & drop ou `Ctrl+O` |
| 📤 **Extrair** | ✅ | Pasta destino, progresso, cancelamento, extração parcial (seleção); pede a senha de arquivos protegidos |
| 📦 **Criar** | ✅ | RAR (via `rar`), ZIP/7z/tar.* (via `7z`), nível 0–5, senha, múltiplas origens; volumes, sólido, recuperação, nomes criptografados, testar e excluir após compactar |
| ➕ **Adicionar** | ✅ | `Alt+A` ou arrastar para a janela grava no arquivo aberto (RAR, ZIP, 7z), na pasta atual; arrastar da lista para o gerenciador de arquivos extrai ali |
| 🗑 **Excluir / Renomear** | ✅ | `Del` remove e `F2` renomeia itens (pastas com o conteúdo) em RAR, ZIP, 7z e tar sem compressão |
| 🔍 **Buscar** | ✅ | `Ctrl+F` filtra em tempo real dentro do arquivo |
| 📁 **Navegar pastas** | ✅ | Duplo clique/Enter entra, **Backspace** / botão ↑ sobe; arquivos compactados dentro de outros abrem na mesma janela |
| 🗂 **Modo navegador** | ✅ | Sem arquivo aberto, a lista mostra as pastas do computador, como no WinRAR: entre, suba, abra um arquivo compactado ou selecione itens e compacte com `Alt+A` |
| 👁 **Ver arquivo** | ✅ | `Alt+V` abre no app padrão; editou e salvou? O Arkivo oferece atualizar o arquivo compactado |
| ⌨️ **Atalhos WinRAR** | ✅ | `Alt+A/E/T/V/W/I/P/L/Q`, `Del`, `F2`, `Ctrl+F`/`Alt+F`, `F5`, `Ctrl+O/N/W/Q`, `Backspace` |
| ⚙️ **Preferências** | ✅ | `Ctrl+,`: ícones grandes/pequenos, colunas visíveis, itens ocultos no navegador e idioma (Português/English); valem na hora e ficam gravadas |
| 🎨 **Splash screen** | ✅ | Imagem personalizada na inicialização |
| 📋 **Fila de tarefas** | ✅ | Extração e criação em fila, painel retrátil, cancelar individual/todas, progresso por tarefa, histórico |
| 🧩 **Integração Nautilus** | ✅ | Menu de contexto: abrir, extrair aqui, extrair para “nome/”, extrair para… e compactar (extensão detecta a API 3.x/4.x) |
| 🖥 **Instalação** | ✅ | `install.sh` por usuário (`~/.local`) e pacote `.deb`; detecta runtime do Nautilus e instala dependências por distro |

---

## 🖼 Interface

> Especificação completa em [`docs/DESIGN.md`](docs/DESIGN.md)

```
┌──────────────────────────────────────────────────────────────────────┐
│ Arkivo — backup.rar                                          [_][□][X]│
├──────────────────────────────────────────────────────────────────────┤
│ Arquivo  Comandos  Ferramentas  Favoritos  Opções  Ajuda              │
├──────────────────────────────────────────────────────────────────────┤
│ [＋ Adicionar] [⇩ Extrair] [✓ Testar] [👁 Ver] [🗑 Excluir] [🔍 Buscar]│
├──────────────────────────────────────────────────────────────────────┤
│ 📁 /home/user/backup.rar                                      [↑]    │
├──────────────────────────────────────────────────────────────────────┤
│ Nome              │ Tamanho │ Compact. │ Modificado    │ CRC32      │
│ 📄 documento.pdf  │ 1.2 MB  │ 1.1 MB   │ 29/10 22:14   │ A1B2C3D4   │
│ 📁 fotos/         │    —    │    —     │ 28/10 09:02   │            │
│ 📄 fotos/img.jpg  │ 3.4 MB  │ 3.3 MB   │ 28/10 09:02   │ 99AA88BB   │
├──────────────────────────────────────────────────────────────────────┤
│ 3 itens, 4.6 MB (seleção: 0)          Taxa: 96%   [▓▓▓▓▓░ 45%]      │
└──────────────────────────────────────────────────────────────────────┘
```

**Capturas de tela** *(em breve — contribua!)*

| Janela principal | Diálogo "Novo arquivo" | Painel de tarefas |
|:---:|:---:|:---:|
| ![main](docs/screenshots/main.png) | ![create](docs/screenshots/create.png) | ![tasks](docs/screenshots/tasks.png) |

---

## 🚀 Instalação Rápida

### Opção 1 — Script automático (recomendado)

```bash
git clone https://github.com/viniciuswerneck/arkivo.git
cd arkivo
./install.sh
```

Instala em `~/.local/bin/arkivo`, ícones no tema hicolor, `.desktop` em `~/.local/share/applications`, associações MIME (`.rar`, `.zip`, `.7z`, `.tar.*`) e a extensão do Nautilus em `~/.local/share/nautilus-python/extensions`. O script confere o **runtime** do Nautilus (`libnautilus-python.so`, não apenas o typelib) e oferece instalar as dependências com `sudo`/`doas` conforme a distro (`ID`/`ID_LIKE` de `/etc/os-release`).

Use `./install.sh --no-prompt` para instalar sem perguntas (útil em scripts). Depois de instalar, reinicie o Nautilus para carregar a extensão: `nautilus -q`.

### Opção 2 — Pacote `.deb`

```bash
./scripts/build-deb.sh                  # gera dist/arkivo_<versão>_all.deb
sudo apt install ./dist/arkivo_1.3.0_all.deb
```

O `.deb` instala em `/usr` (wrapper em `/usr/bin/arkivo`) e recomenda `python3-nautilus` para a integração com o gerenciador de arquivos.

### Opção 3 — Rodar direto do source (desenvolvimento)

```bash
git clone https://github.com/viniciuswerneck/arkivo.git
cd arkivo
./run.sh                    # abre a janela
./run.sh arquivo.rar        # abre já com um arquivo
```

### Opção 4 — Flatpak / AppImage *(em breve)*

---

## 📋 Requisitos

| Dependência | Versão | Para quê | Ubuntu / Debian | Fedora | Arch |
|-------------|--------|----------|-----------------|--------|------|
| Python | ≥ 3.11 | Runtime | `python3` | `python3` | `python` |
| PyGObject | — | Bindings GTK | `python3-gi` | `python3-gobject` | `python-gobject` |
| GTK | 4 | Toolkit | `libgtk-4-1` | `gtk4` | `gtk4` |
| libadwaita | 1 | Widgets GNOME | `libadwaita-1-0` | `libadwaita` | `libadwaita` |
| **unrar** OU **7z** | — | Extrair | `unrar` / `p7zip-full` | `unrar` / `p7zip` | `unrar` / `7zip` |
| **rar** | 7.x | Criar `.rar` | Baixar de [rarlab.com](https://rarlab.com) | Idem | Idem |

> **Nota:** No Ubuntu 24.04+, GTK4, libadwaita e PyGObject já vêm pré-instalados.
>
> **RAR no Debian/Ubuntu:** instale o pacote `unrar` (multiverse/non-free).
> O `unrar-free` não lê o formato RAR atual, e o `7z` dessas distribuições
> lista RAR mas não o descomprime; o Arkivo ignora o `unrar-free` e, sem o
> `unrar`, avisa o que instalar ao extrair.

---

## ⌨️ Atalhos de Teclado (estilo WinRAR)

| Atalho | Ação | Menu / Botão |
|--------|------|--------------|
| `Ctrl+O` | Abrir arquivo | Arquivo → Abrir… |
| `Ctrl+N` | Novo arquivo | Arquivo → Novo arquivo… |
| `Ctrl+W` | Fechar arquivo | Arquivo → Fechar arquivo |
| `Ctrl+Q` | Sair | Arquivo → Sair |
| `Alt+E` / `Ctrl+E` | Extrair para… | Comandos → Extrair para… / Botão "Extrair para" |
| `Alt+A` | Adicionar ao arquivo | Comandos → Adicionar… / Botão "Adicionar" |
| `Alt+T` | Testar integridade | Comandos → Testar |
| `Alt+V` | Ver arquivo | Comandos → Ver |
| `Del` | Excluir do arquivo | Comandos → Excluir |
| `F2` | Renomear dentro do arquivo | Comandos → Renomear |
| `Alt+I` | Informações do arquivo (formato, sólido, recuperação, bloqueio, tamanhos, taxa) | Ferramentas → Informações do arquivo |
| `Alt+P` / `Alt+L` | Proteger (registro de recuperação) / Bloquear um RAR | Comandos |
| `Alt+Q` | Converter para outro formato | Ferramentas → Converter arquivo |
| `Ctrl+F` | Localizar/Buscar | Comandos → Localizar… |
| `Alt+W` | Assistente | Comandos → Assistente |
| `Ctrl+A` | Selecionar tudo | — |
| `F5` | Atualizar | Botão 🔄 na barra de endereço |
| `Backspace` | Subir nível (no arquivo) | Botão ↑ na barra de endereço |
| `Enter` / Duplo clique | Entrar pasta / Ver arquivo | — |

---

## 🧪 Testes

```bash
# Testes unitários + integração (criam arquivos reais em /tmp)
PYTHONPATH=src python3 -m unittest discover -s tests -v

# Smoke test sem sessão gráfica (CI)
xvfb-run -a ./run.sh
```

**O que é testado** (90 testes):
- ✅ Criação RAR → listagem → extração (round-trip) e RAR com senha
- ✅ Criação ZIP via 7z → listagem, extração parcial e proteção contra zip-slip
- ✅ Interface headless (GTK em Xvfb) e performance com 10 mil entradas
- ✅ CLI (`--create`, `--extract`, `--extract-here`, `--extract-to-folder`, `--destination`, `--help`), com vários arquivos de uma vez
- ✅ Extensão do Nautilus: API 3.x/4.x, resolução do executável e menu de contexto
- ✅ `install.sh` executado de verdade em ambiente hermético: pacote por distro, privilégio (`sudo`/`doas`) e `--no-prompt`
- ✅ Formatação de tamanhos e caminhos longos/não-UTF-8

---

## 📁 Estrutura do Projeto

```
arkivo/
├── .gitignore
├── AGENTS.md                 # Instruções para agentes de IA
├── AUDIT_RESIDUAL_UNKNOWNS.md # Incógnitas residuais da auditoria
├── CHANGELOG.md              # Histórico de versões
├── CONTRIBUTING.md           # Guia de contribuição
├── PLANO_INTEGRACAO_NAUTILUS.md # Plano da integração com o Nautilus
├── LICENSE                   # GPL-3.0-or-later
├── README.md                 # Este arquivo
├── SECURITY.md               # Modelo de segurança
├── TAREFAS.md                # Lista única de tarefas + progresso
├── arkivo.desktop            # Entrada de menu / associações MIME
├── arkivo-wrapper            # Wrapper usado pelo pacote .deb
├── config.schema.json        # Schema de preferências
├── icone.png                 # Ícone 652×671 (origem dos tamanhos 16–512px)
├── splash.jpeg               # Splash 1408×768
├── install.sh                # Instalação local (~/.local) e dependências
├── pyproject.toml            # Configuração setuptools + versão do projeto
├── run.sh                    # Launcher direto do source
├── data/                     # Ícones, MIME, metainfo e extensão do Nautilus
├── docs/
│   ├── ARQUITETURA.md        # Camadas, API, concorrência, decisões
│   ├── DESIGN.md             # Especificação visual (paridade WinRAR)
│   ├── MANUAL.md             # Manual do usuário
│   ├── PLANO_DE_ACAO.md      # Visão, fases, riscos, ADRs
│   ├── PLANO_MELHORIAS.md    # Diagnóstico e plano das Fases 11–15
│   └── RESUMO_PROJETO.md     # Resumo executivo completo
├── packaging/                # Metadados de empacotamento
├── po/                       # Traduções (pt-BR, en)
├── scripts/                  # build-deb.sh, update_po.py
├── src/arkivo/
│   ├── __init__.py
│   ├── __main__.py
│   ├── app.py                # Adw.Application, splash, HANDLES_OPEN
│   ├── window.py             # Janela principal, UI, navegação, fila
│   ├── backend.py            # subprocess rar/unrar/7z (SEM GTK)
│   ├── items.py              # EntryItem (GObject para ColumnView)
│   ├── prefs.py              # Persistência JSON (~/.config/arkivo)
│   ├── create_dialog.py      # Diálogo "Novo arquivo" (Adw.AlertDialog)
│   ├── task_queue.py         # Task + TaskQueue (GObject, fila sequencial)
│   └── splash.py             # Splash screen
└── tests/
    ├── test_backend.py       # Integração com arquivos reais (RAR, senha, ZIP)
    ├── test_cli.py           # Linha de comando
    ├── test_install_script.py # install.sh em ambiente hermético
    ├── test_nautilus.py      # Extensão do Nautilus (API 3.x/4.x)
    ├── test_paths.py         # Caminhos longos / não-UTF-8
    ├── test_security.py      # Zip-slip e validações
    └── test_ui.py            # UI headless (Xvfb) e performance
```

**Princípio chave:** `backend.py` **não importa GTK** — permite testes sem display e reuso futuro por CLI.

---

## 🗺 Roadmap

| Fase | Foco | Progresso |
|------|------|-----------|
| **0** | Fundação (MVP) | ✅ 7/7 |
| **1** | Paridade visual WinRAR | ✅ 8/8 |
| **2** | Criar arquivos pela UI | ✅ 6/6 |
| **3** | Seleção & extração parcial | ✅ 5/5 |
| **4** | Fila de tarefas & cancelamento | ✅ 6/6 |
| **5** | Manutenção (testar, reparar, comentários, SFX) | ✅ 5/5 |
| **6** | Integração desktop (ícone SVG, Nautilus, i18n) | ✅ 6/6 |
| **7** | Empacotamento (Flatpak, AppImage, CI) | ✅ 5/5 |
| **8** | Qualidade (testes UI, a11y, lint, manual) | ✅ 7/7 |
| **9** | Melhorias pós-auditoria | ✅ 8/8 |
| **10** | Correções pós-1.2.0 (Nautilus API 4.x) | ✅ 1/1 |
| **11** | Robustez do núcleo (instalador, thread da UI, senha) | ✅ 3/9 |
| **12** | Arquitetura e dívida técnica (`window.py`, preferências, i18n) | 📋 0/7 |
| **13** | Testes e CI (cobertura, instalador, caminho RAR) | 📋 0/7 |

**Próximos passos:**
- [ ] Fase 11 — [plano completo e diagnóstico verificado](docs/PLANO_MELHORIAS.md)
- [ ] Expor filtros para `.iso`, `.cab`, `.lzh` (já funcionam via `7z`)
- [ ] Comparador de dois arquivos compactados
- [ ] Assistente de backup recorrente
- [ ] Integração com Dolphin/Thunar

Ver [`TAREFAS.md`](TAREFAS.md) para lista completa e [`docs/PLANO_MELHORIAS.md`](docs/PLANO_MELHORIAS.md) para o plano de melhorias.

---

## 🤝 Contribuindo

Leia [`CONTRIBUTING.md`](CONTRIBUTING.md) para:
- Configuração do ambiente
- Estilo de código (código em inglês, UI/docs em pt-BR)
- Commits [Conventional Commits](https://www.conventionalcommits.org/)
- Checklist de Pull Request

**Ideias de primeiras contribuições:**
- 🐛 Corrigir bugs reportados nas [Issues](https://github.com/viniciuswerneck/arkivo/issues)
- 🌐 Tradução pt-BR / en (gettext)
- ♿ Acessibilidade (labels, navegação teclado, contraste)
- 🧪 Testes de UI com Xvfb + pytest
- 📦 Empacotamento Flatpak / AppImage

---

## 🔒 Segurança

Veja [`SECURITY.md`](SECURITY.md). Resumo:
- Sem `shell=True`, comandos como lista de argumentos
- Sem rede, sem telemetria, sem auto-update
- `rar`/`unrar`/`7z` executados localmente com argumentos controlados
- Nomes internos validados contra zip-slip; a senha nunca vai na linha de comando (não aparece no `ps`)

**Reportar vulnerabilidade:** use **GitHub Security Advisories** (aba *Security* → *Report a vulnerability*).

---

## 📄 Licença

**GPL-3.0-or-later** — veja [`LICENSE`](LICENSE).

> O Arkivo é software livre; você pode redistribuí-lo e/ou modificá-lo sob os termos da GNU General Public License v3 (ou posterior).
> O binário `rar` (RARLAB) é **trialware proprietário** — **não** está incluído nem redistribuído. O usuário o instala opcionalmente.

---

## 🙏 Créditos

| Projeto | Autor | Licença | Uso no Arkivo |
|---------|-------|---------|---------------|
| **RAR / UnRAR** | Alexander Roshal (RARLAB) | Trialware / Freeware | Motor de criação/extração RAR |
| **7-Zip** | Igor Pavlov | LGPL-2.1+ | Motor ZIP/7z/tar, fallback extração |
| **GTK4** | GNOME Foundation | LGPL-2.1+ | Toolkit gráfico |
| **libadwaita** | GNOME Foundation | LGPL-2.1+ | Widgets estilo GNOME |
| **PyGObject** | GNOME Foundation | LGPL-2.1+ | Bindings Python para GObject |

**Desenvolvido por [WerneckLab](https://lab.werneck.dev.br/)** — Vinícius Werneck

---

## 🔗 Links Úteis

- 📦 **Repositório:** https://github.com/viniciuswerneck/arkivo
- 🐛 **Issues:** https://github.com/viniciuswerneck/arkivo/issues
- 📖 **Documentos:** [`docs/`](docs/)
- 📋 **Tarefas:** [`TAREFAS.md`](TAREFAS.md)
- 📜 **Changelog:** [`CHANGELOG.md`](CHANGELOG.md)
- 💬 **Discussões:** https://github.com/viniciuswerneck/arkivo/discussions

---

<div align="center">

**⭐ Se o Arkivo for útil para você, deixe uma estrela no GitHub!**

Feito com ☕ por [WerneckLab](https://lab.werneck.dev.br/)

</div>