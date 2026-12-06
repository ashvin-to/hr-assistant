"""Alembic migration reproduces the schema from scratch (offline, temp SQLite)."""

import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_DIR = Path(__file__).resolve().parents[1]

EXPECTED_TABLES = {"employees", "leave_types", "leave_balances", "leave_requests", "leave_policies"}


def test_alembic_upgrade_and_downgrade_roundtrip(tmp_path, monkeypatch):
    db_path = tmp_path / "migrated.db"
    url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    # alembic.ini's script_location is relative; pin it to the absolute path.
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)

    command.upgrade(cfg, "head")
    connection = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )}
        assert EXPECTED_TABLES <= tables
        balances_sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='leave_balances'"
        ).fetchone()[0]
        assert "ck_balance_used_lte_quota" in balances_sql
    finally:
        connection.close()

    command.downgrade(cfg, "base")
    connection = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )}
        assert not EXPECTED_TABLES & tables
    finally:
        connection.close()
