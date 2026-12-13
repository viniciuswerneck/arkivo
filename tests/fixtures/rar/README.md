# Arquivos RAR de teste

Arquivos pequenos usados por `tests/test_rar_fixtures.py` (F13-7). São
**dados**, gerados uma vez com o `rar` 7.x: o programa `rar` não está aqui e
não é redistribuído. Para ler, basta o `unrar` ou o `7z`.

| Arquivo | Conteúdo |
| :--- | :--- |
| `simples.rar` | `leia-me.txt`, `pasta/dentro.txt` e o comentário "Comentário de teste" |
| `senha.rar` | `leia-me.txt` com senha `Senha123` (nomes visíveis) |
| `nomes-cifrados.rar` | `leia-me.txt` com senha `Senha123` e nomes cifrados (`-hp`) |
| `volumes.part1.rar` … `part3` | `dados.bin` (60 000 bytes pseudoaleatórios) em volumes de 25 KB |

Como foram gerados (na pasta com os originais):

```bash
rar a -ma5 -m3 -zcoment.txt -tl -- simples.rar leia-me.txt pasta
rar a -ma5 -pSenha123 -- senha.rar leia-me.txt
rar a -ma5 -hpSenha123 -- nomes-cifrados.rar leia-me.txt
rar a -ma5 -m0 -v25k -- volumes.rar dados.bin
```
