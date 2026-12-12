"""跨模块共享的确定性工具。

这里只放与业务无关、被多个核心模块共同依赖的小函数，
避免各模块各自实现 canonical_json / 哈希 / 时间格式导致幂等键漂移。
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any


REQUEST_ID_RE = re.compile(r"^RC-\d{8}-[A-Z0-9]{6}$")


def canonical_json(value: Any) -> str:
    """稳定序列化：键排序 + 紧凑分隔符 + 保留中文。

    幂等键、审计哈希、提示哈希全部使用本函数，禁止改用 ``json.dumps`` 默认口径。
    """
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def idempotency_key(request_id: str, body: dict[str, Any]) -> str:
    """sha256(request_id + '|' + canonical_json(body))。"""
    return sha256_text(f"{request_id}|{canonical_json(body)}")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def local_now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def valid_request_id(request_id: Any) -> bool:
    return isinstance(request_id, str) and bool(REQUEST_ID_RE.fullmatch(request_id))


def compact_text(value: Any, limit: int = 120) -> str:
    text = "" if value is None else str(value)
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def deep_hash(value: Any) -> str:
    return sha256_text(canonical_json(value))


__all__ = [
    "REQUEST_ID_RE",
    "canonical_json",
    "sha256_text",
    "idempotency_key",
    "utc_now_iso",
    "local_now_iso",
    "valid_request_id",
    "compact_text",
    "deep_hash",
]
