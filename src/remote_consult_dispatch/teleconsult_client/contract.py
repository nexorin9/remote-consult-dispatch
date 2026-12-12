"""REST 契约常量（spec.md §2.1 / §2.4 / §2.5）。"""

from __future__ import annotations

from urllib.parse import quote

QUEUE_PATH = "/api/v1/consult-requests"
DISPATCH_PATH_TEMPLATE = "/api/v1/consult-requests/{request_id}/dispatch"
RECEIPT_PATH_TEMPLATE = "/api/v1/consult-requests/{request_id}/receipt"

HEADERS = {
    "Accept": "application/json",
    "Content-Type": "application/json",
}

ELEMENT_FIELDS: tuple[str, ...] = (
    "element_code",
    "value",
    "evidence_span",
    "start_char",
    "end_char",
    "subject",
    "coref_chain",
    "confidence",
    "status",
)

DISPATCH_BODY_FIELDS: tuple[str, ...] = (
    "request_id",
    "source_org",
    "patient_ref",
    "specialty",
    "specialty_raw",
    "specialty_basis",
    "urgency",
    "elements",
    "missing_docs",
    "submitter",
    "operator",
    "dispatched_at",
)

RECEIPT_FIELDS: tuple[str, ...] = (
    "receipt_no",
    "status",
    "returned_reason_code",
    "returned_reason_text",
    "returned_at",
)

RECEIPT_STATUSES: frozenset[str] = frozenset({"dispatched", "returned", "confirmed"})


def build_queue_url(base: str, date: str, page: int = 1, page_size: int = 50) -> str:
    """GET {base}/api/v1/consult-requests?status=submitted&received_date=...&page=..."""
    root = base.rstrip("/")
    return (
        f"{root}{QUEUE_PATH}"
        f"?status=submitted&received_date={quote(str(date), safe='-')}"
        f"&page={int(page)}&page_size={int(page_size)}"
    )


def dispatch_path(request_id: str) -> str:
    return DISPATCH_PATH_TEMPLATE.format(request_id=quote(request_id, safe=""))


def receipt_path(request_id: str) -> str:
    return RECEIPT_PATH_TEMPLATE.format(request_id=quote(request_id, safe=""))


__all__ = [
    "DISPATCH_BODY_FIELDS",
    "DISPATCH_PATH_TEMPLATE",
    "ELEMENT_FIELDS",
    "HEADERS",
    "QUEUE_PATH",
    "RECEIPT_FIELDS",
    "RECEIPT_PATH_TEMPLATE",
    "RECEIPT_STATUSES",
    "build_queue_url",
    "dispatch_path",
    "receipt_path",
]
