# AGENTS.md — Arkivo

Instruções persistentes para agentes de IA (e humanos) que trabalham neste
repositório. **Valem sempre.**

## O que é este projeto

**Arkivo** — frontend gráfico para Linux que cria, lista, testa e extrai
arquivos compactados, com **interface deliberadamente parecida com o WinRAR**
para reduzir a curva de aprendizado de quem vem do Windows.

- Stack: **Python 3.11+ / PyGObject / GTK4 / libadwaita**
- Motor: binários `rar`, `unrar` e `7z` executados via `subprocess`
- Sem rede, sem telemetria, sem reimplementar o algoritmo RAR (proprietário)

## Fonte da verdade (leia antes de codar)

| Tema | Documento |
| :--- | :--- |
| O que fazer agora / progresso | `TAREFAS.md` |
| Plano, fases, riscos, decisões | `docs/PLANO_DE_ACAO.md` |
| Arquitetura e API interna | `docs/ARQUITETURA.md` |
| Interface e paridade com WinRAR | `docs/DESIGN.md` |
| Histórico de mudanças | `CHANGELOG.md` |

Se o código divergir da documentação, **atualize a documentação na mesma tarefa**.

## Comandos

```bash
./run.sh                                  # abre a janela
./run.sh arquivo.rar                      # abre já com um arquivo
PYTHONPATH=src python3 -m unittest discover -s tests -v
xvfb-run -a ./run.sh                      # smoke test sem sessão gráfica
```

Não há dependências pip: PyGObject/GTK vêm do sistema.

## Regras de código

- `backend.py` **nunca** importa GTK. Toda lógica de arquivo é testável sem display.
- Comandos externos sempre como **lista de argumentos** (`subprocess` sem `shell=True`).
- Operações longas rodam em thread; UI só é tocada via `GLib.idle_add`.
- Type hints em tudo; `from __future__ import annotations`.
- Identificadores e código em inglês; **UI, comentários e docs em pt-BR**.
- Nada de `print()` no app: use toast, `Adw.MessageDialog` ou logging.

## Definição de pronto (DoD)

Uma tarefa só é concluída quando:

1. O critério de aceite descrito em `TAREFAS.md` é verdadeiro.
2. `PYTHONPATH=src python3 -m unittest discover -s tests` passa.
3. A UI foi executada (ao menos `xvfb-run`) quando a mudança é visual.
4. `TAREFAS.md` (checkbox + painel) e `CHANGELOG.md` foram atualizados.

## Armadilhas conhecidas

- **`unrar lt` mudou de formato na série 7.x**: hoje são blocos `Chave: valor`,
  não colunas fixas. O parser novo está em `_parse_lt`, com fallback legado.
- **`unrar` também abre ZIP**, mas com suporte limitado: roteie por assinatura
  (`is_rar()`), não por extensão, e prefira `7z` para formatos não-RAR.
- **Não redistribuir `rar`**: é trialware. O app deve detectar e orientar.
- **Nome/ícone do WinRAR são marca registrada**: copie o *layout funcional*,
  nunca assets, ícones ou o nome.
- `rar`/`unrar` aceitam `--` para encerrar switches; mantenha ao passar caminhos.

## Protocolo de progresso

1. Antes de começar: marque `[~]` e escreva `→ em andamento: <resumo>`.
2. Ao terminar: `[x]`, ajuste o painel de progresso e o registro de datas.
3. Adicione entrada no `CHANGELOG.md` em `[Não lançado]`.
4. Se descobrir trabalho novo, crie a tarefa na fase correta — não faça "por fora".
