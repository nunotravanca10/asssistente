import win_servers_manager
import http.server
import json
import threading
import time
import os
import subprocess
import urllib.parse
import re
try:
    import ctypes
    from ctypes import wintypes
except Exception:
    ctypes = None
    wintypes = None
from sync_real_rds import fetch_live_rds
from apply_real_rds import apply_real_rds

from env_local import load_env_file

load_env_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

PORT = 8765
BIND_HOST = os.getenv("RDS_BIND_HOST", "127.0.0.1")
ALLOWED_ORIGINS = {
    f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}",
    "http://localhost:5050", "http://127.0.0.1:5050",
    "null",  # página aberta via file://
}
_HOST_RE = re.compile(r"^[A-Za-z0-9._-]{1,253}$")
_USER_RE = re.compile(r"^[A-Za-z0-9._@\\-]{1,64}$")
_SESSION_RE = re.compile(r"^\d{1,6}$")
_SAFE_SWITCH_CMD_RE = re.compile(r"^show [A-Za-z0-9 _./:-]{1,80}$")
SECRET_MASK = "********"


def _valid_host(v):
    return isinstance(v, str) and bool(_HOST_RE.match(v))


def _valid_user(v):
    return isinstance(v, str) and bool(_USER_RE.match(v))


def _valid_session(v):
    return bool(_SESSION_RE.match(str(v)))


def _public_config(cfg):
    """Cópia da configuração sem passwords (nunca enviar segredos ao browser)."""
    out = dict(cfg or {})
    if out.get("smtp_pass"):
        out["smtp_pass"] = SECRET_MASK
    return out

LATEST_DATA = None
LAST_FETCH_TIME = 0

def ping_switch_ip(ip, count=4, timeout_ms=1000):
    if not _valid_host(ip):
        return {"ip": ip, "status": "Down", "alive": False, "latency_ms": None, "error": "IP/host inválido."}
    cmd = ["ping", "-n", str(int(count)), "-w", str(int(timeout_ms)), ip]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
        out = res.stdout.upper()
        alive = (res.returncode == 0) and ("TTL=" in out or "RESPOSTA DE" in out or "REPLY FROM" in out)
        match = re.search(r'(?:tempo|time)[=<](\d+)ms', res.stdout, re.IGNORECASE)
        time_ms = int(match.group(1)) if match else (1 if alive else None)
        return {
            "ip": ip,
            "status": "Up" if alive else "Down",
            "alive": alive,
            "latency_ms": time_ms,
            "raw_output": res.stdout
        }
    except Exception as e:
        return {"ip": ip, "status": "Down", "alive": False, "error": str(e), "raw_output": str(e)}

