import os
import json
import time
import sqlite3
import smtplib
import subprocess
import threading
from email.mime.text import MIMEText
from datetime import datetime
from flask import Flask, render_template, jsonify, request

app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "semaphore_win.db")
CONFIG_PATH = os.path.join(BASE_DIR, "config_email.json")
STATE_PATH = os.path.join(BASE_DIR, "estado_windows_updates.json")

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
    {"hostname": "cmb18", "ip": "10.14.1.18", "os": "Windows Server 2012 R2 Standard", "winrm": "Fechado"},
    {"hostname": "cmb20", "ip": "10.14.1.20", "os": "Windows Server 2012 R2 Standard", "winrm": "OK"},
    {"hostname": "CMB21", "ip": "10.14.1.21", "os": "Windows Server 2022 Datacenter", "winrm": "OK"},
    {"hostname": "cmb23", "ip": "10.14.1.23", "os": "Windows Server 2022 Datacenter", "winrm": "OK"},
    {"hostname": "cmb24", "ip": "10.14.1.24", "os": "Windows Server 2012 R2 Standard", "winrm": "Fechado"},
    {"hostname": "CMB27", "ip": "10.14.1.27", "os": "Windows Server 2022 Standard", "winrm": "OK"},
    {"hostname": "CMB30", "ip": "10.14.1.30", "os": "Windows Server 2025 Datacenter", "winrm": "OK"},
    {"hostname": "CMB33", "ip": "10.14.1.33", "os": "Windows Server 2025 Datacenter", "winrm": "OK"},
    {"hostname": "CMB34", "ip": "10.14.1.34", "os": "Windows Server 2019 Datacenter", "winrm": "OK"},
    {"hostname": "CMB40", "ip": "10.14.1.40", "os": "Windows Server 2022 Datacenter", "winrm": "OK"},
    {"hostname": "CMB44", "ip": "10.14.1.44", "os": "Windows Server 2025 Datacenter", "winrm": "Fechado"},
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
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    for k, v in DEFAULT_CONFIG.items():
        cfg.setdefault(k, v)
    return cfg

def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)

