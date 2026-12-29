@echo off
chcp 65001 >nul
title Shadow RDS Launcher - Município de Benavente
echo =========================================================================
echo   Iniciador de Sessão Shadow RDS (MSTSC) - Município de Benavente
echo =========================================================================
echo.
set /p SRV="Servidor Host FQDN [Enter para VIDRDESKTOP1.cmb1.local]: "
if "%SRV%"=="" set SRV=VIDRDESKTOP1.cmb1.local
set /p SESS="ID da Sessão [Enter para 259]: "
if "%SESS%"=="" set SESS=259
echo.
echo [OK] A abrir sessão Shadow com Controlo Total no Windows...
echo Executando: mstsc.exe /v:%SRV% /shadow:%SESS% /control /noConsentPrompt
start "" mstsc.exe /v:%SRV% /shadow:%SESS% /control /noConsentPrompt
