# Segurança

## Como relatar

Enquanto o projeto não estiver publicado, relate diretamente ao mantenedor.
Após a publicação, use **GitHub Security Advisories** (aba *Security* →
*Report a vulnerability*) em vez de abrir issue pública.

## Modelo de execução

O Arkivo é um frontend: ele **não** interpreta os formatos, apenas executa
binários locais (`rar`, `unrar`, `7z`) com argumentos controlados.

- Sem `shell=True`; comandos montados como lista de argumentos.
- `--` encerra a leitura de switches antes de caminhos vindos do usuário.
- Sem acesso à rede, sem telemetria, sem atualizações automáticas.
- Nenhum arquivo extraído é executado automaticamente.

## Riscos conhecidos

| Risco | Estado |
| :--- | :--- |
| *Zip-slip*: entradas com `../` ou caminho absoluto escrevendo fora do destino | **Mitigado** (F8-7): nomes validados antes de extrair |
| Arquivo malicioso explorando falha do `unrar`/`7z` | Fora do escopo; mantenha os binários atualizados |
| Senha em linha de comando visível em `ps` | **Mitigado** (F11-7): a senha vai pela entrada padrão dos binários, que rodam sem terminal; fica só na memória do app durante a sessão |
| Extração sobrescrevendo arquivos existentes | **Mitigado** (F16-2): a interface pergunta antes de sobrescrever |

## Boas práticas para usuários

- Baixe `rar`/`unrar` apenas de `rarlab.com`.
- Evite extrair arquivos de origem desconhecida em pastas sensíveis.
