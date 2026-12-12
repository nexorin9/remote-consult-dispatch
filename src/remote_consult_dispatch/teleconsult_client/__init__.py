"""区域远程会诊平台 REST 对接：入站队列、派单写回与回执读取。"""

from __future__ import annotations

from .client import TeleconsultClient
from .contract import (
    DISPATCH_BODY_FIELDS,
    DISPATCH_PATH_TEMPLATE,
    ELEMENT_FIELDS,
    HEADERS,
    QUEUE_PATH,
    RECEIPT_FIELDS,
    RECEIPT_PATH_TEMPLATE,
    build_queue_url,
)

__all__ = [
    "DISPATCH_BODY_FIELDS",
    "DISPATCH_PATH_TEMPLATE",
    "ELEMENT_FIELDS",
    "HEADERS",
    "QUEUE_PATH",
    "RECEIPT_FIELDS",
    "RECEIPT_PATH_TEMPLATE",
    "TeleconsultClient",
    "build_queue_url",
]
