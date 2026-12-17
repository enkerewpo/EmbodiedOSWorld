@echo off
rem The quick start for Windows. `quickstart` beside this file serves macOS and Linux.
cd /d "%~dp0"
where /q uv
if errorlevel 1 (
    echo Install uv, then retry in a new window:
    echo powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    exit /b 2
)
uv run --locked eosworld quickstart %*
