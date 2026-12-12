"""可审计的调用元数据：只留哈希与计数，绝不落原文。"""

from __future__ import annotations

from typing import Any

from ..common import canonical_json, sha256_text, utc_now_iso


def _hash(payload: Any, explicit: str) -> str:
    if explicit:
        return explicit
    if payload is None:
        return ""
    return sha256_text(canonical_json(payload))


def build_metadata(
    *,
    model_name: str = "",
    prompt_version: str = "v1",
    request_payload: Any = None,
    response_payload: Any = None,
    request_hash: str = "",
    response_hash: str = "",
    elapsed_ms: float = 0.0,
    token_usage: dict | None = None,
    retries: int = 0,
    degraded: bool = False,
    endpoint: str = "",
) -> dict:
    """组装模型调用元数据。

    哈希一律经 ``common.canonical_json`` 稳定序列化后再 sha256；
    入参刻意不接收原文文本，避免敏感信息进入审计链。
    """
    return {
        "model": model_name,
        "model_name": model_name,
        "prompt_version": prompt_version,
        "request_hash": _hash(request_payload, request_hash),
        "response_hash": _hash(response_payload, response_hash),
        "elapsed_ms": round(float(elapsed_ms), 3),
        "token_usage": dict(token_usage or {}),
        "retries": int(retries),
        "degraded": bool(degraded),
        "endpoint": endpoint,
        "timestamp": utc_now_iso(),
    }


__all__ = ["build_metadata"]
