#!/usr/bin/env bash
# Instala o Arkivo no usuário (não requer root).
# Uso: ./install.sh [--no-prompt]
#
# Variáveis de ambiente (uso avançado):
#   ARKIVO_OS_RELEASE         caminho alternativo para /etc/os-release
#   ARKIVO_NAUTILUS_EXT_DIRS  diretórios (separados por ':') onde procurar o
#                              carregador Python do Nautilus; quando definido,
#                              substitui os caminhos padrão do sistema

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PROJECT_ROOT="$SCRIPT_DIR"

APP_ID="io.github.arkivo"
DATA_DIR="$PROJECT_ROOT/data"
DESKTOP_SOURCE="$DATA_DIR/$APP_ID.desktop"
ICON_SOURCE="$DATA_DIR/$APP_ID.svg"
ICON_PNG_SOURCE="$DATA_DIR/$APP_ID.png"

XDG_DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
DESKTOP_DIR="$XDG_DATA/applications"
ICON_THEME_DIR="$XDG_DATA/icons/hicolor"
ICON_DIR="$ICON_THEME_DIR/scalable/apps"
PNG_DIR="$ICON_THEME_DIR/512x512/apps"
MIME_DIR="$XDG_DATA/mime/packages"
METAINFO_DIR="$XDG_DATA/metainfo"
LOCALE_DIR="$XDG_DATA/locale"
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
NAUTILUS_EXT_DIR="$XDG_DATA/nautilus-python/extensions"

OS_RELEASE_FILE="${ARKIVO_OS_RELEASE:-/etc/os-release}"
NAUTILUS_EXT_SEARCH="${ARKIVO_NAUTILUS_EXT_DIRS:-}"

for required in "$DESKTOP_SOURCE" "$ICON_SOURCE" "$PROJECT_ROOT/arkivo-wrapper"; do
    if [[ ! -f "$required" ]]; then
        echo "erro: arquivo não encontrado: $required" >&2
        exit 1
    fi
done

# ---------------------------------------------------------------- opções
# Lidas antes de qualquer pergunta: com "--no-prompt" nenhuma leitura pode
# interromper a instalação (o `read` devolve erro em EOF e o `set -e` abortaria
# o script no meio).
NO_PROMPT=false
for arg in "$@"; do
    if [[ "$arg" == "--no-prompt" ]]; then
        NO_PROMPT=true
    fi
done

# ---------------------------------------------------------------- auxiliares

# Remove aspas envolventes de um valor.
strip_quotes() {
    local value="${1:-}"
    value="${value#\"}"
    value="${value%\"}"
    value="${value#\'}"
    value="${value%\'}"
    printf '%s' "$value"
}

# Valor de uma chave no arquivo os-release. Leitura em bash puro: um
# `sed | head` receberia SIGPIPE (141) sob `pipefail` quando o arquivo tem
# muitas linhas, e `local x="$(...)"` esconderia a falha.
os_release_value() {
    local key="$1"
    [[ -r "$OS_RELEASE_FILE" ]] || return 0
    local line value=""
    while IFS= read -r line || [[ -n "$line" ]]; do
        if [[ "$line" == "$key="* ]]; then
            value="${line#"$key="}"
            break
        fi
    done < "$OS_RELEASE_FILE"
    strip_quotes "$value"
}

# Define PKG_CMD (array) e PKG_NAME a partir da distro. A distro tem
# precedência sobre os gerenciadores instalados, para não oferecer o pacote
# Debian em uma máquina que também tem o `dnf`.
detect_package_manager() {
    PKG_CMD=()
    PKG_NAME="nautilus-python"

    local os_id os_id_like families
    os_id="$(os_release_value ID)"
    os_id_like="$(os_release_value ID_LIKE)"
    families=" $(printf '%s %s' "$os_id" "$os_id_like" | tr ' ' '\n' | tr '\n' ' ') "

    case "$families" in
        *" debian "*|*" ubuntu "*)
            PKG_CMD=(apt-get install -y)
            PKG_NAME="python3-nautilus"
            return
            ;;
        *" fedora "*|*" rhel "*|*" centos "*)
            PKG_CMD=(dnf install -y)
            return
            ;;
        *" arch "*|*" manjaro "*)
            PKG_CMD=(pacman -S --noconfirm)
            return
            ;;
        *" suse "*|*" opensuse "*)
            PKG_CMD=(zypper install -y)
            return
            ;;
    esac

    # Reserva: inferir pelo gerenciador disponível.
    if command -v apt-get >/dev/null 2>&1; then
        PKG_CMD=(apt-get install -y)
        PKG_NAME="python3-nautilus"
    elif command -v dnf >/dev/null 2>&1; then
        PKG_CMD=(dnf install -y)
    elif command -v pacman >/dev/null 2>&1; then
        PKG_CMD=(pacman -S --noconfirm)
    elif command -v zypper >/dev/null 2>&1; then
        PKG_CMD=(zypper install -y)
    fi
}