def send_m365_email(subject, body):
    cfg = load_config()
    if not cfg.get("smtp_pass") or cfg["smtp_pass"] == "COLOCA_AQUI_A_PASSWORD_DO_NOREPLY":
        return False, "Password SMTP nao configurada em Settings (config_email.json)"
    try:
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = cfg["email_from"]
        msg["To"] = cfg["email_to"]

        with smtplib.SMTP(cfg["smtp_server"], int(cfg["smtp_port"]), timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(cfg["smtp_user"], cfg["smtp_pass"])
            server.sendmail(cfg["email_from"], [cfg["email_to"]], msg.as_string())
        return True, f"Email enviado com sucesso para {cfg['email_to']}"
    except Exception as e:
        return False, f"Erro ao enviar email M365: {str(e)}"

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
    # Migração segura se a base de dados V2 já existir
    try:
        c.execute("ALTER TABLE tasks ADD COLUMN updates_summary TEXT DEFAULT '[]'")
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

def run_ps_task(task_id, template_name, target, send_email=True):
    start_dt = datetime.now()
    data_hoje = start_dt.strftime("%Y-%m-%d")
    data_hora = start_dt.strftime("%Y-%m-%d %H:%M:%S")
    cfg = load_config()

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
        if "Auditar" in template_name or "Auditoria" in template_name:
            ps_cmd = f"""
            try {{
                $res = Invoke-Command -ComputerName '{h}' -ErrorAction Stop -ScriptBlock {{
                    $s = New-Object -ComObject Microsoft.Update.Session
                    $sr = $s.CreateUpdateSearcher().Search("IsInstalled=0 and Type='Software' and IsHidden=0")
                    $titles = @($sr.Updates | ForEach-Object {{ $_.Title }})
                    [PSCustomObject]@{{ Count = $sr.Updates.Count; Titles = $titles }}
                }}
                Write-Output "OK|$($res.Count)|$($res.Titles -join '||')"
            }} catch {{
                Write-Output "ERR|$($_.Exception.Message)"
            }}
            """
        else:
            ps_cmd = f"""
            try {{
                $ping = Test-Connection -ComputerName '{h}' -Count 1 -Quiet
                if ($ping) {{ Write-Output "OK|0|Host online e acessivel" }} else {{ Write-Output "ERR|Sem resposta ICMP" }}
            }} catch {{
                Write-Output "ERR|$($_.Exception.Message)"
            }}
            """

        try:
            proc = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd],
                                  capture_output=True, text=True, timeout=45)
            out = proc.stdout.strip()
            if out.startswith("OK|"):
                parts = out.split("|", 2)
                cnt = int(parts[1])
                raw_titles = parts[2] if len(parts) > 2 else ""
                titles_list = [t.strip() for t in raw_titles.split("||") if t.strip()]
                details = "; ".join(titles_list) if titles_list else "Sistema atualizado (0 pendentes)"
                logs.append(f"[SUCCESS] {h}: {cnt} atualizacoes pendentes -> {details}")

                conn = sqlite3.connect(DB_PATH)
                conn.execute("UPDATE servers SET pending_updates=?, pending_list=?, winrm='OK' WHERE hostname=?",
                             (cnt, json.dumps(titles_list, ensure_ascii=False), h))
                conn.commit()
                conn.close()

                if "Auditar" in template_name or "Auditoria" in template_name:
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

                        if h in estado_anterior:
                            reg = estado_anterior[h]
                            dt_rep = datetime.strptime(reg["DataReportado"], "%Y-%m-%d").date()
                            dias = (start_dt.date() - dt_rep).days
                            if reg.get("Hash") != hash_atual:
                                abrir_ticket = True
                                motivo_ticket = "Novas atualizacoes detetadas"
                                estado_txt = "NOVA OCORRENCIA ABERTA"
                                novo_estado[h] = {"DataReportado": data_hoje, "Hash": hash_atual, "Count": cnt}
                            elif dias >= 7:
                                abrir_ticket = True
                                motivo_ticket = f"Mais de 7 dias sem intervencao (reportado em {reg['DataReportado']})"
                                estado_txt = "NOVA OCORRENCIA ABERTA (Reabertura >7d)"
                                novo_estado[h] = {"DataReportado": data_hoje, "Hash": hash_atual, "Count": cnt}
                            else:
                                estado_txt = f"AGUARDA JANELA (reportado em {reg['DataReportado']})"
                                novo_estado[h] = reg
                        else:
                            abrir_ticket = True
                            motivo_ticket = "Atualizacoes pendentes detetadas"
                            estado_txt = "NOVA OCORRENCIA ABERTA"
                            novo_estado[h] = {"DataReportado": data_hoje, "Hash": hash_atual, "Count": cnt}

                        if abrir_ticket and send_email:
                            assunto_t = f"[Atualizacoes Windows] {h} ({ip}) - {cnt} atualizacoes pendentes"
                            lista_fmt = "\n".join([f" - {t}" for t in titles_list])
                            corpo_t = (
                                f"Servidor: {h} ({ip})\n"
                                f"Data/Hora: {data_hora}\n"
                                f"Motivo: {motivo_ticket}\n"
                                f"Total Pendentes: {cnt}\n\n"
                                f"Lista de atualizacoes pendentes:\n{lista_fmt}\n\n"
                                f"Consola Web Windows: http://localhost:5050\n"
                            )
                            ok_mail, msg_mail = send_m365_email(assunto_t, corpo_t)
                            logs.append(f"   -> Ticket Email ({h}): {msg_mail}")

                    report_lines.append(f"{h.ljust(16)} | {ip.ljust(15)} | {pend_str.ljust(13)} | {estado_txt}")
            else:
                has_error = True
                err_msg = out.replace("ERR|", "") or proc.stderr.strip()
                logs.append(f"[FAILED] {h}: {err_msg}")
                if "Auditar" in template_name or "Auditoria" in template_name:
                    report_lines.append(f"{h.ljust(16)} | {ip.ljust(15)} | {'? pendentes'.ljust(13)} | ERRO DE LIGACAO (WinRM/Offline)")
        except Exception as e:
            has_error = True
            logs.append(f"[FAILED] {h}: {str(e)}")
            if "Auditar" in template_name or "Auditoria" in template_name:
                report_lines.append(f"{h.ljust(16)} | {ip.ljust(15)} | {'? pendentes'.ljust(13)} | ERRO DE LIGACAO (WinRM/Offline)")

        # Atualizar progresso em tempo real na base de dados
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE tasks SET output=?, updates_summary=? WHERE id=?",
                     ("\n".join(logs), json.dumps(updates_summary, ensure_ascii=False), task_id))
        conn.commit()
        conn.close()

    if ("Auditar" in template_name or "Auditoria" in template_name) and target == "ALL":
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(novo_estado, f, indent=2, ensure_ascii=False)

        if send_email:
            tabela = "\n".join(report_lines)
            assunto_hb = f"[Heartbeat Auditoria Windows] {data_hoje} - {len(hosts)} servidores verificados"
            corpo_hb = (
                f"Resumo consolidado da auditoria diaria de atualizacoes Windows Server (Municipio de Benavente).\n"
                f"Data/Hora: {data_hora}\n\n"
                f"HOST             | IP              | PENDENTES     | ESTADO\n"
                f"--------------------------------------------------------------------------------\n"
                f"{tabela}\n"
                f"--------------------------------------------------------------------------------\n\n"
                f"Nota: As ocorrencias individuais em {cfg['email_to']} so sao abertas quando surgem atualizacoes novas ou apos 7 dias sem intervencao.\n"
            )
            ok_hb, msg_hb = send_m365_email(assunto_hb, corpo_hb)
            logs.append(f"\n=== [EMAIL HEARTBEAT] {msg_hb} ===")

    duration_sec = int((datetime.now() - start_dt).total_seconds())
    dur_str = f"{duration_sec} seconds" if duration_sec > 0 else "a few seconds"
    final_status = "Failed" if has_error and target != "ALL" else "Success"

    conn = sqlite3.connect(DB_PATH)
    conn.execute("UPDATE tasks SET status=?, duration=?, output=?, updates_summary=? WHERE id=?",
                 (final_status, dur_str, "\n".join(logs), json.dumps(updates_summary, ensure_ascii=False), task_id))
    conn.commit()
    conn.close()

