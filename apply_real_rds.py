import re
import json
import os
from sync_real_rds import fetch_live_rds, SERVER_CONFIG

def apply_real_rds(rds_data=None):
    if rds_data is None:
        print("Fetching live RDS sessions from infrastructure via quser/qwinsta...")
        rds_data = fetch_live_rds()
    
    total_sessions = len(rds_data.get("connections", []))
    active_sessions = len([c for c in rds_data.get("connections", []) if c.get("state") == "Active"])
    disc_sessions = len([c for c in rds_data.get("connections", []) if c.get("state") == "Disconnected"])
    print(f"Loaded {total_sessions} real connections ({active_sessions} ativas, {disc_sessions} desconectadas).")
    
    # Files to update
    files = ["resumo_semanal.html", "dist/resumo_semanal.html"]
    
    for fpath in files:
        if not os.path.exists(fpath):
            continue
            
        with open(fpath, "r", encoding="utf-8") as f:
            content = f.read()

        # 1. Update RDS_DEFAULT_DATA
        pattern = r"const RDS_DEFAULT_DATA\s*=\s*\{.*?\n\s*\};"
        new_data_str = "const RDS_DEFAULT_DATA = " + json.dumps(rds_data, indent=6, ensure_ascii=False) + ";"
        content = re.sub(pattern, lambda _: new_data_str, content, flags=re.DOTALL)

        # 2. Update RDS Broker display text in subbar and headers to CMB21
        content = content.replace("CMB-RDS-BROKER.cmb1.local", "CMB21.cmb1.local")
        content = content.replace("Servidor de Origem: cmb1.local", "Servidor de Origem: CMB21.cmb1.local (10.14.1.21)")
        content = content.replace("Remote Desktop Services · cmb1.local", "Remote Desktop Services · CMB21.cmb1.local")
        
        # 3. Update RDS tab button badge
        content = re.sub(
            r'<span class="tab-pill" id="tab-badge-rds"[^>]*>.*?</span>',
            f'<span class="tab-pill" id="tab-badge-rds" style="background:#0284c7; color:#fff;">{total_sessions} sessões</span>',
            content
        )

        # 4. Update initial KPI values in HTML
        content = re.sub(
            r'<span class="rds-kpi-val" id="rds-kpi-total">.*?</span>',
            f'<span class="rds-kpi-val" id="rds-kpi-total">{total_sessions}</span>',
            content
        )
        content = re.sub(
            r'<span class="rds-kpi-val" id="rds-kpi-active"[^>]*>.*?</span>',
            f'<span class="rds-kpi-val" id="rds-kpi-active" style="color:#34d399;">{active_sessions}</span>',
            content
        )
        content = re.sub(
            r'<span class="rds-kpi-val" id="rds-kpi-disc"[^>]*>.*?</span>',
            f'<span class="rds-kpi-val" id="rds-kpi-disc" style="color:#fbbf24;">{disc_sessions}</span>',
            content
        )

        # 4.1 Update last_refreshed badge in HTML
        last_ref = rds_data.get("last_refreshed", "")
        if last_ref:
            content = re.sub(
                r'<span class="badge"[^>]*id="rds-last-refreshed"[^>]*>.*?</span>',
                f'<span class="badge" style="background:#1e293b; color:#94a3b8;" id="rds-last-refreshed">Sincronizado: {last_ref}</span>',
                content,
                flags=re.DOTALL
            )

        # 5. Build dynamic RDS_HOSTS_PROBE_LIST with real session counts
        probe_list = [
            {"id": "broker", "name": "CMB21.cmb1.local", "role": "Connection Broker Central", "type": "broker", "sessions": total_sessions, "status": "ok"}
        ]
        for s in rds_data["servers"]:
            s_name = s["name"]
            meta = SERVER_CONFIG.get(s_name, {})
            conns = [c for c in rds_data["connections"] if c["server_short"] == s_name]
            act = len([c for c in conns if c["state"] == "Active"])
            dsc = len([c for c in conns if c["state"] == "Disconnected"])
            status = "ok" if s["status"] == "Online" else "fail"
            probe_list.append({
                "id": s_name.lower().replace("-", ""),
                "name": s["fqdn"],
                "coll": meta.get("collection", "Geral"),
                "sessions": len(conns),
                "active": act,
                "disc": dsc,
                "status": status
            })
        
        probe_pattern = r"const RDS_HOSTS_PROBE_LIST\s*=\s*\[.*?\n\s*\];"
        new_probe_str = "const RDS_HOSTS_PROBE_LIST = " + json.dumps(probe_list, indent=6, ensure_ascii=False) + ";"
        content = re.sub(probe_pattern, lambda _: new_probe_str, content, flags=re.DOTALL)

        # 6. Update RAW_PERIPHERALS broker entry to CMB21
        content = content.replace(
            '{ id: "broker", name: "RD Connection Broker", target: "cmb1.local", proto: "RPC / Gestão RDS", isDrain: false }',
            '{ id: "broker", name: "RD Connection Broker (CMB21)", target: "CMB21.cmb1.local", proto: "RPC / Gestão RDS (10.14.1.21)", isDrain: false }'
        )

        with open(fpath, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        print(f"Updated {fpath} successfully.")

if __name__ == "__main__":
    apply_real_rds()
