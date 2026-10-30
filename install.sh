#!/usr/bin/env bash
# Instala o Arkivo no usuário (não requer root).
# Uso: ./install.sh [--no-prompt]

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

for required in "$DESKTOP_SOURCE" "$ICON_SOURCE" "$PROJECT_ROOT/arkivo-wrapper"; do    if [[ ! -f "$required" ]]; then
        echo "erro: arquivo não encontrado: $required" >&2
        exit 1
    fi
done

echo "Instalando Arkivo (App ID: $APP_ID)..."

mkdir -p "$DESKTOP_DIR" "$ICON_DIR" "$MIME_DIR" "$LOCALE_DIR" "$BIN_DIR" "$NAUTILUS_EXT_DIR" "$METAINFO_DIR"

# ---------------------------------------------------------------- wrapper
echo "  → $BIN_DIR/arkivo"
sed "s|__ARKIVO_ROOT__|$PROJECT_ROOT|g" \
    "$PROJECT_ROOT/arkivo-wrapper" > "$BIN_DIR/arkivo"
chmod +x "$BIN_DIR/arkivo"

# ---------------------------------------------------------------- .desktop
# O nome do arquivo DEVE ser igual ao application_id (io.github.arkivo),
# senão o GNOME/Ubuntu não associa a janela ao ícone no dock.
echo "  → $DESKTOP_DIR/$APP_ID.desktop"
sed -e "s|^Exec=.*|Exec=$BIN_DIR/arkivo %F|" \
    -e "s|^TryExec=.*|TryExec=$BIN_DIR/arkivo|" \
    "$DESKTOP_SOURCE" > "$DESKTOP_DIR/$APP_ID.desktop"

# Remove entry antiga (nome sem app id) para não duplicar no menu.
rm -f "$DESKTOP_DIR/arkivo.desktop"

# ---------------------------------------------------------------- ícone
echo "  → $ICON_DIR/$APP_ID.svg"
cp "$ICON_SOURCE" "$ICON_DIR/$APP_ID.svg"
# Nome legado, mantido para temas que referenciem "arkivo".
cp "$ICON_SOURCE" "$ICON_DIR/arkivo.svg"

if [[ -f "$ICON_PNG_SOURCE" ]]; then
    mkdir -p "$PNG_DIR"
    cp "$ICON_PNG_SOURCE" "$PNG_DIR/$APP_ID.png"
    cp "$ICON_PNG_SOURCE" "$PNG_DIR/arkivo.png"
    echo "  → $PNG_DIR/$APP_ID.png"
fi

# ---------------------------------------------------------------- MIME
cp "$DATA_DIR/arkivo.xml" "$MIME_DIR/arkivo.xml"
echo "  → $MIME_DIR/arkivo.xml"

cp "$DATA_DIR/$APP_ID.metainfo.xml" "$METAINFO_DIR/$APP_ID.metainfo.xml"
echo "  → $METAINFO_DIR/$APP_ID.metainfo.xml"

# ---------------------------------------------------------------- Nautilus
echo "  → $NAUTILUS_EXT_DIR/arkivo-nautilus.py"
cp "$DATA_DIR/arkivo-nautilus.py" "$NAUTILUS_EXT_DIR/arkivo-nautilus.py"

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
SET_DEFAULT="${1:-}"
if [[ "$SET_DEFAULT" != "--no-prompt" ]]; then
    read -r -p "Definir Arkivo como padrão para abrir .rar, .zip, .7z, .tar? [s/N] " -n 1 REPLY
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
