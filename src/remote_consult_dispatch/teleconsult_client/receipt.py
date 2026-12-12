"""回执解析与退回原因回流索引。"""

from __future__ import annotations

from ..errors import SCHEMA_INVALID, STATUS_INVALID, AppError
from .contract import RECEIPT_FIELDS, RECEIPT_STATUSES


def parse_receipt(payload: dict) -> dict:
    """按 §2.5 固定五字段解析回执；状态越界不静默纠正。"""
    if not isinstance(payload, dict):
        raise AppError(SCHEMA_INVALID, "回执载荷不是对象")
    status = payload.get("status", "")
    if status not in RECEIPT_STATUSES:
        raise AppError(STATUS_INVALID, "回执状态越界", {"status": status})
    return {field: payload.get(field, "") or "" for field in RECEIPT_FIELDS}


def index_return_reason(dao, request, receipt: dict, rows: list[dict] | None = None) -> bool:
    """把平台退回原因落本机索引并留审计，返回是否新增。"""
    request_id = request if isinstance(request, str) else request["request_id"]
    added = dao.index_return_reason(
        request_id,
        receipt.get("returned_reason_code", ""),
        receipt.get("returned_reason_text", ""),
        receipt.get("returned_at", ""),
        receipt.get("receipt_no", ""),
    )
    if added:
        dao.append_audit(
            request_id,
            "platform",
            "return_reason_indexed",
            element_summary=rows or [],
            metadata={
                "receipt_no": receipt.get("receipt_no", ""),
                "reason_code": receipt.get("returned_reason_code", ""),
            },
        )
    return added


__all__ = ["index_return_reason", "parse_receipt"]
