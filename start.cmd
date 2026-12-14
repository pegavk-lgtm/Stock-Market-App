@echo off
setlocal
cd /d "%~dp0"
if exist ".tools\uv.exe" (
    set "UV_CACHE_DIR=%CD%\.tools\cache"
    set "UV_PYTHON_INSTALL_DIR=%CD%\.tools\python"
    set "UV_PYTHON_BIN_DIR=%CD%\.tools"
    set "UV_EXE=%CD%\.tools\uv.exe"
) else (
    set "UV_EXE=uv"
)
"%UV_EXE%" run --locked streamlit run app.py --server.headless=false --browser.serverAddress=127.0.0.1
if errorlevel 1 pause
