"""幂等：键口径、同键复用、异 payload 冲突与持久化。"""

from __future__ import annotations

import pytest

from remote_consult_dispatch.common import canonical_json, idempotency_key, sha256_text
from remote_consult_dispatch.dispatch_state import IdempotencyStore
from remote_consult_dispatch.errors import IDEMPOTENCY_CONFLICT
from remote_consult_dispatch.store import Dao, connect, migrate
from remote_consult_dispatch.teleconsult_client import TeleconsultClient
from remote_consult_dispatch.teleconsult_client.dispatch import build_body, send
from remote_consult_dispatch.dispatch_state import StateMachine

RID = "RC-20261110-000001"


def _dao(tmp_path, name="idem.db"):
    conn = connect(tmp_path / name)
    migrate(conn)
    return conn, Dao(conn)


def test_key_formula_and_order_independence():
    body = {"urgency": "urgent", "request_id": RID}
    reordered = {"request_id": RID, "urgency": "urgent"}
    expected = sha256_text(f"{RID}|{canonical_json(body)}")
    assert idempotency_key(RID, body) == expected
    assert IdempotencyStore.key(RID, body) == IdempotencyStore.key(RID, reordered)


def test_claim_same_key_returns_existing(tmp_path):
    conn, dao = _dao(tmp_path)
    try:
        store = IdempotencyStore(dao)
        body = {"request_id": RID, "specialty": "心血管内科"}
        key = store.key(RID, body)
        first = store.claim(RID, key, body)
        second = store.claim(RID, key, dict(body))
        assert first["existed"] is False
        assert second["existed"] is True
        assert second["key"] == first["key"] == key
        assert second["body"] == body
        assert len(dao.export_audit_rows()) == 0
    finally:
        conn.close()


def test_different_payload_for_same_request_conflicts(tmp_path):
    conn, dao = _dao(tmp_path)
    try:
        store = IdempotencyStore(dao)
        first = {"request_id": RID, "specialty": "心血管内科"}
        store.claim(RID, store.key(RID, first), first)
        second = {"request_id": RID, "specialty": "呼吸内科"}
        with pytest.raises(Exception) as excinfo:
            store.claim(RID, store.key(RID, second), second)
        assert excinfo.value.code == IDEMPOTENCY_CONFLICT
    finally:
        conn.close()


def test_wrong_key_is_rejected(tmp_path):
    conn, dao = _dao(tmp_path)
    try:
        store = IdempotencyStore(dao)
        with pytest.raises(Exception) as excinfo:
            store.claim(RID, "not-the-right-key", {"request_id": RID})
        assert excinfo.value.code == IDEMPOTENCY_CONFLICT
    finally:
        conn.close()


def test_idempotency_survives_reconnect(tmp_path):
    path = tmp_path / "idem.db"
    conn, dao = _dao(tmp_path)
    body = {"request_id": RID, "urgency": "urgent"}
    key = IdempotencyStore(dao).claim(RID, IdempotencyStore.key(RID, body), body)["key"]
    conn.close()

    conn = connect(path)
    migrate(conn)
    try:
        dao = Dao(conn)
        stored = IdempotencyStore(dao).get(key=key)
        assert stored["request_id"] == RID
        assert stored["body"] == body
    finally:
        conn.close()


def test_dispatch_after_5xx_keeps_same_key_and_single_order(fake_platform, tmp_path):
    conn, dao = _dao(tmp_path, "dispatch_idem.db")
    request = {
        "request_id": RID,
        "source_org": "中心卫生院",
        "patient_ref": "PT-REF-0001",
        "requester_name": "申请医师01",
    }
    dao.upsert_request(request)
    rows = [
        {
            "element_code": "chief_complaint",
            "value": "胸闷",
            "evidence_span": "胸闷",
            "start_char": 0,
            "end_char": 2,
            "subject": "patient",
            "coref_chain": "1",
            "confidence": 0.9,
            "status": "confirmed",
        }
    ]
    dao.replace_elements(RID, rows)
    machine = StateMachine(dao=dao)
    machine.transition(RID, "analyzing")
    machine.transition(RID, "pending_confirm")
    body = build_body(
        request,
        rows,
        {"specialty": "心血管内科", "urgency": "urgent", "missing_docs": []},
        "operator",
    )
    fake_platform.fail_next_dispatches(1)
    try:
        with TeleconsultClient(sleep_fn=lambda _delay: None) as client:
            receipt = send(client, dao, request, body)
        assert receipt["status"] == "dispatched"
        assert len(fake_platform.dispatches) == 1
        record = IdempotencyStore(dao).get(request_id=RID)
        assert record["key"] == idempotency_key(RID, body)
        assert fake_platform.dispatches[0]["idempotency_key"] == record["key"]
    finally:
        conn.close()
