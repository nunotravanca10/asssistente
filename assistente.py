import os
import sys
import subprocess

# Se o script for iniciado pelo Python global (ex: botão Run do editor) e não for um .exe (PyInstaller),
# reexecuta automaticamente usando o Python do ambiente virtual (.venv) do projeto.
if not getattr(sys, "frozen", False):
    _VENV_PYTHON = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "Scripts", "python.exe")
    if os.path.exists(_VENV_PYTHON) and os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(_VENV_PYTHON):
        sys.exit(subprocess.call([_VENV_PYTHON, *sys.argv]))

import json
import atexit
import datetime
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox
import requests
from msal import PublicClientApplication, SerializableTokenCache
from google import genai
from winotify import Notification
import logging

log = logging.getLogger("assistente")

# --- CAMINHOS E CONFIGURAÇÃO ---
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

from env_local import load_env_file

load_env_file(os.path.join(BASE_DIR, ".env"))

CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
WEEKLY_HTML_FILE = os.path.join(BASE_DIR, "resumo_semanal.html")
# Nota: "offline_access" é reservado no MSAL e adicionado automaticamente
SCOPES = ["Mail.Read", "Calendars.Read"]
GEMINI_MODELS = (
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.7-flash",
)


def load_config() -> dict:
    """Carrega a configuração guardada em config.json ou variáveis de ambiente."""
    cfg = {
        "client_id": os.getenv("MS_CLIENT_ID", "9ab72bf0-3818-4288-ad97-36643216959d"),
        "tenant_id": os.getenv("MS_TENANT_ID", "cac9d721-bc98-451f-a08a-027629656a91"),
        "gemini_api_key": os.getenv("GEMINI_API_KEY", ""),
    }
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                for key in cfg:
                    if saved.get(key):
                        cfg[key] = saved[key]
        except Exception:
            pass
    return cfg


def save_config(cfg: dict):
    """Guarda a configuração no ficheiro config.json."""
    clean_cfg = {
        "client_id": cfg.get("client_id", ""),
        "tenant_id": cfg.get("tenant_id", ""),
        "gemini_api_key": cfg.get("gemini_api_key", ""),
    }
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(clean_cfg, f, indent=2, ensure_ascii=False)


def ask_credentials_dialog(current_cfg: dict | None = None) -> dict | None:
    """Abre uma janela gráfica para introduzir o Client ID, Tenant ID e Gemini API Key."""
    cfg = current_cfg or load_config()
    result_data = {}

    root = tk.Tk()
    root.title("Configuração - Assistente Microsoft 365 & Gemini")
    root.resizable(False, False)

    # Centrar a janela no ecrã
    width, height = 480, 270
    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    x = (screen_w - width) // 2
    y = (screen_h - height) // 2
    root.geometry(f"{width}x{height}+{x}+{y}")
    root.attributes("-topmost", True)

    frame = ttk.Frame(root, padding=20)
    frame.pack(fill="both", expand=True)

    ttk.Label(
        frame,
        text="Introduza as credenciais do Microsoft Entra ID (Azure) e Gemini:",
        font=("Segoe UI", 10, "bold"),
    ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

    # Client ID
    ttk.Label(frame, text="Client ID (App ID):").grid(row=1, column=0, sticky="w", pady=6)
    client_id_var = tk.StringVar(value=cfg.get("client_id", ""))
    entry_client = ttk.Entry(frame, textvariable=client_id_var, width=44)
    entry_client.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=6)

    # Tenant ID
    ttk.Label(frame, text="Tenant ID:").grid(row=2, column=0, sticky="w", pady=6)
    tenant_id_var = tk.StringVar(value=cfg.get("tenant_id", ""))
    entry_tenant = ttk.Entry(frame, textvariable=tenant_id_var, width=44)
    entry_tenant.grid(row=2, column=1, sticky="ew", padx=(10, 0), pady=6)

    # Gemini API Key
    ttk.Label(frame, text="Gemini API Key:").grid(row=3, column=0, sticky="w", pady=6)
    gemini_key_var = tk.StringVar(value=cfg.get("gemini_api_key", ""))
    entry_gemini = ttk.Entry(frame, textvariable=gemini_key_var, width=44, show="*")
    entry_gemini.grid(row=3, column=1, sticky="ew", padx=(10, 0), pady=6)

    def on_save(event=None):
        c_id = client_id_var.get().strip()
        t_id = tenant_id_var.get().strip()
        g_key = gemini_key_var.get().strip()

        if not c_id or not t_id or not g_key:
            messagebox.showwarning(
                "Campos Obrigatórios",
                "Por favor, preencha o Client ID, o Tenant ID e a Gemini API Key (em https://aistudio.google.com/app/apikey).",
                parent=root,
            )
            return

        result_data["client_id"] = c_id
        result_data["tenant_id"] = t_id
        result_data["gemini_api_key"] = g_key
        save_config(result_data)
        root.destroy()

    def on_cancel():
        root.destroy()

    btn_frame = ttk.Frame(frame)
    btn_frame.grid(row=4, column=0, columnspan=2, pady=(18, 0), sticky="e")

    ttk.Button(btn_frame, text="Cancelar", command=on_cancel).pack(side="right", padx=(8, 0))
    ttk.Button(btn_frame, text="Guardar e Continuar", command=on_save).pack(side="right")

    root.bind("<Return>", on_save)
    (entry_gemini if (cfg.get("client_id") and cfg.get("tenant_id")) else entry_client).focus_set()
    root.mainloop()

    return result_data if result_data else None


