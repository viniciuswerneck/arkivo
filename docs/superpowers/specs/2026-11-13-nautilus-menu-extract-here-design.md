# Design — Menu de contexto do Nautilus: "Extrair aqui com o Arkivo"

> Data: 2026-11-13 · Issue: F10-1 (`TAREFAS.md`)
> Status: **implementado e validado em runtime real** (Nautilus 50.2.2)
>
> Nota: o `install.sh` foi endurecido depois, pela Fase 11 (F11-1, F11-2,
> F11-3) — a detecção passou a checar o *runtime* (`libnautilus-python.so`)
> em vez de apenas o *typelib*, o modo `--no-prompt` deixou de abortar e a
> distro/auxiliar de privilégio passaram a ser detectados corretamente.

## Problema

Ao clicar com o botão direito em um arquivo compactado no Nautilus, os itens
do Arkivo ("Extrair aqui com Arkivo", "Extrair para… com Arkivo", "Compactar
com Arkivo", "Abrir com Arkivo") **não aparecem**.

## Diagnóstico (investigação com evidência)

A extensão existe (`data/arkivo-nautilus.py`), é copiada para
`~/.local/share/nautilus-python/extensions/` e está correta quanto aos *flags*
de CLI. Ainda assim, o menu não aparece. Duas causas independentes:

### Causa A — incompatibilidade de API no código da extensão

`data/arkivo-nautilus.py` fazia:

```python
gi.require_version("Nautilus", "3.0")
```

O módulo C do `nautilus-python` (`nautilus_python_init_python`, em
`src/nautilus-python.c`) já fixa o namespace **antes** de carregar qualquer
`.py` da extensão:

```c
PyRun_SimpleString("import gi; gi.require_version('Nautilus', '4.1')");
```

Quando o namespace já está fixado, exigir outra versão levanta `ValueError`
("Namespace Nautilus already requires version 4.1"). O `except (ImportError,
ValueError)` do Arkivo engolia essa exceção e caía no fallback
`class ArkivoExtension: pass` — **extensão inerte, nenhum menu**.

Evidência (`/tmp/opencode/runtime_repro.py`, reproduz o runtime real do
`nautilus-python`):

```
1) C fixou o namespace em 4.1
2) Nautilus dentro da extensão: None
3) RESULTADO: extensão INERTE -> nenhum menu aparece no Nautilus
```

Consequência visível: com o pacote instalado, o menu ainda não aparecia.

Há ainda uma inconsistência interna: a extensão exigia a API `3.0`, mas usava
as **assinaturas da API 4.x** (`get_file_items(self, files)`), que na API 3.x
recebem `(window, files)`. Ou seja, mesmo se carregasse, quebraria em 3.x.

### Causa B — pacote de runtime ausente

`python3-nautilus` (Debian/Ubuntu) / `nautilus-python` (Fedora/Arch) não está
instalado; ele fornece `libnautilus-python.so`, o módulo C que o Nautilus usa
para carregar extensões `.py`. Sem ele, o Nautilus nem tenta carregar o arquivo.

Além disso, `install.sh` detectava a dependência com
`gi.require_version('Nautilus', '3.0')` — que **sempre falha** em sistemas
modernos, então o aviso disparava mesmo com tudo instalado — e sugeria instalar
`nautilus-python` via `apt-get`, pacote que **não existe** no Debian/Ubuntu
(o nome correto lá é `python3-nautilus`).

## Causa raiz

> A extensão é escrita contra a API 3.x do Nautilus e desativa-se silenciosamente
> em qualquer Nautilus 43+ (API 4.x), onde o `nautilus-python` já fixa o
> namespace em 4.0/4.1 antes de carregar o `.py`.

## Abordagens consideradas

| # | Abordagem | Trade-off |
|---|-----------|-----------|
| 1 | **Detecção de versão tolerante + assinaturas variádicas** (escolhida) | Extensão passa a funcionar em 3.x e 4.x; exige reescrever o bootstrap de imports e as assinaturas dos providers |
| 2 | Fixar `require_version("Nautilus", "4.0")` e abandonar 3.x | Menos código, mas quebra em distros antigas (Nautilus 42, Debian 11) e ainda falha quando o C já fixou 4.1 |
| 3 | Manter 3.0 e usar `gi.get_required_version()` para detectar | Não resolve: a API 3.x não é a que o runtime oferece |

**Escolhida: 1.** O guia oficial de migração do `nautilus-python` prescreve
exatamente esse padrão (`*args` + `args[-1]`), que é a única forma de atender
3.x e 4.x com o mesmo código.

## Desenho

### `data/arkivo-nautilus.py`

1. **Bootstrap de imports tolerante**: tenta `require_version` em `4.1 → 4.0 →
   3.0`, aceitando `ValueError` e continuando; idempotente quando o namespace
   já está fixado pelo módulo C.
2. **Assinaturas variádicas**: `get_file_items(self, *args)` e
   `get_background_items(self, *args)`, usando `args[-1]` — funciona com
   `(files)` na API 4.x e `(window, files)` na API 3.x.
3. **MenuItem defensivo**: construtor com `name`/`label` e `tip`/`icon`
   aplicados apenas se suportados (o `nautilus-python` 4.1 removeu `tip` e
   `icon` da documentação).

### `install.sh`

1. Detectar bindings aceitando 4.1/4.0/3.0 (não só 3.0).
2. Detectar o nome do pacote por família: `python3-nautilus` (Debian/Ubuntu)
   ou `nautilus-python` (Fedora/Arch/openSUSE).
3. Usar `sudo` quando necessário.
4. Instruir a reiniciar o **Nautilus** (`nautilus -q`), não o Shell GNOME.

### `scripts/build-deb.sh`

Declarar `python3-nautilus` em `Recommends` para que o `.deb` funcional
instale a dependência da extensão.

### Testes

`tests/test_nautilus.py` passa a simular a semântica real de *version pinning*
do `gi`, cobrindo: namespace pré-fixado em 4.1 (comportamento do módulo C),
somente 3.0 disponível, e as assinaturas legadas com `window`.

## Critérios de aceite

- [x] A extensão fica **ativa** quando o namespace já está fixado em 4.1.
- [x] A extensão fica **ativa** quando só existe a API 3.0.
- [x] `get_file_items` aceita `(files)` e `(window, files)`.
- [x] `get_background_items` aceita `(current_folder)` e `(window, current_folder)`.
- [x] `install.sh` sugere o nome de pacote correto por distro.
- [x] `install.sh` não reporta aviso falso quando as bindings estão presentes.
- [x] Suíte completa passa; `ruff` e `mypy` limpos.
