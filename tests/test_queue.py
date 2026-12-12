"""增量拉取：分页、游标、批内失败隔离与平台不可达离线态。"""

from __future__ import annotations

from remote_consult_dispatch.audit import AuditChain
from remote_consult_dispatch.errors import REQUEST_ID_INVALID
from remote_consult_dispatch.store import Dao, connect, migrate
from remote_consult_dispatch.teleconsult_client import TeleconsultClient
from remote_consult_dispatch.teleconsult_client.queue import CURSOR_NAME, fetch_incremental

DATE = "2026-11-10"


def _dao(tmp_path, name="queue.db"):
    conn = connect(tmp_path / name)
    migrate(conn)
    return conn, Dao(conn)


def _client():
    return TeleconsultClient(sleep_fn=lambda _delay: None)


def test_incremental_fetch_pagination_and_cursor(fake_platform, sample_requests, tmp_path):
    fake_platform.requests = sample_requests[:5]
    conn, dao = _dao(tmp_path)
    try:
        with _client() as client:
            fresh = fetch_incremental(client, dao, DATE, page_size=2)
        assert [item["request_id"] for item in fresh] == [
            item["request_id"] for item in sample_requests[:5]
        ]
        assert len(dao.list_requests()) == 5
        assert dao.get_cursor(CURSOR_NAME) == sample_requests[4]["request_id"]
        assert [item["request_id"] for item in dao.list_audit()] == [
            item["request_id"] for item in sample_requests[:5]
        ]
        with _client() as client:
            assert fetch_incremental(client, dao, DATE, page_size=2) == []
        assert len(dao.list_requests()) == 5
    finally:
        conn.close()


def test_invalid_item_does_not_stop_batch(fake_platform, sample_requests, tmp_path):
    invalid = {**sample_requests[0], "request_id": "BAD-ID"}
    fake_platform.requests = [sample_requests[0], invalid, sample_requests[1]]
    conn, dao = _dao(tmp_path)
    try:
        with _client() as client:
            fresh = fetch_incremental(client, dao, DATE)
        assert len(fresh) == 2
        assert len(dao.list_requests()) == 2
        rejected = [
            row for row in dao.list_audit() if row["action"] == "queue_item_rejected"
        ]
        assert len(rejected) == 1
        assert rejected[0]["metadata"]["error"] == REQUEST_ID_INVALID
    finally:
        conn.close()


def test_explicit_cursor_skips_seen_requests(fake_platform, sample_requests, tmp_path):
    fake_platform.requests = sample_requests[:4]
    conn, dao = _dao(tmp_path)
    try:
        cursor = sample_requests[2]["request_id"]
        with _client() as client:
            fresh = fetch_incremental(client, dao, DATE, cursor=cursor)
        assert [item["request_id"] for item in fresh] == [sample_requests[3]["request_id"]]
        assert dao.get_cursor(CURSOR_NAME) == sample_requests[3]["request_id"]
    finally:
        conn.close()


def test_platform_unavailable_marks_offline_and_keeps_cursor(fake_platform, sample_requests, tmp_path):
    fake_platform.requests = sample_requests[:2]
    conn, dao = _dao(tmp_path)
    try:
        with _client() as client:
            fetch_incremental(client, dao, DATE)
        cursor_before = dao.get_cursor(CURSOR_NAME)

        fake_platform.fail_next_queue(10)
        with _client() as client:
            assert fetch_incremental(client, dao, DATE) == []
            assert client.last_queue_error["code"] == "PLATFORM_UNAVAILABLE"
        assert dao.get_cursor(CURSOR_NAME) == cursor_before
        assert all(item["state"] == "offline_queue" for item in dao.list_requests())
        offline_audits = [
            row for row in dao.list_audit() if row["action"] == "queue_offline"
        ]
        assert len(offline_audits) == 2
        assert all(row["metadata"]["cursor"] == cursor_before for row in offline_audits)
    finally:
        conn.close()


def test_cursor_survives_reconnect(fake_platform, sample_requests, tmp_path):
    path = tmp_path / "queue.db"
    fake_platform.requests = sample_requests[:3]
    conn, dao = _dao(tmp_path)
    with _client() as client:
        fetch_incremental(client, dao, DATE)
    conn.close()

    conn = connect(path)
    migrate(conn)
    try:
        assert Dao(conn).get_cursor(CURSOR_NAME) == sample_requests[2]["request_id"]
    finally:
        conn.close()


def test_queue_ingest_audit_uses_dao_not_bypass(tmp_path):
    conn, dao = _dao(tmp_path, "audit_queue.db")
    try:
        AuditChain(dao).append("RC-20261110-000001", "operator", "manual_note")
        assert len(dao.export_audit_rows()) == 1
    finally:
        conn.close()
