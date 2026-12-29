"""
Módulo Embutido de Gestão & Auditoria de Windows Servers (Semaphore UI CMB)
Integrado nativamente no rds_service.py e no assistente.py
"""

import os
import sys
import json
import time
import sqlite3
import smtplib
import subprocess
import logging
import threading
from email.mime.text import MIMEText
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WIN_DATA_DIR = os.path.join(BASE_DIR, "consola_win_servers")
os.makedirs(WIN_DATA_DIR, exist_ok=True)

DB_PATH = os.path.join(WIN_DATA_DIR, "semaphore_win.db")
CONFIG_PATH = os.path.join(WIN_DATA_DIR, "config_email.json")
STATE_PATH = os.path.join(WIN_DATA_DIR, "estado_windows_updates.json")

DEFAULT_CONFIG = {
    "smtp_server": "smtp.office365.com",
    "smtp_port": 587,
    "email_from": "noreply@cm-benavente.pt",
    "smtp_user": "noreply@cm-benavente.pt",
    "smtp_pass": "COLOCA_AQUI_A_PASSWORD_DO_NOREPLY",
    "email_to": "nuno.oliveira@cm-benavente.pt",
    "auto_schedule_hour": "08:00",
    "auto_schedule_enabled": True
}

SERVERS_DEFAULT = [
    {"hostname": "cmb4", "ip": "10.14.1.4", "os": "Windows Server 2025 Datacenter", "winrm": "OK"},
    {"hostname": "cmb5", "ip": "10.14.1.5", "os": "Windows Server 2025 Datacenter", "winrm": "OK"},
    {"hostname": "CMB6", "ip": "10.14.1.6", "os": "Windows Server 2019 Datacenter", "winrm": "OK"},
    {"hostname": "CMB7", "ip": "10.14.1.7", "os": "Windows Server 2022 Datacenter", "winrm": "OK"},
    {"hostname": "cmb8", "ip": "10.14.1.8", "os": "Windows Server 2016 Standard", "winrm": "OK"},
    {"hostname": "cmb9", "ip": "10.14.1.9", "os": "Windows Server 2019 Datacenter", "winrm": "OK"},
    {"hostname": "PEARL", "ip": "10.14.1.11", "os": "Windows Server 2025 Datacenter", "winrm": "OK"},
    {"hostname": "CMB12", "ip": "10.14.1.12", "os": "Windows Server 2016 Standard", "winrm": "OK"},
    {"hostname": "CMB15", "ip": "10.14.1.15", "os": "Windows Server 2025 Datacenter", "winrm": "OK"},
    {"hostname": "cmb17", "ip": "10.14.1.17", "os": "Windows Server 2019 Datacenter", "winrm": "OK"},
    {"hostname": "cmb18", "ip": "10.14.1.18", "os": "Windows Server 2012 R2 Standard", "winrm": "OK"},
    {"hostname": "cmb20", "ip": "10.14.1.20", "os": "Windows Server 2012 R2 Standard", "winrm": "OK"},
    {"hostname": "CMB21", "ip": "10.14.1.21", "os": "Windows Server 2022 Datacenter", "winrm": "OK"},
    {"hostname": "cmb23", "ip": "10.14.1.23", "os": "Windows Server 2022 Datacenter", "winrm": "OK"},
    {"hostname": "cmb24", "ip": "10.14.1.24", "os": "Windows Server 2012 R2 Standard", "winrm": "OK"},
    {"hostname": "CMB27", "ip": "10.14.1.27", "os": "Windows Server 2022 Standard", "winrm": "OK"},
    {"hostname": "CMB30", "ip": "10.14.1.30", "os": "Windows Server 2025 Datacenter", "winrm": "OK"},
    {"hostname": "CMB33", "ip": "10.14.1.33", "os": "Windows Server 2025 Datacenter", "winrm": "OK"},
    {"hostname": "CMB34", "ip": "10.14.1.34", "os": "Windows Server 2019 Datacenter", "winrm": "OK"},
    {"hostname": "CMB40", "ip": "10.14.1.40", "os": "Windows Server 2022 Datacenter", "winrm": "OK"},
    {"hostname": "CMB44", "ip": "10.14.1.44", "os": "Windows Server 2025 Datacenter", "winrm": "OK"},
    {"hostname": "CMB46", "ip": "10.14.1.46", "os": "Windows Server 2019 Datacenter", "winrm": "OK"},
    {"hostname": "CMB48", "ip": "10.14.1.48", "os": "Windows Server 2019 Datacenter", "winrm": "OK"},
    {"hostname": "AIRC-IIS2", "ip": "10.14.1.56", "os": "Windows Server 2019 Datacenter", "winrm": "OK"},
    {"hostname": "AIRC-1B", "ip": "10.14.1.57", "os": "Windows Server 2022 Datacenter", "winrm": "OK"},
    {"hostname": "AIRC-2B", "ip": "10.14.1.58", "os": "Windows Server 2016 Datacenter", "winrm": "OK"},
    {"hostname": "CMB59", "ip": "10.14.1.59", "os": "Windows Server 2025 Datacenter", "winrm": "OK"},
    {"hostname": "PURPLE", "ip": "10.14.1.92", "os": "Windows Server 2025 Standard", "winrm": "OK"},
    {"hostname": "WHITE", "ip": "10.14.1.110", "os": "Windows Server 2025 Datacenter", "winrm": "OK"},
]

