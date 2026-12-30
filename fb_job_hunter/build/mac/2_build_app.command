#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."

echo "=================================================="
echo "  BUOC 2: DONG GOI APP DESKTOP macOS (.app)"
echo "=================================================="

if [ ! -x ".venv/bin/python" ]; then
  echo "[LOI] Chua co .venv. Vui long chay 1_setup_env.command truoc!"
  read -r -p "Nhan Enter de dong..."
  exit 1
fi

if [ ! -f "ui/icon/icon.png" ]; then
  echo "[LOI] Khong tim thay icon tai ui/icon/icon.png"
  read -r -p "Nhan Enter de dong..."
  exit 1
fi

if ! .venv/bin/python -c "import playwright, customtkinter" >/dev/null 2>&1; then
  echo "[INFO] Chua co playwright/customtkinter trong .venv, dang cai tu requirements.txt..."
  .venv/bin/python -m pip install -r requirements.txt
fi

if ! .venv/bin/python -c "import PyInstaller" >/dev/null 2>&1; then
  echo "[INFO] Chua co PyInstaller, dang cai dat nhanh..."
  .venv/bin/python -m pip install pyinstaller
fi

ROOT_DIR="$(pwd)"
mkdir -p "$ROOT_DIR/build/mac/tmp"
ICONSET_DIR="$ROOT_DIR/build/mac/tmp/icon.iconset"
ICON_ICNS="$ROOT_DIR/build/mac/tmp/icon.icns"
rm -rf "$ICONSET_DIR"
mkdir -p "$ICONSET_DIR"

if command -v sips >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1; then
  echo "[INFO] Dang tao icon.icns tu ui/icon/icon.png..."
  for size in 16 32 128 256 512; do
    sips -s format png -z "$size" "$size" "$ROOT_DIR/ui/icon/icon.png" --out "$ICONSET_DIR/icon_${size}x${size}.png" >/dev/null
    double=$((size * 2))
    sips -s format png -z "$double" "$double" "$ROOT_DIR/ui/icon/icon.png" --out "$ICONSET_DIR/icon_${size}x${size}@2x.png" >/dev/null
  done
  iconutil -c icns "$ICONSET_DIR" -o "$ICON_ICNS"
else
  echo "[INFO] Dang tao icon.icns bang Pillow..."
  .venv/bin/python -c "from PIL import Image; Image.open('ui/icon/icon.png').convert('RGBA').save('$ICON_ICNS', format='ICNS')"
fi

echo "[INFO] Dang dong goi FB_Job_Hunter.app bang PyInstaller..."
.venv/bin/python -m PyInstaller \
  --noconfirm \
  --clean \
  --onedir \
  --windowed \
  --name "FB_Job_Hunter" \
  --icon "$ICON_ICNS" \
  --add-data "$ROOT_DIR/ui/icon:ui/icon" \
  --collect-all customtkinter \
  --collect-all playwright \
  --distpath "$ROOT_DIR/dist/mac" \
  --workpath "$ROOT_DIR/build/mac/tmp" \
  --specpath "$ROOT_DIR/build/mac/tmp" \
  "$ROOT_DIR/main.py"

echo ""
echo "=================================================="
echo "[THANH CONG] App macOS nam tai:"
echo "  dist/mac/FB_Job_Hunter.app"
echo ""
echo "De chay tren may Mac khac:"
echo "  Copy FB_Job_Hunter.app sang may Mac do."
echo "  Neu macOS bao app chua ky (Gatekeeper), chay lenh:"
echo "  xattr -cr /duong/dan/FB_Job_Hunter.app"
echo "=================================================="
read -r -p "Nhan Enter de dong..."
