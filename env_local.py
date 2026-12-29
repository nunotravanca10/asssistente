"""Carrega variáveis de um ficheiro .env local (ignorado pelo Git) para os.environ.

Formato: uma linha CHAVE=valor (comentários com #). Não substitui variáveis já definidas no Windows.
"""
import os


def load_env_file(path: str) -> int:
    n = 0
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key, val = key.strip(), val.strip()
                if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                    val = val[1:-1]
                if key and key not in os.environ:
                    os.environ[key] = val
                    n += 1
    except FileNotFoundError:
        pass
    return n
