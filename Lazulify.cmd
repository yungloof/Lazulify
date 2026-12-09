@echo off
rem Abre o Lazulify sem deixar um terminal aberto.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Ambiente nao encontrado. Veja "Instalar" no README.md.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m lazulify %*
