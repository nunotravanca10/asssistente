@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Servidor Integrado CMB - LDAPS, RDS & Windows Servers (Porta 8765)
color 0B

echo =========================================================================
echo   CAMARA MUNICIPAL DE BENAVENTE - DIVISAO DE INFORMATICA
echo   Servidor Local Integrado CMB (Porta 8765)
echo   - Gestao de Sessoes RDS Shadow & Mensagens
echo   - Gestao & Auditoria de 29 Windows Servers (WUA / WinRM)
echo   - Monitorizacao Switches L2 & Perifericos de Rede
echo   - Validacao de Autenticacao LDAPS (10.14.1.110)
echo =========================================================================
echo.

set "PY_EXE="

if exist "C:\Users\nuno.oliveira\AppData\Local\Python\pythoncore-3.15-64\python.exe" (
    set "PY_EXE=C:\Users\nuno.oliveira\AppData\Local\Python\pythoncore-3.15-64\python.exe"
    goto run
)

if exist ".venv\Scripts\python.exe" (
    set "PY_EXE=.venv\Scripts\python.exe"
    goto run
)

where python >nul 2>nul
if %errorlevel% equ 0 (
    set "PY_EXE=python"
    goto run
)

:run
if not defined PY_EXE (
    echo [ERRO] Python nao encontrado no sistema.
    pause
    exit /b 1
)

echo [OK] Python localizado: %PY_EXE%
echo [OK] A iniciar o servico integrado na porta 8765...
echo.
echo -------------------------------------------------------------------------
echo   Portal Web no Navegador: http://localhost:8765/
echo   Controlador LDAPS:       10.14.1.110:636 (white.cmb1.local)
echo   Servico Integrado:       http://127.0.0.1:8765/
echo.
echo   Mantenha esta janela aberta enquanto utiliza o portal.
echo   Pressione Ctrl+C para encerrar.
echo -------------------------------------------------------------------------
echo.

start "" http://localhost:8765/
"%PY_EXE%" rds_service.py

echo.
echo O servico foi encerrado.
pause