def scheduler_loop():
    last_run_date = ""
    while True:
        try:
            cfg = load_config()
            if cfg.get("auto_schedule_enabled"):
                now = datetime.now()
                hhmm = now.strftime("%H:%M")
                today = now.strftime("%Y-%m-%d")
                if hhmm == cfg.get("auto_schedule_hour", "08:00") and last_run_date != today:
                    last_run_date = today
                    conn = sqlite3.connect(DB_PATH)
                    c = conn.cursor()
                    c.execute("INSERT INTO tasks (template_name, target, status, user_name, start_time, duration, output, updates_summary) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                              ("Windows - Auditar Updates (Agendado)", "ALL", "Running", "Agendador Automatico", now.strftime("%Y-%m-%d %H:%M"), "running...", "Execucao automatica diaria...", "[]"))
                    tid = c.lastrowid
                    conn.commit()
                    conn.close()
                    threading.Thread(target=run_ps_task, args=(tid, "Windows - Auditar Updates (Agendado)", "ALL", True), daemon=True).start()
        except Exception:
            pass
        time.sleep(25)

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/tasks")
def get_tasks():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT 50").fetchall()
    conn.close()
    res = []
    for r in rows:
        d = dict(r)
        try:
            d["updates_summary"] = json.loads(d.get("updates_summary") or "[]")
        except Exception:
            d["updates_summary"] = []
        res.append(d)
    return jsonify(res)

@app.route("/api/servers")
def get_servers():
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
    return jsonify(res)

@app.route("/api/config", methods=["GET", "POST"])
def api_config():
    if request.method == "POST":
        data = request.json
        cfg = load_config()
        if not data.get("smtp_pass") or data.get("smtp_pass") == "********":
            data.pop("smtp_pass", None)
        cfg.update(data)
        save_config(cfg)
        return jsonify({"ok": True})
    public = dict(load_config())
    if public.get("smtp_pass"):
        public["smtp_pass"] = "********"
    return jsonify(public)

@app.route("/api/test-email", methods=["POST"])
def api_test_email():
    ok, msg = send_m365_email("[Teste Consola Windows] Ligacao SMTP Microsoft 365 OK",
                              f"Teste de envio da Consola Web Windows Servers realizado em {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}.")
    return jsonify({"ok": ok, "message": msg})

@app.route("/api/run", methods=["POST"])
def run_task():
    data = request.json
    template = data.get("template", "Windows - Auditar Updates (Safe)")
    target = data.get("target", "ALL")
    user = data.get("user", "Nuno Oliveira")
    send_email = data.get("send_email", True)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO tasks (template_name, target, status, user_name, start_time, duration, output, updates_summary) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
              (template, target, "Running", user, now_str, "running...", "A iniciar execucao PowerShell...", "[]"))
    task_id = c.lastrowid
    conn.commit()
    conn.close()

    threading.Thread(target=run_ps_task, args=(task_id, template, target, send_email), daemon=True).start()
    return jsonify({"id": task_id, "status": "Running"})


@app.route("/portal")
@app.route("/resumo")
def serve_portal():
    parent_dir = os.path.dirname(BASE_DIR)
    portal_file = os.path.join(parent_dir, "resumo_semanal.html")
    if os.path.exists(portal_file):
        with open(portal_file, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/html; charset=utf-8"}
    return "Ficheiro resumo_semanal.html não encontrado.", 404

ALLOWED_ORIGINS = {
    "http://localhost:5050", "http://127.0.0.1:5050",
    "http://localhost:8765", "http://127.0.0.1:8765",
    "null",
}


@app.before_request
def block_foreign_origins():
    origin = request.headers.get("Origin")
    if origin and origin not in ALLOWED_ORIGINS:
        return "Origem não permitida.", 403


@app.before_request
def handle_options_preflight():
    if request.method == "OPTIONS":
        res = app.make_default_options_response()
        res.headers['Access-Control-Allow-Origin'] = request.headers.get('Origin', 'null')
        res.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS, PUT, DELETE'
        res.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With, Access-Control-Request-Private-Network'
        res.headers['Access-Control-Allow-Private-Network'] = 'true'
        return res

@app.after_request
def add_cors_headers(response):
    if request.headers.get('Origin') in ALLOWED_ORIGINS:
        response.headers['Access-Control-Allow-Origin'] = request.headers['Origin']
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS, PUT, DELETE'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With, Access-Control-Request-Private-Network'
    response.headers['Access-Control-Allow-Private-Network'] = 'true'
    return response

if __name__ == "__main__":
    init_db()
    threading.Thread(target=scheduler_loop, daemon=True).start()
    app.run(host=os.getenv("CONSOLA_BIND_HOST", "127.0.0.1"), port=5050, debug=False)
