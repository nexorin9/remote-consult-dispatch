"""HTTP 重试：429 / 5xx / 超时指数退避，4xx 不重试。

``max_retries`` 表示首次调用之后最多重试的次数（不是总调用次数）。
所有错误统一收敛为带稳定错误码的 AppError，便于网关写审计元数据。
"""

from __future__ import annotations

import time
from typing import Any, Callable

import httpx

from ..errors import MODEL_4XX, MODEL_TIMEOUT, MODEL_UNAVAILABLE, AppError


def _is_retryable_status(status: int) -> bool:
    return status == 429 or status >= 500


def with_retry(
    fn: Callable[[], Any],
    max_retries: int = 3,
    base_delay: float = 0.01,
    sleep_fn: Callable[[float], None] | None = None,
) -> Any:
    """调用 ``fn``，按指数退避重试；耗尽后抛带 retries 的 AppError。"""
    sleep = sleep_fn if sleep_fn is not None else time.sleep
    retries = 0
    while True:
        pending: AppError | None = None
        try:
            result = fn()
        except (httpx.TimeoutException, TimeoutError):
            pending = AppError(
                MODEL_TIMEOUT,
                "模型请求超时",
                {"retries": retries, "max_retries": max_retries},
            )
        except httpx.TransportError:
            pending = AppError(
                MODEL_UNAVAILABLE,
                "模型服务不可达",
                {"retries": retries, "max_retries": max_retries},
            )
        except AppError:
            # 调用方已完成分类的错误，不在此盲目重试。
            raise

        if pending is None:
            status = getattr(result, "status_code", None)
            if status is not None and 400 <= status < 500 and status != 429:
                raise AppError(
                    MODEL_4XX,
                    f"模型网关返回 4xx：{status}",
                    {"status_code": status, "retries": retries},
                )
            if status is not None and _is_retryable_status(status):
                pending = AppError(
                    MODEL_UNAVAILABLE,
                    f"模型网关返回 {status}，重试后仍不可用",
                    {"status_code": status, "retries": retries, "max_retries": max_retries},
                )

        if pending is not None:
            if retries < max_retries:
                sleep(base_delay * (2**retries))
                retries += 1
                continue
            pending.details["retries"] = retries
            raise pending

        return result


__all__ = ["with_retry"]