# Define PRIV_HELPER ("sudo", "doas" ou vazio quando root).
detect_privilege_helper() {
    PRIV_HELPER=""
    if [[ "$(id -u)" == "0" ]]; then
        return
    fi
    if command -v sudo >/dev/null 2>&1; then
        PRIV_HELPER="sudo"
    elif command -v doas >/dev/null 2>&1; then
        PRIV_HELPER="doas"
    fi
}

# Executa um comando com privilégios. Devolve 127 quando não há auxiliar.
run_privileged() {
    if [[ "$(id -u)" == "0" ]]; then
        "$@"
    elif [[ -n "$PRIV_HELPER" ]]; then
        "$PRIV_HELPER" "$@"
    else
        return 127
    fi
}

# Prefixo de privilégio para um comando. Vazio quando já somos root.
privilege_prefix() {
    if [[ "$(id -u)" == "0" ]]; then
        printf ''
    elif [[ -n "$PRIV_HELPER" ]]; then
        printf '%s ' "$PRIV_HELPER"
    else
        printf ''
    fi
}

# O comando precisa ser executado como root? (usuário sem auxiliar de privilégio)
needs_root() {
    [[ "$(id -u)" != "0" && -z "$PRIV_HELPER" ]]
}

# Instrução para instalar o runtime manualmente. O texto depende do nível de
# privilégio disponível: root executa direto, sudo/doas viram prefixo e, sem
# nenhum auxiliar, o comando precisa ser executado como root — imprimi-lo
# "cru" seria uma receita que falha com permissão negada.
print_manual_instruction() {
    local cmd="${PKG_CMD[*]} $PKG_NAME"
    if needs_root; then
        echo "    execute como root (nenhum auxiliar de privilégio como sudo ou"
        echo "    doas foi encontrado neste sistema):"
        printf '      %s\n' "$cmd"
    else
        printf '    %s%s\n' "$(privilege_prefix)" "$cmd"
    fi
}

