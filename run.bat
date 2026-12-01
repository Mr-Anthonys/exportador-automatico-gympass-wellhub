@echo off
REM Inicia o serviço do expediente usando o ambiente virtual do projeto.
cd /d "%~dp0"
".venv\Scripts\pythonw.exe" main.py %*