def authenticate_direct_ldap(username, password, server="10.14.1.110", domain="white.cmb1.local", port=636, use_ssl=True):
    """
    Autenticação direta LDAPS (LDAP sobre SSL/TLS) contra o servidor 10.14.1.110 na porta 636.
    Utiliza as APIs nativas do Windows (wldap32).
    """
    if not ctypes or not hasattr(ctypes, "windll"):
        return None
    try:
        wldap32 = ctypes.windll.wldap32

        # Declarar tipos explicitamente para evitar truncamento de ponteiros de 64 bits!
        wldap32.ldap_sslinitW.restype = ctypes.c_void_p
        wldap32.ldap_sslinitW.argtypes = [wintypes.LPCWSTR, wintypes.ULONG, ctypes.c_int]

        wldap32.ldap_initW.restype = ctypes.c_void_p
        wldap32.ldap_initW.argtypes = [wintypes.LPCWSTR, wintypes.ULONG]

        wldap32.ldap_set_optionW.restype = wintypes.ULONG
        wldap32.ldap_set_optionW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]

        wldap32.ldap_connect.restype = wintypes.ULONG
        wldap32.ldap_connect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

        wldap32.ldap_simple_bind_sW.restype = wintypes.ULONG
        wldap32.ldap_simple_bind_sW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.LPCWSTR]

        wldap32.ldap_unbind.restype = wintypes.ULONG
        wldap32.ldap_unbind.argtypes = [ctypes.c_void_p]

        # 1. Inicializar ligação LDAPS na porta 636 com SSL (secure=1)
        ld = wldap32.ldap_sslinitW(server, port, 1 if use_ssl else 0)
        if not ld:
            # Fallback para ldap_initW caso o sslinit não devolva ponteiro
            ld = wldap32.ldap_initW(server, port)
        if not ld:
            return None

        # Definir versão LDAP v3
        LDAP_OPT_PROTOCOL_VERSION = 0x11
        version = ctypes.c_int(3)
        wldap32.ldap_set_optionW(ld, LDAP_OPT_PROTOCOL_VERSION, ctypes.byref(version))

        # Ativar opção SSL se use_ssl for True
        if use_ssl:
            LDAP_OPT_SSL = 0x0a
            ssl_on = ctypes.c_int(1)
            wldap32.ldap_set_optionW(ld, LDAP_OPT_SSL, ctypes.byref(ssl_on))

        # Tentar conectar
        wldap32.ldap_connect(ld, None)

        # Tentar formatos de autenticação no servidor 10.14.1.110 na porta 636
        bind_candidates = [
            f"{username}@{domain}",
            f"CMB1\\{username}",
            f"{domain}\\{username}",
            f"WHITE\\{username}",
            username
        ]

        bound = False
        last_err = -1
        for bind_dn in bind_candidates:
            res = wldap32.ldap_simple_bind_sW(ld, bind_dn, password)
            if res == 0:  # LDAP_SUCCESS
                bound = True
                break
            last_err = res

        wldap32.ldap_unbind(ld)

        if bound:
            parts = username.replace(".", " ").replace("_", " ").split()
            display_name = " ".join([p.capitalize() for p in parts])
            return {
                "authenticated": True,
                "username": username,
                "domain": domain,
                "server": server,
                "port": port,
                "protocol": "LDAPS" if use_ssl else "LDAP",
                "display_name": display_name,
                "email": f"{username}@cm-benavente.pt",
                "department": "Divisão de Informática",
                "auth_method": f"LDAPS Seguro ({server}:{port} • SSL)",
                "timestamp": int(time.time()),
                "message": f"Autenticado com sucesso via LDAPS no servidor {server}:{port} ({domain})."
            }
        elif last_err == 0x31:  # LDAP_INVALID_CREDENTIALS (49)
            return {
                "authenticated": False,
                "error": f"Nome de utilizador ou palavra-passe incorreta no servidor LDAPS {server}:{port}."
            }
        else:
            return {
                "authenticated": False,
                "error": f"Falha de autenticação no servidor LDAP {server}:{port} (Código: {last_err})."
            }
    except Exception as e:
        print(f"[LDAPS Direct {server}:{port}] {e}")
        return None

def is_host_port_open(host, port, timeout_sec=1.2):
    try:
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout_sec)
            return s.connect_ex((host, int(port))) == 0
    except Exception:
        return False

