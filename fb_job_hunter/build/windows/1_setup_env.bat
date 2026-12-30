@echo off
chcp 65001 >nul
cd /d "%~dp0..\.."

echo ==================================================
echo   BUOC 1: KIEM TRA & TAO MOI TRUONG (WINDOWS)
echo ==================================================

where python >nul 2>&1
if errorlevel 1 (
    echo [LOI] Khong tim thay Python trong PATH. Hay cai Python 3.10+ truoc.
    pause
    exit /b 1
)

if exist ".venv\Scripts\python.exe" (
    echo [OK] Da co san .venv, bo qua buoc tao moi truong ao.
) else (
    if exist ".venv" (
        echo [INFO] Phat hien .venv tu he dieu hanh khac, dang tao lai .venv cho Windows...
        rmdir /s /q ".venv"
    ) else (
        echo [INFO] Dang tao moi truong ao .venv...
    )
    python -m venv .venv
    if errorlevel 1 (
        echo [LOI] Tao .venv that bai.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" -c "import playwright, customtkinter, PyInstaller, PIL" >nul 2>&1
if %errorlevel%==0 (
    echo [OK] Cac thu vien (playwright, customtkinter, pyinstaller, pillow) da duoc cai san. Bo qua pip install.
) else (
    echo [INFO] Dang cai dat thu vien con thieu...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller pillow
    if errorlevel 1 (
        echo [LOI] Cai dat thu vien that bai.
        pause
        exit /b 1
    )
)

dir /b "%LOCALAPPDATA%\ms-playwright\chromium-*" >nul 2>&1
if %errorlevel%==0 (
    echo [OK] Playwright Chromium da co san tren may. Bo qua tai trinh duyet.
) else (
    echo [INFO] Dang tai Playwright Chromium (du phong neu may khong co Chrome/Edge)...
    ".venv\Scripts\python.exe" -m playwright install chromium
)

echo.
echo [HOAN TAT] Moi truong Windows da san sang! Chay tiep 2_build_exe.bat de dong goi.
pause
