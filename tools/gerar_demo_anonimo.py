"""Gera resumo_demo_anonimo.html: versão do painel SEM dados reais, para partilhar por link.

Uso (na raiz do projeto):   python tools/gerar_demo_anonimo.py

1. Os dados do dia (emails, agenda, ocorrências, servidores) são substituídos por dados de exemplo.
2. Nos dados fixos do HTML, IPs, nomes de servidores/PCs, utilizadores, pessoas, domínios, emails e
   a comunidade SNMP são trocados por valores de exemplo (mapeamento consistente).
3. Antes de gravar, procura no resultado tudo o que foi identificado como real; se sobrar algo, NÃO grava.

Mantém: o nome "Câmara Municipal de Benavente" e a meteorologia (dados públicos).
O ficheiro gerado contém um aviso ("DEMONSTRAÇÃO") e fica ignorado pelo Git.
"""
import copy
import datetime
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "resumo_semanal.html")
DST = os.path.join(ROOT, "resumo_demo_anonimo.html")

PAYLOAD_RE = re.compile(r"(window\.WEEKLY_DATA\s*=\s*)(\{.*?\})(;\s*</script>)", re.S)


# ---------------------------------------------------------------- dados do dia
def synth_payload(d):
    now = datetime.datetime.now()
    out = copy.deepcopy(d)
    out.update(
        in_cmb_network=True,
        local_ip="10.200.0.10",
        network_label="Rede Municipal / VPN (10.200.0.10)",
        summary=(
            "DEMONSTRAÇÃO com dados de exemplo. Hoje há 7 emails, 5 eventos na agenda e 9 ocorrências "
            "atribuídas no Infracontrol. Destacam-se um pedido de aprovação, uma atualização planeada "
            "de servidores e a renovação de credenciais de uma aplicação."
        ),
        actions=[
            "[Infracontrol #100001] Atualização planeada de servidores (exemplo)",
            "[Infracontrol #100002] Renovar credenciais de aplicação (exemplo)",
            "[Caixa de Entrada] Rever pedido de aprovação (exemplo)",
            "[Caixa de Entrada] Confirmar reunião de segunda-feira (exemplo)",
            "[Infracontrol #100003] Normalizar nomes de servidores (exemplo)",
        ],
    )
    subjects = [
        "Pedido de aprovação de compra de equipamento",
        "Atualização planeada de servidores — próxima semana",
        "Relatório mensal de incidentes",
        "Renovação de licenças de software",
        "Convite: reunião de coordenação",
        "Aviso: manutenção da rede no fim de semana",
        "Resposta ao pedido de acesso",
    ]
    mails = []
    for i, e in enumerate(d.get("emails", [])):
        m = copy.deepcopy(e)
        m.update(
            id=f"demo-mail-{i+1}",
            subject=subjects[i % len(subjects)],
            bodyPreview="Texto de exemplo da mensagem. Este conteúdo é fictício e serve apenas para demonstração.",
            ai_summary="Resumo de exemplo: mensagem fictícia que pede uma ação simples até ao final da semana.",
            webLink="#",
            parentFolderId="demo-folder",
            folderName="Caixa de Entrada",
            sender={"emailAddress": {"name": f"Remetente {i+1}", "address": f"remetente{i+1}@exemplo.pt"}},
        )
        m.pop("@odata.etag", None)
        mails.append(m)
    out["emails"] = mails
    evs = []
    for i, e in enumerate(d.get("events", [])):
        v = copy.deepcopy(e)
        v.update(id=f"demo-event-{i+1}", subject=f"Reunião de exemplo {i+1}", calendarName="Calendário",
                 location={"displayName": "Sala de reuniões"})
        v.pop("@odata.etag", None)
        evs.append(v)
    out["events"] = evs
    cats = ["Servidores", "Redes", "Aplicações", "Impressoras", "Contas e acessos", "Postos de trabalho"]
    ics = []
    for i, x in enumerate(d.get("infracontrol", [])):
        v = copy.deepcopy(x)
        mine = x.get("scope") == "minhas"
        v.update(
            id=str(100001 + i),
            title=cats[i % len(cats)],
            description=f"Descrição de exemplo da ocorrência {i+1}. Conteúdo fictício.",
            shortDesc=f"Ocorrência de exemplo {i+1}",
            acknowledgedBy="Técnico Demo" if mine else "Por atribuir (Grupo INFOR)",
            userGroup="INFOR",
            # campos do ticket completo: nunca copiar texto livre, moradas ou coordenadas reais
            category=cats[i % len(cats)],
            action="",
            note="Nota de exemplo." if x.get("note") else "",
            itemGroup="",
            location=(
                {"street": "Rua de Exemplo", "number": str(i + 1), "city": "Cidade Exemplo", "lat": "38.9800", "lon": "-8.8100"}
                if (x.get("location") or {}).get("street") or (x.get("location") or {}).get("city")
                else {"street": "", "number": "", "city": "", "lat": "", "lon": ""}
            ),
        )
        ics.append(v)
    out["infracontrol"] = ics
    ws = copy.deepcopy(d.get("windows_servers", {}))
    for i, s in enumerate(ws.get("servers", [])):
        s["hostname"] = f"SRV-{i+1:02d}"
        s["ip"] = f"10.200.1.{i+10}"
        s["pending_list"] = [f"Atualização cumulativa de exemplo (KB{9000000+i*10+k})" for k in range(len(s.get("pending_list", [])))]
    ws["tasks"], ws["config"], ws["state"] = [], {}, {}
    out["windows_servers"] = ws
    out["last_sync"] = now.strftime("%d/%m/%Y às %H:%M") + " (DEMO)"
    return out


