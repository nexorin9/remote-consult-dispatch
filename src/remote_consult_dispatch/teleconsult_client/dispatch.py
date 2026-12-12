"""派单写回：请求体组装、未确认拦截、幂等发送与 pending_writeback 恢复。"""

from __future__ import annotations

from ..audit.chain import AuditChain
from ..common import utc_now_iso, valid_request_id
from ..dispatch_state.idempotency import IdempotencyStore
from ..dispatch_state.machine import StateMachine
from ..errors import (
    GUARD_URGENCY_INVALID,
    REQUEST_ID_INVALID,
    STATE_CONFIRM_REQUIRED,
    AppError,
)
from .contract import DISPATCH_BODY_FIELDS, ELEMENT_FIELDS
from .receipt import index_return_reason, parse_receipt


def _field(source, name: str, default=None):
    if source is None:
        return default
    if isinstance(source, dict):
        return source.get(name, default)
    return getattr(source, name, default)


def build_body(
    request: dict,
    rows: list[dict],
    conclusion,
    operator: str,
    dispatched_at: str | None = None,
) -> dict:
    """按 §2.4 逐字段组装派单 body；只带已确认要素行。"""
    request_id = _field(request, "request_id", "")
    if not valid_request_id(request_id):
        raise AppError(REQUEST_ID_INVALID, "request_id 格式不符", {"request_id": request_id})

    urgency = _field(conclusion, "urgency", "") or _field(request, "urgency_requested", "routine")
    if urgency not in {"routine", "urgent"}:
        raise AppError(GUARD_URGENCY_INVALID, "会诊类别越界", {"urgency": urgency})

    elements = []
    for row in rows:
        if row.get("status") != "confirmed":
            continue
        elements.append({name: row.get(name, "") for name in ELEMENT_FIELDS})

    missing_docs = []
    for doc in _field(conclusion, "missing_docs", []) or []:
        missing_docs.append(
            {
                "doc_code": _field(doc, "doc_code", ""),
                "doc_label": _field(doc, "doc_label", ""),
                "reason": _field(doc, "reason", ""),
            }
        )

    body = {
        "request_id": request_id,
        "source_org": _field(request, "source_org", ""),
        "patient_ref": _field(request, "patient_ref", ""),
        "specialty": _field(conclusion, "specialty", ""),
        "specialty_raw": _field(conclusion, "specialty_raw", "")
        or _field(request, "specialty_requested", ""),
        "specialty_basis": _field(conclusion, "specialty_basis", ""),
        "urgency": urgency,
        "elements": elements,
        "missing_docs": missing_docs,
        "submitter": _field(conclusion, "submitter", "") or _field(request, "requester_name", ""),
        "operator": operator or _field(conclusion, "operator", "") or "",
        "dispatched_at": dispatched_at or utc_now_iso(),
    }
    return {name: body[name] for name in DISPATCH_BODY_FIELDS}


def _finalize_receipt(dao, request_id: str, receipt: dict, actor: str, rows=None, key: str = "") -> dict:
    """回执落库 + 状态推进到 dispatched/returned。"""
    dao.save_receipt(request_id, receipt)
    index_return_reason(dao, request_id, receipt, rows or [])
    target = "returned" if receipt["status"] == "returned" else "dispatched"
    if dao.get_request(request_id)["state"] != target:
        StateMachine(dao=dao).transition(request_id, target, actor=actor)
    AuditChain(dao).append(
        request_id,
        actor,
        "dispatch_succeeded",
        element_summary=rows or [],
        metadata={"receipt_no": receipt["receipt_no"], "status": receipt["status"]},
        idempotency_key=key,
    )
    return receipt


def send(client, dao, request: dict, body: dict, operator: str | None = None) -> dict:
    """发送派单；已 dispatched 直接返回既有回执，不再落第二单。"""
    request_id = _field(request, "request_id", "")
    if not valid_request_id(request_id):
        raise AppError(REQUEST_ID_INVALID, "request_id 格式不符", {"request_id": request_id})
    actor = operator or "operator"
    audit = AuditChain(dao)
    machine = StateMachine(dao=dao, audit=audit)

    existing = dao.get_receipt(request_id)
    if existing is not None:
        audit.append(
            request_id,
            actor,
            "dispatch_duplicate_skipped",
            metadata={"receipt_no": existing.get("receipt_no", "")},
        )
        return existing

    rows = dao.list_elements(request_id)
    unconfirmed = [row for row in rows if row.get("status") == "unconfirmed"]
    if unconfirmed or not rows:
        raise AppError(
            STATE_CONFIRM_REQUIRED,
            "存在未确认要素，拒绝派单",
            {"request_id": request_id, "unconfirmed": len(unconfirmed)},
        )

    record = dao.get_request(request_id)
    degraded = bool(_field(request, "degraded", False)) or bool(record and record.get("degraded"))
    if degraded:
        # 降级态禁止进入 dispatched，借状态机写非法跃迁审计后抛错。
        machine.transition(request_id, "dispatched", actor=actor, degraded=True)

    key = IdempotencyStore(dao).key(request_id, body)
    claim = IdempotencyStore(dao).claim(request_id, key, body)

    current = machine.current_state(request_id)
    if current != "pending_writeback":
        machine.transition(request_id, "pending_writeback", actor=actor)

    try:
        response = client.dispatch(request_id, body)
        receipt = parse_receipt(response)
        try:
            receipt = parse_receipt(client.fetch_receipt(request_id))
        except AppError as exc:
            dao.save_receipt(request_id, receipt)
            audit.append(
                request_id,
                actor,
                "receipt_fetch_failed",
                metadata={"error": exc.code, "receipt_no": receipt["receipt_no"]},
                idempotency_key=key,
            )
            return receipt
        return _finalize_receipt(dao, request_id, receipt, actor, rows=rows, key=key)
    except AppError as exc:
        audit.append(
            request_id,
            actor,
            "writeback_failed",
            metadata={"error": exc.code, "claimed_existing": claim["existed"]},
            idempotency_key=key,
        )
        raise


def recover_pending_writeback(client, dao, request_id: str, operator: str = "system") -> bool:
    """从 pending_writeback 恢复：已有回执则定稿，否则用原幂等键重发。"""
    record = dao.get_request(request_id)
    if record is None or record["state"] != "pending_writeback":
        return False
    receipt = dao.get_receipt(request_id)
    if receipt is not None:
        parse_receipt(receipt)
        _finalize_receipt(
            dao,
            request_id,
            receipt,
            operator,
            rows=dao.list_elements(request_id),
            key=dao.get_idempotency(request_id=request_id)["key"]
            if dao.get_idempotency(request_id=request_id)
            else "",
        )
        return True
    idem = dao.get_idempotency(request_id=request_id)
    if idem is None:
        return False
    send(client, dao, record, idem["body"], operator=operator)
    return True


__all__ = ["build_body", "recover_pending_writeback", "send"]
