# Assistente Inteligente Microsoft 365 + Gemini

Este projeto está guardado no **OneDrive** (`C:\Users\nuno.oliveira\OneDrive\Apps\PYTHON\assistente`) e sincroniza automaticamente entre computadores.

---

## 1. Ficheiros Principais

- **Executável pronto a usar (sem precisar de consola):**
  - `dist\tray_assistant.exe`
  - `dist\config.json` (configuração lida pelo `.exe`)
- **Código-fonte Python:**
  - `tray_assistant.py` — Aplicação principal que fica na bandeja do relógio do Windows (Systray) e verifica novos emails/eventos a cada 5 minutos.
  - `assistente.py` — Lógica de autenticação Microsoft Graph (MSAL), janela gráfica (`tkinter`) para introduzir credenciais, análise com Gemini (`gemini-2.5-flash`) e notificações nativas (`winotify`).
  - `config.json` — Ficheiro onde ficam guardados o `client_id`, `tenant_id` e `gemini_api_key`.
  - `token_cache.bin` — Cache automática do token Microsoft 365 (criado após o primeiro login).

---

## 2. Credenciais Configuradas (Azure Entra ID)

- **Nome da App no Azure:** `GeminiWorkAssistant`
- **Client ID (`Application (client) ID`):** `9ab72bf0-3818-4288-ad97-36643216959d`
- **Tenant ID (`Directory (tenant) ID`):** `cac9d721-bc98-451f-a08a-027629656a91`
- **Redirect URI (Mobile and desktop applications):** `http://localhost:8400`
- **Permissões Microsoft Graph (tipo `Delegated`):**
  - `Mail.Read`
  - `Calendars.Read`
  - `User.Read`
  - `offline_access`
- **Gemini API Key:** Obtida em https://aistudio.google.com/app/apikey

---

## 3. Como Executar em Qualquer PC (Trabalho ou Casa)

### Opção A — Usar diretamente o Executável (Recomendado)
1. Abre a pasta `dist` e executa `tray_assistant.exe`.
2. Se faltar a Gemini API Key, abre automaticamente a caixa para a colares e guarda em `dist\config.json`.
3. Fica um ícone azul (**G**) junto ao relógio do Windows com as opções:
   - **Verificar Agora**
   - **Configurar Credenciais...**
   - **Sair**

### Opção B — Executar ou Editar o Código Python (`.py`)
1. Abre a pasta `C:\Users\nuno.oliveira\OneDrive\Apps\PYTHON\assistente` no Antigravity.
2. Se mudares de PC e o nome do utilizador do Windows for diferente de `nuno.oliveira`, recria o ambiente virtual na pasta:
   ```powershell
   cd "C:\Users\<TEU_UTILIZADOR>\OneDrive\Apps\PYTHON\assistente"
   python -m venv --clear .venv
   .\.venv\Scripts\pip.exe install -r requirements.txt
   ```
3. Para voltar a gerar o `.exe` após alterações ao código:
   ```powershell
   .\.venv\Scripts\pyinstaller.exe --noconsole --onefile tray_assistant.py
   ```


---

## 4. Segurança e configuração

- `config.json`, `consola_win_servers/config_email.json` e `token_cache.bin` **não** vão para o Git. Usa `config.example.json` e `config_email.example.json` como modelo.
- Variáveis de ambiente usadas: `INFRACONTROL_USER`, `INFRACONTROL_PASS`, `SWITCH_USER`, `SWITCH_PASS`, `GEMINI_API_KEY`.
- O serviço local (porta 8765) e a consola (porta 5050) ouvem só em `127.0.0.1` e recusam pedidos de outros sites. Para expor na rede: `RDS_BIND_HOST` / `CONSOLA_BIND_HOST` (não recomendado sem autenticação).
- Comandos aos switches limitam-se a `show ...`.

## 5. Logs

Os erros e mensagens do programa ficam em `%LOCALAPPDATA%\AssistenteCMB\logs\` (`assistente.log` e `rds_service.log`), fora do OneDrive. Rodam a 1 MB (5 ficheiros). Passwords, tokens e chaves são ocultados. Para mudar a pasta: variável `ASSISTENTE_LOG_DIR`.

Para ver em direto: `Get-Content "$env:LOCALAPPDATA\AssistenteCMB\logs\assistente.log" -Wait -Tail 30`

