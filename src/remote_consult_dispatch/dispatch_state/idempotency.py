"""派单幂等控制。

键口径复用 common.idempotency_key：sha256(request_id + '|' + canonical_json(body))。
"""

from __future__ import annotations

from ..common import idempotency_key as compute_key
from ..errors import IDEMPOTENCY_CONFLICT, AppError


class IdempotencyStore:
    """把幂等键与请求体绑定落库，重复派单返回既有记录。"""

    def __init__(self, dao):
        self.dao = dao

    @staticmethod
    def key(request_id: str, body: dict) -> str:
        return compute_key(request_id, body)

    def claim(self, request_id: str, key: str, body: dict) -> dict:
        expected = self.key(request_id, body)
        if key != expected:
            raise AppError(
                IDEMPOTENCY_CONFLICT,
                "幂等键与请求体不一致",
                {"request_id": request_id, "key": key, "expected": expected},
            )
        return self.dao.claim_idempotency(request_id, key, body)

    def get(self, key: str | None = None, request_id: str | None = None) -> dict | None:
        return self.dao.get_idempotency(key=key, request_id=request_id)


__all__ = ["IdempotencyStore"]