def get_valid_config() -> dict | None:
    """Obtém a configuração ou abre a caixa de diálogo se faltar o Client ID / Tenant ID / Gemini Key."""
    cfg = load_config()
    force_dialog = "--config" in sys.argv
    if (
        force_dialog
        or not cfg.get("client_id")
        or not cfg.get("tenant_id")
        or not cfg.get("gemini_api_key")
        or cfg.get("client_id") == "TEU_CLIENT_ID_AQUI"
        or cfg.get("tenant_id") == "TEU_TENANT_ID_AQUI"
    ):
        cfg = ask_credentials_dialog(cfg)
    return cfg


def show_notification(title: str, msg: str):
    """Mostra uma notificação nativa no Windows."""
    try:
        toast = Notification(app_id="Assistente Gemini", title=title, msg=msg, duration="short")
        toast.show()
    except Exception as e:
        print(f"[Notificação] {title}: {msg} (Erro toast: {e})")


# --- AUTENTICAÇÃO MICROSOFT GRAPH ---
def get_access_token(client_id: str, tenant_id: str):
    authority = f"https://login.microsoftonline.com/{tenant_id}"
    cache_file = os.path.join(BASE_DIR, "token_cache.bin")
    cache = SerializableTokenCache()

    if os.path.exists(cache_file):
        with open(cache_file, "r", encoding="utf-8") as f:
            cache.deserialize(f.read())

    def _save_cache():
        if cache.has_state_changed:
            with open(cache_file, "w", encoding="utf-8") as f:
                f.write(cache.serialize())

    atexit.register(_save_cache)

    app = PublicClientApplication(client_id, authority=authority, token_cache=cache)
    accounts = app.get_accounts()

    if accounts:
        result = app.acquire_token_silent(SCOPES, account=accounts[0])
        if result and "access_token" in result:
            _save_cache()
            return result["access_token"]

    result = app.acquire_token_interactive(scopes=SCOPES, port=8400)
    if "access_token" not in result:
        print("Erro na autenticação MSAL:", result.get("error_description", result))
    _save_cache()
    return result.get("access_token")


# --- RECOLHA DE DADOS DO GRAPH API (EMAILS DE HOJE EM TODAS AS PASTAS/SUBPASTAS + AGENDA 7 DIAS) ---
def _get_folder_map(token: str) -> dict[str, str]:
    """Obtém o mapa {folder_id: nome_da_pasta} incluindo todas as pastas e subpastas."""
    headers = {"Authorization": f"Bearer {token}"}
    folder_map = {}

    def _scan_folders(url: str, parent_prefix: str = ""):
        while url:
            resp = requests.get(url, headers=headers, timeout=15)
            if not resp.ok:
                break
            data = resp.json()
            for f in data.get("value", []):
                fid = f.get("id")
                fname = f.get("displayName", "Pasta")
                # Não juntar "Caixa de Entrada/" ao nome das subpastas para manter Caixa de Entrada separada
                if parent_prefix and parent_prefix.lower() not in ("caixa de entrada", "inbox"):
                    full_name = f"{parent_prefix}/{fname}"
                else:
                    full_name = fname
                if fid:
                    folder_map[fid] = full_name
                if f.get("childFolderCount", 0) > 0 and fid:
                    child_url = f"https://graph.microsoft.com/v1.0/me/mailFolders/{fid}/childFolders?$top=100&$select=id,displayName,childFolderCount"
                    _scan_folders(child_url, full_name)
            url = data.get("@odata.nextLink")

    try:
        _scan_folders("https://graph.microsoft.com/v1.0/me/mailFolders?$top=100&$select=id,displayName,childFolderCount")
    except Exception:
        pass
    return folder_map


