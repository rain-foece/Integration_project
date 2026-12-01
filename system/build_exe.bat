@echo off
setlocal
cd /d "%~dp0.."

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found. Install Python 3.12+ and retry.
    exit /b 1
)

python -c "import PyInstaller" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] PyInstaller is missing. Run:
    echo   python -m pip install -r system\requirements.txt -r system\requirements-dev.txt
    exit /b 1
)

echo Cleaning the previous PyInstaller build...
if exist build rmdir /s /q build
if exist dist\ForensicsPlatform.exe del /q dist\ForensicsPlatform.exe

python -m PyInstaller --noconfirm --clean --distpath dist --workpath build system\ForensicsPlatform.spec
if errorlevel 1 (
    echo [ERROR] Build failed. Review the PyInstaller output above.
    exit /b 1
)

if not exist dist\ForensicsPlatform.exe (
    echo [ERROR] Build finished without producing dist\ForensicsPlatform.exe.
    exit /b 1
)

python -c "from pathlib import Path; p=Path('dist/ForensicsPlatform.exe'); print(f'[OK] {p.resolve()} ({p.stat().st_size / 1024 / 1024:.1f} MiB)')"
endlocal
