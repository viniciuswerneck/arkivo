# Arkivo

Frontend gráfico (GTK4 + libadwaita) para criar, listar, testar e extrair
arquivos compactados no Linux — um "WinRAR" de código aberto que usa os
binários `rar`, `unrar` e `7z` como motor.

> **Status:** v0.1.0 — MVP funcional (abrir, listar, extrair). Interface estilo
> WinRAR em desenvolvimento (Fase 1 de [`TAREFAS.md`](TAREFAS.md)).

**Desenvolvido por [WerneckLab](https://lab.werneck.dev.br/)**

## Por que não implementamos o algoritmo RAR

O formato RAR é proprietário. O Arkivo **não** reimplementa a compressão:
ele orquestra as ferramentas oficiais. Consequências práticas:

- **Extrair** funciona com `unrar` (gratuito) ou `7z`.
- **Criar RAR** exige o binário `rar` instalado pelo usuário (trialware,
  não redistribuível).
- O nome/ícone do WinRAR são marca registrada; este projeto tem identidade
  própria e copia apenas o **layout funcional** (ver `docs/DESIGN.md`).

## Requisitos

| Dependência | Para quê | Instalação |
|---|---|---|
| Python ≥ 3.11 + PyGObject | rodar a interface | já presente no Ubuntu |
| GTK 4 + libadwaita | interface | já presente no Ubuntu |
| `unrar` ou `7z` | listar/extrair | `unrar` já instalado em `~/.local/bin` |
| `rar` | criar arquivos .rar | já instalado em `~/.local/bin` |

## Rodar

```bash
./run.sh                 # abre a janela
./run.sh arquivo.rar     # abre já com um arquivo
```

Ou, sem o script:

```bash
PYTHONPATH=src python3 -m arkivo
```

## Interface

O alvo é familiaridade imediata para quem vem do Windows: menu clássico,
toolbar de ícones grandes (Adicionar, Extrair para, Testar, Ver, Excluir,
Localizar, Assistente), lista com colunas ordenáveis e barra de status com
contagem, tamanho e progresso. Especificação completa, atalhos e checklist de
aceite em [`docs/DESIGN.md`](docs/DESIGN.md).

## Documentação

| Documento | Conteúdo |
| :--- | :--- |
| [`TAREFAS.md`](TAREFAS.md) | lista única de tarefas e progresso |
| [`docs/PLANO_DE_ACAO.md`](docs/PLANO_DE_ACAO.md) | visão, fases, riscos, decisões |
| [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md) | camadas, API interna, concorrência |
| [`docs/DESIGN.md`](docs/DESIGN.md) | interface e paridade com o WinRAR |
| [`AGENTS.md`](AGENTS.md) | regras para agentes de IA e DoD |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | ambiente, estilo, checklist de PR |
| [`SECURITY.md`](SECURITY.md) | modelo de execução e riscos |
| [`CHANGELOG.md`](CHANGELOG.md) | histórico de versões |

## Testes

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Os testes criam arquivos reais em diretório temporário (RAR, RAR com senha e ZIP).
Smoke test sem sessão gráfica: `xvfb-run -a ./run.sh`.

## Estrutura

```
arkivo/
├── run.sh                  # launcher a partir do código-fonte
├── pyproject.toml
├── src/arkivo/
│   ├── app.py              # Adw.Application, tratamento de "abrir com"
│   ├── window.py           # janela, lista, progresso, drag & drop
│   └── backend.py          # rar/unrar/7z via subprocess (sem GTK)
└── tests/test_backend.py
```

A separação é intencional: `backend.py` não importa GTK, então pode ser
reutilizado por uma CLI ou por testes automatizados.

## Atalhos (atuais)

| Atalho | Ação |
|---|---|
| `Ctrl+O` | abrir arquivo |
| `Ctrl+E` | extrair tudo |

Arrastar um arquivo compactado sobre a janela também o abre. O conjunto
completo estilo WinRAR chega na Fase 1.
