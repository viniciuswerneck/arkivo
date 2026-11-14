# Plano de Integração com Nautilus

## Visão Geral

Este plano descreve as etapas necessárias para garantir que o Arkivo se integre perfeitamente ao Nautilus (Gerenciador de Arquivos GNOME) após a instalação, de modo que o usuário tenha acesso às opções de compactar e extrair diretamente no menu de contexto.

### Estado Atual

| Item | Status |
|------|--------|
| Código da extensão Nautilus (`data/arkivo-nautilus.py`) | ✅ Implementado (compatível com a API 3.x e 4.x) |
| Instalação da extensão via `install.sh` | ✅ Configurado |
| Arquivo `.desktop` com tipos MIME | ✅ Configurado |
| Wrapper script `arkivo` | ✅ Configurado |
| Testes unitários (21 testes com bindings simuladas) | ✅ Passando |
| Detecção e instalação da dependência `nautilus-python` | ✅ Automática por distro |
| Dependência `python3-nautilus` / `nautilus-python` | ✅ Instalada e validada |
| Testes de runtime reais | ✅ Log do Nautilus 50.2.2 confirma o carregamento da extensão |

## Etapas do Plano

### 1. Garantir que a extensão seja instalada

O script `install.sh` já copia a extensão para o diretório correto:

```bash
# install.sh (linhas 271-272)
echo "  → $NAUTILUS_EXT_DIR/arkivo-nautilus.py"
cp "$DATA_DIR/arkivo-nautilus.py" "$NAUTILUS_EXT_DIR/arkivo-nautilus.py"
```

**Onde é instalada:** `~/.local/share/nautilus-python/extensions/arkivo-nautilus.py`

Isso deve ser executado durante a instalação padrão. Verificar se esta etapa faz parte do fluxo de instalação padrão.

### 2. Gerenciar a dependência `nautilus-python`

A extensão requer o pacote de bindings Python do Nautilus. O nome do pacote
depende da distro:

| Distro | Pacote |
|--------|--------|
| Debian / Ubuntu | `python3-nautilus` |
| Fedora / Arch / openSUSE | `nautilus-python` |

O código detecta a versão da API disponível e funciona tanto na 3.x (Nautilus
42 e anteriores) quanto na 4.x (Nautilus 43+):

```python
gi.require_version("GObject", "2.0")
for _version in NAUTILUS_API_VERSIONS:  # ("4.1", "4.0", "3.0")
    try:
        gi.require_version("Nautilus", _version)
    except ValueError:
        continue
    break
else:
    raise ImportError("Nenhuma versão da API do Nautilus disponível")
```

> **Importante:** o módulo C do `nautilus-python` já fixa a versão do namespace
> antes de carregar o `.py` da extensão. Por isso a extensão **não** pode
> exigir uma versão fixa — ela precisa descobrir a que está disponível.

Os providers usam assinaturas variádicas para atender às duas APIs:

```python
def get_file_items(self, *args):
    files = args[-1]  # (files) na API 4.x; (window, files) na API 3.x
```

O `install.sh` verifica **o runtime** que carrega a extensão
(`libnautilus-python.so`, entregue pelo pacote `python3-nautilus` /
`nautilus-python`) e, separadamente, as *bindings* GObject (o *typelib*). São
pacotes distintos: ter o typelib não garante que a extensão carregue. Quando
falta o runtime, o instalador oferece instalar o pacote correto da distro,
detectada por `ID`/`ID_LIKE` em `/etc/os-release`, usando `sudo` ou `doas`
conforme disponíveis — e, sem nenhum auxiliar de privilégio, apenas instrui o
usuário em vez de tentar o comando privilegiado.

### 3. Configuração do `.desktop` e tipos MIME

O arquivo `.desktop` já inclui os tipos MIME necessários:

```ini
MimeType=application/vnd.rar;application/x-rar;application/zip;application/x-7z-compressed;application/x-tar;application/gzip;application/x-bzip2;application/x-xz;
```

Isso permite que o Nautilus associe arquivos .rar, .zip, .7z, .tar ao Arkivo.

**Verificar que após a instalação:**
- `update-desktop-database` é executado (install.sh, linha 333)
- O cache de MIME é atualizado (`update-mime-database`, linha 336)

### 4. Wrapper script e flags de linha de comando

O wrapper `arkivo` (instalado em `~/.local/bin/arkivo`) suporta as flags necessárias:

- `--create` - criar archive
- `--extract-here` - extrair na pasta atual
- `--extract` - extrair para destino
- `--destination <path>` - definir destino da criação

O extensão Nautilus chama esses comandos via `subprocess.Popen`, passando os arquivos selecionados.

### 5. Fluxo de instalação completo

Para que a integração funcione "pronto após instalação", o fluxo deve ser:

1. **Executar `./install.sh`** (ou `./install.sh --no-prompt` para instalação silenciosa)
2. Isso instala:
   - Wrapper em `~/.local/bin/arkivo`
   - `.desktop` em `~/.local/share/applications/`
   - Ícone em `~/.local/share/icons/hicolor/scalable/apps/`
   - MIME types registrados
   - **Extensão Nautilus em `~/.local/share/nautilus-python/extensions/`**
   - Atualização de caches

3. **Reiniciar o Nautilus** (`nautilus -q`, que encerra o processo; ele volta
   a abrir na próxima navegação)
   - O menu de contexto é construído pelo processo do próprio Nautilus, não
     pelo Shell GNOME — reiniciar o Shell não recarrega a extensão.

4. **Testar:**
   - Clicar com botão direito em um arquivo .rar, .zip, .7z ou .tar
   - Deveriam aparecer: "Compactar com Arkivo", "Extrair aqui com Arkivo", "Extrair para… com Arkivo", "Abrir com Arkivo"
   - Clicar em área vazia do diretório: "Compactar com Arkivo" (para criar novo archive)

### 6. Considerações de distribuição

#### Flatpak
O manifesto `io.github.arkivo.yml` já está configurado. Para integração Nautilus no Flatpak, garantir que o acesso aos bindings Python esteja disponível ou que a extensão seja embutida apropriadamente.

#### .deb
O `scripts/build-deb.sh` copia a extensão para `usr/share/nautilus-python/extensions/`, que é o local sistema-wide.

### 7. Verificação pós-instalação

Após instalar, verificar estes itens:

```bash
# Verificar se a extensão foi copiada
ls -la ~/.local/share/nautilus-python/extensions/arkivo-nautilus.py

# Verificar o .desktop
ls -la ~/.local/share/applications/io.github.arkivo.desktop

# Verificar MIME types
grep -r "arkivo" ~/.local/share/mime/packages/ 2>/dev/null || true

# Verificar wrapper
which arkivo
```

### 8. Próximos passos (Backlog)

Itens identificados para melhoria futura:

1. **Suporte a outras gerências de arquivos** (Dolphin, Thunar) - identificados no backlog do TAREFAS.md
2. **Versão flatpak** com integração de extensões

## Critério de Aceite

A integração com Nautilus está completa quando, após executar `./install.sh` sem flags especiais:

1. O aplicativo aparece no menu de aplicações
2. Arquivos .rar, .zip, .7z, .tar exibem menu de contexto Arkivo
3. Todas as 4 ações funcionam: Compactar, Extrair aqui, Extrair para…, Abrir
4. O menu de fundo também oferece "Compactar com Arkivo"