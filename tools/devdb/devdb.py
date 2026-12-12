"""Run a local PostgreSQL server without Docker (development fallback).

Usage:  uv run --package kneepulse-devdb python tools/devdb/devdb.py
Data lives in ./.devdb (git-ignored). Prints a DATABASE_URL to put in .env.
Docker Compose (docker-compose.yml) remains the primary/production-like path.
"""

import signal
import sys
import time
from pathlib import Path

import pgserver
import psycopg

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / ".devdb"
DB_NAME = "kneepulse"


def _update_env(uri: str) -> None:
    """pgserver picks a free port, so keep .env's DATABASE_URL in sync."""
    env = ROOT / ".env"
    if not env.exists():
        return
    lines = env.read_text(encoding="utf-8").splitlines()
    out = [f"DATABASE_URL={uri}" if ln.startswith("DATABASE_URL=") else ln for ln in lines]
    if not any(ln.startswith("DATABASE_URL=") for ln in lines):
        out.append(f"DATABASE_URL={uri}")
    env.write_text("\n".join(out) + "\n", encoding="utf-8")


def main() -> None:
    srv = pgserver.get_server(DATA_DIR, cleanup_mode="stop")
    # srv.psql() breaks on paths containing spaces, so use psycopg directly.
    with psycopg.connect(srv.get_uri(), autocommit=True) as conn:
        row = conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DB_NAME,)).fetchone()
        if row is None:
            conn.execute(f'CREATE DATABASE "{DB_NAME}"')
    uri = srv.get_uri(DB_NAME).replace("postgresql://", "postgresql+psycopg://", 1)
    _update_env(uri)
    print(f"PostgreSQL running. DATABASE_URL={uri}", flush=True)
    if "--once" in sys.argv:
        return
    signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
