# Arquitetura — Arkivo

## 1. Camadas

```
┌──────────────────────────────────────────────────────────────┐
│  app.py        Adw.Application, linha de comando, ciclo vida │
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
| `preferences_dialog.py` | diálogo de Preferências (`Ctrl+,`); avisa a janela por `set_large_icons`, `set_column_visible`, `set_show_hidden`, `set_language_choice` | gravar o config (a janela grava via `prefs.save`) |
| `archive_info_dialog.py` | diálogo "Informações do arquivo" (`Alt+I`); `info_rows` monta as linhas sem GTK | chamar binários (os dados vêm de `backend.archive_info`) |
| `app.py` | registra app id, interpreta a linha de comando (`parse_args`, também na instância já aberta via `HANDLES_COMMAND_LINE`), abre arquivo vindo do SO, fila de extrações da CLI | lógica de arquivo |
| `window.py` | monta a janela (`__init__`, ações, atalhos, CSS), estado dos botões (`_refresh_state`), toasts e erros; junta os mixins abaixo | chamar `subprocess` direto |
| `window_layout.py` … `window_options.py` | mixins da janela (F12-1), um assunto cada: layout, lista, tarefas, abrir, navegação (inclui o navegador de pastas), ver, comandos, arrastar/adicionar, extrair/testar, opções | criar estado próprio (tudo nasce em `ArkivoWindow.__init__`) |
| `window_base.py` | interface da janela só para o mypy (`TYPE_CHECKING`): atributos e métodos que um mixin chama em outro | existir em execução (lá os mixins herdam de `object`) |
| `window_common.py` | auxiliares usados por mais de um mixin (`ARCHIVE_PATTERNS`, `_NestedLevel`) | — |
| `backend.py` | montar comandos, parsear saída, validar caminhos; descobre os binários uma vez por sessão (`detect_tools`, `refresh=True` no F5) | tocar em widgets |
| `viewer.py` | cópias de "Ver", detectar edição, gravar de volta, extração para arrastar (`ViewSession`) | tocar em widgets |
| `extract_dialog.py` | diálogo de destino + sobrescrita | extrair (só coleta a configuração) |

## 3. API interna

| Função | Assinatura resumida | Retorno |
| :--- | :--- | :--- |
| `detect_tools()` | — | `Toolset(unrar, rar, sevenzip)` |
| `list_entries(archive, password=None)` | caminho | `list[Entry]` (`Entry.encrypted` marca itens cifrados; nomes cifrados sem senha levantam `PasswordError`) |
| `needs_password(entries, members=None)` / `check_password(archive, password, entries)` | listagem | `bool` / `None` (levanta `PasswordError` se a senha estiver errada) |
| `extract(archive, destination, *, password, members, on_progress, cancel, overwrite)` | caminho; `overwrite` ∈ `overwrite`/`skip`/`rename` | `None` (levanta `ArchiveError`) |
| `find_conflicts(entries, destination, members=None)` | listagem já carregada | nomes que já existem no destino |
| `default_extract_dir(archive)` | caminho | `<pasta>/<nome sem extensão>` |
| `create_archive(archive, sources, *, fmt, level, password, volume_size, solid, recovery_percent, encrypt_names, test_after, delete_sources, on_progress, cancel)` | caminho + itens; opções recusadas no formato errado | `None` |
| `test_archive(archive, *, password, on_progress, cancel)` | caminho | `None` (levanta `ArchiveError` se corrompido) |
| `add_to_archive(archive, sources, *, folder, password, on_progress, cancel)` | arquivo existente + itens + pasta interna | `None` |
| `can_add_to(archive, tools=None)` | caminho | `bool` (RAR exige `rar`; tar comprimido não) |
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
        └── não ──► 7z disponível? ── sim ──► 7z (l -slt / x; a / d -spd para alterar)
                              └── não ──► unrar (fallback)
```

Motivo: `unrar` abre ZIP, mas perde recursos; extensão de arquivo não é
confiável (`.rar` renomeado, `.sfx`). Ver ADR-003/004.

## 5. Concorrência e progresso

- Operação longa → `threading.Thread(daemon=True)`.
- Callback `on_progress(fração|None, mensagem)` chamado na thread de trabalho.
- UI atualizada **apenas** via `GLib.idle_add`.
- `list_entries` e `extract` nunca rodam na thread do GTK (F11-5). Abrir e
  recarregar listam numa thread; cada abertura leva um marcador
  (`window._loading`) e um resultado cujo marcador foi superado (outra
  abertura, ou o arquivo foi fechado) é descartado. O arquivo anterior só é
  esquecido quando o novo abre com sucesso.
- Os binários rodam em sessão nova, sem terminal; a senha vai pela entrada
  padrão, nunca no `argv` (F11-7).
- Cancelamento por `threading.Event` (F11-8): a saída é lida numa thread à
  parte e o pedido é verificado a cada 0,1 s, mesmo com o binário calado.
  Cancelar manda SIGTERM ao grupo de processos (sessão própria), espera
  `CANCEL_GRACE` (2 s), manda SIGKILL e só então levanta `CancelledError`.
- Percentual vem de `(\d{1,3})%` na saída; sem percentual, a barra pulsa.
- Fila (`TaskQueue(max_concurrent=n)`): até `n` tarefas rodam juntas, na
  ordem de chegada (F12-3); a janela usa `n = 1`, porque duas operações no
  mesmo arquivo compactado não podem se cruzar. Só `finish_task` libera uma
  vaga: cancelar marca a tarefa e sinaliza o worker, mas a vaga só abre
  quando ele termina; avisos atrasados são ignorados. `window._run_worker`
  garante o `finish_task`. O histórico é gravado de forma atômica e itens
  inválidos nele são ignorados.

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
- Código de saída ≠ 0 → erro; cancelamento → `CancelledError` ("Operação cancelada.").
- As mensagens do backend passam por `_()` (`i18n.py` não importa GTK), então
  aparecem no idioma do sistema. A saída crua dos binários (`rar`, `7z`) não é
  traduzida.
- `i18n._()` consulta a tradução **na hora da chamada**: `set_language()` vale
  também para módulos que já fizeram `from .i18n import _`.
- UI: `Adw.MessageDialog` para falhas, `Adw.Toast` para sucesso.

## 7. Segurança

- Sem `shell=True`; argumentos sempre em lista.
- `--` encerra switches antes de caminhos em **todo** comando; no `rar`/`unrar`
  também `-@` (`backend.NO_FILE_LISTS`), porque `@nome` continua sendo lido como
  lista de arquivos depois de `--`. Assim nenhum nome vira opção (`-sdel`, `@lista`).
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
