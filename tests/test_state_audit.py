"""状态机与审计链联动：非法跃迁留痕、脱敏摘要与二次派单审计。"""

from __future__ import annotations

import pytest

from remote_consult_dispatch.audit import AuditChain
from remote_consult_dispatch.common import canonical_json
from remote_consult_dispatch.dispatch_state import StateMachine
from remote_consult_dispatch.dispatch_state.idempotency import IdempotencyStore
from remote_consult_dispatch.errors import STATE_INVALID_TRANSITION
from remote_consult_dispatch.store import Dao, connect, migrate
from remote_consult_dispatch.teleconsult_client import TeleconsultClient
from remote_consult_dispatch.teleconsult_client.dispatch import build_body, send

RID = "RC-20261110-000001"


def _setup(tmp_path):
    conn = connect(tmp_path / "state_audit.db")
    migrate(conn)
    dao = Dao(conn)
    dao.upsert_request({"request_id": RID, "source_org": "中心卫生院"})
    return conn, dao, AuditChain(dao)


def test_each_illegal_transition_appends_one_audit(tmp_path):
    conn, dao, audit = _setup(tmp_path)
    try:
        machine = StateMachine(dao=dao, audit=audit)
        for target in ("dispatched", "returned", "confirmed"):
            with pytest.raises(Exception) as excinfo:
                machine.transition(RID, target)
            assert excinfo.value.code == STATE_INVALID_TRANSITION
        rows = audit.query(RID)
        assert len(rows) == 3
        assert all(row["action"] == "state_transition_rejected" for row in rows)
        assert [row["metadata"]["to"] for row in rows] == ["dispatched", "returned", "confirmed"]
    finally:
        conn.close()


def test_degraded_rejection_audit_records_flag_and_error(tmp_path):
    conn, dao, audit = _setup(tmp_path)
    try:
        machine = StateMachine(dao=dao, audit=audit)
        machine.transition(RID, "analyzing")
        machine.transition(RID, "pending_confirm")
        with pytest.raises(Exception):
            machine.transition(RID, "dispatched", degraded=True)
        final = audit.query(RID)[-1]
        assert final["metadata"]["degraded"] is True
        assert final["metadata"]["error"] == STATE_INVALID_TRANSITION
        assert final["metadata"]["from"] == "pending_confirm"
    finally:
        conn.close()


def test_audit_summary_has_no_raw_text(tmp_path):
    conn, dao, audit = _setup(tmp_path)
    try:
        rows = [
            {
                "element_code": "chief_complaint",
                "value": "患者姓名张三胸闷气促",
                "evidence_span": "患者姓名张三胸闷气促",
                "start_char": 0,
                "end_char": 10,
                "subject": "patient",
                "coref_chain": "1",
                "confidence": 0.9,
                "status": "confirmed",
            }
        ]
        audit.append(RID, "operator", "elements_confirmed", element_summary=rows)
        record = audit.query(RID)[0]
        assert record["element_summary"] == [
            {
                "element_code": "chief_complaint",
                "start_char": 0,
                "end_char": 10,
                "status": "confirmed",
            }
        ]
        assert "胸闷" not in canonical_json(record)
        assert "张三" not in canonical_json(record)
        assert audit.scan_phi() == []
    finally:
        conn.close()


def test_duplicate_dispatch_leaves_audit_but_only_one_platform_call(fake_platform, tmp_path):
    conn = connect(tmp_path / "dup.db")
    migrate(conn)
    dao = Dao(conn)
    request = {
        "request_id": RID,
        "source_org": "中心卫生院",
        "patient_ref": "PT-REF-0001",
        "requester_name": "申请医师01",
    }
    dao.upsert_request(request)
    row = {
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
    dao.replace_elements(RID, [row])
    machine = StateMachine(dao=dao, audit=AuditChain(dao))
    machine.transition(RID, "analyzing")
    machine.transition(RID, "pending_confirm")
    body = build_body(
        request,
        [row],
        {"specialty": "心血管内科", "urgency": "routine", "missing_docs": []},
        "operator",
        "2026-11-10T09:00:00+08:00",
    )
    try:
        with TeleconsultClient(sleep_fn=lambda _delay: None) as client:
            first = send(client, dao, request, body)
            second = send(client, dao, request, body)
        assert first == second
        assert len(fake_platform.dispatches) == 1
        actions = [row_["action"] for row_ in dao.list_audit(RID)]
        assert "dispatch_succeeded" in actions
        assert actions.count("dispatch_duplicate_skipped") == 1
        key = IdempotencyStore(dao).key(RID, body)
        assert any(row_["idempotency_key"] == key for row_ in dao.list_audit(RID))
    finally:
        conn.close()
