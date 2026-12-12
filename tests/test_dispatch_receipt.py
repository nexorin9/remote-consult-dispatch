"""派单写回与回执回流：body 逐字段、确认拦截、退避耗尽恢复、退回索引。"""

from __future__ import annotations

import pytest

from remote_consult_dispatch.dispatch_state import IdempotencyStore, StateMachine
from remote_consult_dispatch.errors import (
    GUARD_URGENCY_INVALID,
    PLATFORM_UNAVAILABLE,
    STATE_CONFIRM_REQUIRED,
    STATUS_INVALID,
)
from remote_consult_dispatch.store import Dao, connect, migrate
from remote_consult_dispatch.teleconsult_client import TeleconsultClient
from remote_consult_dispatch.teleconsult_client.contract import DISPATCH_BODY_FIELDS, ELEMENT_FIELDS
from remote_consult_dispatch.teleconsult_client.dispatch import (
    build_body,
    recover_pending_writeback,
    send,
)
from remote_consult_dispatch.teleconsult_client.receipt import index_return_reason, parse_receipt

RID = "RC-20261110-000001"


def _row(element_code="chief_complaint", value="胸闷", status="confirmed", start=0):
    return {
        "element_code": element_code,
        "value": value,
        "evidence_span": value,
        "start_char": start,
        "end_char": start + len(value),
        "subject": "patient",
        "coref_chain": "1",
        "confidence": 0.9,
        "status": status,
    }


def _setup(tmp_path, name="dispatch.db", *, confirmed=True):
    conn = connect(tmp_path / name)
    migrate(conn)
    dao = Dao(conn)
    request = {
        "request_id": RID,
        "source_org": "中心卫生院",
        "patient_ref": "PT-REF-0001",
        "requester_name": "申请医师01",
        "urgency_requested": "urgent",
        "specialty_requested": "心内",
    }
    dao.upsert_request(request)
    rows = [
        _row(),
        _row("allergy", "青霉素过敏", "confirmed" if confirmed else "unconfirmed", 10),
    ]
    dao.replace_elements(RID, rows)
    machine = StateMachine(dao=dao)
    machine.transition(RID, "analyzing")
    machine.transition(RID, "pending_confirm")
    conclusion = {
        "specialty": "心血管内科",
        "specialty_raw": "心内",
        "specialty_basis": "基层请求心内科会诊",
        "urgency": "urgent",
        "missing_docs": [
            {"doc_code": "CONSENT", "doc_label": "知情同意书", "reason": "未签署", "basis": "法定要素"}
        ],
        "submitter": "申请医师01",
    }
    body = build_body(request, rows, conclusion, "operator01", "2026-11-10T09:00:00+08:00")
    return conn, dao, request, rows, conclusion, body


def test_build_body_field_by_field(tmp_path):
    conn, dao, request, rows, conclusion, body = _setup(tmp_path)
    try:
        assert tuple(body) == DISPATCH_BODY_FIELDS
        assert body["request_id"] == RID
        assert body["source_org"] == "中心卫生院"
        assert body["patient_ref"] == "PT-REF-0001"
        assert body["specialty"] == "心血管内科"
        assert body["specialty_raw"] == "心内"
        assert body["specialty_basis"] == "基层请求心内科会诊"
        assert body["urgency"] == "urgent"
        assert body["submitter"] == "申请医师01"
        assert body["operator"] == "operator01"
        assert body["dispatched_at"] == "2026-11-10T09:00:00+08:00"
        assert len(body["elements"]) == 2
        assert all(tuple(item) == ELEMENT_FIELDS for item in body["elements"])
        assert body["missing_docs"] == [
            {"doc_code": "CONSENT", "doc_label": "知情同意书", "reason": "未签署"}
        ]
    finally:
        conn.close()


def test_build_body_isolate_failed_rows(tmp_path):
    conn, dao, request, rows, conclusion, body = _setup(tmp_path, confirmed=False)
    try:
        assert len(body["elements"]) == 1
        assert body["elements"][0]["element_code"] == "chief_complaint"
    finally:
        conn.close()


def test_build_body_rejects_urgency_out_of_range(tmp_path):
    conn, dao, request, rows, conclusion, body = _setup(tmp_path)
    try:
        conclusion["urgency"] = "急诊"
        with pytest.raises(Exception) as excinfo:
            build_body(request, rows, conclusion, "operator01")
        assert excinfo.value.code == GUARD_URGENCY_INVALID
    finally:
        conn.close()


def test_send_rejects_unconfirmed_rows(fake_platform, tmp_path):
    conn, dao, request, rows, conclusion, body = _setup(
        tmp_path, "unconfirmed.db", confirmed=False
    )
    try:
        with TeleconsultClient(sleep_fn=lambda _delay: None) as client:
            with pytest.raises(Exception) as excinfo:
                send(client, dao, request, body)
        assert excinfo.value.code == STATE_CONFIRM_REQUIRED
        assert fake_platform.dispatches == []
        assert dao.get_request(RID)["state"] == "pending_confirm"
    finally:
        conn.close()


