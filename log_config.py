"""Logging em ficheiro para o assistente (funciona também sem consola / .exe --noconsole).

- Ficheiro: %LOCALAPPDATA%\\AssistenteCMB\\logs\\<nome>.log (fora do OneDrive).
  Pode ser alterado com a variável de ambiente ASSISTENTE_LOG_DIR.
- Rotação: 5 ficheiros de 1 MB.
- Tudo o que o programa escreve com print() também fica no log.
- Erros não tratados (incluindo em threads) ficam registados com traceback.
- Passwords, tokens e chaves são ocultados antes de gravar.
"""
import logging
import os
import re
import sys
import threading
from logging.handlers import RotatingFileHandler

_CONFIGURED = False

_REDACT = [
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer ***"),
    (re.compile(r"(?i)(-pw\s+)\S+"), r"\1***"),
    (
        re.compile(r"(?i)((?:password|passwd|pass|pwd|secret|token|api[_-]?key|smtp_pass)[\"']?\s*[:=]\s*[\"']?)[^\s\"',}&]+"),
        r"\1***",
    ),
    (re.compile(r"AIza[0-9A-Za-z_-]{20,}"), "***"),
]


def redact(text: str) -> str:
    for rx, repl in _REDACT:
        text = rx.sub(repl, text)
    return text


class _RedactFilter(logging.Filter):
    def filter(self, record):
        try:
            record.msg = redact(record.getMessage())
            record.args = ()
        except Exception:
            pass
        return True


class _Tee:
    """Substitui sys.stdout/sys.stderr: escreve na consola (se existir) e no log."""

    def __init__(self, original, logger, level):
        self._orig = original
        self._logger = logger
        self._level = level
        self._buf = ""

    def write(self, data):
        if not isinstance(data, str):
            data = str(data)
        if self._orig is not None:
            try:
                self._orig.write(data)
            except Exception:
                pass
        self._buf += data
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            if line.strip():
                self._logger.log(self._level, line.rstrip())
        return len(data)

    def flush(self):
        if self._orig is not None:
            try:
                self._orig.flush()
            except Exception:
                pass

    def isatty(self):
        return bool(self._orig is not None and getattr(self._orig, "isatty", lambda: False)())

    def __getattr__(self, name):
        return getattr(self._orig, name)


def get_log_dir() -> str:
    base = os.getenv("ASSISTENTE_LOG_DIR")
    if not base:
        root = os.getenv("LOCALAPPDATA") or os.path.expanduser("~")
        base = os.path.join(root, "AssistenteCMB", "logs")
    os.makedirs(base, exist_ok=True)
    return base


def setup_logging(name: str = "assistente", level: int = logging.INFO) -> logging.Logger:
    """Configura o logging uma única vez e devolve o logger `name`."""
    global _CONFIGURED
    if _CONFIGURED:
        return logging.getLogger(name)

    root = logging.getLogger()
    root.setLevel(level)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s [%(name)s] %(message)s", "%Y-%m-%d %H:%M:%S")

    try:
        path = os.path.join(get_log_dir(), f"{name}.log")
        fh = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=5, encoding="utf-8")
        fh.setFormatter(fmt)
        fh.addFilter(_RedactFilter())
        root.addHandler(fh)
    except Exception as e:  # sem permissões / disco cheio: não impede o programa de arrancar
        sys.stderr and sys.stderr.write(f"[log] Não foi possível criar o ficheiro de log: {e}\n")

    # Tudo o que é print() passa também para o log
    sys.stdout = _Tee(sys.stdout, logging.getLogger("stdout"), logging.INFO)
    sys.stderr = _Tee(sys.stderr, logging.getLogger("stderr"), logging.ERROR)

    def _excepthook(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        logging.getLogger("crash").critical("Erro não tratado", exc_info=(exc_type, exc, tb))

    def _thread_hook(args):
        if args.exc_type is SystemExit:
            return
        logging.getLogger("thread").error(
            "Erro não tratado na thread %s", getattr(args.thread, "name", "?"),
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )

    sys.excepthook = _excepthook
    threading.excepthook = _thread_hook

    _CONFIGURED = True
    log = logging.getLogger(name)
    log.info("=== %s iniciado (pid %s) ===", name, os.getpid())
    return log