# --------------------------------------------------------------- dados fixos
def build_maps(html, payload):
    maps = {"ip": {}, "user": {}, "host": {}}
    for i, ip in enumerate(sorted(set(re.findall(r"\b(?:10|172|192)\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", html)),
                                  key=lambda s: tuple(int(p) for p in s.split(".")))):
        maps["ip"][ip] = f"10.201.{i // 250}.{i % 250 + 1}"
    users = sorted(set(re.findall(r"CMB1\\\\([A-Za-z0-9_.\-]+)", html)), key=str.lower)
    for i, u in enumerate(users):
        maps["user"][u] = f"utilizador{i+1:02d}"
    for h_ in sorted(set(s.get("hostname", "") for s in payload.get("windows_servers", {}).get("servers", []))):
        if h_:
            maps["host"][h_] = None  # só para denylist (já substituídos no payload)
    return maps


def anonymize_static(html, maps):
    # utilizadores de domínio (CMB1\\nome) e as mesmas pessoas escritas "nome.apelido" / "Nome Apelido"
    for real, fake in maps["user"].items():
        html = html.replace("CMB1\\\\" + real, "DOMINIO\\\\" + fake)
        html = re.sub(re.escape(real), fake, html, flags=re.I)
        if "." in real:
            a, b = real.split(".", 1)
            html = re.sub(rf"\b{re.escape(a)}\s+{re.escape(b)}\b", "Utilizador " + fake[-2:], html, flags=re.I)
    # nome de apresentação ao lado de cada utilizador de domínio (pode ser nome real, p.ex. "Maria J Ferreira")
    html = re.sub(r'("user":\s*"DOMINIO\\\\utilizador(\d+)",\s*"name":\s*")[^"]*(")',
                  lambda m: f"{m.group(1)}Utilizador {m.group(2)}{m.group(3)}", html)
    # IPs (do mais longo para o mais curto, evita trocar prefixos)
    for ip in sorted(maps["ip"], key=len, reverse=True):
        html = re.sub(rf"(?<![\d.]){re.escape(ip)}(?![\d])", maps["ip"][ip], html)
    # domínios e emails
    html = re.sub(r"white\.cmb1\.local", "dominio.empresa.local", html, flags=re.I)
    html = re.sub(r"cmb1\.local", "empresa.local", html, flags=re.I)
    html = re.sub(r"cm-benavente\.pt", "exemplo.pt", html, flags=re.I)
    html = re.sub(r"\b[\w.+-]+@(?:[\w-]+\.)+(?:pt|com|local)\b", "demo@exemplo.pt", html)
    # pessoas (autor do painel)
    for pat, rep in [
        (r"nuno\.oliveira", "utilizador.demo"), (r"Nuno\s+Travanca", "Utilizador Demo"),
        (r"Nuno\s+Oliveira", "Utilizador Demo"), (r"travanca", "tecnico"),
        (r"\bNuno\b", "Utilizador"), (r"\bnuno\b", "utilizador"), (r"oliveira", "demo"),
    ]:
        html = re.sub(pat, rep, html, flags=re.I if pat.islower() or "\\" not in pat else 0)
    # nomes de máquinas
    html = re.sub(r"\bCMB(\d{1,3})\b", r"SRV\1", html)
    vdi = {}
    html = re.sub(r"(?i)\bVID[A-Z]\w*", lambda m: vdi.setdefault(m.group(0).lower(), f"vdi-srv{len(vdi)+1:02d}"), html)
    html = re.sub(r"\bPC-[A-Z0-9-]+", "PC-DEMO", html)
    html = re.sub(r"\bAIRC-\w+", "APP-DEMO", html)
    # equipamentos de rede: nº de série FortiGate, nomes de VLAN/rede e locais dos switches
    html = re.sub(r"\bFG\d+GTK\d+\b", "FG000000000000", html)
    html = re.sub(r"\bCMB-VLAN", "VLAN", html)
    nets, locs = {}, {}
    html = re.sub(r"\bBN\d{4}[A-Z]{1,2}\b", lambda m: nets.setdefault(m.group(0), f"REDE-{len(nets)+1:02d}"), html)
    html = re.sub(r"\b(?:SEDE|OBRAS|DMOUASU|ESQ)-[A-Z0-9-]+\b",
                  lambda m: locs.setdefault(m.group(0), f"LOCAL-{len(locs)+1:02d}"), html)
    # comunidade SNMP
    html = re.sub(r'("snmpCommunity"\s*:\s*")CMB(")', r"\1public\2", html)
    html = re.sub(r"(?i)(community[^\n]{0,60}?[\"'`=])CMB\b", r"\1public", html)
    return html