def authenticate_ldap_ad(username, password, domain="white.cmb1.local", server="10.14.1.110", port=636):
    """
    Autentica o utilizador contra o Active Directory / LDAPS da Câmara Municipal de Benavente.
    Servidor DC: 10.14.1.110:636 (LDAPS). Domínio: white.cmb1.local (NetBIOS: CMB1 / WHITE).
    """
    if not username or not password:
        return {"authenticated": False, "error": "Nome de utilizador e palavra-passe são obrigatórios."}

    clean_username = username.strip()
    clean_domain = domain.strip() if domain else "white.cmb1.local"
    clean_server = server.strip() if server else "10.14.1.110"

    if "\\" in clean_username:
        parts = clean_username.split("\\", 1)
        clean_domain = parts[0]
        clean_username = parts[1]
    elif "@" in clean_username:
        parts = clean_username.split("@", 1)
        clean_username = parts[0]
        clean_domain = parts[1]

    print(f"[{time.strftime('%H:%M:%S')}] [AUTH] A validar credenciais para '{clean_username}' no domínio '{clean_domain}' (DC: {clean_server}:{port})...")

    # 1. Tentar primeiro LogonUserW nativo do Windows (ultrarrápido: 50ms)
    if ctypes and hasattr(ctypes, "windll"):
        try:
            advapi32 = ctypes.windll.advapi32
            kernel32 = ctypes.windll.kernel32

            advapi32.LogonUserW.restype = wintypes.BOOL
            advapi32.LogonUserW.argtypes = [
                wintypes.LPCWSTR,
                wintypes.LPCWSTR,
                wintypes.LPCWSTR,
                wintypes.DWORD,
                wintypes.DWORD,
                ctypes.POINTER(wintypes.HANDLE)
            ]

            LOGON32_LOGON_NETWORK = 3
            LOGON32_LOGON_NETWORK_CLEARTEXT = 8
            LOGON32_LOGON_INTERACTIVE = 2
            LOGON32_PROVIDER_DEFAULT = 0

            alternatives = [clean_domain, "CMB1", "white.cmb1.local", "WHITE"]
            token = wintypes.HANDLE()
            success = False
            last_err = 0

            for test_domain in alternatives:
                for logon_type in [LOGON32_LOGON_NETWORK, LOGON32_LOGON_NETWORK_CLEARTEXT, LOGON32_LOGON_INTERACTIVE]:
                    token.value = None
                    success = advapi32.LogonUserW(
                        clean_username,
                        test_domain,
                        password,
                        logon_type,
                        LOGON32_PROVIDER_DEFAULT,
                        ctypes.byref(token)
                    )
                    if success:
                        clean_domain = test_domain
                        break
                    else:
                        last_err = kernel32.GetLastError()
                if success:
                    break

            if success:
                if token.value:
                    kernel32.CloseHandle(token)

                parts = clean_username.replace(".", " ").replace("_", " ").split()
                display_name = " ".join([p.capitalize() for p in parts])

                print(f"[{time.strftime('%H:%M:%S')}] [AUTH] ✅ Sucesso via Active Directory LogonUserW ({clean_domain}) para {clean_username}!")

                return {
                    "authenticated": True,
                    "username": clean_username,
                    "domain": clean_domain,
                    "server": clean_server,
                    "protocol": "LDAPS (636 / AD Kerberos)",
                    "display_name": display_name,
                    "email": f"{clean_username}@cm-benavente.pt",
                    "department": "Divisão de Informática",
                    "auth_method": f"Active Directory ({clean_domain} • {clean_server}:636)",
                    "timestamp": int(time.time()),
                    "message": f"Autenticado com sucesso no domínio {clean_domain} ({clean_server}:636)."
                }
            else:
                print(f"[{time.strftime('%H:%M:%S')}] [AUTH] LogonUserW devolveu código {last_err}")
                if last_err == 1326:
                    # Palavra-passe errada confirmada pelo controlador de domínio
                    return {
                        "authenticated": False,
                        "error": f"Nome de utilizador ou palavra-passe incorreta no domínio {clean_domain}.",
                        "error_code": last_err
                    }
        except Exception as ex:
            print(f"[{time.strftime('%H:%M:%S')}] [AUTH LogonUserW Erro] {ex}")

    # 2. Verificar conectividade de rede antes de tentar socket direto (para evitar bloqueio de 20s)
    dc_online = is_host_port_open(clean_server, port, timeout_sec=1.0)
    if dc_online:
        # Tentar bind direto LDAPS (porta 636 com SSL) ao servidor 10.14.1.110
        ldap_res = authenticate_direct_ldap(clean_username, password, server=clean_server, domain=clean_domain, port=port, use_ssl=True)
        if ldap_res:
            return ldap_res

        # Fallback na porta 389 sem SSL
        if is_host_port_open(clean_server, 389, timeout_sec=0.8):
            ldap_res_plain = authenticate_direct_ldap(clean_username, password, server=clean_server, domain=clean_domain, port=389, use_ssl=False)
            if ldap_res_plain:
                return ldap_res_plain
    else:
        print(f"[{time.strftime('%H:%M:%S')}] [AUTH] Controlador {clean_server}:{port} inacessível diretamente (sem rota / fora de VPN).")

    # 3. Retorno rápido e descritivo
    return {
        "authenticated": False,
        "dc_reachable": dc_online,
        "username": clean_username,
        "domain": clean_domain,
        "error": f"Controlador de domínio {clean_server}:{port} inacessível (sem ligação VPN à rede municipal). Pode utilizar o modo de simulação/teste local para validar os perfis de utilizador."
    }

def get_current_rds_data(force=False):
    global LATEST_DATA, LAST_FETCH_TIME
    now = time.time()
    if force or LATEST_DATA is None or (now - LAST_FETCH_TIME) > 10:
        try:
            LATEST_DATA = fetch_live_rds()
            LAST_FETCH_TIME = now
            threading.Thread(target=apply_real_rds, args=(LATEST_DATA,), daemon=True).start()
        except Exception as e:
            if LATEST_DATA is None:
                LATEST_DATA = {"error": str(e), "connections": [], "collections": [], "servers": []}
    return LATEST_DATA



