@echo off
chcp 65001 >nul
title Consola Orquestracao Windows Servers V3 (Benavente)
cd /d "%~dp0"

echo =========================================================================
echo   CAMARA MUNICIPAL DE BENAVENTE - CONSOLA WINDOWS SERVERS V3
echo   Orquestrador WinRM & Agendador M365 (Porta 5050)
echo =========================================================================
echo.

set "PY_EXE="
if exist "..\.venv\Scripts\python.exe" set "PY_EXE=..\.venv\Scripts\python.exe"
if not defined PY_EXE if exist "C:\Users\nuno.oliveira\AppData\Local\Python\pythoncore-3.15-64\python.exe" set "PY_EXE=C:\Users\nuno.oliveira\AppData\Local\Python\pythoncore-3.15-64\python.exe"
if not defined PY_EXE set "PY_EXE=python"

echo [OK] Python: %PY_EXE%
echo [OK] A verificar dependencias (Flask)...
"%PY_EXE%" -m pip install flask --quiet

echo.
echo =========================================================================
echo   Servico Ativo em: http://localhost:5050
echo   Integrado com o Portal Principal: resumo_semanal.html (Separador 8)
echo =========================================================================
echo.
"%PY_EXE%" app.py
pause
