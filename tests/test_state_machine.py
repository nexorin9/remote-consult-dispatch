"""状态机：完整跃迁表、非法跃迁审计、降级态拦截。"""

from __future__ import annotations

import pytest

from remote_consult_dispatch.audit import AuditChain
from remote_consult_dispatch.dispatch_state import STATES, TRANSITIONS, StateMachine, can_transition
from remote_consult_dispatch.errors import STATE_INVALID_TRANSITION, AppError
from remote_consult_dispatch.store import Dao, connect, migrate

RID = "RC-20261110-000001"


def _setup(tmp_path, *, with_audit_chain=False):
    conn = connect(tmp_path / "state.db")
    migrate(conn)
    dao = Dao(conn)
    dao.upsert_request({"request_id": RID, "source_org": "中心卫生院"})
    machine = StateMachine(dao=dao, audit=AuditChain(dao) if with_audit_chain else None)
    return conn, dao, machine


def test_transitions_table_covers_all_states():
    assert set(TRANSITIONS) == set(STATES)
    for source, targets in TRANSITIONS.items():
        assert source in STATES
        for target in targets:
            assert target in STATES


def test_can_transition_matrix():
    assert can_transition("submitted", "analyzing")
    assert can_transition("pending_confirm", "dispatched")
    assert can_transition("pending_writeback", "dispatched")
    assert can_transition("dispatched", "returned")
    assert not can_transition("submitted", "dispatched")
    assert not can_transition("dispatched", "dispatched")
    assert not can_transition("confirmed", "pending_confirm")


def test_full_lifecycle_state_sequence(tmp_path):
    conn, dao, machine = _setup(tmp_path)
    try:
        sequence = [
            "analyzing",
            "pending_confirm",
            "pending_writeback",
            "dispatched",
            "returned",
            "pending_confirm",
        ]
        for target in sequence:
            assert machine.transition(RID, target, actor="operator") == target
            assert dao.get_request(RID)["state"] == target
        assert len(dao.list_audit(RID)) == len(sequence)
    finally:
        conn.close()


def test_illegal_transition_raises_and_writes_audit(tmp_path):
    conn, dao, machine = _setup(tmp_path)
    try:
        with pytest.raises(AppError) as excinfo:
            machine.transition(RID, "dispatched", actor="operator")
        assert excinfo.value.code == STATE_INVALID_TRANSITION
        assert dao.get_request(RID)["state"] == "submitted"
        audit = dao.list_audit(RID)
        assert len(audit) == 1
        assert audit[0]["action"] == "state_transition_rejected"
        assert audit[0]["actor"] == "operator"
        assert audit[0]["metadata"]["from"] == "submitted"
        assert audit[0]["metadata"]["to"] == "dispatched"
        assert audit[0]["metadata"]["error"] == STATE_INVALID_TRANSITION
    finally:
        conn.close()


def test_dispatched_cannot_be_redispatched(tmp_path):
    conn, dao, machine = _setup(tmp_path)
    try:
        for target in ("analyzing", "pending_confirm", "dispatched"):
            machine.transition(RID, target)
        with pytest.raises(AppError) as excinfo:
            machine.transition(RID, "dispatched")
        assert excinfo.value.code == STATE_INVALID_TRANSITION
        assert dao.get_request(RID)["state"] == "dispatched"
        assert dao.list_audit(RID)[-1]["action"] == "state_transition_rejected"
    finally:
        conn.close()


def test_confirmed_is_terminal(tmp_path):
    conn, dao, machine = _setup(tmp_path)
    try:
        machine.transition(RID, "analyzing")
        machine.transition(RID, "pending_confirm")
        machine.transition(RID, "dispatched")
        machine.transition(RID, "confirmed")
        with pytest.raises(AppError) as excinfo:
            machine.transition(RID, "pending_confirm")
        assert excinfo.value.code == STATE_INVALID_TRANSITION
    finally:
        conn.close()


def test_degraded_never_reaches_dispatched(tmp_path):
    conn, dao, machine = _setup(tmp_path)
    try:
        machine.transition(RID, "analyzing")
        machine.transition(RID, "pending_confirm")
        with pytest.raises(AppError) as excinfo:
            machine.transition(RID, "dispatched", actor="system", degraded=True)
        assert excinfo.value.code == STATE_INVALID_TRANSITION
        assert dao.get_request(RID)["state"] == "pending_confirm"
        assert dao.list_audit(RID)[-1]["metadata"]["degraded"] is True
    finally:
        conn.close()


def test_offline_queue_can_be_recovered(tmp_path):
    conn, dao, machine = _setup(tmp_path)
    try:
        machine.transition(RID, "offline_queue")
        assert dao.get_request(RID)["state"] == "offline_queue"
        machine.transition(RID, "submitted")
        machine.transition(RID, "analyzing")
        assert dao.get_request(RID)["state"] == "analyzing"
    finally:
        conn.close()


def test_machine_without_dao_tracks_state_locally():
    machine = StateMachine()
    assert machine.current_state(RID) == "submitted"
    assert machine.transition(RID, "analyzing") == "analyzing"
    with pytest.raises(AppError) as excinfo:
        machine.transition(RID, "dispatched")
    assert excinfo.value.code == STATE_INVALID_TRANSITION
    assert [event["action"] for event in machine.audit_events()] == [
        "state_transition",
        "state_transition_rejected",
    ]


def test_machine_uses_injected_audit_chain(tmp_path):
    conn, dao, machine = _setup(tmp_path, with_audit_chain=True)
    try:
        machine.transition(RID, "analyzing", actor="reviewer")
        assert dao.list_audit(RID)[0]["actor"] == "reviewer"
    finally:
        conn.close()