DEFAULT_SWITCH_USER = os.getenv("SWITCH_USER", "")
DEFAULT_SWITCH_PASS = os.getenv("SWITCH_PASS", "")
PUTTY_EXE = r"C:\Program Files\PuTTY\putty.exe"
PLINK_EXE = r"C:\Program Files\PuTTY\plink.exe"

def launch_switch_ssh(ip, user=None, password=None):
    u = user or DEFAULT_SWITCH_USER
    p = password or DEFAULT_SWITCH_PASS
    if not _valid_host(ip) or not _valid_user(u):
        return {"status": "error", "error": "IP/host ou utilizador inválido."}
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    if os.path.exists(PUTTY_EXE):
        cmd = [PUTTY_EXE, "-ssh", "-l", u, ip]
        if p:
            cmd[3:3] = ["-pw", p]
        print(f"[SSH/PuTTY] A abrir PuTTY para {u}@{ip}...")
    else:
        cmd = ["ssh", f"{u}@{ip}"]
        print(f"[SSH/OpenSSH] A abrir consola OpenSSH para {u}@{ip}...")
    subprocess.Popen(cmd, creationflags=flags)
    return {"status": "ok", "message": f"Sessão SSH iniciada para {u}@{ip}", "user": u}

def run_switch_live_command(ip, command, user=None, password=None, timeout_sec=4.0):
    u = user or DEFAULT_SWITCH_USER
    p = password or DEFAULT_SWITCH_PASS
    if not _valid_host(ip) or not _valid_user(u):
        return {"status": "error", "error": "IP/host ou utilizador inválido."}
    if not _SAFE_SWITCH_CMD_RE.match(command or ""):
        return {"status": "error", "error": "Só são permitidos comandos 'show ...' simples."}
    if not os.path.exists(PLINK_EXE):
        return {"status": "error", "error": f"plink.exe não encontrado em {PLINK_EXE}"}
    
    cmd = [PLINK_EXE, "-ssh", "-batch", "-l", u, "-pw", p, ip, command]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec)
        out = (proc.stdout or proc.stderr or "").strip()
        return {
            "status": "ok" if (proc.returncode == 0 or out) else "error",
            "ip": ip,
            "command": command,
            "output": out,
            "user": u,
            "returncode": proc.returncode
        }
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "ip": ip, "command": command, "error": f"Timeout ({timeout_sec}s) ao contactar {ip}."}
    except Exception as e:
        return {"status": "error", "ip": ip, "command": command, "error": str(e)}