def fetch_graph_data(token, days: int = 7):
    headers = {"Authorization": f"Bearer {token}"}
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    start_str = now_utc.isoformat()
    end_str = (now_utc + datetime.timedelta(days=days)).isoformat()

    # Início do dia de hoje (00:00 hora local convertida para UTC)
    today_start_local = datetime.datetime.now().astimezone().replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    today_start_utc = today_start_local.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Mapa de todas as pastas e subpastas para identificar onde está cada email e filtrar Lixo/Rascunhos/Enviados
    folder_map = _get_folder_map(token)
    excluded_keywords = {
        "itens enviados", "sent items",
        "itens eliminados", "deleted items",
        "rascunhos", "drafts",
        "email de lixo", "e-mail de lixo", "junk email",
        "caixa de saída", "outbox", "a enviar",
        "problemas de sincronização", "conversation history", "histórico de conversações",
    }

    # 1. Obter todos os emails recebidos hoje em TODAS as pastas e subpastas (/me/messages)
    mail_url = (
        "https://graph.microsoft.com/v1.0/me/messages"
        f"?$filter=receivedDateTime ge {today_start_utc} and isDraft eq false"
        "&$orderby=receivedDateTime desc"
        "&$top=150"
        "&$select=subject,sender,bodyPreview,receivedDateTime,isRead,webLink,parentFolderId"
    )
    mail_resp = requests.get(mail_url, headers=headers, timeout=15)
    if not mail_resp.ok:
        log.warning("Graph: falha ao obter emails (HTTP %s): %s", mail_resp.status_code, mail_resp.text[:200])
    raw_mails = mail_resp.json().get("value", []) if mail_resp.ok else []

    mail_res = []
    for m in raw_mails:
        pf_id = m.get("parentFolderId", "")
        folder_name = folder_map.get(pf_id, "Caixa de Entrada")
        # Ignora emails na pasta de Enviados, Eliminados ou Rascunhos
        base_folder_lower = folder_name.split("/")[0].strip().lower()
        if base_folder_lower in excluded_keywords:
            continue
        m["folderName"] = folder_name
        mail_res.append(m)

    # 2. Obter eventos de TODOS os calendários para os próximos 10 dias (incluindo o dia de hoje completo)
    start_cal_utc = today_start_utc
    end_cal_utc = (today_start_local + datetime.timedelta(days=max(days, 10))).astimezone(
        datetime.timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    cal_headers = {
        "Authorization": f"Bearer {token}",
        "Prefer": 'outlook.timezone="GMT Standard Time"',
    }

    cal_res = []
    seen_event_ids = set()

    # Listar todos os calendários da conta para não falhar subcalendários
    cals_resp = requests.get(
        "https://graph.microsoft.com/v1.0/me/calendars?$select=id,name",
        headers=headers,
        timeout=15,
    )
    calendars = cals_resp.json().get("value", []) if cals_resp.ok else [{"id": None, "name": "Calendário"}]

    for cal in calendars:
        cid = cal.get("id")
        cname = cal.get("name", "Calendário")
        if cid:
            cal_url = f"https://graph.microsoft.com/v1.0/me/calendars/{cid}/calendarView"
        else:
            cal_url = "https://graph.microsoft.com/v1.0/me/calendarView"

        cal_resp = requests.get(
            cal_url,
            headers=cal_headers,
            params={
                "startDateTime": start_cal_utc,
                "endDateTime": end_cal_utc,
                "$top": "50",
                "$orderby": "start/dateTime",
                "$select": "id,subject,start,end,location,isAllDay",
            },
            timeout=15,
        )
        if cal_resp.ok:
            for ev in cal_resp.json().get("value", []):
                ev_id = ev.get("id") or f"{ev.get('subject')}_{(ev.get('start') or {}).get('dateTime')}"
                if ev_id not in seen_event_ids:
                    seen_event_ids.add(ev_id)
                    ev["calendarName"] = cname
                    cal_res.append(ev)

    cal_res.sort(key=lambda e: (e.get("start") or {}).get("dateTime", ""))

    return mail_res, cal_res


# --- RECOLHA DE OCORRÊNCIAS DO INFRACONTROL (MINHAS + GRUPO INFOR) ---
INFRACONTROL_URL = "https://online.infracontrol.com/Services/v8/Service.asmx"
INFRACONTROL_LOGIN = {
    "System": os.getenv("INFRACONTROL_SYSTEM", "CM Benavente"),
    "Username": os.getenv("INFRACONTROL_USER", ""),
    "Password": os.getenv("INFRACONTROL_PASS", ""),
}
INFRACONTROL_USER_EMAIL = "nuno.oliveira@cm-benavente.pt"


def fetch_infracontrol_issues(user_email: str = INFRACONTROL_USER_EMAIL) -> list[dict]:
    """Obtém as ocorrências ativas do Infracontrol atribuídas ao Nuno e as por atribuir do Grupo INFOR."""
    import xml.etree.ElementTree as ET

    soap_body = f"""<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
  <soap:Body>
    <ListActiveIssues xmlns="http://infracontrol.com/services/v8">
      <login>
        <System>{INFRACONTROL_LOGIN["System"]}</System>
        <Username>{INFRACONTROL_LOGIN["Username"]}</Username>
        <Password>{INFRACONTROL_LOGIN["Password"]}</Password>
      </login>
    </ListActiveIssues>
  </soap:Body>
</soap:Envelope>"""

    try:
        resp = requests.post(
            INFRACONTROL_URL,
            data=soap_body.encode("utf-8"),
            headers={
                "Content-Type": "text/xml; charset=utf-8",
                "SOAPAction": "http://infracontrol.com/services/v8/ListActiveIssues",
            },
            timeout=18,
        )
        if not resp.ok:
            log.warning("Infracontrol: HTTP %s ao listar ocorrências (credenciais em INFRACONTROL_USER/PASS?)", resp.status_code)
            return []

        root = ET.fromstring(resp.text)
        ns = {"n": "http://infracontrol.com/services/v8"}
        issues = []
        target_email = user_email.lower().strip()

        for item in root.findall(".//n:Issue", ns):
            ug = (item.findtext("n:UserGroup", "", ns) or "").strip()
            ack = (item.findtext("n:AcknowledgedBy", "", ns) or "").strip()
            ack_lower = ack.lower()

            is_mine = target_email in ack_lower
            is_infor_unassigned = ("INFOR" in ug.upper()) and not ack

            if not (is_mine or is_infor_unassigned):
                continue

            iid = (item.findtext("n:IssueId", "", ns) or "").strip()
            title = (item.findtext("n:Title", "", ns) or "Sem categoria").strip()
            desc = (item.findtext("n:Description", "", ns) or "").strip()
            status_txt = (item.findtext("n:Status/n:Text", "", ns) or "Ativa").strip()
            prio_txt = (item.findtext("n:Priority/n:Text", "", ns) or "Normal").strip()
            created_raw = (item.findtext("n:CreatedUtc", "", ns) or "").strip()
            deadline_raw = (item.findtext("n:DeadlineUtc", "", ns) or "").strip()

            def _tx(path: str) -> str:
                return (item.findtext(path, "", ns) or "").strip()

            def _fmt_dt(s: str) -> str:
                return f"{s[8:10]}/{s[5:7]}/{s[0:4]} {s[11:16]}" if len(s) >= 16 and s[4] == "-" else ""

            def _fmt_iso(s: str) -> str:
                if len(s) >= 16 and s[4] == "-":
                    return f"{s[8:10]}/{s[5:7]}/{s[0:4]} {s[11:16]}"
                return s[:16] if s else "---"

            issues.append(
                {
                    "id": iid,
                    "scope": "minhas" if is_mine else "infor_livres",
                    "scopeLabel": "Minhas Ocorrências (Nuno)" if is_mine else "Grupo INFOR (Por Atribuir)",
                    "title": title,
                    "description": desc,
                    "shortDesc": (desc.replace("\r", " ").replace("\n", " ").strip()[:110] or title),
                    "status": status_txt,
                    "priority": prio_txt,
                    "acknowledgedBy": ack or "Por atribuir (Grupo INFOR)",
                    "userGroup": ug or "INFOR",
                    "createdRaw": created_raw,
                    "created": _fmt_iso(created_raw),
                    "deadline": _fmt_iso(deadline_raw) if deadline_raw else "---",
                    # --- ticket completo (janela de duplo clique no painel) ---
                    "category": _tx("n:Category"),
                    "typeText": _tx("n:Type/n:Text"),
                    "action": _tx("n:Action"),
                    "acknowledged": _fmt_dt(_tx("n:AcknowledgedUtc")),
                    "incident": _fmt_dt(_tx("n:IncidentUtc")),
                    "lastModified": _fmt_dt(_tx("n:LastModifiedUtc")),
                    "pendingUntil": _fmt_dt(_tx("n:PendingUntilUtc")),
                    "isPublic": _tx("n:Public").lower() == "true",
                    "confidential": _tx("n:Confidential").lower() == "true",
                    "dataProtection": _tx("n:DataProtectionClassificationStatus"),
                    "itemGroup": _tx("n:ItemGroup"),
                    "note": _tx("n:Note"),
                    "location": {
                        "street": _tx("n:Location/n:StreetName"),
                        "number": _tx("n:Location/n:StreetNumber"),
                        "city": _tx("n:Location/n:City"),
                        "lat": _tx("n:Location/n:Coordinate/n:X"),
                        "lon": _tx("n:Location/n:Coordinate/n:Y"),
                    },
                }
            )

        # Ordenar: Minhas primeiro, depois por data de criação decrescente
        issues.sort(key=lambda x: (0 if x["scope"] == "minhas" else 1, x.get("createdRaw", "")), reverse=False)
        minhas = sorted([x for x in issues if x["scope"] == "minhas"], key=lambda x: x.get("createdRaw", ""), reverse=True)
        livres = sorted([x for x in issues if x["scope"] != "minhas"], key=lambda x: x.get("createdRaw", ""), reverse=True)
        return minhas + livres
    except Exception as e:
        log.exception("Infracontrol: erro ao obter ocorrências")
        return []


# --- METEOROLOGIA (OPEN-METEO) ---
WMO_WEATHER_MAP = {
    0: ("Céu Limpo", "☀️"),
    1: ("Pouco Nublado", "🌤️"),
    2: ("Parcialmente Nublado", "⛅"),
    3: ("Nublado", "☁️"),
    45: ("Nevoeiro", "🌫️"),
    48: ("Nevoeiro com Geada", "🌫️"),
    51: ("Chuvisco Fraco", "🌦️"),
    53: ("Chuvisco Moderado", "🌦️"),
    55: ("Chuvisco Intenso", "🌧️"),
    61: ("Chuva Fraca", "🌦️"),
    63: ("Chuva Moderada", "🌧️"),
    65: ("Chuva Forte", "🌧️"),
    71: ("Queda de Neve Fraca", "❄️"),
    73: ("Queda de Neve Moderada", "❄️"),
    75: ("Queda de Neve Forte", "❄️"),
    80: ("Aguaceiros Fracos", "🌦️"),
    81: ("Aguaceiros Moderados", "🌧️"),
    82: ("Aguaceiros Fortes", "⛈️"),
    95: ("Trovoada", "⛈️"),
    96: ("Trovoada com Granizo", "⛈️"),
    99: ("Trovoada Forte", "⛈️"),
}


def _wmo_info(code: int | None) -> tuple[str, str]:
    if code is None:
        return ("Estável", "🌤️")
    return WMO_WEATHER_MAP.get(int(code), ("Nublado", "⛅"))


def _wind_dir_cardinal(deg: float | None) -> str:
    if deg is None:
        return "N"
    dirs = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSO", "SO", "OSO", "O", "ONO", "NO", "NNO"]
    return dirs[int((float(deg) + 11.25) // 22.5) % 16]


def fetch_weather_data(lat: float = 38.9819, lon: float = -8.8108, location_name: str = "Benavente") -> dict:
    """Obtém a meteorologia completa (atual, horária, 10 dias, UV, nascer/pôr do sol e qualidade do ar) via Open-Meteo."""
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,surface_pressure,wind_speed_10m,wind_direction_10m"
        "&hourly=temperature_2m,precipitation_probability,weather_code,wind_speed_10m,dew_point_2m,visibility,uv_index"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max,sunrise,sunset,uv_index_max"
        "&forecast_days=10&timezone=Europe%2FLisbon"
    )
    aqi_url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={lat}&longitude={lon}"
        "&current=european_aqi,pm10,pm2_5,grass_pollen,olive_pollen&timezone=Europe%2FLisbon"
    )
    weekdays_pt = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
    try:
        r = requests.get(url, timeout=10)
        if r.status_code != 200:
            log.warning("Meteorologia: HTTP %s do Open-Meteo", r.status_code)
            return {}
        raw = r.json()
        cur = raw.get("current", {})
        c_cond, c_icon = _wmo_info(cur.get("weather_code"))

        aqi_val = None  # None = sem dados (nunca inventar um valor)
        try:
            ra = requests.get(aqi_url, timeout=5)
            if ra.status_code == 200:
                acur = ra.json().get("current", {})
                if acur.get("european_aqi") is not None:
                    aqi_val = int(round(acur["european_aqi"]))
            else:
                log.warning("Qualidade do ar: HTTP %s do Open-Meteo", ra.status_code)
        except Exception as e:
            log.warning("Qualidade do ar indisponível: %s", e)

        if aqi_val is None:
            aqi_label = "Indisponível"
            aqi_desc = "Sem dados de qualidade do ar neste momento."
        elif aqi_val <= 25:
            aqi_label = "Boa"
            aqi_desc = "A qualidade do ar é excelente e ideal para atividades ao ar livre sem restrições."
        elif aqi_val <= 50:
            aqi_label = "Razoável"
            aqi_desc = "A qualidade do ar é aceitável; sem risco significativo para a população em geral."
        elif aqi_val <= 75:
            aqi_label = "Moderada"
            aqi_desc = "A qualidade do ar é aceitável; contudo, poderá existir preocupação moderada para pessoas muito sensíveis."
        else:
            aqi_label = "Fraca"
            aqi_desc = "Recomenda-se reduzir esforços prolongados ao ar livre caso sinta sintomas respiratórios."

        hourly = raw.get("hourly", {})
        h_times = hourly.get("time", [])
        h_temps = hourly.get("temperature_2m", [])
        h_probs = hourly.get("precipitation_probability", [])
        h_codes = hourly.get("weather_code", [])
        h_winds = hourly.get("wind_speed_10m", [])
        h_dew = hourly.get("dew_point_2m", [])
        h_vis = hourly.get("visibility", [])
        h_uv = hourly.get("uv_index", [])

        now_hour_prefix = datetime.datetime.now().strftime("%Y-%m-%dT%H")
        cur_idx = 0
        for idx, t_str in enumerate(h_times):
            if t_str.startswith(now_hour_prefix):
                cur_idx = idx
                break

        dew_point = h_dew[cur_idx] if cur_idx < len(h_dew) else None
        vis_km = round(h_vis[cur_idx] / 1000.0, 1) if cur_idx < len(h_vis) and h_vis[cur_idx] is not None else None
        uv_now = round(h_uv[cur_idx]) if cur_idx < len(h_uv) and h_uv[cur_idx] is not None else None

        daily = raw.get("daily", {})
        d_dates = daily.get("time", [])
        d_codes = daily.get("weather_code", [])
        d_max = daily.get("temperature_2m_max", [])
        d_min = daily.get("temperature_2m_min", [])
        d_psum = daily.get("precipitation_sum", [])
        d_pprob = daily.get("precipitation_probability_max", [])
        d_wind = daily.get("wind_speed_10m_max", [])
        d_sunrise = daily.get("sunrise", [])
        d_sunset = daily.get("sunset", [])
        d_uvmax = daily.get("uv_index_max", [])

        sunrise_today = d_sunrise[0][11:16] if d_sunrise and len(d_sunrise[0]) >= 16 else None
        sunset_today = d_sunset[0][11:16] if d_sunset and len(d_sunset[0]) >= 16 else None

        current_data = {
            "temp": cur.get("temperature_2m", 0),
            "apparent_temp": cur.get("apparent_temperature", 0),
            "humidity": cur.get("relative_humidity_2m", 0),
            "wind_speed": cur.get("wind_speed_10m", 0),
            "wind_dir": _wind_dir_cardinal(cur.get("wind_direction_10m")),
            "pressure": round(cur["surface_pressure"]) if cur.get("surface_pressure") is not None else None,
            "dew_point": round(dew_point, 1) if dew_point is not None else None,
            "visibility_km": vis_km,
            "uv_index": uv_now,
            "sunrise": sunrise_today,
            "sunset": sunset_today,
            "aqi": aqi_val,
            "aqi_label": aqi_label,
            "aqi_desc": aqi_desc,
            "precipitation": cur.get("precipitation", 0.0),
            "weather_code": cur.get("weather_code", 0),
            "condition": c_cond,
            "icon": c_icon,
        }

        hours_by_date = {}
        for idx, t_str in enumerate(h_times):
            if len(t_str) < 16:
                continue
            d_key = t_str[:10]
            hr_key = t_str[11:16]
            hc, hi = _wmo_info(h_codes[idx] if idx < len(h_codes) else 0)
            hours_by_date.setdefault(d_key, []).append(
                {
                    "time": hr_key,
                    "temp": h_temps[idx] if idx < len(h_temps) else 0,
                    "rain_prob": h_probs[idx] if idx < len(h_probs) else 0,
                    "wind": h_winds[idx] if idx < len(h_winds) else 0,
                    "condition": hc,
                    "icon": hi,
                }
            )

        daily_list = []
        for i, dt_str in enumerate(d_dates):
            try:
                dt_obj = datetime.date.fromisoformat(dt_str)
                wd = weekdays_pt[dt_obj.weekday()]
                dd = dt_obj.strftime("%d")
                label = "Hoje" if i == 0 else f"{wd} {dd}"
            except Exception:
                label = dt_str
            dc, di = _wmo_info(d_codes[i] if i < len(d_codes) else 0)
            daily_list.append(
                {
                    "date": dt_str,
                    "label": label,
                    "temp_max": d_max[i] if i < len(d_max) else 0,
                    "temp_min": d_min[i] if i < len(d_min) else 0,
                    "rain_mm": d_psum[i] if i < len(d_psum) else 0.0,
                    "rain_prob": d_pprob[i] if i < len(d_pprob) else 0,
                    "wind_max": d_wind[i] if i < len(d_wind) else 0,
                    "sunrise": d_sunrise[i][11:16] if i < len(d_sunrise) and len(d_sunrise[i]) >= 16 else sunrise_today,
                    "sunset": d_sunset[i][11:16] if i < len(d_sunset) and len(d_sunset[i]) >= 16 else sunset_today,
                    "uv_max": round(d_uvmax[i], 1) if i < len(d_uvmax) and d_uvmax[i] is not None else uv_now,
                    "condition": dc,
                    "icon": di,
                    "hours": hours_by_date.get(dt_str, []),
                }
            )

        return {
            "location": location_name,
            "lat": lat,
            "lon": lon,
            "updated_at": datetime.datetime.now().strftime("%H:%M WET"),
            "current": current_data,
            "daily": daily_list,
        }
    except Exception as e:
        print(f"[Weather] Aviso ao obter meteorologia: {e}")
        return {}



# --- PROCESSAMENTO COM GEMINI ---
def _fallback_analysis(emails, events, infracontrol=None) -> tuple[list[str], str]:
    """Gera sempre tarefas, síntese executiva e resumo individual por email caso a quota do Gemini seja atingida."""
    infracontrol = infracontrol or []
    minhas_ic = [i for i in infracontrol if i.get("scope") == "minhas"]
    folders = {}
    unread_count = 0
    for m in emails:
        fname = m.get("folderName", "Caixa de Entrada")
        folders[fname] = folders.get(fname, 0) + 1
        if not m.get("isRead", True):
            unread_count += 1
        if not m.get("ai_summary"):
            prev = (m.get("bodyPreview") or "").replace("\r", " ").replace("\n", " ").strip()
            m["ai_summary"] = prev if prev else f"Email sobre '{m.get('subject', '(Sem assunto)')}'."

    top_folders = ", ".join(f"{k} ({v})" for k, v in sorted(folders.items(), key=lambda x: -x[1])[:4])
    summary = (
        f"Foram recebidos hoje {len(emails)} emails ({unread_count} não lidos) distribuídos por {len(folders)} pastas "
        f"({top_folders}), existem {len(minhas_ic)} ocorrências ativas atribuídas a ti no Infracontrol "
        f"e {len(events)} eventos agendados para os próximos 7 dias."
    )

    actions = []
    for ic in minhas_ic[:2]:
        actions.append(f"[Infracontrol #{ic['id']}] {ic['title']}: {ic['shortDesc'][:65]}")

    # Priorizar emails não lidos ou pedidos de aprovação
    for m in emails:
        subj = (m.get("subject") or "").strip()
        folder = m.get("folderName", "Caixa de Entrada")
        if not m.get("isRead", True) or "aprova" in (m.get("bodyPreview") or "").lower() or "fw:" in subj.lower():
            act = f"[{folder}] Rever: {subj[:65]}"
            if act not in actions:
                actions.append(act)
        if len(actions) >= 6:
            break

    if not actions:
        for m in emails[:4]:
            subj = (m.get("subject") or "(Sem assunto)").strip()
            folder = m.get("folderName", "Caixa de Entrada")
            actions.append(f"[{folder}] Verificar: {subj[:65]}")

    return actions, summary


def analyze_with_gemini(emails, events, gemini_api_key: str, infracontrol=None) -> tuple[list[str], str]:
    infracontrol = infracontrol or []
    # Preenche resumo base individual para cada email
    for m in emails:
        prev = (m.get("bodyPreview") or "").replace("\r", " ").replace("\n", " ").strip()
        m["ai_summary"] = prev if prev else f"Mensagem recebida na pasta {m.get('folderName', 'Caixa de Entrada')}."

    if not gemini_api_key:
        return _fallback_analysis(emails, events, infracontrol)

    # Enviar apenas os campos essenciais ao Gemini para ser rápido e não exceder limites de tokens
    compact_emails = [
        {
            "idx": i,
            "folder": m.get("folderName", "Caixa de Entrada"),
            "from": (m.get("sender", {}).get("emailAddress", {}).get("name") or ""),
            "subject": m.get("subject", ""),
            "preview": (m.get("bodyPreview") or "")[:200],
            "unread": not m.get("isRead", True),
        }
        for i, m in enumerate(emails[:40])
    ]
    minhas_ic = [
        {"id": ic["id"], "categoria": ic["title"], "descricao": ic["shortDesc"], "criado": ic["created"]}
        for ic in infracontrol
        if ic.get("scope") == "minhas"
    ]

    # limite de tempo por pedido (ms): sem isto um modelo sem resposta bloqueava o ciclo para sempre
    ai_client = genai.Client(api_key=gemini_api_key, http_options={"timeout": 45000})
    prompt = f"""
    Analisa os seguintes {len(emails)} emails recebidos hoje (organizados por pastas), as {len(minhas_ic)} ocorrências ativas no Infracontrol atribuídas ao Nuno e os eventos da semana.
    1. Extrai 4 a 6 tarefas ou avisos mais importantes e acionáveis na chave "actions" (indica a pasta ou [Infracontrol #ID] entre parênteses retos).
    2. Escreve um resumo executivo completo (2 a 3 frases em português) na chave "summary" (mencionando emails, agenda e ocorrências Infracontrol).
    3. Na chave "email_summaries", cria um dicionário onde a chave é o índice ("0", "1", ...) e o valor é um resumo claro em 1 a 2 frases em português do que trata esse email e o que é preciso fazer.
    Formata a resposta estritamente em JSON com as chaves:
      - "actions": lista de strings
      - "summary": string
      - "email_summaries": objeto {{"0": "resumo...", "1": "resumo..."}}

    Minhas ocorrências ativas no Infracontrol:
    {json.dumps(minhas_ic, ensure_ascii=False)}

    Eventos da semana:
    {json.dumps(events, ensure_ascii=False)}

    Emails de hoje:
    {json.dumps(compact_emails, ensure_ascii=False)}
    """

    response = None
    for model_name in GEMINI_MODELS:
        try:
            response = ai_client.models.generate_content(
                model=model_name,
                contents=prompt,
                config={"response_mime_type": "application/json"},
            )
            break
        except Exception as e:
            log.warning("Gemini: modelo %s falhou: %s", model_name, e)
            continue

    if not response:
        log.error("Gemini: todos os modelos falharam; a usar análise local (verifica a chave e os nomes em GEMINI_MODELS)")
        return _fallback_analysis(emails, events, infracontrol)

    try:
        data = json.loads(response.text)
        email_sums = data.get("email_summaries") or {}
        if isinstance(email_sums, dict):
            for idx_str, sum_text in email_sums.items():
                try:
                    idx = int(idx_str)
                    if 0 <= idx < len(emails) and sum_text:
                        emails[idx]["ai_summary"] = str(sum_text).strip()
                except Exception:
                    pass
        actions = data.get("actions") or []
        summary = data.get("summary") or ""
        if not actions or not summary:
            fb_actions, fb_summary = _fallback_analysis(emails, events, infracontrol)
            actions = actions or fb_actions
            summary = summary or fb_summary
        return actions, summary
    except Exception:
        log.exception("Gemini: resposta inválida; a usar análise local")
        return _fallback_analysis(emails, events, infracontrol)


def check_cmb_network() -> dict:
    """Verifica com precisão se a máquina está ligada à rede interna CMB (localmente ou via VPN)."""
    import socket

    local_ip = "127.0.0.1"
    in_cmb = False

    # 1. Determina a interface utilizada para alcançar os nós centrais CMB (Cluster Nutanix 10.14.1.110)
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.14.1.110", 445))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            s.close()
        except Exception:
            local_ip = "127.0.0.1"

    # Se o IP de saída para a rede CMB for da rede municipal (10.14.x.x) ou túnel VPN (10.0.x.x)
    if local_ip.startswith("10.14.") or local_ip.startswith("10.0."):
        # Testa conectividade TCP real rápida (Cluster Nutanix SMB 445 ou FAZ HTTPS 443)
        for host, port in [("10.14.1.110", 445), ("10.14.1.14", 443)]:
            try:
                test_s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                test_s.settimeout(0.7)
                res = test_s.connect_ex((host, port))
                test_s.close()
                if res == 0:
                    in_cmb = True
                    break
            except Exception:
                pass
    else:
        # Fora da rede CMB (ex: 192.168.x.x doméstica) - teste rápido aos mesmos nós caso haja roteamento sem IP direto
        try:
            test_s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            test_s.settimeout(0.5)
            res = test_s.connect_ex(("10.14.1.110", 445))
            test_s.close()
            if res == 0:
                in_cmb = True
        except Exception:
            pass

    net_label = f"Rede Municipal CMB / VPN ({local_ip})" if in_cmb else f"Rede Doméstica · Sem VPN ({local_ip})"
    return {
        "in_cmb_network": in_cmb,
        "local_ip": local_ip,
        "network_label": net_label,
    }



def load_windows_servers_data(base_dir):
    """Carrega o resumo consolidado da Consola Web Windows Servers V3 (Semaphore UI)."""
    win_dir = os.path.join(base_dir, "consola_win_servers")
    db_path = os.path.join(win_dir, "semaphore_win.db")
    cfg_path = os.path.join(win_dir, "config_email.json")
    state_path = os.path.join(win_dir, "estado_windows_updates.json")

    data = {
        "servers": [],
        "tasks": [],
        "config": {},
        "state": {},
        "stats": {
            "total_servers": 0,
            "online_servers": 0,
            "servers_with_updates": 0,
            "total_pending_updates": 0,
            "last_audit": "N/D"
        }
    }

    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                data["config"] = json.load(f)
            # Nunca embutir segredos no HTML gerado
            for k in ("smtp_pass", "password", "api_key"):
                data["config"].pop(k, None)
        except Exception:
            pass

    if os.path.exists(state_path):
        try:
            with open(state_path, "r", encoding="utf-8") as f:
                data["state"] = json.load(f)
        except Exception:
            pass

    if os.path.exists(db_path):
        try:
            import sqlite3
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            c = conn.cursor()
            c.execute("SELECT * FROM servers ORDER BY hostname")
            for r in c.fetchall():
                d = dict(r)
                try:
                    d["pending_list"] = json.loads(d.get("pending_list") or "[]")
                except Exception:
                    d["pending_list"] = []
                data["servers"].append(d)

            c.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT 50")
            for r in c.fetchall():
                d = dict(r)
                try:
                    d["updates_summary"] = json.loads(d.get("updates_summary") or "[]")
                except Exception:
                    d["updates_summary"] = []
                data["tasks"].append(d)
            conn.close()
        except Exception:
            pass

    s_list = data["servers"]
    data["stats"]["total_servers"] = len(s_list)
    data["stats"]["online_servers"] = sum(1 for s in s_list if s.get("winrm") == "OK")
    data["stats"]["servers_with_updates"] = sum(1 for s in s_list if s.get("pending_updates", 0) > 0)
    data["stats"]["total_pending_updates"] = sum(s.get("pending_updates", 0) for s in s_list)
    if data["tasks"]:
        data["stats"]["last_audit"] = data["tasks"][0].get("start_time", "N/D")

    return data


def update_weekly_html(
    emails, events, actions, summary: str, infracontrol=None, weather=None, open_browser: bool = False
):
    """Atualiza o ficheiro resumo_semanal.html com os dados mais recentes da semana."""
    infracontrol = infracontrol or []
    weather = weather if weather is not None else fetch_weather_data()
    bundled_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    template_path = os.path.join(bundled_dir, "resumo_semanal.html")
    target_path = WEEKLY_HTML_FILE
    src_path = target_path if os.path.exists(target_path) else template_path
    if not os.path.exists(src_path):
        return

    net_status = check_cmb_network()
    now = datetime.datetime.now()
    end_week = now + datetime.timedelta(days=7)
    payload = {
        "in_cmb_network": net_status["in_cmb_network"],
        "local_ip": net_status["local_ip"],
        "network_label": net_status["network_label"],
        "week_range": f"Semana de {now.strftime('%d/%m/%Y')} a {end_week.strftime('%d/%m/%Y')}",
        "last_sync": now.strftime("%d/%m/%Y às %H:%M"),
        "summary": summary or "Resumo semanal atualizado com os teus emails, eventos do Microsoft 365 e ocorrências Infracontrol.",
        "actions": actions,
        "emails": emails,
        "events": events,
        "infracontrol": infracontrol,
        "weather": weather,
        "windows_servers": load_windows_servers_data(BASE_DIR),
    }

    with open(src_path, "r", encoding="utf-8") as f:
        html = f.read()

    import re
    replacement = f'<script id="weekly-data-script">\n    window.WEEKLY_DATA = {json.dumps(payload, ensure_ascii=False)};\n  </script>'
    html = re.sub(
        r'<script id="weekly-data-script">.*?</script>',
        lambda _: replacement,
        html,
        flags=re.DOTALL,
    )

    with open(target_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)

    if open_browser:
        open_web_browser(target_path)


def open_web_browser(html_path: str | None = None):
    """Abre o resumo_semanal.html na Web (num separador normal do browser predefinido)."""
    target = html_path or WEEKLY_HTML_FILE
    if os.path.exists(target):
        webbrowser.open(f"file:///{target.replace(os.sep, '/')}")


# --- DISPARO DE NOTIFICAÇÕES E ATUALIZAÇÃO DA PÁGINA WEB ---
_NOTIFIED_ACTIONS: set[str] = set()


def run_routine(open_web: bool = False):
    cfg = get_valid_config()
    if not cfg:
        print("Configuração cancelada pelo utilizador.")
        return

    try:
        token = get_access_token(cfg["client_id"], cfg["tenant_id"])
    except Exception as e:
        print(f"Erro ao iniciar autenticação com os dados fornecidos: {e}")
        cfg = ask_credentials_dialog(cfg)
        if not cfg:
            return
        token = get_access_token(cfg["client_id"], cfg["tenant_id"])

    if not token:
        show_notification("Assistente Gemini", "Erro ao autenticar no Microsoft 365")
        return

    emails, events = fetch_graph_data(token, days=7)
    infracontrol = fetch_infracontrol_issues()
    minhas_count = sum(1 for i in infracontrol if i.get("scope") == "minhas")
    print(
        f"[Microsoft 365 & Infracontrol] {len(emails)} emails hoje, "
        f"{len(events)} eventos na agenda e {minhas_count} ocorrências atribuídas ({len(infracontrol)} total INFOR)."
    )

    actions, summary = ([], "Sem emails recebidos hoje ou eventos registados para os próximos 7 dias.")
    if emails or events or infracontrol:
        actions, summary = analyze_with_gemini(emails, events, cfg.get("gemini_api_key", ""), infracontrol=infracontrol)

    update_weekly_html(
        emails,
        events,
        actions,
        summary,
        infracontrol=infracontrol,
        open_browser=open_web or ("--web" in sys.argv),
    )

    if not emails and not events and not infracontrol:
        show_notification("Assistente Gemini", "Sem emails recebidos hoje ou eventos para esta semana.")
        return

    for action in actions[:3]:
        print(f"[Tarefa Gemini] {action}")
        # Evita repetir a mesma notificação a cada ciclo de 5 minutos
        if action in _NOTIFIED_ACTIONS:
            continue
        _NOTIFIED_ACTIONS.add(action)
        show_notification(
            title="Lembrete / Tarefa Pendente",
            msg=action,
        )


if __name__ == "__main__":
    run_routine(open_web=True)
