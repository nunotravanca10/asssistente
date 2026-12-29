import os
import sys
import subprocess

# Se o script for iniciado pelo Python global (ex: botão Run do editor) e não for um .exe (PyInstaller),
# reexecuta automaticamente usando o Python do ambiente virtual (.venv) do projeto.
if not getattr(sys, "frozen", False):
    _VENV_PYTHON = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "Scripts", "python.exe")
    if os.path.exists(_VENV_PYTHON) and os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(_VENV_PYTHON):
        sys.exit(subprocess.call([_VENV_PYTHON, *sys.argv]))

import time
import threading
import logging
from log_config import setup_logging

setup_logging("assistente")
log = logging.getLogger("tray")
from PIL import Image, ImageDraw
import pystray
from pystray import MenuItem as item

# Importa as rotinas definidas em assistente.py e popup_app.py
from assistente import (
    run_routine,
    ask_credentials_dialog,
    get_valid_config,
    WEEKLY_HTML_FILE,
    open_web_browser,
)
from popup_app import launch_popup_app

# Flag para controlo da thread de background
is_running = True
CHECK_INTERVAL_SECONDS = 300  # 5 minutos


def create_tray_image():
    """Gera um ícone simples em memória se não tiveres um ficheiro .ico/.png."""
    width, height = 64, 64
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    # Círculo azul com rebordo
    draw.ellipse((4, 4, 60, 60), fill=(24, 119, 242), outline=(255, 255, 255), width=3)
    # Letra "G" simples no centro
    draw.rectangle((26, 20, 38, 44), fill=(255, 255, 255))
    return image


def worker_loop():
    """Ciclo periódico que corre em segundo plano."""
    global is_running
    while is_running:
        try:
            print("[Systray] A verificar novos emails e reuniões...")
            run_routine(open_web=False)
        except Exception as e:
            log.exception("Erro no ciclo de verificação")

        # Espera o intervalo sem bloquear a terminação imediata
        for _ in range(CHECK_INTERVAL_SECONDS):
            if not is_running:
                break
            time.sleep(1)


def on_open_popup(icon, item):
    """Abre a janela Pop-up App Desktop (popup_app.py)."""
    threading.Thread(target=launch_popup_app, daemon=True).start()


def on_open_web(icon, item):
    """Abre o ficheiro resumo_semanal.html no Browser Web normal após verificar estado atual de rede e atualizar RDS."""
    try:
        from assistente import check_cmb_network
        import re, json
        if os.path.exists(WEEKLY_HTML_FILE):
            net = check_cmb_network()
            with open(WEEKLY_HTML_FILE, "r", encoding="utf-8") as f:
                c = f.read()
            m = re.search(r"window\.WEEKLY_DATA\s*=\s*(\{.*?\});", c, re.DOTALL)
            if m:
                d = json.loads(m.group(1))
                if d.get("in_cmb_network") != net["in_cmb_network"] or d.get("local_ip") != net["local_ip"]:
                    d["in_cmb_network"] = net["in_cmb_network"]
                    d["local_ip"] = net["local_ip"]
                    d["network_label"] = net["network_label"]
                    rep = f'<script id="weekly-data-script">\n    window.WEEKLY_DATA = {json.dumps(d, ensure_ascii=False)};\n  </script>'
                    c = re.sub(r'<script id="weekly-data-script">.*?</script>', lambda _: rep, c, flags=re.DOTALL)
                    with open(WEEKLY_HTML_FILE, "w", encoding="utf-8", newline="\n") as f:
                        f.write(c)

            # Se estiver na rede interna, sincroniza as sessões reais do CMB21 / RDSH
            if net.get("in_cmb_network"):
                try:
                    from apply_real_rds import apply_real_rds
                    apply_real_rds()
                except Exception:
                    pass
    except Exception:
        pass

    if os.path.exists(WEEKLY_HTML_FILE):
        open_web_browser(WEEKLY_HTML_FILE)
    else:
        threading.Thread(target=run_routine, kwargs={"open_web": True}, daemon=True).start()


def on_sync_rds(icon, item):
    """Sincroniza imediatamente as sessões RDS com o servidor CMB21 e abre o dashboard."""
    try:
        if icon:
            icon.notify("A consultar sessões RDS em CMB21...", "Assistente Gemini")
        from apply_real_rds import apply_real_rds
        apply_real_rds()
        if icon:
            icon.notify("Sessões RDS sincronizadas com sucesso!", "Assistente Gemini")
        open_web_browser(WEEKLY_HTML_FILE)
    except Exception as e:
        if icon:
            icon.notify(f"Erro ao sincronizar RDS: {e}", "Assistente Gemini")


def on_check_now(icon, item):
    """Sincroniza agora com Microsoft 365 e abre na Web."""
    icon.notify("A sincronizar com Microsoft 365...", "Assistente Gemini")
    threading.Thread(target=run_routine, kwargs={"open_web": True}, daemon=True).start()


def on_configure(icon, item):
    """Abre a janela gráfica para editar Client ID, Tenant ID e Gemini API Key."""
    threading.Thread(target=ask_credentials_dialog, daemon=True).start()


def on_exit(icon, item):
    """Encerra a aplicação de forma limpa."""
    global is_running
    is_running = False
    icon.stop()
    sys.exit(0)


def setup_tray():
    # Garante que temos configuração válida antes de arrancar o ciclo
    get_valid_config()

    image = create_tray_image()

    menu = pystray.Menu(
        item("Assistente Gemini M365", None, enabled=False),
        pystray.Menu.SEPARATOR,
        item("Abrir App Pop-up (PC)", on_open_popup, default=True),
        item("Abrir na Web (Browser)", on_open_web),
        item("Sincronizar RDS (Live CMB21)", on_sync_rds),
        item("Verificar Agora", on_check_now),
        item("Configurar Credenciais...", on_configure),
        pystray.Menu.SEPARATOR,
        item("Sair", on_exit),
    )

    icon = pystray.Icon("GeminiAssistant", image, "Gemini M365 Assistant", menu)

    # Inicia o serviço HTTP local para sincronização em tempo real das sessões RDS
    try:
        from rds_service import start_rds_server
        start_rds_server()
    except Exception as e:
        print(f"[Aviso] Não foi possível iniciar serviço RDS local: {e}")

    # Inicia a monitorização em background como thread daemon
    bg_thread = threading.Thread(target=worker_loop, daemon=True)
    bg_thread.start()

    # O run() tem de ser chamado na main thread (loop de eventos do Windows)
    icon.run()


if __name__ == "__main__":
    setup_tray()