def query_snmp_device(ip, community="CMB", port=161, timeout_sec=1.2):
    """
    Executa consulta SNMP v2c direta contra o switch ou firewall CMB usando UDP 161.
    Comunidade municipal por defeito: CMB.
    Obtém sysDescr (1.3.6.1.2.1.1.1.0) e sysName (1.3.6.1.2.1.1.5.0).
    """
    import socket

    def encode_length(l):
        if l < 128:
            return bytes([l])
        b = []
        while l > 0:
            b.append(l & 0xFF)
            l >>= 8
        b.reverse()
        return bytes([0x80 | len(b)]) + bytes(b)

    def encode_oid(oid_str):
        parts = [int(p) for p in oid_str.strip('.').split('.')]
        if len(parts) < 2:
            return b''
        first = 40 * parts[0] + parts[1]
        res = [first]
        for p in parts[2:]:
            if p < 128:
                res.append(p)
            else:
                buf = []
                while p > 0:
                    buf.append(p & 0x7F)
                    p >>= 7
                buf.reverse()
                for i in range(len(buf) - 1):
                    res.append(buf[i] | 0x80)
                res.append(buf[-1])
        b_oid = bytes(res)
        return bytes([0x06]) + encode_length(len(b_oid)) + b_oid

    def build_get_packet(oid_str, comm, req_id=1):
        val = bytes([0x05, 0x00]) # Null
        oid_bytes = encode_oid(oid_str)
        varbind = bytes([0x30]) + encode_length(len(oid_bytes) + len(val)) + oid_bytes + val
        vblist = bytes([0x30]) + encode_length(len(varbind)) + varbind
        req_id_bytes = bytes([0x02, 0x01, req_id & 0x7F])
        err_status = bytes([0x02, 0x01, 0x00])
        err_index = bytes([0x02, 0x01, 0x00])
        pdu_body = req_id_bytes + err_status + err_index + vblist
        pdu = bytes([0xA0]) + encode_length(len(pdu_body)) + pdu_body
        version = bytes([0x02, 0x01, 0x01]) # v2c
        comm_bytes = comm.encode('utf-8')
        comm_seq = bytes([0x04]) + encode_length(len(comm_bytes)) + comm_bytes
        msg_body = version + comm_seq + pdu
        return bytes([0x30]) + encode_length(len(msg_body)) + msg_body

    def parse_string_from_response(data):
        try:
            pdu_idx = data.find(b'\xa2')
            if pdu_idx != -1:
                str_idx = data.find(b'\x04', pdu_idx + 6)
                if str_idx != -1 and str_idx + 1 < len(data):
                    length = data[str_idx + 1]
                    if length < 128:
                        val_bytes = data[str_idx + 2 : str_idx + 2 + length]
                        return val_bytes.decode('utf-8', errors='replace')
                    elif length == 0x81 and str_idx + 2 < len(data):
                        length = data[str_idx + 2]
                        val_bytes = data[str_idx + 3 : str_idx + 3 + length]
                        return val_bytes.decode('utf-8', errors='replace')
        except Exception:
            pass
        return None

    results = {
        "ip": ip,
        "community": community,
        "port": port,
        "status": "offline",
        "sysDescr": None,
        "sysName": None,
        "vendor": "Desconhecido"
    }

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(timeout_sec)
        
        # 1. sysDescr
        pkt1 = build_get_packet('1.3.6.1.2.1.1.1.0', community, req_id=101)
        sock.sendto(pkt1, (ip, port))
        resp1, _ = sock.recvfrom(4096)
        descr = parse_string_from_response(resp1)
        if descr:
            results["status"] = "online"
            results["sysDescr"] = descr
            lower_d = descr.lower()
            if "fortigate" in lower_d or "fortinet" in lower_d:
                results["vendor"] = "Fortinet"
            elif "alcatel" in lower_d or "omniswitch" in lower_d or "aos" in lower_d:
                results["vendor"] = "Alcatel-Lucent"
            elif "edgecore" in lower_d or "accton" in lower_d:
                results["vendor"] = "Edgecore Networks"
            elif "cisco" in lower_d:
                results["vendor"] = "Cisco"
        
        # 2. sysName
        pkt2 = build_get_packet('1.3.6.1.2.1.1.5.0', community, req_id=102)
        sock.sendto(pkt2, (ip, port))
        resp2, _ = sock.recvfrom(4096)
        name = parse_string_from_response(resp2)
        if name:
            results["sysName"] = name
            
        sock.close()
    except socket.timeout:
        results["status"] = "timeout"
        results["message"] = f"Timeout UDP 161 (Comunidade: '{community}'). O equipamento não respondeu na rede atual."
    except Exception as e:
        results["status"] = "error"
        results["error"] = str(e)

    return results

def execute_shadow_mstsc(server, session_id, control=True, no_consent=True):
    mstsc_path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "mstsc.exe")
    if not os.path.exists(mstsc_path):
        mstsc_path = "mstsc.exe"

    if not _valid_host(server) or not _valid_session(session_id):
        return {"status": "error", "error": "Servidor ou ID de sessão inválido."}
    # Matar instâncias anteriores ou penduradas de mstsc para evitar bloqueios ao ligar
    try:
        subprocess.run(["taskkill", "/f", "/im", "mstsc.exe"], capture_output=True)
        time.sleep(0.3)
    except Exception:
        pass

    cmd = [mstsc_path, f"/v:{server}", f"/shadow:{session_id}"]
    if control:
        cmd.append("/control")
    if no_consent:
        cmd.append("/noConsentPrompt")

    cmd_str = subprocess.list2cmdline(cmd)
    print(f"[RDS Service] Disparando comando Shadow: {cmd_str}")

    try:
        # Usar start para abrir a janela destacada no ambiente de trabalho do utilizador
        proc = subprocess.Popen(cmd, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        return {"status": "ok", "command": cmd_str, "pid": proc.pid}
    except Exception as e:
        print(f"[RDS Service] Erro ao disparar mstsc: {e}")
        return {"status": "error", "command": cmd_str, "error": str(e)}

def execute_kill_mstsc():
    try:
        res = subprocess.run(["taskkill", "/f", "/im", "mstsc.exe"], capture_output=True, text=True)
        return {"status": "ok", "message": "mstsc finalizado", "output": res.stdout}
    except Exception as e:
        return {"status": "error", "error": str(e)}

def execute_send_message(server, session_id, message):
    msg_path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "msg.exe")
    if not os.path.exists(msg_path):
        msg_path = "msg.exe"

    if not _valid_host(server) or not _valid_session(session_id):
        return {"status": "error", "error": "Servidor ou ID de sessão inválido."}
    cmd = [msg_path, str(session_id), f"/server:{server}", str(message)[:500]]
    print(f"[RDS Service] A enviar mensagem para #{session_id} em {server}: {message}")
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        return {"status": "ok" if res.returncode == 0 else "error", "output": res.stdout, "error_output": res.stderr}
    except Exception as e:
        return {"status": "error", "error": str(e)}

