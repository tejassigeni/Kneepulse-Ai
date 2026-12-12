"""Run a local PostgreSQL server without Docker (development fallback).

Usage:  uv run --package kneepulse-devdb python tools/devdb/devdb.py
Data lives in ./.devdb (git-ignored). Creates the development database (`kneepulse`) and an
isolated integration-test database (`kneepulse_test`), then writes DATABASE_URL and
TEST_DATABASE_URL into .env. Docker Compose remains the primary/production-like path.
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
TEST_DB_NAME = "kneepulse_test"


def _set_env_var(lines: list[str], key: str, value: str) -> list[str]:
    out = [f"{key}={value}" if ln.startswith(f"{key}=") else ln for ln in lines]
    if not any(ln.startswith(f"{key}=") for ln in lines):
        out.append(f"{key}={value}")
    return out


def _update_env(values: dict[str, str]) -> None:
    """pgserver picks a free port, so keep .env's database URLs in sync."""
    env = ROOT / ".env"
    if not env.exists():
        return
    lines = env.read_text(encoding="utf-8").splitlines()
    for key, value in values.items():
        lines = _set_env_var(lines, key, value)
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    srv = pgserver.get_server(DATA_DIR, cleanup_mode="stop")
    # srv.psql() breaks on paths containing spaces, so use psycopg directly.
    with psycopg.connect(srv.get_uri(), autocommit=True) as conn:
        for name in (DB_NAME, TEST_DB_NAME):
            row = conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone()
            if row is None:
                conn.execute(f'CREATE DATABASE "{name}"')
    uri = srv.get_uri(DB_NAME).replace("postgresql://", "postgresql+psycopg://", 1)
    test_uri = srv.get_uri(TEST_DB_NAME).replace("postgresql://", "postgresql+psycopg://", 1)
    _update_env({"DATABASE_URL": uri, "TEST_DATABASE_URL": test_uri})
    print(f"PostgreSQL running. DATABASE_URL={uri}", flush=True)
    print(f"Integration test DB. TEST_DATABASE_URL={test_uri}", flush=True)
    if "--once" in sys.argv:
        return
    signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
