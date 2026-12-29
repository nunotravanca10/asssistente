@echo off
cd /d "%~dp0"
echo A atualizar a partir do GitHub...
git pull origin main
start "" "%~dp0resumo_semanal.html"