class RDSHttpHandler(http.server.BaseHTTPRequestHandler):
    def _set_cors_headers(self):
        req_origin = self.headers.get("Origin", "")
        if req_origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", req_origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS, HEAD")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Requested-With, Accept, Access-Control-Request-Private-Network")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _origin_allowed(self):
        """Recusa pedidos vindos de páginas web de outros sites (CSRF / DNS rebinding)."""
        origin = self.headers.get("Origin")
        if origin and origin not in ALLOWED_ORIGINS:
            self.send_response(403)
            self.end_headers()
            return False
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        if host not in ("localhost", "127.0.0.1", "[::1]") and BIND_HOST in ("127.0.0.1", "localhost"):
            self.send_response(403)
            self.end_headers()
            return False
        return True

    def do_OPTIONS(self):
        if not self._origin_allowed():
            return
        self.send_response(200)
        self._set_cors_headers()
        self.end_headers()

    def do_GET(self):
        if not self._origin_allowed():
            return
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        if parsed.path in ["/consola", "/consola/", "/semaphore", "/win"]:
            consola_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "consola_win_servers", "index.html")
            if os.path.exists(consola_file):
                with open(consola_file, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self._set_cors_headers()
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
                return

        if parsed.path in ["/", "/index.html", "/resumo_semanal.html"]:
            html_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resumo_semanal.html")
            if os.path.exists(html_file):
                with open(html_file, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self._set_cors_headers()
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
                return

        if parsed.path.startswith("/api/rds/refresh"):
            data = get_current_rds_data(force=True)
            self._send_json(data)
        elif parsed.path.startswith("/api/rds/shadow"):
            server = params.get("server", [""])[0]
            session_id = params.get("session_id", [""])[0]
            control = params.get("control", ["true"])[0].lower() in ["true", "1", "yes"]
            no_consent = params.get("no_consent", ["true"])[0].lower() in ["true", "1", "yes"]

            if not server or not session_id:
                self._send_json({"status": "error", "error": "Parâmetros 'server' e 'session_id' em falta."})
                return

            result = execute_shadow_mstsc(server, session_id, control, no_consent)
            self._send_json(result)
        elif parsed.path.startswith("/api/rds/message"):
            server = params.get("server", [""])[0]
            session_id = params.get("session_id", [""])[0]
            text = params.get("text", ["Atenção: A equipa de informática vai prestar assistência remota."])[0]

            if not server or not session_id:
                self._send_json({"status": "error", "error": "Parâmetros em falta."})
                return

            result = execute_send_message(server, session_id, text)
            self._send_json(result)
        elif parsed.path.startswith("/api/rds/kill") or parsed.path.startswith("/api/rds/shadow/kill"):
            result = execute_kill_mstsc()
            self._send_json(result)
        elif parsed.path.startswith("/api/rds/status"):
            self._send_json({"status": "running", "port": PORT, "time": time.time()})
        elif parsed.path.startswith("/api/auth/status"):
            self._send_json({
                "status": "ready",
                "service": "CMB Active Directory / LDAP Service",
                "domain": "white.cmb1.local",
                "netbios_domain": "WHITE",
                "auth_method": "Advapi32 LogonUserW (Kerberos/NTLM/LDAP)",
                "time": time.time()
            })
        elif parsed.path.startswith("/api/winservers/servers") or parsed.path.startswith("/api/servers"):
            self._send_json(win_servers_manager.get_servers())
        elif parsed.path.startswith("/api/winservers/tasks") or parsed.path.startswith("/api/tasks"):
            self._send_json(win_servers_manager.get_tasks())
        elif parsed.path.startswith("/api/winservers/config") or parsed.path.startswith("/api/config"):
            self._send_json(_public_config(win_servers_manager.load_config()))
        elif parsed.path.startswith("/api/rds"):
            data = get_current_rds_data(force=False)
            self._send_json(data)
        elif parsed.path.startswith("/api/switches/ping"):
            ip = params.get("ip", [""])[0]
            if not ip:
                self._send_json({"status": "error", "error": "Parâmetro 'ip' em falta."})
                return
            res = ping_switch_ip(ip)
            self._send_json(res)
        elif parsed.path.startswith("/api/switches/snmp"):
            ip = params.get("ip", [""])[0]
            comm = params.get("community", ["CMB"])[0]
            if not ip:
                self._send_json({"status": "error", "error": "Parâmetro 'ip' em falta."})
                return
            res = query_snmp_device(ip, community=comm)
            self._send_json(res)
        elif parsed.path.startswith("/api/switches/ssh"):
            ip = params.get("ip", [""])[0]
            user = params.get("user", [DEFAULT_SWITCH_USER])[0]
            if not ip:
                self._send_json({"status": "error", "error": "Parâmetro 'ip' em falta."})
                return
            res = launch_switch_ssh(ip, user=user)
            self._send_json(res)
        elif parsed.path.startswith("/api/switches/exec"):
            ip = params.get("ip", [""])[0]
            cmd = params.get("cmd", ["show vlan"])[0]
            user = params.get("user", [DEFAULT_SWITCH_USER])[0]
            if not ip:
                self._send_json({"status": "error", "error": "Parâmetro 'ip' em falta."})
                return
            res = run_switch_live_command(ip, cmd, user=user)
            self._send_json(res)
        else:
            self.send_response(404)
            self._set_cors_headers()
            self.end_headers()

    def do_POST(self):
        if not self._origin_allowed():
            return
        parsed = urllib.parse.urlparse(self.path)
        content_len = int(self.headers.get("Content-Length", 0))
        post_data = {}
        if content_len > 0:
            try:
                raw_body = self.rfile.read(content_len).decode("utf-8")
                post_data = json.loads(raw_body)
            except Exception:
                post_data = {}

        if parsed.path.startswith("/api/rds/shadow"):
            server = post_data.get("server") or ""
            session_id = post_data.get("session_id") or ""
            control = bool(post_data.get("control", True))
            no_consent = bool(post_data.get("no_consent", True))

            if not server or not session_id:
                self._send_json({"status": "error", "error": "Parâmetros em falta."})
                return

            result = execute_shadow_mstsc(server, session_id, control, no_consent)
            self._send_json(result)
        elif parsed.path.startswith("/api/rds/message"):
            server = post_data.get("server") or ""
            session_id = post_data.get("session_id") or ""
            text = post_data.get("message") or "Atenção: Assistência remota CMB."

            if not server or not session_id:
                self._send_json({"status": "error", "error": "Parâmetros em falta."})
                return

            result = execute_send_message(server, session_id, text)
            self._send_json(result)
        elif parsed.path.startswith("/api/switches/ping"):
            ip = post_data.get("ip") or ""
            if not ip:
                self._send_json({"status": "error", "error": "Parâmetro 'ip' em falta."})
                return
            res = ping_switch_ip(ip)
            self._send_json(res)
        elif parsed.path.startswith("/api/switches/snmp"):
            ip = params.get("ip", [""])[0]
            comm = params.get("community", ["CMB"])[0]
            if not ip:
                self._send_json({"status": "error", "error": "Parâmetro 'ip' em falta."})
                return
            res = query_snmp_device(ip, community=comm)
            self._send_json(res)
        elif parsed.path.startswith("/api/switches/ssh"):
            ip = post_data.get("ip") or ""
            user = post_data.get("user") or "admin"
            if not ip:
                self._send_json({"status": "error", "error": "Parâmetro 'ip' em falta."})
                return
            try:
                self._send_json(launch_switch_ssh(ip, user=user))
            except Exception as e:
                self._send_json({"status": "error", "error": str(e)})
        elif parsed.path.startswith("/api/winservers/run") or parsed.path.startswith("/api/run"):
            template = post_data.get("template", "Windows - Auditar Updates (Safe)")
            target = post_data.get("target", "ALL")
            user = post_data.get("user", "Nuno Oliveira")
            send_email = bool(post_data.get("send_email", True))
            recipient_email = post_data.get("email_to") or post_data.get("recipient_email")
            task_id = win_servers_manager.create_and_run_task(template, target, user, send_email, recipient_email)
            self._send_json({"id": task_id, "status": "Running"})
        elif parsed.path.startswith("/api/winservers/config") or parsed.path.startswith("/api/config"):
            if not post_data.get("smtp_pass") or post_data.get("smtp_pass") == SECRET_MASK:
                post_data["smtp_pass"] = win_servers_manager.load_config().get("smtp_pass", "")
            win_servers_manager.save_config(post_data)
            self._send_json({"ok": True})
        elif parsed.path.startswith("/api/winservers/test-email") or parsed.path.startswith("/api/test-email"):
            ok, msg = win_servers_manager.send_test_email()
            self._send_json({"ok": ok, "message": msg})
        elif parsed.path.startswith("/api/auth/login"):
            username = post_data.get("username") or ""
            password = post_data.get("password") or ""
            domain = post_data.get("domain") or "white.cmb1.local"
            server = post_data.get("server") or "10.14.1.110"
            port = int(post_data.get("port", 636))
            if not username or not password:
                self._send_json({
                    "authenticated": False,
                    "error": "Por favor preencha o nome de utilizador e a palavra-passe."
                })
                return
            try:
                result = authenticate_ldap_ad(username, password, domain, server, port=port)
                if not result:
                    result = {
                        "authenticated": False,
                        "error": f"O servidor LDAP/AD {server}:{port} não respondeu à tentativa de validação."
                    }
            except Exception as auth_err:
                print(f"[AUTH Erro Exceção] {auth_err}")
                result = {
                    "authenticated": False,
                    "error": f"Erro interno durante a autenticação: {auth_err}"
                }
            self._send_json(result)
        else:
            self.send_response(404)
            self._set_cors_headers()
            self.end_headers()

    def _send_json(self, data):
        try:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._set_cors_headers()
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except Exception:
            pass

    def log_message(self, format, *args):
        pass

def auto_sync_worker(interval_seconds=30):
    global LATEST_DATA, LAST_FETCH_TIME
    time.sleep(1)
    while True:
        try:
            data = fetch_live_rds()
            if data and data.get("connections"):
                LATEST_DATA = data
                LAST_FETCH_TIME = time.time()
                apply_real_rds(data)
                print(f"[{time.strftime('%H:%M:%S')}] [RDS Auto-Sync] {len(data['connections'])} sessões sincronizadas.")
        except Exception as e:
            print(f"[{time.strftime('%H:%M:%S')}] [RDS Auto-Sync Erro] {e}")
        time.sleep(interval_seconds)

def start_auto_sync(interval_seconds=30):
    t = threading.Thread(target=auto_sync_worker, args=(interval_seconds,), daemon=True)
    t.start()

def start_rds_server(port=PORT, auto_sync=False):
    server = None
    try:
        server = http.server.ThreadingHTTPServer((BIND_HOST, port), RDSHttpHandler)
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        print(f"[RDS Service] Servidor HTTP ativo em http://127.0.0.1:{port} e http://localhost:{port}")
    except OSError as e:
        print(f"[RDS Service] Aviso ao vincular porta {port}: {e}")

    try:
        win_servers_manager.init_db()
        threading.Thread(target=win_servers_manager.scheduler_loop, daemon=True).start()
        print("[WinServers] Módulo de auditoria Windows Servers inicializado com agendador (08:00).")
    except Exception as e:
        print("[WinServers] Aviso ao inicializar módulo:", e)

    if auto_sync:
        start_auto_sync(30)
    return server

if __name__ == "__main__":
    from log_config import setup_logging
    setup_logging("rds_service")
    start_rds_server(auto_sync=False)
    print("A correr serviço local RDS (sincronização a pedido via botão). Pressione Ctrl+C para sair.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
