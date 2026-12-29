@echo off
chcp 65001 >nul
title Auditoria Windows Servers & M365 - CMB
color 0A
cd /d "%~dp0"

echo =========================================================================
echo   CAMARA MUNICIPAL DE BENAVENTE - DIVISAO DE INFORMATICA
echo   Auditoria Direta de Servidores Windows (WUA / WinRM)
echo   Envio de Relatorio Automatico por Email (Microsoft 365)
echo =========================================================================
echo.

set "PY_EXE="
if exist ".venv\Scripts\python.exe" set "PY_EXE=.venv\Scripts\python.exe"
if not defined PY_EXE if exist "C:\Users\nuno.oliveira\AppData\Local\Python\pythoncore-3.15-64\python.exe" set "PY_EXE=C:\Users\nuno.oliveira\AppData\Local\Python\pythoncore-3.15-64\python.exe"
if not defined PY_EXE set "PY_EXE=python"

echo [OK] A iniciar auditoria com: %PY_EXE%
echo.

"%PY_EXE%" executar_auditoria_windows.py %*

echo.
pause
