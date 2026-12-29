"""Gera resumo_apresentacao.html: cópia do painel sem passwords nem chaves.

Uso (na raiz do projeto):   python tools/gerar_apresentacao.py

Lê os segredos de config.json, consola_win_servers/config_email.json e .env, e
substitui cada valor por ******** no HTML. Falha se sobrar algum segredo.
O ficheiro resultante pode ser levado para outro PC; o original não é alterado.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "resumo_semanal.html")
DST = os.path.join(ROOT, "resumo_apresentacao.html")
MASK = "********"
MIN_LEN = 6  # evita estragar o HTML com valores curtos (ex.: comunidade SNMP)


def _json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def collect_secrets():
    secrets = {}

    def add(label, value):
        if isinstance(value, str) and len(value) >= MIN_LEN:
            secrets[value] = label

    cfg = _json(os.path.join(ROOT, "config.json"))
    add("chave Gemini", cfg.get("gemini_api_key"))
    sw = cfg.get("switch_credentials") or {}
    add("password switches", sw.get("password"))
    mail = _json(os.path.join(ROOT, "consola_win_servers", "config_email.json"))
    add("password SMTP", mail.get("smtp_pass"))
    try:
        with open(os.path.join(ROOT, ".env"), encoding="utf-8-sig") as f:
            for line in f:
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.strip().split("=", 1)
                    if any(t in k.upper() for t in ("PASS", "KEY", "SECRET", "TOKEN")):
                        add(k, v.strip().strip("\"'"))
    except FileNotFoundError:
        pass
    return secrets


def main():
    if not os.path.exists(SRC):
        sys.exit(f"Não encontrei {SRC}")
    with open(SRC, encoding="utf-8") as f:
        html = f.read()

    total = 0
    for value, label in sorted(collect_secrets().items(), key=lambda kv: -len(kv[0])):
        n = html.count(value)
        if n:
            html = html.replace(value, MASK)
            total += n
            print(f"  {label}: {n} substituição(ões)")

    leftovers = [v for v in collect_secrets() if v in html]
    if leftovers:
        sys.exit("ERRO: ainda há segredos no ficheiro; não foi gravado.")

    with open(DST, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    print(f"OK: {DST} ({len(html):,} bytes, {total} segredo(s) ocultado(s))")


if __name__ == "__main__":
    main()
