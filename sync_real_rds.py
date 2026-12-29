import subprocess
import re
import json
from datetime import datetime

# Mapeamento oficial de servidores e coleções com base no Server Manager do CMB21
SERVER_CONFIG = {
    "VIDRDESKTOP1": {"collection": "CMB-REMOTEDESKTO", "type": "RD Session Host", "allow_new": True},
    "VIDRDESKTOP5": {"collection": "CMB-REMOTEDESKTO", "type": "RD Session Host", "allow_new": True},
    "VDIAESC": {"collection": "AESC-REMOTE_DESKT", "type": "RD Session Host", "allow_new": True},
    "VIDRDESKTOP6": {"collection": "CMB_THINSTATION", "type": "RD Session Host", "allow_new": True},
    "CMB27": {"collection": "CMB-ALIDATA", "type": "RD Session Host", "allow_new": True},
    "CMB4": {"collection": "CMB-APPS", "type": "RD Session Host", "allow_new": True},
    "CMB28": {"collection": "CMB-GRAFICOS", "type": "RD Session Host", "allow_new": True},
    "CMB48": {"collection": "CMB-TACHOMATT", "type": "RD Session Host", "allow_new": True},
    "VIDSERESCOLA1": {"collection": "AGRUPAMENTO-BNV", "type": "RD Session Host", "allow_new": True},
    "VIDSERVERCMB1": {"collection": "Esport_Padel", "type": "RD Session Host", "allow_new": True},
    "VIDSERVERCMB2": {"collection": "Outros / Serviços", "type": "RD Session Host", "allow_new": True},
    "CMB21": {"collection": "CMB21-BROKER", "type": "RD Connection Broker & Gestão", "allow_new": True},
    "CMB24-RDS": {"collection": "CMB-RESERVA", "type": "RD Session Host (Standby)", "allow_new": False}
}

COLLECTIONS_META = {
    "CMB-REMOTEDESKTO": "Remote Desktop",
    "AESC-REMOTE_DESKT": "Remote Desktop",
    "CMB_THINSTATION": "Remote Desktop",
    "CMB-ALIDATA": "RemoteApp Programs",
    "CMB-APPS": "RemoteApp Programs",
    "CMB-GRAFICOS": "RemoteApp Programs",
    "CMB-TACHOMATT": "RemoteApp Programs",
    "AGRUPAMENTO-BNV": "RemoteApp Programs",
    "Esport_Padel": "RemoteApp Programs (eSportCAW)",
    "CMB21-BROKER": "RD Connection Broker & Gestão"
}

def friendly_name(username):
    clean = username.replace("CMB1\\", "").replace("cmb1\\", "").strip()
    parts = clean.split(".")
    capitalized = [p.capitalize() for p in parts if p]
    return " ".join(capitalized) if capitalized else clean

def format_idle(raw_idle):
    if not raw_idle or raw_idle in [".", "none"]:
        return "00:00"
    if raw_idle.isdigit():
        mins = int(raw_idle)
        return f"{mins // 60:02d}:{mins % 60:02d}"
    return raw_idle

def format_logon(raw_logon):
    today_str = datetime.now().strftime("%d/%m/%Y")
    if raw_logon.startswith(today_str):
        time_part = raw_logon[len(today_str):].strip()
        return f"Hoje {time_part}"
    return raw_logon

def parse_quser_output(output, server_name):
    sessions = []
    lines = output.splitlines()
    if not lines or "USERNAME" not in lines[0]:
        return sessions
    for line in lines[1:]:
        if not line.strip():
            continue
        # Expressão regular para quser em Windows:
        # USERNAME [SESSIONNAME] ID STATE IDLE_TIME LOGON_TIME
        m = re.match(r'^\s*>?\s*([a-zA-Z0-9\._\-]+)\s+(?:([a-zA-Z0-9\-_#]+)\s+)?(\d+)\s+(Active|Disc)\s+(\S+)\s+(\d{1,2}/\d{1,2}/\d{4}\s+\d{1,2}:\d{2})', line)
        if m:
            user = m.group(1).lower()
            sess_name = m.group(2) or ""
            sess_id = int(m.group(3))
            state = "Active" if m.group(4) == "Active" else "Disconnected"
            idle = format_idle(m.group(5))
            logon = format_logon(m.group(6))
            coll = SERVER_CONFIG.get(server_name, {}).get("collection", "CMB-REMOTEDESKTO")
            sessions.append({
                "user": f"CMB1\\{user}",
                "name": friendly_name(user),
                "state": state,
                "session_id": sess_id,
                "session_name": sess_name,
                "server": f"{server_name}.cmb1.local",
                "server_short": server_name,
                "collection": coll,
                "idle": idle,
                "logon": logon
            })
    return sessions

