#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."

echo "=================================================="
echo "  BUOC 1: KIEM TRA & TAO MOI TRUONG (macOS)"
echo "=================================================="

if ! command -v python3 >/dev/null 2>&1; then
  echo "[LOI] Khong tim thay python3. Hay cai Python 3.10+ (brew install python python-tk) truoc."
  read -r -p "Nhan Enter de dong..."
  exit 1
fi

if ! python3 -c "import tkinter" >/dev/null 2>&1; then
  echo "[LOI] python3 thieu tkinter. Hay chay: brew install python-tk"
  read -r -p "Nhan Enter de dong..."
  exit 1
fi

if [ -x ".venv/bin/python" ]; then
  echo "[OK] Da co san .venv, bo qua buoc tao moi truong ao."
else
  if [ -d ".venv" ]; then
    echo "[INFO] Phat hien .venv tu he dieu hanh khac, dang tao lai .venv cho macOS..."
    rm -rf .venv
  else
    echo "[INFO] Dang tao moi truong ao .venv..."
  fi
  python3 -m venv .venv
fi

if .venv/bin/python -c "import playwright, customtkinter, PyInstaller, PIL" >/dev/null 2>&1; then
  echo "[OK] Cac thu vien (playwright, customtkinter, pyinstaller, pillow) da duoc cai san. Bo qua pip install."
else
  echo "[INFO] Dang cai dat thu vien con thieu..."
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt pyinstaller pillow
fi

if ls "$HOME/Library/Caches/ms-playwright"/chromium-* >/dev/null 2>&1; then
  echo "[OK] Playwright Chromium da co san tren may. Bo qua tai trinh duyet."
else
  echo "[INFO] Dang tai Playwright Chromium..."
  .venv/bin/python -m playwright install chromium
fi

echo ""
echo "[HOAN TAT] Moi truong macOS da san sang! Chay tiep 2_build_app.command de dong goi."
read -r -p "Nhan Enter de dong..."
