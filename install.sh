#!/usr/bin/env bash
set -euo pipefail

echo "Instalando Arkivo..."

# 1. Instalar script de execução
mkdir -p ~/.local/bin
cat > ~/.local/bin/arkivo <<'SCRIPT'
#!/usr/bin/env bash
cd /home/vinicius/dev/app/arkivo
export PYTHONPATH="${PWD}/src${PYTHONPATH:+:${PYTHONPATH}}"
exec python3 -m arkivo "$@"
SCRIPT
chmod +x ~/.local/bin/arkivo

# 2. Instalar ícones (já feito, mas garante)
python3 - <<'PYEOF'
from PIL import Image
import os
img = Image.open("/home/vinicius/dev/app/arkivo/icone.png")
sizes = [16, 22, 24, 32, 48, 64, 128, 256, 512]
for size in sizes:
    resized = img.resize((size, size), Image.Resampling.LANCZOS)
    dir_path = f"/home/vinicius/.local/share/icons/hicolor/{size}x{size}/apps"
    os.makedirs(dir_path, exist_ok=True)
    resized.save(f"{dir_path}/arkivo.png")
os.makedirs("/home/vinicius/.local/share/icons/hicolor/scalable/apps", exist_ok=True)
img.save("/home/vinicius/.local/share/icons/hicolor/scalable/apps/arkivo.png")
PYEOF
gtk-update-icon-cache -f -t /home/vinicius/.local/share/icons/hicolor

# 3. Instalar .desktop
mkdir -p ~/.local/share/applications
cp /home/vinicius/dev/app/arkivo/arkivo.desktop ~/.local/share/applications/
update-desktop-database ~/.local/share/applications

# 4. Associar MIME types
for mime in application/vnd.rar application/zip application/x-7z-compressed application/x-tar application/gzip application/x-bzip2 application/x-xz; do
    xdg-mime default arkivo.desktop "$mime" 2>/dev/null || true
done

echo "Arkivo instalado! Use 'arkivo' no terminal ou procure no menu de aplicativos."
