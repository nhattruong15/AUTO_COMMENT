@echo off
chcp 65001 >nul
cd /d "%~dp0..\.."

echo ==================================================
echo   BUOC 2: DONG GOI FILE CHAY WINDOWS (.EXE)
echo ==================================================

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Chua co .venv. Vui long chay 1_setup_env.bat truoc!
    pause
    exit /b 1
)

if not exist "ui\icon\icon.png" (
    echo [LOI] Khong tim thay icon tai ui\icon\icon.png
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -c "import playwright, customtkinter" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Chua co playwright/customtkinter trong .venv, dang cai tu requirements.txt...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

".venv\Scripts\python.exe" -c "import PIL" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Chua co Pillow, dang cai dat nhanh...
    ".venv\Scripts\python.exe" -m pip install pillow
)

".venv\Scripts\python.exe" -c "import PyInstaller" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Chua co PyInstaller, dang cai dat nhanh...
    ".venv\Scripts\python.exe" -m pip install pyinstaller
)

echo [INFO] Dang chuyen ui\icon\icon.png sang icon.ico cho file .exe...
".venv\Scripts\python.exe" -c "from PIL import Image; img = Image.open('ui/icon/icon.png').convert('RGBA'); img.save('ui/icon/icon.ico', format='ICO', sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])"
if errorlevel 1 (
    echo [LOI] Khong tao duoc icon.ico tu ui\icon\icon.png
    pause
    exit /b 1
)

if not exist "build\windows\tmp" mkdir "build\windows\tmp"

echo [INFO] Dang dong goi FB_Job_Hunter bang PyInstaller...
".venv\Scripts\python.exe" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onedir ^
    --windowed ^
    --name "FB_Job_Hunter" ^
    --icon "%CD%\ui\icon\icon.ico" ^
    --add-data "%CD%\ui\icon;ui\icon" ^
    --collect-all customtkinter ^
    --collect-all playwright ^
    --distpath "%CD%\dist\windows" ^
    --workpath "%CD%\build\windows\tmp" ^
    --specpath "%CD%\build\windows\tmp" ^
    "%CD%\main.py"

if errorlevel 1 (
    echo [LOI] Dong goi that bai. Kiem tra lai thong bao loi o tren.
    pause
    exit /b 1
)

echo.
echo ==================================================
echo [THANH CONG] Thu muc app nam tai:
echo   dist\windows\FB_Job_Hunter\FB_Job_Hunter.exe
echo.
echo Ban chi can nen thu muc dist\windows\FB_Job_Hunter thanh .zip
echo va copy sang may Windows khac de chay (khong can cai Python).
echo ==================================================
pause
