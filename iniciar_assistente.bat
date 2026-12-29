@echo off
cd /d "%~dp0"
rem Arranca o assistente (icone na bandeja) sem janela de consola.
if not exist ".venv\Scripts\pythonw.exe" (
  echo Falta o ambiente Python. Corre: python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
  pause ^& exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" tray_assistant.py
