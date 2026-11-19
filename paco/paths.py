"""Paths and connection settings for a private, relocatable workstation install."""
import hashlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = Path(os.environ.get("PACO_RUNTIME", ROOT / "runtime")).resolve()
RELEASE = RUNTIME / "release"
PGDATA = RUNTIME / "postgres"
PORT = 55439
SOCKET = Path(f"/tmp/paco-{os.getuid()}-{hashlib.sha256(os.fsencode(RUNTIME)).hexdigest()[:12]}")
DBNAME = "paco_preds"

def dsn():
    return os.environ.get("PACO_DSN") or f"host={SOCKET} port={PORT} dbname={DBNAME} connect_timeout=5"
