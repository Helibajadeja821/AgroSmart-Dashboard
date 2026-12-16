"""Small DB-API compatibility layer for local SQLite and hosted PostgreSQL."""
from __future__ import annotations

import re
import sqlite3
from typing import Any

from config import app_config as cfg

try:
    import psycopg
except ImportError:
    psycopg = None


class Row(dict):
    """Mapping rows that also retain SQLite's numeric-index behavior."""
    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


def row_factory(cursor):
    columns = [column.name for column in cursor.description]
    return lambda values: Row(zip(columns, values))


def using_postgres() -> bool:
    return bool(cfg.DATABASE_URL)


def _postgres_sql(sql: str) -> str:
    return re.sub(r"\?", "%s", sql)


class Connection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql: str, params: tuple[Any, ...] = ()):
        return self.raw.execute(_postgres_sql(sql) if using_postgres() else sql, params)

    def executescript(self, script: str):
        if using_postgres():
            with self.raw.cursor() as cursor:
                for statement in script.split(";"):
                    if statement.strip():
                        cursor.execute(statement)
        else:
            return self.raw.executescript(script)

    def cursor(self):
        return self.raw.cursor()

    def commit(self):
        return self.raw.commit()

    def close(self):
        return self.raw.close()

    def __getattr__(self, name):
        return getattr(self.raw, name)


def connect():
    if using_postgres():
        if psycopg is None:
            raise RuntimeError("DATABASE_URL is set but psycopg is not installed")
        return Connection(psycopg.connect(cfg.DATABASE_URL, row_factory=row_factory))
    cfg.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(cfg.DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    return Connection(connection)


def execute(connection, sql: str, params: tuple[Any, ...] = ()):
    return connection.execute(sql, params)


def executescript(connection, statements: list[str]) -> None:
    if using_postgres():
        with connection.cursor() as cursor:
            for statement in statements:
                cursor.execute(statement)
    else:
        connection.executescript("\n".join(statements))


def value(row, key: str, index: int = 0):
    return row[key] if isinstance(row, dict) else row[index]


POSTGRES_SCHEMA = [
    "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS admin_user (id TEXT PRIMARY KEY, password_hash TEXT NOT NULL, is_default_password INTEGER NOT NULL DEFAULT 1)",
    "CREATE TABLE IF NOT EXISTS devices (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, device_id TEXT UNIQUE NOT NULL, key_hash TEXT NOT NULL, paired_at DOUBLE PRECISION NOT NULL, last_seen_at DOUBLE PRECISION, fw TEXT, owner_id TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS pairing_requests (code TEXT PRIMARY KEY, device_id TEXT NOT NULL, fw TEXT, expires_at DOUBLE PRECISION NOT NULL, claimed INTEGER NOT NULL DEFAULT 0, device_key TEXT)",
    "CREATE TABLE IF NOT EXISTS settings_data (owner_id TEXT PRIMARY KEY, data TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS telemetry (id BIGSERIAL PRIMARY KEY, device_id TEXT NOT NULL, ts DOUBLE PRECISION NOT NULL, raw INTEGER NOT NULL, moisture_pct DOUBLE PRECISION NOT NULL, pump_on INTEGER NOT NULL, mode TEXT NOT NULL, rssi INTEGER, uptime_sec INTEGER, fw TEXT)",
    "CREATE TABLE IF NOT EXISTS events (id BIGSERIAL PRIMARY KEY, device_id TEXT NOT NULL, type TEXT NOT NULL, reason TEXT, ts DOUBLE PRECISION NOT NULL, value DOUBLE PRECISION)",
    "CREATE TABLE IF NOT EXISTS commands (id BIGSERIAL PRIMARY KEY, device_id TEXT NOT NULL, action TEXT NOT NULL, duration_sec INTEGER NOT NULL, created_at DOUBLE PRECISION NOT NULL, acked_at DOUBLE PRECISION)",
]


def migrate_sqlite_to_postgres(connection) -> int:
    source_path = cfg.SQLITE_MIGRATION_PATH
    if not using_postgres() or not source_path.exists():
        return 0
    source = sqlite3.connect(source_path)
    source.row_factory = sqlite3.Row
    tables = {
        "settings": ["key", "value"],
        "admin_user": ["id", "password_hash", "is_default_password"],
        "devices": ["id", "name", "device_id", "key_hash", "paired_at", "last_seen_at", "fw", "owner_id"],
        "pairing_requests": ["code", "device_id", "fw", "expires_at", "claimed", "device_key"],
        "settings_data": ["owner_id", "data"],
        "telemetry": ["id", "device_id", "ts", "raw", "moisture_pct", "pump_on", "mode", "rssi", "uptime_sec", "fw"],
        "events": ["id", "device_id", "type", "reason", "ts", "value"],
        "commands": ["id", "device_id", "action", "duration_sec", "created_at", "acked_at"],
    }
    copied = 0
    try:
        for table, columns in tables.items():
            rows = source.execute(f"SELECT {','.join(columns)} FROM {table}").fetchall()
            placeholders = ",".join("?" for _ in columns)
            sql = f"INSERT INTO {table} ({','.join(columns)}) VALUES ({placeholders}) ON CONFLICT DO NOTHING"
            for row in rows:
                execute(connection, sql, tuple(row))
                copied += 1
        connection.commit()
    finally:
        source.close()
    return copied
