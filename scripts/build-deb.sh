#!/usr/bin/env bash
# Gera um pacote .deb instalável a partir do código-fonte.
#
# Uso:
#   ./scripts/build-deb.sh
#
# Saída: dist/arkivo_<versão>_all.deb
# Requer: dpkg-deb, msgfmt (gettext). Não requer root.

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
cd "$PROJECT_ROOT"

VERSION="$(python3 - <<'PY'
import tomllib
from pathlib import Path
print(tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"])
PY
)"
ARCH="all"
PKG_NAME="arkivo"
OUT_DIR="$PROJECT_ROOT/dist"
PKG_DIR="$(mktemp -d)"

cleanup() {
    rm -rf "$PKG_DIR"
}
trap cleanup EXIT

echo "Construindo ${PKG_NAME} ${VERSION} (${ARCH})..."

# ------------------------------------------------------------------ arquivos
install -d "$PKG_DIR/DEBIAN"
install -d "$PKG_DIR/usr/bin"
install -d "$PKG_DIR/usr/lib/arkivo"
install -d "$PKG_DIR/usr/share/applications"
install -d "$PKG_DIR/usr/share/icons/hicolor/scalable/apps"
install -d "$PKG_DIR/usr/share/icons/hicolor/512x512/apps"
install -d "$PKG_DIR/usr/share/mime/packages"
install -d "$PKG_DIR/usr/share/metainfo"
install -d "$PKG_DIR/usr/share/nautilus-python/extensions"
install -d "$PKG_DIR/usr/share/doc/arkivo"

# Código-fonte preservando o layout esperado por app.py (raiz/splash.jpeg).
cp -r src data "$PKG_DIR/usr/lib/arkivo/"
cp splash.jpeg "$PKG_DIR/usr/lib/arkivo/"
find "$PKG_DIR/usr/lib/arkivo" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$PKG_DIR/usr/lib/arkivo" -type f -name "*.pyc" -delete
# Não empacotar backups locais de edição (*.bak, *.orig).
find "$PKG_DIR/usr/lib/arkivo" -type f \( -name "*.bak" -o -name "*.orig" -o -name "*.bak2" \) -delete

# Wrapper com o root correto para instalação em /usr.
sed "s|__ARKIVO_ROOT__|/usr/lib/arkivo|g" arkivo-wrapper \
    > "$PKG_DIR/usr/bin/arkivo"
chmod 0755 "$PKG_DIR/usr/bin/arkivo"

install -m 0644 data/io.github.arkivo.desktop \
    "$PKG_DIR/usr/share/applications/io.github.arkivo.desktop"
install -m 0644 data/io.github.arkivo.svg \
    "$PKG_DIR/usr/share/icons/hicolor/scalable/apps/io.github.arkivo.svg"
install -m 0644 data/io.github.arkivo.png \
    "$PKG_DIR/usr/share/icons/hicolor/512x512/apps/io.github.arkivo.png"
install -m 0644 data/arkivo.xml \
    "$PKG_DIR/usr/share/mime/packages/arkivo.xml"
install -m 0644 data/io.github.arkivo.metainfo.xml \
    "$PKG_DIR/usr/share/metainfo/io.github.arkivo.metainfo.xml"
install -m 0644 data/arkivo-nautilus.py \
    "$PKG_DIR/usr/share/nautilus-python/extensions/arkivo-nautilus.py"
install -m 0644 LICENSE "$PKG_DIR/usr/share/doc/arkivo/copyright"
install -m 0644 docs/MANUAL.md "$PKG_DIR/usr/share/doc/arkivo/MANUAL.md"

# Traduções compiladas
for po in po/*.po; do
    lang="$(basename "$po" .po)"
    install -d "$PKG_DIR/usr/share/locale/$lang/LC_MESSAGES"
    msgfmt -o "$PKG_DIR/usr/share/locale/$lang/LC_MESSAGES/arkivo.mo" "$po"
done

# ------------------------------------------------------------------ control
INSTALLED_SIZE="$(du -sk "$PKG_DIR" | cut -f1)"
cat > "$PKG_DIR/DEBIAN/control" <<EOF
Package: $PKG_NAME
Version: $VERSION
Section: utils
Priority: optional
Architecture: $ARCH
Installed-Size: $INSTALLED_SIZE
Maintainer: WerneckLab <contato@werneck.dev.br>
Depends: python3 (>= 3.11), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1, gir1.2-notify-0.7
Recommends: p7zip-full, unrar-free | unrar, python3-nautilus
Suggests: rar
Homepage: https://lab.werneck.dev.br/
Description: frontend gráfico para arquivos RAR, ZIP, 7z e tar
 O Arkivo é uma interface GTK4/libadwaita inspirada no WinRAR para
 listar, extrair, criar e testar arquivos compactados. O motor usa os
 binários rar, unrar e 7z; o Arkivo não redistribui o rar (trialware).
EOF

cat > "$PKG_DIR/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
fi
if command -v update-mime-database >/dev/null 2>&1; then
    update-mime-database /usr/share/mime || true
fi

exit 0
EOF

cat > "$PKG_DIR/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
fi
if command -v update-mime-database >/dev/null 2>&1; then
    update-mime-database /usr/share/mime || true
fi

exit 0
EOF

chmod 0755 "$PKG_DIR/DEBIAN/postinst" "$PKG_DIR/DEBIAN/postrm"

# ------------------------------------------------------------------ pacote
mkdir -p "$OUT_DIR"
DEB_PATH="$OUT_DIR/${PKG_NAME}_${VERSION}_${ARCH}.deb"
dpkg-deb --root-owner-group --build "$PKG_DIR" "$DEB_PATH" >/dev/null

echo "Pacote criado: $DEB_PATH"
echo "Instale com: sudo apt install $DEB_PATH"