def leftovers(html, original, maps):
    bad = []
    bad += [ip for ip in maps["ip"] if re.search(rf"(?<![\d.]){re.escape(ip)}(?![\d])", html)]
    bad += [u for u in maps["user"] if re.search(re.escape(u), html, re.I)]
    bad += sorted(set(re.findall(r"\bFG\d+GTK\d+\b|\bBN\d{4}[A-Z]{1,2}\b|\bCMB-VLAN\w*|\b(?:SEDE|OBRAS|DMOUASU)-[A-Z0-9-]+\b", html)))
    for tok in ["cmb1", "cm-benavente", "travanca", "nuno", "oliveira", "VIDSER", "VIDRDESK", "snmpCommunity\": \"CMB"]:
        if re.search(re.escape(tok), html, re.I):
            bad.append(tok)
    bad += sorted(set(re.findall(r"\bCMB\d+\b", html)))
    bad += [h_ for h_ in sorted(set(re.findall(r"\bPC-(?!DEMO)[A-Z0-9-]+", html)))]
    # qualquer IP privado que não seja do intervalo de exemplo
    bad += [ip for ip in re.findall(r"\b(?:10|172|192)\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", html)
            if not (ip.startswith("10.200.") or ip.startswith("10.201."))]
    return sorted(set(bad))


def main():
    if not os.path.exists(SRC):
        sys.exit(f"Não encontrei {SRC}")
    html = open(SRC, encoding="utf-8").read().lstrip("\ufeff")
    m = PAYLOAD_RE.search(html)
    if not m:
        sys.exit("Não encontrei window.WEEKLY_DATA no HTML.")
    payload = json.loads(m.group(2))
    maps = build_maps(html, payload)
    demo = synth_payload(payload)
    html = html[: m.start(2)] + json.dumps(demo, ensure_ascii=False) + html[m.end(2):]
    html = anonymize_static(html, maps)  # também sobre os dados de exemplo (rede de segurança)
    # passwords e chaves (config.json, config_email.json, .env)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gerar_apresentacao as ga
    secrets = ga.collect_secrets()
    for value in sorted(secrets, key=len, reverse=True):
        html = html.replace(value, "********")
    html = re.sub(r"<title>(.*?)</title>",
                  lambda t: "<title>DEMO — " + t.group(1) + "</title>\n"
                  '<meta name="claude:search" content="Painel de demonstração com dados fictícios: resumo do dia com emails, '
                  "agenda, ocorrências de suporte informático, meteorologia, sessões de ambiente de trabalho remoto, switches "
                  "de rede e servidores Windows. Visual escuro, com separadores numerados, cartões, tabelas e mapas. "
                  'Também chamado dashboard de operações de TI.">',
                  html, count=1, flags=re.S)
    # as substituições acima não devem alterar o payload já anónimo; confirma
    bad = leftovers(html, None, maps)
    bad += [f"SEGREDO: {label}" for value, label in secrets.items() if value in html]
    if bad:
        print("ERRO: sobraram dados reais; o ficheiro NÃO foi gravado:", file=sys.stderr)
        for b in bad[:60]:
            print("  -", b, file=sys.stderr)
        sys.exit(1)
    with open(DST, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    print(f"OK: {DST} ({len(html):,} bytes) | IPs trocados: {len(maps['ip'])} | utilizadores: {len(maps['user'])}")


if __name__ == "__main__":
    main()
