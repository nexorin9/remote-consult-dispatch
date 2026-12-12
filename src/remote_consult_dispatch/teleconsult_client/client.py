"""真实 httpx 平台客户端：Bearer 鉴权、幂等键、退避重试与错误码。"""

from __future__ import annotations

import time
from typing import Any, Callable

import httpx

from ..common import idempotency_key, valid_request_id
from ..config import Settings, load_settings
from ..errors import (
    PLATFORM_4XX,
    PLATFORM_TIMEOUT,
    PLATFORM_UNAVAILABLE,
    REQUEST_ID_INVALID,
    SCHEMA_INVALID,
    AppError,
)
from .contract import (
    HEADERS,
    QUEUE_PATH,
    dispatch_path,
    receipt_path,
)

_REQUIRED_INBOUND = ("source_org", "patient_ref", "received_at", "summary_text")


class TeleconsultClient:
    """区域远程会诊平台 REST 客户端。

    transport 仅用于测试注入；生产路径使用真实 httpx 网络栈。
    """

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] | None = None,
        max_retries: int = 3,
        base_delay: float = 0.01,
        timeout: float | None = None,
        event_hooks: dict[str, list[Callable]] | None = None,
    ):
        self.settings = settings or load_settings()
        self.sleep_fn = sleep_fn or time.sleep
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.rejections: list[dict] = []
        self.last_retries = 0
        self._client = httpx.Client(
            base_url=self.settings.teleconsult_base_url,
            headers=dict(HEADERS),
            transport=transport,
            timeout=timeout if timeout is not None else max(5.0, self.settings.model_timeout),
            event_hooks=event_hooks,
        )

    def __enter__(self) -> TeleconsultClient:
        return self

    def __exit__(self, *_args) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _auth_headers(self, key: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.settings.teleconsult_api_token}",
        }
        if key is not None:
            headers["Idempotency-Key"] = key
        return headers

    def _send(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict | None = None,
        key: str | None = None,
    ) -> dict:
        """统一错误映射：4xx 不重试，429/5xx/超时指数退避至多 max_retries 次。"""
        self.last_retries = 0
        for attempt in range(self.max_retries + 1):
            try:
                response = self._client.request(
                    method,
                    path,
                    params=params,
                    json=json_body,
                    headers=self._auth_headers(key),
                )
            except httpx.TimeoutException as exc:
                if attempt < self.max_retries:
                    self._backoff(attempt)
                    continue
                raise AppError(
                    PLATFORM_TIMEOUT,
                    "平台请求超时",
                    {"method": method, "path": path, "retries": self.last_retries},
                ) from exc
            except httpx.TransportError as exc:
                if attempt < self.max_retries:
                    self._backoff(attempt)
                    continue
                raise AppError(
                    PLATFORM_UNAVAILABLE,
                    "平台不可达",
                    {"method": method, "path": path, "retries": self.last_retries},
                ) from exc

            status = response.status_code
            if status == 429 or 500 <= status < 600:
                if attempt < self.max_retries:
                    self._backoff(attempt)
                    continue
                raise AppError(
                    PLATFORM_UNAVAILABLE,
                    "平台返回错误状态",
                    {
                        "method": method,
                        "path": path,
                        "status": status,
                        "retries": self.last_retries,
                    },
                )
            if 400 <= status < 500:
                raise AppError(
                    PLATFORM_4XX,
                    "平台拒绝请求（4xx，不重试）",
                    {"method": method, "path": path, "status": status, "retries": 0},
                )
            try:
                payload = response.json()
            except (ValueError, UnicodeDecodeError) as exc:
                raise AppError(
                    PLATFORM_UNAVAILABLE,
                    "平台响应不是合法 JSON",
                    {"method": method, "path": path, "status": status, "reason": "non-json"},
                ) from exc
            if not isinstance(payload, dict):
                raise AppError(
                    SCHEMA_INVALID,
                    "平台响应结构不符合约定",
                    {"method": method, "path": path},
                )
            return payload
        raise AppError(PLATFORM_UNAVAILABLE, "平台请求失败", {"path": path})

    def _backoff(self, attempt: int) -> None:
        delay = self.base_delay * (2**attempt)
        self.last_retries += 1
        self.sleep_fn(delay)

    def _validate_inbound(self, item: Any) -> dict:
        if not isinstance(item, dict):
            raise AppError(REQUEST_ID_INVALID, "队列条目不是对象")
        request_id = item.get("request_id")
        if not valid_request_id(request_id):
            raise AppError(
                REQUEST_ID_INVALID,
                "request_id 缺失或格式不符，拒收",
                {"request_id": request_id},
            )
        missing = [name for name in _REQUIRED_INBOUND if not item.get(name)]
        if missing:
            raise AppError(
                SCHEMA_INVALID,
                "申请单缺少必填字段，拒收",
                {"request_id": request_id, "missing": missing},
            )
        return item

    def fetch_queue(self, date: str, page: int = 1, page_size: int = 50) -> list[dict]:
        """GET 待受理队列；非法条目拒收记错误码，不猜、不污染整批。"""
        data = self._send(
            "GET",
            QUEUE_PATH,
            params={
                "status": "submitted",
                "received_date": date,
                "page": page,
                "page_size": page_size,
            },
        )
        items = data.get("items") or []
        accepted: list[dict] = []
        for item in items:
            try:
                accepted.append(self._validate_inbound(item))
            except AppError as exc:
                self.rejections.append(exc.as_dict())
        return accepted

    def fetch_queue_page(self, date: str, page: int = 1, page_size: int = 50) -> dict:
        """取一页原始响应（含 total），供分页循环使用。"""
        data = self._send(
            "GET",
            QUEUE_PATH,
            params={
                "status": "submitted",
                "received_date": date,
                "page": page,
                "page_size": page_size,
            },
        )
        items = data.get("items") or []
        accepted: list[dict] = []
        for item in items:
            try:
                accepted.append(self._validate_inbound(item))
            except AppError as exc:
                self.rejections.append(exc.as_dict())
        return {
            "items": accepted,
            "total": int(data.get("total") or 0),
            "page": int(data.get("page") or page),
        }

    def fetch_all_pages(self, date: str, page_size: int = 50) -> list[dict]:
        """按页拉全当天队列；总页数由平台 total 决定。"""
        result: list[dict] = []
        page = 1
        total: int | None = None
        while True:
            payload = self.fetch_queue_page(date, page=page, page_size=page_size)
            result.extend(payload["items"])
            total = payload["total"]
            if len(payload["items"]) < page_size or (total is not None and len(result) >= total):
                break
            page += 1
            if page > 10000:  # 防御性上限，避免异常平台无限分页
                raise AppError(PLATFORM_UNAVAILABLE, "分页数量异常", {"page": page})
        return result

    def dispatch(self, request_id: str, body: dict) -> dict:
        """POST 派单；Idempotency-Key = sha256(request_id + '|' + canonical_json(body))。"""
        if not valid_request_id(request_id):
            raise AppError(REQUEST_ID_INVALID, "request_id 格式不符，拒绝派单", {"request_id": request_id})
        key = idempotency_key(request_id, body)
        return self._send("POST", dispatch_path(request_id), json_body=body, key=key)

    def fetch_receipt(self, request_id: str) -> dict:
        """GET 回执。"""
        if not valid_request_id(request_id):
            raise AppError(REQUEST_ID_INVALID, "request_id 格式不符，拒绝读回执", {"request_id": request_id})
        return self._send("GET", receipt_path(request_id))


__all__ = ["TeleconsultClient"]
