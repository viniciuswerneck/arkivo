# Conferência dos atalhos com o WinRAR (F16-11)

Roteiro para a última parte da F16-11: conferir, **numa instalação real do
WinRAR**, se cada atalho do Arkivo faz a mesma coisa lá. Nenhum atalho foi
incluído "de memória"; os que não baterem viram correção.

Como usar: abra o WinRAR com um arquivo `.rar` qualquer, aperte o atalho e
anote na coluna "No WinRAR" o que aconteceu (ou o atalho que o WinRAR usa
para aquela ação). Marque `[x]` quando bater.

A tabela é conferida por `tests/test_shortcut_checklist.py`: se um atalho
mudar no código (`ArkivoWindow._install_accels`) e não aqui, o teste falha.

| Ação | Id | Arkivo | No WinRAR | Confere? |
| :--- | :--- | :--- | :--- | :---: |
| Abrir arquivo | `win.open` | `Ctrl+O` |  | [ ] |
| Novo arquivo | `win.new` | `Ctrl+N` |  | [ ] |
| Fechar arquivo | `win.close` | `Ctrl+W` |  | [ ] |
| Sair | `win.quit` | `Ctrl+Q` |  | [ ] |
| Extrair para… | `win.extract` | `Alt+E`, `Ctrl+E` |  | [ ] |
| Adicionar | `win.add` | `Alt+A` |  | [ ] |
| Testar | `win.test` | `Alt+T` |  | [ ] |
| Ver | `win.view` | `Alt+V` |  | [ ] |
| Excluir | `win.delete` | `Del` |  | [ ] |
| Renomear | `win.rename` | `F2` |  | [ ] |
| Mostrar informações | `win.archive-info` | `Alt+I` |  | [ ] |
| Localizar | `win.find` | `Ctrl+F`, `Alt+F` |  | [ ] |
| Preferências (Configurações) | `win.prefs` | `Ctrl+,` |  | [ ] |
| Proteger (registro de recuperação) | `win.protect` | `Alt+P` |  | [ ] |
| Bloquear | `win.lock` | `Alt+L` |  | [ ] |
| Converter arquivos | `win.convert` | `Alt+Q` |  | [ ] |
| Assistente | `win.wizard` | `Alt+W` |  | [ ] |
| Selecionar tudo | `win.select-all` | `Ctrl+A` |  | [ ] |
| Atualizar | `win.refresh` | `F5` |  | [ ] |
| Ajuda / atalhos | `win.shortcuts` | `F1` |  | [ ] |
| Reparar | `win.repair` | `Alt+R` |  | [ ] |
| Comentário | `win.comment` | `Alt+C` |  | [ ] |
| Gerar SFX | `win.sfx` | `Alt+S` |  | [ ] |

Depois de conferir: corrija no código o que não bater, marque a F16-11 como
concluída em `TAREFAS.md` e registre no `CHANGELOG.md`.