def test_send_blocks_degraded_request(fake_platform, tmp_path):
    conn, dao, request, rows, conclusion, body = _setup(tmp_path, "degraded.db")
    try:
        request["degraded"] = True
        with TeleconsultClient(sleep_fn=lambda _delay: None) as client:
            with pytest.raises(Exception) as excinfo:
                send(client, dao, request, body)
        assert excinfo.value.code == "STATE_INVALID_TRANSITION"
        assert fake_platform.dispatches == []
        assert dao.get_request(RID)["state"] == "pending_confirm"
    finally:
        conn.close()


def test_send_writes_receipt_and_finalizes_state(fake_platform, tmp_path):
    conn, dao, request, rows, conclusion, body = _setup(tmp_path, "ok.db")
    try:
        with TeleconsultClient(sleep_fn=lambda _delay: None) as client:
            receipt = send(client, dao, request, body, operator="operator01")
        assert receipt["status"] == "dispatched"
        assert dao.get_receipt(RID) == receipt
        assert dao.get_request(RID)["state"] == "dispatched"
        assert len(fake_platform.dispatches) == 1
        actions = [item["action"] for item in dao.list_audit(RID)]
        assert "state_transition" in actions
        assert "dispatch_succeeded" in actions
    finally:
        conn.close()


def test_returned_receipt_indexes_reason(fake_platform, tmp_path):
    conn, dao, request, rows, conclusion, body = _setup(tmp_path, "returned.db")
    returned = {
        "receipt_no": "RCV-RETURN-1",
        "status": "returned",
        "returned_reason_code": "MISSING_CONSENT",
        "returned_reason_text": "缺知情同意书",
        "returned_at": "2026-11-10T10:00:00+08:00",
    }
    fake_platform.set_receipt(RID, returned)
    try:
        with TeleconsultClient(sleep_fn=lambda _delay: None) as client:
            receipt = send(client, dao, request, body)
        assert receipt == returned
        assert dao.get_request(RID)["state"] == "returned"
        assert dao.list_return_reasons(RID)[0]["reason_code"] == "MISSING_CONSENT"
        assert any(
            item["action"] == "return_reason_indexed" for item in dao.list_audit(RID)
        )
    finally:
        conn.close()


def test_retry_exhausted_leaves_pending_writeback_then_recovers(fake_platform, tmp_path):
    conn, dao, request, rows, conclusion, body = _setup(tmp_path, "retry.db")
    fake_platform.fail_next_dispatches(20)
    try:
        with TeleconsultClient(sleep_fn=lambda _delay: None, max_retries=3) as client:
            with pytest.raises(Exception) as excinfo:
                send(client, dao, request, body)
        assert excinfo.value.code == PLATFORM_UNAVAILABLE
        assert dao.get_request(RID)["state"] == "pending_writeback"
        assert IdempotencyStore(dao).get(request_id=RID)["body"] == body
        assert any(item["action"] == "writeback_failed" for item in dao.list_audit(RID))

        fake_platform.dispatch_failures = 0
        with TeleconsultClient(sleep_fn=lambda _delay: None) as client:
            assert recover_pending_writeback(client, dao, RID) is True
        assert dao.get_request(RID)["state"] == "dispatched"
        assert len(fake_platform.dispatches) == 1
        assert fake_platform.dispatches[0]["idempotency_key"] == IdempotencyStore(dao).key(RID, body)
    finally:
        conn.close()


def test_recover_from_stored_receipt_without_network(fake_platform, tmp_path):
    conn, dao, request, rows, conclusion, body = _setup(tmp_path, "recover_receipt.db")
    try:
        StateMachine(dao=dao).transition(RID, "pending_writeback")
        receipt = {
            "receipt_no": "RCV-CACHED",
            "status": "confirmed",
            "returned_reason_code": "",
            "returned_reason_text": "",
            "returned_at": "",
        }
        dao.save_receipt(RID, receipt)
        with TeleconsultClient(sleep_fn=lambda _delay: None) as client:
            assert recover_pending_writeback(client, dao, RID) is True
        assert dao.get_request(RID)["state"] == "dispatched"
        assert fake_platform.dispatches == []
    finally:
        conn.close()


def test_parse_receipt_validates_status_and_fields():
    parsed = parse_receipt({"receipt_no": "RCV-1", "status": "dispatched"})
    assert parsed == {
        "receipt_no": "RCV-1",
        "status": "dispatched",
        "returned_reason_code": "",
        "returned_reason_text": "",
        "returned_at": "",
    }
    with pytest.raises(Exception) as excinfo:
        parse_receipt({"status": "unknown"})
    assert excinfo.value.code == STATUS_INVALID


def test_index_return_reason_helper(tmp_path):
    conn, dao = _setup(tmp_path, "helper.db")[:2]
    try:
        receipt = {
            "receipt_no": "RCV-1",
            "status": "returned",
            "returned_reason_code": "MISSING_CONSENT",
            "returned_reason_text": "缺知情同意书",
            "returned_at": "2026-11-10T10:00:00+08:00",
        }
        assert index_return_reason(dao, RID, receipt, [_row()]) is True
        assert index_return_reason(dao, RID, receipt, [_row()]) is False
    finally:
        conn.close()
