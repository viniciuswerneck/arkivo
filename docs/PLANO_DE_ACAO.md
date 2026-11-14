# Plano de Ação — Arkivo

> Documento de **estratégia**: o que é o produto, o que não é, em que ordem
> construir e como saber que cada fase terminou. A granularidade executável
> fica em [`../TAREFAS.md`](../TAREFAS.md).

## 1. Visão

Um "WinRAR para Linux" de código aberto: mesma **organização visual** e mesmos
**gestos** que um usuário de Windows já conhece (menus, barra de ícones grande,
lista em colunas, barra de status), rodando nativo em GTK4.

## 2. Objetivos

1. Abrir, listar, extrair, criar e testar RAR/ZIP/7z/tar com poucos cliques.
2. Curva de aprendizado ~zero para quem vem do WinRAR.
3. Não bloquear a interface: toda tarefa longa é assíncrona e cancelável.
4. Não reimplementar formatos proprietários: orquestrar `rar`, `unrar` e `7z`.

## 3. Não-objetivos

- Implementar compressão/descompressão RAR do zero (ilegal e desnecessário).
- Compatibilidade com Windows/macOS (o alvo é Linux desktop).
- Sincronização em nuvem, contas, telemetria.
- Ser um gerenciador de arquivos completo.

## 4. Restrições e riscos

| Risco | Impacto | Mitigação |
| :--- | :--- | :--- |
| `rar` é trialware e não redistribuível | Alto | Detectar binário; nunca empacotar; extração funciona com `unrar`/`7z` |
| Marca WinRAR | Médio | Copiar layout funcional, criar identidade/ícones próprios |
| Formatos de saída do `unrar`/`7z` mudam entre versões | Médio | Parsers com fallback + testes de integração com binários reais |
| Arquivos com 10k+ entradas travam a UI | Médio | `ColumnView` virtualizada + listagem em thread |
| Dependência de ambiente GTK no CI | Baixo | Testes de backend puros + smoke test em Xvfb |
| Caminhos não-UTF-8 / acentos | Baixo | `errors="replace"`, testes dedicados (F8-5) |

## 5. Fases

Cada fase só começa quando a anterior atinge o DoD. Detalhe das tarefas em `TAREFAS.md`.

### Fase 0 — Fundação ✅ (v0.1.0)

Backend (listar/extrair/criar), janela mínima, suíte de testes e documentação.
**DoD:** `./run.sh` abre um `.rar` e extrai conteúdo idêntico ao original.

### Fase 1 — Paridade visual com WinRAR (próxima)

Menu clássico, toolbar de ícones grandes, barra de endereço, lista em colunas
ordenáveis, barra de status e menu de contexto.
**DoD:** um usuário de WinRAR identifica e executa as 6 ações básicas sem ajuda;
checklist visual de `docs/DESIGN.md §9` aprovado.

### Fase 2 — Criação de arquivos pela interface

Diálogo "Novo arquivo" (formato, nível, senha, volumes) + seleção de origens.
**DoD:** criar `.rar` e `.zip` pela UI, com progresso e validações.

### Fase 3 — Seleção e extração parcial

Seleção múltipla, extrair selecionados, busca, navegação em pastas internas.
**DoD:** extrair 1 de 3 arquivos gera apenas o selecionado.

### Fase 4 — Fila de tarefas

Histórico, cancelamento individual, execução sequencial, notificação.
**DoD:** cancelar no meio deixa o destino consistente e a UI responsiva.

### Fase 5 — Manutenção

Testar, reparar, comentários, adicionar/remover itens, SFX.
**DoD:** `rar t` e `rar r` expostos na UI com relatório legível.

### Fase 6 — Integração com o desktop

`.desktop`, ícone, MIME/handler padrão, extensão Nautilus, i18n.
**DoD:** duplo clique em `.rar` no Nautilus abre o Arkivo.

### Fase 7 — Empacotamento

Licença, git, Flatpak/AppImage, CI.
**DoD:** instalação em máquina limpa sem passos manuais além do `rar` opcional.

### Fase 8 — Qualidade

Testes de UI, performance, acessibilidade, lint/tipos, manual.
**DoD:** CI verde com testes de backend + UI e `ruff`/`mypy` sem erros.

### Fases 9 a 13 — Pós-1.2.0

As Fases 0–8 foram concluídas. A Fase 9 (melhorias pós-auditoria), a Fase 10
(correção da extensão do Nautilus) e as Fases 11–13 (robustez do núcleo,
arquitetura/dívida técnica e testes/CI) estão detalhadas em
[`TAREFAS.md`](../TAREFAS.md) e no
[`PLANO_MELHORIAS.md`](PLANO_MELHORIAS.md).

O plano de melhorias registra um diagnóstico verificado no código e prioriza
cinco fases: **11** (robustez do núcleo), **12** (arquitetura e dívida
técnica), **13** (testes e CI), **14** (UX e produto) e **15** (distribuição
e docs). A ordem é obrigatória: refatorar antes de parar a UI de travar é
trabalho jogado fora.

**DoD das Fases 11–13:** o app instala sem abortar, não trava ao abrir
arquivos, lida com senha e cancelamento, `window.py` deixa de ser um
monólito, e o que antes era testado por busca de texto passa a ser testado por
comportamento.

## 6. Decisões (ADRs resumidos)

| ID | Decisão | Motivo |
| :--- | :--- | :--- |
| ADR-001 | Python + PyGObject + GTK4/libadwaita | Já disponível no sistema; prototipagem rápida; integração nativa GNOME |
| ADR-002 | Motor externo via `subprocess` (não binding/FFI) | Estável entre versões, sem compilar C++, licença isolada |
| ADR-003 | Roteamento por assinatura de arquivo, não extensão | `unrar` abre ZIP parcialmente; extensão mente |
| ADR-004 | 7z como motor padrão de não-RAR | Suporte amplo e manutenção ativa; `unrar` só para RAR |
| ADR-005 | Sem `shell=True`, sempre lista de argumentos | Evita injeção via nome de arquivo |
| ADR-006 | Layout WinRAR-like, identidade própria | Familiaridade sem violar marca |
| ADR-007 | `ColumnView` em vez de `ListBox` na lista principal | Virtualização e colunas ordenáveis (F1-4) |

## 7. Métricas de sucesso

- Tempo para extrair um RAR: ≤ 3 cliques a partir da janela vazia.
- Nenhuma operação bloqueia a UI por > 100 ms.
- 100% das operações longas canceláveis.
- Suíte de testes verde em toda alteração.
