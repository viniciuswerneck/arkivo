# Contribuindo com o Arkivo

## Pré-requisitos

- Linux com GTK 4 e libadwaita (Ubuntu 24.04+ já traz)
- Python ≥ 3.11 com PyGObject (`python3-gi`)
- `unrar` ou `7z` para extrair; `rar` para criar RAR

## Ambiente

```bash
git clone <url> arkivo && cd arkivo
./run.sh                     # roda direto da fonte
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Não há `pip install`: as dependências gráficas vêm do sistema.

## Fluxo de trabalho

1. Escolha uma tarefa em `TAREFAS.md` (comece pelas fases não concluídas).
2. Marque `[~]` e escreva `→ em andamento: <resumo>`.
3. Implemente com teste quando possível.
4. Rode a suíte e, se mudou UI, `xvfb-run -a ./run.sh`.
5. Marque `[x]`, atualize o painel e o `CHANGELOG.md` (`[Não lançado]`).
6. Abra o PR descrevendo **o quê**, **por quê** e **como verificou**.

## Estilo

- Código, nomes e mensagens de commit em inglês; UI/docs em pt-BR.
- Commits no padrão Conventional Commits: `feat:`, `fix:`, `docs:`, `test:`,
  `refactor:`, `chore:`.
- `backend.py` não importa GTK; UI não chama `subprocess`.
- Sem `shell=True`, sem `print()`, sem dependência nova sem discussão.

## Checklist de PR

- [ ] Critério de aceite da tarefa é verdadeiro.
- [ ] Testes passando (`unittest`), inclusive caso de erro.
- [ ] Documentação afetada atualizada (`TAREFAS.md`, `CHANGELOG.md`, `docs/`).
- [ ] Nenhum binário proprietário (`rar`) adicionado ao repositório.
- [ ] UI verificada em tema claro e escuro, se aplicável.
