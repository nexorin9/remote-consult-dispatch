"""SQLite 表结构与事务迁移。

迁移表按版本顺序保存，逐条 SQL 在单个事务内执行；任一步失败则整批回滚，
库文件不会停在半迁移状态。审计表额外安装 UPDATE/DELETE 触发器，保证只增不改。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

from ..errors import SCHEMA_INVALID, AppError

SCHEMA_VERSION = 1

# 迁移表：版本号 -> 该版本要执行的 SQL 语句（顺序敏感）。
MIGRATIONS: dict[int, tuple[str, ...]] = {
    1: (
        """CREATE TABLE IF NOT EXISTS requests (
            request_id          TEXT PRIMARY KEY,
            source_org          TEXT NOT NULL DEFAULT '',
            patient_ref         TEXT NOT NULL DEFAULT '',
            received_at         TEXT NOT NULL DEFAULT '',
            requester_name      TEXT NOT NULL DEFAULT '',
            requester_dept      TEXT NOT NULL DEFAULT '',
            specialty_requested TEXT NOT NULL DEFAULT '',
            urgency_requested   TEXT NOT NULL DEFAULT '',
            summary_text        TEXT NOT NULL DEFAULT '',
            attachments         TEXT NOT NULL DEFAULT '[]',
            consent_signed      INTEGER NOT NULL DEFAULT 0,
            state               TEXT NOT NULL DEFAULT 'submitted',
            degraded            INTEGER NOT NULL DEFAULT 0,
            payload             TEXT NOT NULL DEFAULT '{}',
            analysis_error      TEXT NOT NULL DEFAULT '',
            created_at          TEXT NOT NULL DEFAULT '',
            updated_at          TEXT NOT NULL DEFAULT ''
        )""",
        """CREATE TABLE IF NOT EXISTS element_drafts (
            row_order     INTEGER NOT NULL,
            request_id    TEXT NOT NULL REFERENCES requests(request_id) ON DELETE CASCADE,
            element_code  TEXT NOT NULL DEFAULT '',
            value         TEXT NOT NULL DEFAULT '',
            evidence_span TEXT NOT NULL DEFAULT '',
            start_char    INTEGER NOT NULL DEFAULT 0,
            end_char      INTEGER NOT NULL DEFAULT 0,
            subject       TEXT NOT NULL DEFAULT 'unknown',
            coref_chain   TEXT NOT NULL DEFAULT '',
            confidence    REAL NOT NULL DEFAULT 0.0,
            status        TEXT NOT NULL DEFAULT 'unconfirmed',
            meta          TEXT NOT NULL DEFAULT '{}',
            PRIMARY KEY (request_id, row_order)
        )""",
        """CREATE TABLE IF NOT EXISTS audit (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id       TEXT NOT NULL,
            actor            TEXT NOT NULL DEFAULT '',
            action           TEXT NOT NULL DEFAULT '',
            at               TEXT NOT NULL DEFAULT '',
            element_summary  TEXT NOT NULL DEFAULT '[]',
            metadata         TEXT NOT NULL DEFAULT '{}',
            idempotency_key  TEXT NOT NULL DEFAULT ''
        )""",
        """CREATE TABLE IF NOT EXISTS receipts (
            request_id           TEXT PRIMARY KEY,
            receipt_no           TEXT NOT NULL DEFAULT '',
            status               TEXT NOT NULL DEFAULT '',
            returned_reason_code TEXT NOT NULL DEFAULT '',
            returned_reason_text TEXT NOT NULL DEFAULT '',
            returned_at          TEXT NOT NULL DEFAULT '',
            payload              TEXT NOT NULL DEFAULT '{}',
            saved_at             TEXT NOT NULL DEFAULT ''
        )""",
        """CREATE TABLE IF NOT EXISTS idempotency (
            key         TEXT PRIMARY KEY,
            request_id  TEXT NOT NULL,
            body_hash   TEXT NOT NULL DEFAULT '',
            body        TEXT NOT NULL DEFAULT '{}',
            created_at  TEXT NOT NULL DEFAULT ''
        )""",
        "CREATE INDEX IF NOT EXISTS idx_idempotency_request ON idempotency(request_id)",
        """CREATE TABLE IF NOT EXISTS templates (
            scope     TEXT PRIMARY KEY,
            version   TEXT NOT NULL DEFAULT '',
            saved_at  TEXT NOT NULL DEFAULT ''
        )""",
        """CREATE TABLE IF NOT EXISTS model_calls (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id TEXT NOT NULL,
            metadata   TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT ''
        )""",
        """CREATE TABLE IF NOT EXISTS cursors (
            name       TEXT PRIMARY KEY,
            value      TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT ''
        )""",
        """CREATE TABLE IF NOT EXISTS return_reasons (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id    TEXT NOT NULL,
            receipt_no    TEXT NOT NULL DEFAULT '',
            reason_code   TEXT NOT NULL DEFAULT '',
            reason_text   TEXT NOT NULL DEFAULT '',
            returned_at   TEXT NOT NULL DEFAULT '',
            indexed_at    TEXT NOT NULL DEFAULT '',
            UNIQUE (request_id, receipt_no, reason_code, returned_at)
        )""",
        """CREATE TRIGGER IF NOT EXISTS audit_no_update
        BEFORE UPDATE ON audit
        BEGIN
            SELECT RAISE(ABORT, 'AUDIT_IMMUTABLE');
        END""",
        """CREATE TRIGGER IF NOT EXISTS audit_no_delete
        BEFORE DELETE ON audit
        BEGIN
            SELECT RAISE(ABORT, 'AUDIT_IMMUTABLE');
        END""",
    ),
}

TABLES: tuple[str, ...] = (
    "requests",
    "element_drafts",
    "audit",
    "receipts",
    "idempotency",
    "templates",
    "model_calls",
    "cursors",
    "return_reasons",
)


def connect(path: str | Path) -> sqlite3.Connection:
    """打开（必要时创建）库文件，开启外键与行字典访问。"""
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _statements(versions: Iterable[int]) -> list[str]:
    sql: list[str] = []
    for version in versions:
        sql.extend(MIGRATIONS[version])
    return sql


def migrate(conn: sqlite3.Connection) -> int:
    """事务内把库升级到 SCHEMA_VERSION，失败整批回滚。"""
    current = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if current > SCHEMA_VERSION:
        raise AppError(
            SCHEMA_INVALID,
            "数据库版本高于本程序支持的版本",
            {"current": current, "supported": SCHEMA_VERSION},
        )
    versions = [v for v in sorted(MIGRATIONS) if v > current]
    if not versions:
        return current
    conn.execute("BEGIN IMMEDIATE")
    try:
        for statement in _statements(versions):
            conn.execute(statement)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
    except BaseException as exc:
        conn.rollback()
        raise AppError(
            SCHEMA_INVALID,
            "数据库迁移失败，已回滚",
            {"from": current, "to": SCHEMA_VERSION, "reason": str(exc)},
        ) from exc
    return SCHEMA_VERSION


__all__ = ["MIGRATIONS", "SCHEMA_VERSION", "TABLES", "connect", "migrate"]