def load_config():
    if not os.path.exists(CONFIG_PATH):
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG.copy()
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        for k, v in DEFAULT_CONFIG.items():
            cfg.setdefault(k, v)
        return cfg
    except Exception:
        return DEFAULT_CONFIG.copy()

def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        print("[WinServers] Erro ao gravar config_email.json:", e)
        return False

def send_m365_email(subject, body, to_email=None):
    cfg = load_config()
    target_to = (to_email or "").strip() or cfg.get("email_to") or "nuno.oliveira@cm-benavente.pt"
    if not cfg.get("smtp_pass") or cfg["smtp_pass"] == "COLOCA_AQUI_A_PASSWORD_DO_NOREPLY":
        return False, "Password SMTP não configurada em config_email.json"
    try:
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = cfg["email_from"]
        msg["To"] = target_to

        with smtplib.SMTP(cfg["smtp_server"], int(cfg["smtp_port"]), timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(cfg["smtp_user"], cfg["smtp_pass"])
            server.sendmail(cfg["email_from"], [target_to], msg.as_string())
        return True, f"Email enviado com sucesso para {target_to}"
    except Exception as e:
        return False, f"Erro ao enviar email M365: {str(e)}"

def send_test_email():
    return send_m365_email(
        "[Teste Consola Windows] Ligação SMTP Microsoft 365 OK",
        f"Teste de envio do serviço embutido CMB realizado em {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}."
    )

def init_db():
    load_config()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        template_name TEXT,
        target TEXT,
        status TEXT,
        user_name TEXT,
        start_time TEXT,
        duration TEXT,
        output TEXT,
        updates_summary TEXT DEFAULT '[]'
    )""")
    try:
        c.execute("ALTER TABLE tasks ADD COLUMN updates_summary TEXT DEFAULT '[]'")
    except sqlite3.OperationalError:
        pass
    try:
        c.execute("ALTER TABLE tasks ADD COLUMN pid INTEGER")
    except sqlite3.OperationalError:
        pass

    c.execute("""CREATE TABLE IF NOT EXISTS servers (
        hostname TEXT PRIMARY KEY,
        ip TEXT,
        os TEXT,
        winrm TEXT,
        pending_updates INTEGER DEFAULT 0,
        pending_list TEXT DEFAULT '[]'
    )""")
    try:
        c.execute("ALTER TABLE servers ADD COLUMN pending_list TEXT DEFAULT '[]'")
    except sqlite3.OperationalError:
        pass

    c.execute("SELECT COUNT(*) FROM servers")
    if c.fetchone()[0] == 0:
        for s in SERVERS_DEFAULT:
            c.execute("INSERT INTO servers (hostname, ip, os, winrm) VALUES (?, ?, ?, ?)",
                      (s["hostname"], s["ip"], s["os"], s["winrm"]))
    conn.commit()
    conn.close()
    close_orphan_tasks()


def _pid_alive(pid):
    """True se o processo existe (Windows: OpenProcess, nunca os.kill, que mataria o processo)."""
    if not pid:
        return False
    if pid == os.getpid():
        return True
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        code = ctypes.c_ulong()
        return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
    finally:
        k32.CloseHandle(h)


def close_orphan_tasks():
    """Tarefas 'Running' cujo processo já não existe (serviço reiniciado) ficavam presas para sempre.
    Marca-as como Failed. Sem pid registado (linhas antigas): só se tiverem mais de 70 min (limite da instalação: 65 min)."""
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute("SELECT id, pid, start_time FROM tasks WHERE status='Running'").fetchall()
        now = datetime.now()
        for tid, pid, start in rows:
            if pid:
                orphan = not _pid_alive(pid)
            else:
                try:
                    orphan = (now - datetime.strptime(start, "%Y-%m-%d %H:%M")).total_seconds() > 70 * 60
                except Exception:
                    orphan = True
            if orphan:
                conn.execute(
                    "UPDATE tasks SET status='Failed', duration='interrompida', "
                    "output=COALESCE(output,'') || char(10) || '[INTERROMPIDA] O serviço foi reiniciado ou terminou antes de a tarefa acabar. Voltar a executar.' "
                    "WHERE id=?", (tid,))
        conn.commit()
        conn.close()
    except Exception:
        log_orphan = logging.getLogger("assistente")
        log_orphan.exception("close_orphan_tasks falhou")

def get_servers():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM servers ORDER BY hostname").fetchall()
    conn.close()
    res = []
    for r in rows:
        d = dict(r)
        try:
            d["pending_list"] = json.loads(d.get("pending_list") or "[]")
        except Exception:
            d["pending_list"] = []
        res.append(d)
    return res

def get_tasks(limit=50):
    init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    res = []
    for r in rows:
        d = dict(r)
        try:
            d["updates_summary"] = json.loads(d.get("updates_summary") or "[]")
        except Exception:
            d["updates_summary"] = []
        res.append(d)
    return res

def create_and_run_task(template_name, target="ALL", user_name="Nuno Oliveira", send_email=True, recipient_email=None):
    init_db()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO tasks (template_name, target, status, user_name, start_time, duration, output, updates_summary, pid) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
              (template_name, target, "Running", user_name, now_str, "running...", "A iniciar execução PowerShell...", "[]", os.getpid()))
    task_id = c.lastrowid
    conn.commit()
    conn.close()

    try:
        import executar_auditoria_windows
        executar_auditoria_windows.export_tasks_live_js()
    except Exception:
        pass

    def _safe_run():
        try:
            run_ps_task(task_id, template_name, target, send_email, False, recipient_email)
        except Exception as e:
            logging.getLogger("assistente").exception("tarefa %s falhou", task_id)
            try:
                cn = sqlite3.connect(DB_PATH)
                cn.execute("UPDATE tasks SET status='Failed', duration='erro', output=COALESCE(output,'') || char(10) || ? WHERE id=?",
                           (f"[ERRO] {type(e).__name__}: {e}", task_id))
                cn.commit()
                cn.close()
            except Exception:
                pass

    t = threading.Thread(target=_safe_run, daemon=True)
    t.start()
    return task_id

def run_ps_task(task_id, template_name, target, send_email=True, force_email=False, recipient_email=None):
    start_dt = datetime.now()
    data_hoje = start_dt.strftime("%Y-%m-%d")
    data_hora = start_dt.strftime("%Y-%m-%d %H:%M:%S")
    cfg = load_config()
    target_email = (recipient_email or "").strip() or cfg.get("email_to") or "nuno.oliveira@cm-benavente.pt"

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT hostname, ip FROM servers ORDER BY hostname")
    all_hosts = c.fetchall()
    conn.close()

    hosts = all_hosts if target == "ALL" else [r for r in all_hosts if r[0] == target]
    logs = []
    report_lines = []
    updates_summary = []
    has_error = False

    is_install = ("Instalar" in template_name or "Install" in template_name)
    allow_reboot = ("Com Reinício" in template_name or "Com Reincio" in template_name or "AutoReboot" in template_name or "--reboot" in template_name)
    is_audit = ("Auditar" in template_name or "Auditoria" in template_name or "Updates" in template_name) and not is_install
    is_hotfix = ("HotFix" in template_name or "Instaladas" in template_name) and not is_install
    is_ping = (not is_audit and not is_hotfix and not is_install)

    estado_anterior = {}
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                estado_anterior = json.load(f)
        except Exception:
            estado_anterior = {}
    novo_estado = {}

    for h, ip in hosts:
        logs.append(f"=== [{datetime.now().strftime('%H:%M:%S')}] A contactar {h} ({ip}) via WinRM ===")

        if is_install:
            reboot_param_str = "$true" if allow_reboot else "$false"
            ps_cmd = f"""
            try {{
                $res = Invoke-Command -ComputerName '{h}' -ErrorAction Stop -ScriptBlock {{
                    param([bool]$rbParam)
                    $ErrorActionPreference = "SilentlyContinue"
                    $taskScript = @'
param([string]$rebootParam = "false")
$ErrorActionPreference = "SilentlyContinue"
$logPath = "C:\\Windows\\Temp\\cmb_update_result.json"

try {{
    $cbsReboot = Test-Path "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending"
    $wuReboot = Test-Path "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired"
    if ($cbsReboot -or $wuReboot) {{
        if ($rebootParam -eq "true" -or $rebootParam -eq "1" -or $rebootParam -eq "$true") {{
            Start-Process "shutdown.exe" -ArgumentList '/r /t 30 /c "Reinicio automatico agendado pelo CMB Assistente apos instalacao de atualizacoes."'
            $resObj = [PSCustomObject]@{{
                Status = "SUCCESS"
                ResultCode = 2
                InstalledCount = 0
                RebootRequired = $true
                Rebooted = $true
                Details = "Servidor a reiniciar para finalizar a aplicacao de atualizacoes previamente instaladas (RebootPending ativo)."
                InstalledUpdates = @()
            }}
            $resObj | ConvertTo-Json | Set-Content -Path $logPath -Encoding UTF8
            exit 0
        }} else {{
            $resObj = [PSCustomObject]@{{
                Status = "REBOOT_REQUIRED"
                ResultCode = 2
                InstalledCount = 0
                RebootRequired = $true
                Rebooted = $false
                Details = "O servidor ja possui atualizacoes criticas instaladas e esta a aguardar reinicio obrigatorio (RebootPending=True). E necessario reiniciar o servidor para que o Windows finalize a instalacao e liberte o Windows Update."
                InstalledUpdates = @()
            }}
            $resObj | ConvertTo-Json | Set-Content -Path $logPath -Encoding UTF8
            exit 0
        }}
    }}

    $Session = New-Object -ComObject Microsoft.Update.Session
    $Searcher = $Session.CreateUpdateSearcher()
    $Criteria = "IsInstalled=0 and Type='Software' and IsHidden=0"
    $SearchResult = $Searcher.Search($Criteria)

    if ($SearchResult.Updates.Count -eq 0) {{
        $resObj = [PSCustomObject]@{{
            Status = "SUCCESS"
            InstalledCount = 0
            RebootRequired = $false
            Rebooted = $false
            Details = "Nenhuma atualização pendente encontrada para instalar."
            InstalledUpdates = @()
        }}
        $resObj | ConvertTo-Json | Set-Content -Path $logPath -Encoding UTF8
        exit 0
    }}

    $UpdatesToDownload = New-Object -ComObject Microsoft.Update.UpdateColl
    foreach ($upd in $SearchResult.Updates) {{
        if (-not $upd.EulaAccepted) {{
            try {{ $upd.AcceptEula() }} catch {{}}
        }}
        $UpdatesToDownload.Add($upd) | Out-Null
    }}
    $Downloader = $Session.CreateUpdateDownloader()
    $Downloader.Updates = $UpdatesToDownload
    $Downloader.Download()

    $UpdatesToInstall = New-Object -ComObject Microsoft.Update.UpdateColl
    $installedTitles = @()
    foreach ($upd in $SearchResult.Updates) {{
        if ($upd.IsDownloaded) {{
            if (-not $upd.EulaAccepted) {{
                try {{ $upd.AcceptEula() }} catch {{}}
            }}
            $UpdatesToInstall.Add($upd) | Out-Null
            $kb = if ($upd.KBArticleIDs -and $upd.KBArticleIDs.Count -gt 0) {{ "KB" + ($upd.KBArticleIDs -join ", KB") }} else {{ "" }}
            $t = if ($kb -and -not ($upd.Title -match "KB\\d+")) {{ "$($upd.Title) ($kb)" }} else {{ "$($upd.Title)" }}
            $installedTitles += $t
        }}
    }}

    if ($UpdatesToInstall.Count -eq 0) {{
        $resObj = [PSCustomObject]@{{
            Status = "SUCCESS"
            InstalledCount = 0
            RebootRequired = $false
            Rebooted = $false
            Details = "Download não concluído ou pacotes não elegíveis."
            InstalledUpdates = @()
        }}
        $resObj | ConvertTo-Json | Set-Content -Path $logPath -Encoding UTF8
        exit 0
    }}

    $Installer = $Session.CreateUpdateInstaller()
    $Installer.Updates = $UpdatesToInstall
    $InstallResult = $Installer.Install()

    $rebootReq = [bool]$InstallResult.RebootRequired
    $rebooted = $false

    if (($rebootParam -eq "true" -or $rebootParam -eq "1" -or $rebootParam -eq "$true") -and $rebootReq) {{
        $rebooted = $true
        Start-Process "shutdown.exe" -ArgumentList '/r /t 30 /c "Reinicio automatico agendado pelo CMB Assistente apos instalacao de atualizacoes."'
    }}

    $resObj = [PSCustomObject]@{{
        Status = "SUCCESS"
        ResultCode = $InstallResult.ResultCode
        InstalledCount = $UpdatesToInstall.Count
        RebootRequired = $rebootReq
        Rebooted = $rebooted
        Details = "$($UpdatesToInstall.Count) atualizações instaladas com sucesso."
        InstalledUpdates = $installedTitles
    }}
    $resObj | ConvertTo-Json | Set-Content -Path $logPath -Encoding UTF8

}} catch {{
    $errObj = [PSCustomObject]@{{
        Status = "ERROR"
        Details = $_.Exception.Message
        RebootRequired = $false
        Rebooted = $false
    }}
    $errObj | ConvertTo-Json | Set-Content -Path $logPath -Encoding UTF8
}}
'@

                    $psFile = "C:\\Windows\\Temp\\cmb_run_updates.ps1"
                    $logFile = "C:\\Windows\\Temp\\cmb_update_result.json"
                    Remove-Item -Path $logFile -Force -ErrorAction SilentlyContinue

                    Set-Content -Path $psFile -Value $taskScript -Encoding UTF8

                    $taskName = "CMB_AutoUpdate"
                    $rbVal = if ($rbParam) {{ "true" }} else {{ "false" }}
                    $action = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\\Windows\\Temp\\cmb_run_updates.ps1 -rebootParam " + $rbVal

                    schtasks.exe /Delete /TN $taskName /F 2>$null | Out-Null
                    schtasks.exe /Create /TN $taskName /TR $action /SC ONCE /ST 00:00 /RU "NT AUTHORITY\\SYSTEM" /RL HIGHEST /F 2>$null | Out-Null
                    schtasks.exe /Run /TN $taskName 2>$null | Out-Null

                    $timeoutSec = 3600
                    $elapsed = 0
                    $completed = $false

                    while ($elapsed -lt $timeoutSec) {{
                        Start-Sleep -Seconds 5
                        $elapsed += 5
                        if (Test-Path $logFile) {{
                            try {{
                                $content = Get-Content -Path $logFile -Raw -Encoding UTF8
                                $json = $content | ConvertFrom-Json
                                if ($json.Status) {{
                                    $completed = $true
                                    break
                                }}
                            }} catch {{}}
                        }}
                    }}

                    schtasks.exe /Delete /TN $taskName /F 2>$null | Out-Null
                    Remove-Item -Path $psFile -Force -ErrorAction SilentlyContinue

                    if ($completed -and (Test-Path $logFile)) {{
                        $res = Get-Content -Path $logFile -Raw -Encoding UTF8
                        Write-Output "OK_INSTALL|$res"
                    }} else {{
                        Write-Output "ERR|Tempo limite excedido na instalação de atualizações."
                    }}
                }} -ArgumentList {reboot_param_str}
                Write-Output $res
            }} catch {{
                Write-Output "ERR|$($_.Exception.Message)"
            }}
            """
        elif is_audit:
            # Consulta WUA direta com extração de Título e números de KB
            ps_cmd = f"""
            try {{
                $res = Invoke-Command -ComputerName '{h}' -ErrorAction Stop -ScriptBlock {{
                    $Searcher = (New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher()
                    $Pendentes = $Searcher.Search("IsInstalled=0 and Type='Software' and IsHidden=0")
                    $titles = @($Pendentes.Updates | ForEach-Object {{
                        $kbStr = if ($_.KBArticleIDs -and $_.KBArticleIDs.Count -gt 0) {{ "KB" + ($_.KBArticleIDs -join ", KB") }} else {{ "" }}
                        if ($kbStr -and -not ($_.Title -match "KB\\d+")) {{
                            "$($_.Title) ($kbStr)"
                        }} else {{
                            "$($_.Title)"
                        }}
                    }})
                    [PSCustomObject]@{{ Count = $Pendentes.Updates.Count; Titles = $titles }}
                }}
                Write-Output "OK_AUDIT|$($res.Count)|$($res.Titles -join '||')"
            }} catch {{
                Write-Output "ERR|$($_.Exception.Message)"
            }}
            """
        elif is_hotfix:
            ps_cmd = f"""
            try {{
                $hf = Invoke-Command -ComputerName '{h}' -ErrorAction Stop -ScriptBlock {{
                    Get-HotFix | Sort-Object InstalledOn -Descending | Select-Object -First 10 HotFixID, Description, InstalledOn
                }}
                $titles = @($hf | ForEach-Object {{ "$($_.HotFixID) - $($_.Description) ($($_.InstalledOn))" }})
                Write-Output "OK_HOTFIX|$($titles.Count)|$($titles -join '||')"
            }} catch {{
                Write-Output "ERR|$($_.Exception.Message)"
            }}
            """
        else:
            # Teste de conectividade WinRM (sem alterar contagem de updates)
            ps_cmd = f"""
            try {{
                $ws = Test-WSMan -ComputerName '{h}' -ErrorAction Stop
                Write-Output "OK_PING|ONLINE|WinRM 5985 OK"
            }} catch {{
                $ping = Test-Connection -ComputerName '{h}' -Count 1 -Quiet
                if ($ping) {{
                    Write-Output "OK_PING|PING|Host acessivel via ICMP (WinRM pendente)"
                }} else {{
                    Write-Output "ERR|Host inacessivel (Sem resposta ICMP/WinRM)"
                }}
            }}
            """

        try:
            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            wrapped_cmd = f"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; {ps_cmd}"
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-OutputFormat", "Text", "-Command", wrapped_cmd],
                capture_output=True,
                text=False,
                timeout=3900 if is_install else 60,
                creationflags=creationflags
            )
            raw_out = proc.stdout or b""
            out = ""
            for enc in ("utf-8", "cp850", "latin-1"):
                try:
                    out = raw_out.decode(enc).strip()
                    break
                except Exception:
                    continue
            if not out and raw_out:
                out = raw_out.decode("latin-1", errors="replace").strip()

            if out.startswith("OK_INSTALL|"):
                raw_json = out.split("|", 1)[1] if "|" in out else "{}"
                try:
                    res_data = json.loads(raw_json)
                except Exception:
                    res_data = {"InstalledCount": 0, "Details": raw_json}

                if res_data.get("Status") == "ERROR":
                    has_error = True
                    err_msg = res_data.get("Details", "Erro desconhecido na instalação de atualizações.")
                    logs.append(f"[FAILED] {h}: {err_msg}")
                    continue

                if res_data.get("Status") == "REBOOT_REQUIRED":
                    reboot_req = True
                    rebooted = False
                    inst_count = 0
                    inst_updates = []
                    reb_desc = "REINÍCIO OBRIGATÓRIO PENDENTE (O servidor já tem atualizações críticas instaladas e está a aguardar reinício para que o Windows finalize a instalação)"
                    logs.append(f"[SUCCESS] {h}: {reb_desc}")
                else:
                    inst_count = res_data.get("InstalledCount", 0)
                    reboot_req = res_data.get("RebootRequired", False)
                    rebooted = res_data.get("Rebooted", False)
                    inst_updates = res_data.get("InstalledUpdates", [])

                    if rebooted:
                        reb_desc = "Servidor REINICIADO com sucesso (conforme exigido pelo Windows Update)"
                    elif reboot_req:
                        reb_desc = "REINÍCIO PENDENTE (adiado para janela de manutenção, sem reboot imediato)"
                    else:
                        reb_desc = "Sem necessidade de reinício"

                    logs.append(f"[SUCCESS] {h}: {inst_count} atualizações instaladas. {reb_desc}")

                conn = sqlite3.connect(DB_PATH)
                c_db = conn.cursor()
                c_db.execute("SELECT pending_updates, pending_list FROM servers WHERE hostname=?", (h,))
                row_cur = c_db.fetchone()
                if row_cur:
                    cur_pends = row_cur[0] or 0
                    new_pends = max(0, cur_pends - inst_count)
                    try:
                        cur_list = json.loads(row_cur[1] or "[]")
                    except Exception:
                        cur_list = []
                    new_list = [u for u in cur_list if u not in inst_updates]
                    c_db.execute("UPDATE servers SET pending_updates=?, pending_list=?, winrm='OK' WHERE hostname=?",
                                 (new_pends, json.dumps(new_list, ensure_ascii=False), h))
                conn.commit()
                conn.close()

                if send_email:
                    assunto_i = f"[Instalação Updates] {h} ({ip}) - {inst_count} instaladas ({'Reiniciado' if rebooted else 'Sem Reinício'})"
                    lista_i = "\n".join([f" - {t}" for t in inst_updates]) if inst_updates else " (Nenhuma lista reportada)"
                    corpo_i = (
                        f"Instalação remota de atualizações concluída no servidor {h} ({ip}).\n"
                        f"Data/Hora: {data_hora}\n"
                        f"Total Instaladas: {inst_count}\n"
                        f"Política de Reinício: {'Sim (Reiniciar se necessário)' if allow_reboot else 'Não (Apenas instalar)'}\n"
                        f"Estado do Reinício: {reb_desc}\n\n"
                        f"Atualizações Aplicadas:\n{lista_i}\n\n"
                        f"Consola CMB: http://localhost:8765/\n"
                    )
                    ok_m, msg_m = send_m365_email(assunto_i, corpo_i, to_email=target_email)
                    logs.append(f"   -> Notificação Email ({h}): {msg_m}")

            elif out.startswith("OK_AUDIT|") or (out.startswith("OK|") and is_audit):
                prefix_len = 9 if out.startswith("OK_AUDIT|") else 3
                parts = out[prefix_len:].split("|", 1)
                cnt = int(parts[0]) if (parts and parts[0].isdigit()) else 0
                raw_titles = parts[1] if len(parts) > 1 else ""
                titles_list = [t.strip() for t in raw_titles.split("||") if t.strip()]
                details = "; ".join(titles_list) if titles_list else "Sistema 100% atualizado (0 pendentes)"
                logs.append(f"[SUCCESS] {h}: {cnt} atualizações pendentes -> {details}")

                # Atualiza a contagem e lista de KBs apenas quando é auditoria de updates
                conn = sqlite3.connect(DB_PATH)
                conn.execute("UPDATE servers SET pending_updates=?, pending_list=?, winrm='OK' WHERE hostname=?",
                             (cnt, json.dumps(titles_list, ensure_ascii=False), h))
                conn.commit()
                conn.close()

                if cnt == 0:
                    estado_txt = "OK - Atualizado"
                    pend_str = "0 pendentes"
                else:
                    pend_str = f"{cnt} pendentes"
                    updates_summary.append({
                        "hostname": h,
                        "ip": ip,
                        "count": cnt,
                        "titles": titles_list
                    })
                    hash_atual = "|".join(sorted(titles_list))
                    abrir_ticket = False
                    motivo_ticket = ""

                    if force_email or target != "ALL":
                        abrir_ticket = True
                        motivo_ticket = "Auditoria manual com envio forçado" if force_email else "Auditoria individual direta"
                        estado_txt = "OCORRÊNCIA ABERTA (Manual)"
                        novo_estado[h] = {"DataReportado": data_hoje, "Hash": hash_atual, "Count": cnt}
                    elif h in estado_anterior:
                        reg = estado_anterior[h]
                        try:
                            dt_rep = datetime.strptime(reg.get("DataReportado", ""), "%Y-%m-%d").date()
                            dias = (start_dt.date() - dt_rep).days
                        except Exception:
                            dias = 0
                        if reg.get("Hash") != hash_atual:
                            abrir_ticket = True
                            motivo_ticket = "Novas atualizações detetadas"
                            estado_txt = "NOVA OCORRÊNCIA ABERTA"
                            novo_estado[h] = {"DataReportado": data_hoje, "Hash": hash_atual, "Count": cnt}
                        elif dias >= 7:
                            abrir_ticket = True
                            motivo_ticket = f"Mais de 7 dias sem intervenção (reportado em {reg.get('DataReportado', '')})"
                            estado_txt = "NOVA OCORRÊNCIA ABERTA (Reabertura >7d)"
                            novo_estado[h] = {"DataReportado": data_hoje, "Hash": hash_atual, "Count": cnt}
                        else:
                            estado_txt = f"AGUARDA JANELA (reportado em {reg.get('DataReportado', '')})"
                            novo_estado[h] = reg
                    else:
                        abrir_ticket = True
                        motivo_ticket = "Atualizações pendentes detetadas"
                        estado_txt = "NOVA OCORRÊNCIA ABERTA"
                        novo_estado[h] = {"DataReportado": data_hoje, "Hash": hash_atual, "Count": cnt}

                    if abrir_ticket and send_email:
                        assunto_t = f"[Atualizações Windows] {h} ({ip}) - {cnt} atualizações pendentes"
                        lista_fmt = "\n".join([f" - {t}" for t in titles_list])
                        corpo_t = (
                            f"Servidor: {h} ({ip})\n"
                            f"Data/Hora: {data_hora}\n"
                            f"Motivo: {motivo_ticket}\n"
                            f"Total Pendentes: {cnt}\n\n"
                            f"Lista de atualizações pendentes:\n{lista_fmt}\n\n"
                            f"Assistente Municipal CMB: http://localhost:8765/\n"
                        )
                        ok_mail, msg_mail = send_m365_email(assunto_t, corpo_t, to_email=target_email)
                        logs.append(f"   -> Ticket Email ({h}): {msg_mail}")

                report_lines.append(f"{h.ljust(16)} | {ip.ljust(15)} | {pend_str.ljust(13)} | {estado_txt}")

            elif out.startswith("OK_PING|") or (out.startswith("OK|") and is_ping):
                parts = out.split("|", 2)
                ping_detail = parts[2] if len(parts) > 2 else "WinRM 5985 OK"
                logs.append(f"[SUCCESS] {h}: Conectividade {ping_detail} (Host acessível)")
                # NÃO altera pending_updates nem pending_list
                conn = sqlite3.connect(DB_PATH)
                conn.execute("UPDATE servers SET winrm='OK' WHERE hostname=?", (h,))
                conn.commit()
                conn.close()

            elif out.startswith("OK_HOTFIX|"):
                parts = out.split("|", 2)
                cnt = int(parts[1]) if (len(parts) > 1 and parts[1].isdigit()) else 0
                raw_titles = parts[2] if len(parts) > 2 else ""
                hf_list = [t.strip() for t in raw_titles.split("||") if t.strip()]
                logs.append(f"[SUCCESS] {h}: {cnt} atualizações instaladas recentes -> {'; '.join(hf_list)}")
                conn = sqlite3.connect(DB_PATH)
                conn.execute("UPDATE servers SET winrm='OK' WHERE hostname=?", (h,))
                conn.commit()
                conn.close()

            elif out.startswith("OK_PING|"):
                parts = out.split("|", 2)
                mode_str = parts[1] if len(parts) > 1 else "ONLINE"
                desc_str = parts[2] if len(parts) > 2 else "Acessível"
                winrm_val = "OK" if mode_str == "ONLINE" else "Pendente"
                logs.append(f"[SUCCESS] {h}: {desc_str}")
                conn = sqlite3.connect(DB_PATH)
                conn.execute("UPDATE servers SET winrm=? WHERE hostname=?", (winrm_val, h))
                conn.commit()
                conn.close()

            else:
                has_error = True
                err_msg = out.replace("ERR|", "") or "Sem resposta do servidor"
                logs.append(f"[FAILED] {h}: {err_msg}")
                conn = sqlite3.connect(DB_PATH)
                conn.execute("UPDATE servers SET winrm='Erro' WHERE hostname=?", (h,))
                conn.commit()
                conn.close()
                if is_audit:
                    report_lines.append(f"{h.ljust(16)} | {ip.ljust(15)} | {'? pendentes'.ljust(13)} | ERRO DE LIGAÇÃO (WinRM/Offline)")

        except Exception as e:
            has_error = True
            logs.append(f"[FAILED] {h}: {str(e)}")
            conn = sqlite3.connect(DB_PATH)
            conn.execute("UPDATE servers SET winrm='Erro' WHERE hostname=?", (h,))
            conn.commit()
            conn.close()
            if is_audit:
                report_lines.append(f"{h.ljust(16)} | {ip.ljust(15)} | {'? pendentes'.ljust(13)} | ERRO DE LIGAÇÃO (WinRM/Offline)")

        # Atualizar progresso em tempo real na base de dados
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE tasks SET output=?, updates_summary=? WHERE id=?",
                     ("\n".join(logs), json.dumps(updates_summary, ensure_ascii=False), task_id))
        conn.commit()
        conn.close()

    if is_audit and target == "ALL":
        try:
            with open(STATE_PATH, "w", encoding="utf-8") as f:
                json.dump(novo_estado, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

        if send_email and report_lines:
            tabela = "\n".join(report_lines)
            assunto_hb = f"[Heartbeat Auditoria Windows] {data_hoje} - {len(hosts)} servidores verificados"
            corpo_hb = (
                f"Resumo consolidado da auditoria diária de atualizações Windows Server (Município de Benavente).\n"
                f"Data/Hora: {data_hora}\n\n"
                f"HOST             | IP              | PENDENTES     | ESTADO\n"
                f"--------------------------------------------------------------------------------\n"
                f"{tabela}\n"
                f"--------------------------------------------------------------------------------\n\n"
                f"Nota: As ocorrências individuais em {target_email} só são abertas quando surgem atualizações novas ou após 7 dias sem intervenção.\n"
            )
            ok_hb, msg_hb = send_m365_email(assunto_hb, corpo_hb, to_email=target_email)
            logs.append(f"\n=== [EMAIL HEARTBEAT] {msg_hb} ===")

    duration_sec = int((datetime.now() - start_dt).total_seconds())
    dur_str = f"{duration_sec} seconds" if duration_sec > 0 else "a few seconds"
    final_status = "Failed" if has_error and target != "ALL" else "Success"

    conn = sqlite3.connect(DB_PATH)
    conn.execute("UPDATE tasks SET status=?, duration=?, output=?, updates_summary=? WHERE id=?",
                 (final_status, dur_str, "\n".join(logs), json.dumps(updates_summary, ensure_ascii=False), task_id))
    conn.commit()
    conn.close()

    # Atualiza automaticamente o portal HTML e o tasks_live.js para manter tudo sincronizado
    try:
        import executar_auditoria_windows
        executar_auditoria_windows.update_portal_html()
        executar_auditoria_windows.export_tasks_live_js()
    except Exception:
        pass

def scheduler_loop():
    """Ciclo diário às 08:00 para auditoria automática de Windows Updates."""
    last_run_date = ""
    while True:
        try:
            cfg = load_config()
            if cfg.get("auto_schedule_enabled", True):
                now = datetime.now()
                hhmm = now.strftime("%H:%M")
                today = now.strftime("%Y-%m-%d")
                if hhmm == cfg.get("auto_schedule_hour", "08:00") and last_run_date != today:
                    last_run_date = today
                    create_and_run_task("Windows - Auditar Updates (Agendado)", target="ALL", user_name="Agendador Automático", send_email=True)
        except Exception as e:
            print("[WinServers Scheduler Error]:", e)
        time.sleep(25)