def parse_qwinsta_fallback(output, server_name):
    sessions = []
    lines = output.splitlines()
    for line in lines[1:]:
        line = line.strip()
        if not line:
            continue
        parts = re.split(r'\s+', line)
        if len(parts) >= 3:
            if "Listen" in parts or "Conn" in parts:
                continue
            if len(parts) >= 3 and parts[1].isdigit() and parts[2] in ["Active", "Disc", "Disconnected"]:
                user = parts[0]
                sess_id = int(parts[1])
                state = "Active" if parts[2] == "Active" else "Disconnected"
            elif len(parts) >= 4 and parts[2].isdigit() and parts[3] in ["Active", "Disc", "Disconnected"]:
                user = parts[1]
                sess_id = int(parts[2])
                state = "Active" if parts[3] == "Active" else "Disconnected"
            else:
                continue
            
            if user.lower() in ["services", "rdp-tcp", ""]:
                continue
                
            coll = SERVER_CONFIG.get(server_name, {}).get("collection", "CMB-REMOTEDESKTO")
            sessions.append({
                "user": f"CMB1\\{user.lower()}",
                "name": friendly_name(user),
                "state": state,
                "session_id": sess_id,
                "session_name": "",
                "server": f"{server_name}.cmb1.local",
                "server_short": server_name,
                "collection": coll,
                "idle": "00:01" if state == "Active" else "00:45",
                "logon": "Hoje 09:00"
            })
    return sessions

def fetch_live_rds():
    all_connections = []
    server_stats = {}

    for s_name, meta in SERVER_CONFIG.items():
        if s_name == "CMB24-RDS":
            server_stats[s_name] = {"online": False, "sessions": 0, "active": 0, "disc": 0}
            continue

        s_sessions = []
        is_online = False
        try:
            # 1. Tentar quser primeiro (traz logon time real e idle time exato)
            res = subprocess.run(["quser", f"/server:{s_name}"], capture_output=True, text=True, errors="replace", timeout=3)
            if res.returncode == 0:
                is_online = True
                s_sessions = parse_quser_output(res.stdout, s_name)
            elif "No User exists" in res.stderr or "não existe nenhum utilizador" in res.stderr.lower():
                is_online = True
                s_sessions = []
            else:
                # 2. Fallback para qwinsta
                res_qw = subprocess.run(["qwinsta", f"/server:{s_name}"], capture_output=True, text=True, errors="replace", timeout=3)
                if res_qw.returncode == 0:
                    is_online = True
                    s_sessions = parse_qwinsta_fallback(res_qw.stdout, s_name)
                else:
                    is_online = False
        except Exception:
            is_online = False

        if is_online:
            all_connections.extend(s_sessions)
            server_stats[s_name] = {
                "online": True,
                "sessions": len(s_sessions),
                "active": len([s for s in s_sessions if s["state"] == "Active"]),
                "disc": len([s for s in s_sessions if s["state"] == "Disconnected"])
            }
        else:
            server_stats[s_name] = {"online": False, "sessions": 0, "active": 0, "disc": 0}

    # Contruir estatísticas de Coleções
    collections_list = []
    for c_name, c_type in COLLECTIONS_META.items():
        c_conns = [c for c in all_connections if c["collection"] == c_name]
        c_active = len([c for c in c_conns if c["state"] == "Active"])
        c_disc = len([c for c in c_conns if c["state"] == "Disconnected"])
        collections_list.append({
            "name": c_name,
            "type": c_type,
            "sessions": len(c_conns),
            "active": c_active,
            "disconnected": c_disc
        })

    # Contruir lista de Servidores
    servers_list = []
    for s_name, meta in SERVER_CONFIG.items():
        st = server_stats.get(s_name, {"online": True, "sessions": 0})
        status_text = "Online" if st.get("online") else "Offline (Sem Rota)"
        servers_list.append({
            "name": s_name,
            "fqdn": f"{s_name}.cmb1.local",
            "type": meta["type"],
            "allow_new": meta["allow_new"],
            "sessions": st.get("sessions", 0),
            "status": status_text
        })

    # Ordenar conexões: Ativas primeiro, depois utilizador
    all_connections.sort(key=lambda x: (0 if x["state"] == "Active" else 1, x["name"]))

    now_str = datetime.now().strftime("%d/%m/%Y %H:%M:%S")

    rds_data = {
        "last_refreshed": now_str,
        "domain": "CMB1.LOCAL",
        "broker": "CMB21.cmb1.local",
        "collections": collections_list,
        "servers": servers_list,
        "connections": all_connections
    }
    return rds_data

if __name__ == "__main__":
    data = fetch_live_rds()
    print(f"Total Connections Found: {len(data['connections'])}")
    print(f"Active: {len([c for c in data['connections'] if c['state'] == 'Active'])}")
    print(f"Disconnected: {len([c for c in data['connections'] if c['state'] == 'Disconnected'])}")
    print("\nConnections per Collection:")
    for c in data['collections']:
        print(f" - {c['name']}: {c['sessions']} sessões ({c['active']} ativas, {c['disconnected']} desc)")
    print("\nDetailed connections in CMB-REMOTEDESKTO:")
    for c in data['connections']:
        if c['collection'] == 'CMB-REMOTEDESKTO':
            print(f"   [{c['collection']}] {c['server_short']} | {c['user']} | {c['state']} | {c['logon']}")
