"""SQLite 存储：事务迁移、表结构、只增不改触发器与全部 DAO 方法。"""

from __future__ import annotations

import sqlite3

import pytest

from remote_consult_dispatch.errors import IDEMPOTENCY_CONFLICT, SCHEMA_INVALID, AppError
from remote_consult_dispatch.store import SCHEMA_VERSION, TABLES, Dao, connect, migrate
from remote_consult_dispatch.store import schema as schema_module

RID = "RC-20261110-000001"


def _setup(tmp_path, name="store.db"):
    conn = connect(tmp_path / name)
    migrate(conn)
    return conn, Dao(conn)


def test_schema_version_tables_and_foreign_keys(tmp_path):
    conn, dao = _setup(tmp_path)
    try:
        assert SCHEMA_VERSION == 1
        assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        names = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert set(TABLES) <= names
        triggers = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")
        }
        assert {"audit_no_update", "audit_no_delete"} <= triggers
    finally:
        conn.close()


def test_migrate_is_idempotent(tmp_path):
    conn, _dao = _setup(tmp_path)
    try:
        assert migrate(conn) == SCHEMA_VERSION
        assert migrate(conn) == SCHEMA_VERSION
    finally:
        conn.close()


def test_migrate_rolls_back_on_bad_statement(tmp_path, monkeypatch):
    monkeypatch.setitem(
        schema_module.MIGRATIONS,
        1,
        schema_module.MIGRATIONS[1] + ("THIS IS NOT VALID SQL",),
    )
    conn = connect(tmp_path / "broken.db")
    try:
        with pytest.raises(AppError) as excinfo:
            migrate(conn)
        assert excinfo.value.code == SCHEMA_INVALID
        tables = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        assert tables == []
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 0
    finally:
        conn.close()


def test_request_upsert_is_inbound_idempotent(tmp_path):
    conn, dao = _setup(tmp_path)
    try:
        request = {"request_id": RID, "source_org": "中心卫生院", "summary_text": "胸闷"}
        dao.upsert_request(request)
        dao.set_request_state(RID, "analyzing")
        dao.upsert_request(request)
        assert dao.get_request(RID)["state"] == "analyzing"
        assert len(dao.list_requests()) == 1
        assert len(dao.list_requests(state="analyzing")) == 1
        assert len(dao.list_requests(degraded=True)) == 0
    finally:
        conn.close()


def test_element_crud(tmp_path):
    conn, dao = _setup(tmp_path)
    try:
        dao.upsert_request({"request_id": RID})
        base = {
            "element_code": "chief_complaint",
            "value": "胸闷",
            "evidence_span": "胸闷",
            "start_char": 0,
            "end_char": 2,
            "subject": "patient",
            "coref_chain": "1",
            "confidence": 0.9,
            "status": "unconfirmed",
        }
        second = {**base, "element_code": "allergy", "value": "青霉素", "start_char": 3, "end_char": 6}
        dao.replace_elements(RID, [base, second])
        rows = dao.list_elements(RID)
        assert len(rows) == 2
        assert set(rows[0]) == {
            "element_code", "value", "evidence_span", "start_char", "end_char",
            "subject", "coref_chain", "confidence", "status",
        }
        assert dao.update_element(RID, 1, {"status": "confirmed", "value": "青霉素过敏"}) == 1
        assert dao.list_elements(RID)[1]["status"] == "confirmed"
        assert dao.update_element(RID, {"start_char": 0}, {"status": "rejected"}) == 1
        assert dao.list_elements(RID)[0]["status"] == "rejected"
        dao.replace_elements(RID, [base])
        assert len(dao.list_elements(RID)) == 1
    finally:
        conn.close()


def test_audit_is_insert_only(tmp_path):
    conn, dao = _setup(tmp_path)
    try:
        dao.append_audit(RID, "operator", "elements_confirmed", element_summary=[{"element_code": "allergy"}])
        assert len(dao.export_audit_rows()) == 1
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE audit SET actor = 'other'")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM audit")
    finally:
        conn.close()


def test_receipt_and_return_reason_storage(tmp_path):
    conn, dao = _setup(tmp_path)
    try:
        receipt = {
            "receipt_no": "RCV-1",
            "status": "returned",
            "returned_reason_code": "MISSING_CONSENT",
            "returned_reason_text": "缺知情同意书",
            "returned_at": "2026-11-10T09:00:00+08:00",
        }
        dao.save_receipt(RID, receipt)
        assert dao.get_receipt(RID) == receipt
        assert dao.index_return_reason(RID, "MISSING_CONSENT", "缺知情同意书", receipt["returned_at"], "RCV-1")
        assert not dao.index_return_reason(RID, "MISSING_CONSENT", "缺知情同意书", receipt["returned_at"], "RCV-1")
        assert len(dao.list_return_reasons(RID)) == 1
    finally:
        conn.close()


def test_cursor_template_and_model_call(tmp_path):
    conn, dao = _setup(tmp_path)
    try:
        assert dao.get_cursor("queue") == ""
        dao.set_cursor("queue", RID)
        assert dao.get_cursor("queue") == RID
        assert dao.get_template_version("org", default="v0") == "v0"
        dao.save_template_version("org", "v1")
        assert dao.get_template_version("org") == "v1"
        dao.save_model_call(RID, {"model": "test-model", "retries": 1})
        calls = dao.list_model_calls(RID)
        assert len(calls) == 1
        assert calls[0]["metadata"]["model"] == "test-model"
    finally:
        conn.close()


def test_idempotency_conflict_and_lookup(tmp_path):
    conn, dao = _setup(tmp_path)
    try:
        body = {"request_id": RID, "urgency": "routine"}
        first = dao.claim_idempotency(RID, "key-1", body)
        assert first["existed"] is False
        assert dao.get_idempotency(key="key-1")["body"] == body
        with pytest.raises(AppError) as excinfo:
            dao.claim_idempotency(RID, "key-2", {"request_id": RID, "urgency": "urgent"})
        assert excinfo.value.code == IDEMPOTENCY_CONFLICT
    finally:
        conn.close()


def test_dao_transaction_rolls_back(tmp_path):
    conn, dao = _setup(tmp_path)
    try:
        with pytest.raises(RuntimeError):
            with dao.transaction():
                dao.upsert_request({"request_id": RID})
                raise RuntimeError("boom")
        assert dao.get_request(RID) is None
        assert not conn.in_transaction
    finally:
        conn.close()
