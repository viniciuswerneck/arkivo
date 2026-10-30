# Arquitetura — Arkivo

## 1. Camadas

```
┌──────────────────────────────────────────────────────────────┐
│  app.py        Adw.Application, HANDLES_OPEN, ciclo de vida  │
├──────────────────────────────────────────────────────────────┤
│  window.py     Gtk/Adw: menus, toolbar, ColumnView, status   │
│                threads + GLib.idle_add (única ponte com UI)  │
├──────────────────────────────────────────────────────────────┤
│  backend.py    subprocess: rar / unrar / 7z                  │
│                listar, extrair, criar, formatar tamanho      │
├──────────────────────────────────────────────────────────────┤
│  binários      rar (trial), unrar (free), 7z (livre)         │
└──────────────────────────────────────────────────────────────┘
```

Regra de ouro: **`backend.py` não importa GTK**. Isso permite testes sem display
e reutilização por CLI futura.

## 2. Responsabilidades

| Módulo | Faz | Não faz |
| :--- | :--- | :--- |
| `app.py` | registra app id, ações globais, abre arquivo vindo do SO | lógica de arquivo |
| `window.py` | layout, estado da tela, threads, toasts, erros | chamar `subprocess` direto |
| `backend.py` | montar comandos, parsear saída, validar caminhos | tocar em widgets |

## 3. API interna

| Função | Assinatura resumida | Retorno |
| :--- | :--- | :--- |
| `detect_tools()` | — | `Toolset(unrar, rar, sevenzip)` |
| `list_entries(archive, password=None)` | caminho | `list[Entry]` |
| `extract(archive, destination, *, password, members, on_progress, cancel)` | caminho | `None` (levanta `ArchiveError`) |
| `create_archive(archive, sources, *, fmt, level, password, on_progress, cancel)` | caminho + itens | `None` |
| `is_rar(path)` | caminho | `bool` (assinatura RAR4/RAR5) |
| `format_size(n)` | inteiro | `"1.5 MB"` |

### Modelo de dados

```python
@dataclass(frozen=True)
class Entry:
    name: str
    size: int
    is_dir: bool
    packed_size: int | None = None   # F1-4
    mtime: str | None = None         # F1-4
    crc: str | None = None           # F1-4
    method: str | None = None        # F1-4
```

## 4. Roteamento por formato

```
        ┌── assinatura RAR? ── sim ──► unrar (lt / x)
caminho ┤
        └── não ──► 7z disponível? ── sim ──► 7z (l -slt / x)
                              └── não ──► unrar (fallback)
```

Motivo: `unrar` abre ZIP, mas perde recursos; extensão de arquivo não é
confiável (`.rar` renomeado, `.sfx`). Ver ADR-003/004.

## 5. Concorrência e progresso

- Operação longa → `threading.Thread(daemon=True)`.
- Callback `on_progress(fração|None, mensagem)` chamado na thread de trabalho.
- UI atualizada **apenas** via `GLib.idle_add`.
- Cancelamento por `threading.Event`: o loop de leitura verifica a cada linha e
  chama `proc.terminate()`.
- Percentual vem de `(\d{1,3})%` na saída; sem percentual, a barra pulsa.

Fluxo de extração:

```
clique → escolher pasta → _start_extract()
   ├─ cria Event, trava botões, mostra barra
   ├─ thread: backend.extract(..., on_progress=idle_add, cancel=event)
   └─ fim: idle_add(_finish_extract, erro|None) → toast ou MessageDialog
```

## 6. Erros

- `ArchiveError` carrega as últimas 8 linhas da saída do binário (mensagem útil,
  sem stack trace para o usuário).
- Código de saída ≠ 0 → erro; cancelamento → `ArchiveError("Operação cancelada.")`.
- UI: `Adw.MessageDialog` para falhas, `Adw.Toast` para sucesso.

## 7. Segurança

- Sem `shell=True`; argumentos sempre em lista.
- `--` encerra switches antes de caminhos.
- Sem rede, sem download, sem telemetria.
- Extração de arquivos não confiáveis: validar entradas com `../` e caminhos
  absolutos antes de extrair (tarefa F8-7, mitigação de zip-slip).
- Nunca executar conteúdo extraído automaticamente.

## 8. Desempenho

| Cenário | Estratégia |
| :--- | :--- |
| 10k+ entradas | `ColumnView` virtualizada; listagem em thread (F8-2) |
| Arquivos grandes | progresso por linha, sem bufferizar saída inteira |
| Muitas operações | fila sequencial, uma thread de trabalho (Fase 4) |

## 9. Testes

| Nível | O que cobre | Onde |
| :--- | :--- | :--- |
| Unitário puro | `format_size`, parsers | `tests/test_backend.py` |
| Integração real | criar → listar → extrair (RAR, senha, ZIP) | `tests/test_backend.py` |
| Smoke de UI | abrir janela + arquivo, contar linhas | `xvfb-run` (F8-1) |
| Manual | checklist visual `DESIGN.md §9` | por release |

## 10. Extensões previstas

- `taskqueue.py` (Fase 4): modelo de tarefas desacoplado da janela.
- `create_dialog.py` (Fase 2): diálogo de criação isolado e testável.
- `cli.py`: reaproveita `backend.py` para uso em terminal.
