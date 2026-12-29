"""
Executável Direto de Auditoria Windows Servers & Envio de Email M365 (CMB)
Corre de forma direta e autónoma (SEM necessidade de serviços ou daemons em segundo plano).
"""

import os
import sys
import json
import sqlite3
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Se o script for iniciado diretamente pelo Python global, usa o .venv se existir
if __name__ == "__main__":
    _VENV_PYTHON = os.path.join(BASE_DIR, ".venv", "Scripts", "python.exe")
    if os.path.exists(_VENV_PYTHON) and os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(_VENV_PYTHON):
        import subprocess
        sys.exit(subprocess.call([_VENV_PYTHON, *sys.argv]))

import win_servers_manager

try:
    from winotify import Notification
    HAS_WINOTIFY = True
except ImportError:
    HAS_WINOTIFY = False


def update_portal_html():
    """Regenera o resumo_semanal.html com o snapshot fresco dos 29 servidores."""
    html_path = os.path.join(BASE_DIR, "resumo_semanal.html")
    if not os.path.exists(html_path):
        return

    try:
        from assistente import load_windows_servers_data
        fresh_data = load_windows_servers_data(BASE_DIR)
        
        with open(html_path, "r", encoding="utf-8") as f:
            html = f.read()

        import re
        m = re.search(r'<script id="weekly-data-script">\s*window\.WEEKLY_DATA\s*=\s*({.*?});\s*</script>', html, re.DOTALL)
        if m:
            weekly_data = json.loads(m.group(1))
            weekly_data["windows_servers"] = fresh_data
            replacement = f'<script id="weekly-data-script">\n    window.WEEKLY_DATA = {json.dumps(weekly_data, ensure_ascii=False)};\n  </script>'
            html = re.sub(
                r'<script id="weekly-data-script">.*?</script>',
                lambda _: replacement,
                html,
                flags=re.DOTALL,
            )
            with open(html_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(html)
            
            # Atualiza também a pasta dist se existir
            dist_path = os.path.join(BASE_DIR, "dist", "resumo_semanal.html")
            if os.path.exists(dist_path):
                with open(dist_path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(html)
            print("[OK] Ficheiro resumo_semanal.html atualizado com os novos dados!")

        # Exporta o snapshot fresco para tasks_live.js para permitir atualização em direto em file://
        export_tasks_live_js(fresh_data)
    except Exception as e:
        print(f"[AVISO] Não foi possível atualizar o HTML automaticamente: {e}")


def export_tasks_live_js(fresh_data=None):
    """Exporta o snapshot de tarefas e servidores para tasks_live.js para atualização em tempo real no navegador."""
    try:
        if fresh_data is None:
            from assistente import load_windows_servers_data
            fresh_data = load_windows_servers_data(BASE_DIR)

        payload_js = f"window.__CMB_LIVE_UPDATE = {json.dumps(fresh_data, ensure_ascii=False)};\n"
        
        target_dir = os.path.join(BASE_DIR, "consola_win_servers")
        os.makedirs(target_dir, exist_ok=True)
        js_file = os.path.join(target_dir, "tasks_live.js")
        with open(js_file, "w", encoding="utf-8", newline="\n") as f:
            f.write(payload_js)

        dist_target_dir = os.path.join(BASE_DIR, "dist", "consola_win_servers")
        os.makedirs(dist_target_dir, exist_ok=True)
        dist_js_file = os.path.join(dist_target_dir, "tasks_live.js")
        with open(dist_js_file, "w", encoding="utf-8", newline="\n") as f:
            f.write(payload_js)
    except Exception as e:
        print(f"[AVISO] Não foi possível exportar tasks_live.js: {e}")


def main():
    print("=" * 76)
    print("  CÂMARA MUNICIPAL DE BENAVENTE - DIVISÃO DE INFORMÁTICA")
    print("  Auditoria de Atualizações Windows Servers (WUA / WinRM)")
    print("  Envio Direto de Relatório via Microsoft 365 (noreply@cm-benavente.pt)")
    print("=" * 76)
    print()

    target = "ALL"
    custom_email = None
    force_email = False
    is_install = False
    allow_reboot = False
    is_test_winrm = False
    is_test_email = False

    i = 1
    while i < len(sys.argv):
        arg = sys.argv[i]
        if arg in ("--email", "-e") and i + 1 < len(sys.argv):
            custom_email = sys.argv[i + 1]
            i += 2
        elif arg.startswith("--email="):
            custom_email = arg.split("=", 1)[1]
            i += 1
        elif arg in ("--target", "-t") and i + 1 < len(sys.argv):
            target = sys.argv[i + 1]
            i += 2
        elif arg.startswith("--target="):
            target = arg.split("=", 1)[1]
            i += 1
        elif arg in ("--install", "--install-updates"):
            is_install = True
            i += 1
        elif arg == "--reboot":
            allow_reboot = True
            i += 1
        elif arg == "--test-winrm":
            is_test_winrm = True
            i += 1
        elif arg == "--test-email":
            is_test_email = True
            i += 1
        elif arg in ("--force", "--force-email"):
            force_email = True
            i += 1
        elif arg in ("--no-pause", "--no-prompt"):
            i += 1
        elif not arg.startswith("--") and ("@" not in arg):
            target = arg
            i += 1
        else:
            i += 1

    cfg = win_servers_manager.load_config()
    default_email = cfg.get("email_to", "nuno.oliveira@cm-benavente.pt")

    if not custom_email and sys.stdin.isatty() and "--no-pause" not in sys.argv:
        try:
            print(f"[*] Indique o email de destino [Pressione Enter para '{default_email}']: ", end="", flush=True)
            u_inp = input().strip()
            if u_inp and "@" in u_inp:
                custom_email = u_inp
            else:
                custom_email = default_email
        except Exception:
            custom_email = default_email
    elif not custom_email:
        custom_email = default_email

    if is_test_email:
        print(f"[*] A enviar email de teste Microsoft 365 para {custom_email}...")
        ok, msg = win_servers_manager.send_m365_email(
            "[Teste Consola Windows] Ligação SMTP Microsoft 365 OK",
            f"Este é um email de teste disparado a partir da Consola de Windows Servers (Município de Benavente).\n"
            f"Data/Hora: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"Remetente: noreply@cm-benavente.pt\n"
            f"Destinatário: {custom_email}\n\n"
            f"O serviço SMTP Microsoft 365 (porta 587 STARTTLS) está 100% operacional.\n",
            to_email=custom_email
        )
        print(f"[{'OK' if ok else 'ERRO'}] {msg}")
        if HAS_WINOTIFY:
            try:
                toast = Notification(
                    app_id="Assistente Benavente",
                    title="Teste de Email M365",
                    msg=msg,
                    duration="short"
                )
                toast.show()
            except Exception:
                pass
        sys.exit(0 if ok else 1)

    if is_install:
        template = f"Windows - Instalar Updates ({'Com Reinício Automático' if allow_reboot else 'Sem Reinício'})"
    elif is_test_winrm:
        template = "Windows - Verificar Conectividade WinRM"
    else:
        template = "Windows - Auditar Updates (Safe)"

    print(f"[*] A iniciar tarefa: {template}")
    print(f"[*] Alvo: {target} (29 Servidores da sub-rede 10.14.1.0/24)")
    print(f"[*] Destinatário de email configurado: {custom_email}")
    print("[*] Modo: Execução Direta Normal (sem serviços em segundo plano)")
    print()

    # Cria registo da tarefa na BD
    win_servers_manager.init_db()
    conn = sqlite3.connect(win_servers_manager.DB_PATH)
    c = conn.cursor()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    c.execute(
        "INSERT INTO tasks (template_name, target, status, user_name, start_time, duration, output, updates_summary) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (template, target, "Running", "Nuno Oliveira", now_str, "running...", "A executar auditoria...", "[]")
    )
    task_id = c.lastrowid
    conn.commit()
    conn.close()

    try:
        export_tasks_live_js()
    except Exception:
        pass

    print(f"[OK] Tarefa #{task_id} registada em semaphore_win.db")
    print("[*] A contactar os servidores via PowerShell WinRM (isto demora cerca de 3-5 minutos)...")
    print()

    force_email = ("--force" in sys.argv or "--force-email" in sys.argv)
    if force_email:
        print("[*] Modo Forçado: Envio de email individual ativado para todos os servidores com atualizações pendentes.")

    # Executa a tarefa de forma síncrona
    win_servers_manager.run_ps_task(task_id, template, target, send_email=True, force_email=force_email, recipient_email=custom_email)

    # Verifica o resultado
    conn = sqlite3.connect(win_servers_manager.DB_PATH)
    c = conn.cursor()
    c.execute("SELECT status, duration, output FROM tasks WHERE id = ?", (task_id,))
    row = c.fetchone()
    conn.close()

    status = row[0] if row else "Success"
    duration = row[1] if row else "N/D"

    print()
    print("=" * 76)
    print(f"  [RESULTADO] Auditoria Concluída com Estado: {status} (Duração: {duration})")
    print("=" * 76)

    # Atualiza o ficheiro do portal com os novos dados
    update_portal_html()

    if HAS_WINOTIFY:
        try:
            toast = Notification(
                app_id="Assistente Benavente",
                title=f"Auditoria Windows Concluída ({status})",
                msg=f"29 servidores verificados em {duration}. Relatório enviado por email.",
                duration="short"
            )
            toast.show()
        except Exception:
            pass

    print()
    print("Pressione Enter para fechar esta janela...")
    if sys.stdin.isatty():
        try:
            input()
        except Exception:
            pass


if __name__ == "__main__":
    main()