# Diretórios onde o Nautilus procura carregadores de extensão.
nautilus_extension_dirs() {
    if [[ -n "$NAUTILUS_EXT_SEARCH" ]]; then
        local dir
        while IFS= read -r dir; do
            [[ -n "$dir" ]] && printf '%s\n' "$dir"
        done < <(printf '%s\n' "$NAUTILUS_EXT_SEARCH" | tr ':' '\n')
        return 0
    fi

    local dir
    for dir in \
        /usr/lib/nautilus/extensions-4 \
        /usr/lib64/nautilus/extensions-4 \
        /usr/local/lib/nautilus/extensions-4 \
        /usr/lib/*/nautilus/extensions-4 \
        /usr/lib64/*/nautilus/extensions-4 \
        /usr/local/lib/*/nautilus/extensions-4 \
        /usr/lib/*/nautilus/extensions-3 \
        /usr/lib64/*/nautilus/extensions-3; do
        if [[ -d "$dir" ]]; then
            printf '%s\n' "$dir"
        fi
    done
    return 0
}

# O runtime do Nautilus (libnautilus-python.so) está instalado?
#
# O typelib GObject NÃO basta: o que carrega a extensão em Python é o módulo C
# do pacote nautilus-python, que é um pacote separado do typelib. Um sistema
# pode ter as bindings e ainda assim nunca carregar a extensão.
nautilus_runtime_present() {
    local dir
    while IFS= read -r dir; do
        [[ -n "$dir" ]] || continue
        if [[ -f "$dir/libnautilus-python.so" ]]; then
            return 0
        fi
    done < <(nautilus_extension_dirs)

    # Reserva: o gerenciador de pacotes sabe se o pacote está instalado.
    case "${PKG_CMD[0]:-}" in
        apt-get)
            if dpkg-query -W -f='${Status}' "$PKG_NAME" 2>/dev/null | grep -q "install ok installed"; then
                return 0
            fi
            ;;
        dnf|zypper)
            if rpm -q "$PKG_NAME" >/dev/null 2>&1; then
                return 0
            fi
            ;;
        pacman)
            if pacman -Q "$PKG_NAME" >/dev/null 2>&1; then
                return 0
            fi
            ;;
    esac
    return 1
}

# As bindings GObject do Nautilus estão disponíveis para o Python?
nautilus_typelib_present() {
    if python3 - <<'PY' >/dev/null 2>&1
import gi

# A API do Nautilus mudou em 43 (4.x); tentamos da mais nova para a mais
# antiga, porque o módulo C do nautilus-python já fixa a versão do namespace.
for version in ('4.1', '4.0', '3.0'):
    try:
        gi.require_version('Nautilus', version)
    except ValueError:
        continue
    break
else:
    raise SystemExit(1)

from gi.repository import Nautilus  # noqa: F401
PY
    then
        return 0
    fi
    return 1
}

echo "Instalando Arkivo (App ID: $APP_ID)..."

mkdir -p "$DESKTOP_DIR" "$ICON_DIR" "$PNG_DIR" "$MIME_DIR" "$METAINFO_DIR" \
    "$LOCALE_DIR" "$BIN_DIR" "$NAUTILUS_EXT_DIR"

# ---------------------------------------------------------------- wrapper
sed "s|__ARKIVO_ROOT__|$PROJECT_ROOT|g" "$PROJECT_ROOT/arkivo-wrapper" >"$BIN_DIR/arkivo"
chmod +x "$BIN_DIR/arkivo"
echo "  → $BIN_DIR/arkivo"

# ---------------------------------------------------------------- desktop
# O nome do arquivo DEVE ser igual ao application_id (io.github.arkivo),
# senão o GNOME/Ubuntu não associa a janela ao ícone no dock.
# Exec/TryExec usam o caminho absoluto: "arkivo" no PATH pode não existir na
# sessão (XDG_BIN_HOME customizado, ~/.local/bin fora do PATH) e o TryExec
# esconderia a entrada do menu de aplicativos.
echo "  → $DESKTOP_DIR/$APP_ID.desktop"
sed -e "s|^Exec=.*|Exec=$BIN_DIR/arkivo %F|" \
    -e "s|^TryExec=.*|TryExec=$BIN_DIR/arkivo|" \
    "$DESKTOP_SOURCE" > "$DESKTOP_DIR/$APP_ID.desktop"

# Remove entrada antiga (nome sem app id) para não duplicar no menu.
rm -f "$DESKTOP_DIR/arkivo.desktop"

# ---------------------------------------------------------------- ícones
cp "$ICON_SOURCE" "$ICON_DIR/$APP_ID.svg"
echo "  → $ICON_DIR/$APP_ID.svg"
# Nome legado, mantido para temas que referenciem "arkivo".
cp "$ICON_SOURCE" "$ICON_DIR/arkivo.svg"
if [[ -f "$ICON_PNG_SOURCE" ]]; then
    cp "$ICON_PNG_SOURCE" "$PNG_DIR/$APP_ID.png"
    cp "$ICON_PNG_SOURCE" "$PNG_DIR/arkivo.png"
    echo "  → $PNG_DIR/$APP_ID.png"
fi

# ---------------------------------------------------------------- MIME
cp "$DATA_DIR/arkivo.xml" "$MIME_DIR/arkivo.xml"
echo "  → $MIME_DIR/arkivo.xml"

# ---------------------------------------------------------------- metainfo
cp "$DATA_DIR/$APP_ID.metainfo.xml" "$METAINFO_DIR/$APP_ID.metainfo.xml"
echo "  → $METAINFO_DIR/$APP_ID.metainfo.xml"

# ---------------------------------------------------------------- Nautilus
echo "  → $NAUTILUS_EXT_DIR/arkivo-nautilus.py"
cp "$DATA_DIR/arkivo-nautilus.py" "$NAUTILUS_EXT_DIR/arkivo-nautilus.py"

detect_package_manager
detect_privilege_helper

nautilus_runtime_ok=false
nautilus_typelib_ok=false
if nautilus_runtime_present; then
    nautilus_runtime_ok=true
fi
if nautilus_typelib_present; then
    nautilus_typelib_ok=true
fi

if [[ "$nautilus_runtime_ok" == false || "$nautilus_typelib_ok" == false ]]; then
    echo "  ⚠ aviso: runtime do Nautilus não encontrado"
    if [[ "$nautilus_runtime_ok" == false ]]; then
        echo "    O carregador Python do Nautilus (libnautilus-python.so) não está instalado;"
        echo "    a extensão será copiada, mas não carregará no Nautilus sem ele."
    fi
    if [[ "$nautilus_typelib_ok" == false ]]; then
        echo "    As bindings GObject do Nautilus (typelib) também não estão disponíveis."
    fi
    echo ""

    if [[ -z "${PKG_CMD[*]}" ]]; then
        prefix="$(privilege_prefix)"
        if needs_root; then
            echo "  ! Gerenciador de pacotes não detectado — instale o runtime como root:"
        else
            echo "  ! Gerenciador de pacotes não detectado — instale o runtime com:"
        fi
        echo "    Debian/Ubuntu: ${prefix}apt-get install python3-nautilus"
        echo "    Fedora:        ${prefix}dnf install nautilus-python"
        echo "    Arch:          ${prefix}pacman -S nautilus-python"
        echo "    openSUSE:      ${prefix}zypper install nautilus-python"
    elif [[ "$NO_PROMPT" == true ]]; then
        echo "  → Instale o runtime do Nautilus com:"
        print_manual_instruction
    else
        read -r -p "Deseja instalar $PKG_NAME agora? [s/N] " -n 1 REPLY_NAUT || REPLY_NAUT="n"
        echo
        if [[ "$REPLY_NAUT" =~ ^[Ss]$ ]]; then
            echo "  → Instalando $PKG_NAME..."
            if run_privileged "${PKG_CMD[@]}" "$PKG_NAME" >/dev/null 2>&1; then
                echo "  ✓ $PKG_NAME instalado"
            else
                echo "  ! Não foi possível instalar automaticamente"
                echo "    Instale manualmente:"
                print_manual_instruction
            fi
        fi
    fi
fi

# ---------------------------------------------------------------- traduções
if command -v msgfmt >/dev/null 2>&1 && compgen -G "$PROJECT_ROOT/po/*.po" >/dev/null; then
    for po in "$PROJECT_ROOT"/po/*.po; do
        lang="$(basename "$po" .po)"
        mkdir -p "$LOCALE_DIR/$lang/LC_MESSAGES"
        msgfmt -o "$LOCALE_DIR/$lang/LC_MESSAGES/arkivo.mo" "$po"
        echo "  → $LOCALE_DIR/$lang/LC_MESSAGES/arkivo.mo"
    done
fi

# ---------------------------------------------------------------- caches
echo "Atualizando caches..."
update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
# O cache pertence ao tema hicolor inteiro, não à subpasta scalable/apps.
gtk-update-icon-cache -f -t "$ICON_THEME_DIR" 2>/dev/null || true
update-mime-database "$XDG_DATA/mime" 2>/dev/null || true

# ---------------------------------------------------------------- padrão
if [[ "$NO_PROMPT" != true ]]; then
    read -r -p "Definir Arkivo como padrão para abrir .rar, .zip, .7z, .tar? [s/N] " -n 1 REPLY || REPLY="n"
    echo
else
    REPLY="n"
fi

if [[ "$REPLY" =~ ^[Ss]$ ]]; then
    xdg-mime default "$APP_ID.desktop" \
        application/vnd.rar application/x-rar application/zip \
        application/x-7z-compressed application/x-tar 2>/dev/null || true
    echo "Handlers padrão definidos."
fi

echo "Instalação concluída!"
echo "Execute 'arkivo' ou abra pelo menu de aplicações."
echo
echo "Se o ícone ainda aparecer genérico no dock, saia e entre na sessão"
echo "(ou pressione Alt+F2 e execute 'r') para o GNOME recarregar o shell."
echo ""
echo "Se o menu de contexto Nautilus não aparecer:"
echo "  - Reinicie o Nautilus: nautilus -q (o menu é construído pelo próprio Nautilus)"
echo "  - Ou reinicie a sessão (logout e login)"
echo "  - Verifique se as bindings estão instaladas: python3 -c \"import gi; from gi.repository import Nautilus\""
echo "  - Verifique se o carregador Python do Nautilus (libnautilus-python.so) está instalado"
