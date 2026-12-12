"""增量拉取：分页、游标落库、失败隔离与离线状态不丢件。"""

from __future__ import annotations

from ..errors import PLATFORM_TIMEOUT, PLATFORM_UNAVAILABLE, AppError

CURSOR_NAME = "teleconsult_queue"


def _mark_offline(dao, cursor: str, error: AppError) -> None:
    """平台不可达时把已入站的 submitted 单转入 offline_queue，游标不动。"""
    with dao.transaction():
        for record in dao.list_requests(state="submitted"):
            request_id = record["request_id"]
            dao.set_request_state(request_id, "offline_queue")
            dao.append_audit(
                request_id,
                "system",
                "queue_offline",
                metadata={"cursor": cursor, "error": error.code},
            )


def fetch_incremental(
    client,
    dao,
    date: str,
    cursor: str | None = None,
    page_size: int = 50,
) -> list[dict]:
    """拉当日队列并增量落库，返回本次新入站的单据。

    - 游标落库成功后才推进；平台不可达时保留原游标并写 offline_queue；
    - 单份非法/写库失败只记错误码审计，不中断整批。
    """
    current = cursor if cursor is not None else dao.get_cursor(CURSOR_NAME)
    try:
        items = client.fetch_all_pages(date, page_size=page_size)
    except AppError as exc:
        if exc.code in {PLATFORM_UNAVAILABLE, PLATFORM_TIMEOUT}:
            client.last_queue_error = exc.as_dict()
            _mark_offline(dao, current, exc)
            return []
        raise

    fresh: list[dict] = []
    with dao.transaction():
        for item in items:
            request_id = item["request_id"]
            try:
                if request_id <= current or dao.get_request(request_id) is not None:
                    continue
                dao.upsert_request(item)
                dao.append_audit(
                    request_id,
                    "system",
                    "queue_ingested",
                    metadata={"source_org": item.get("source_org", "")},
                )
                fresh.append(item)
            except Exception as exc:  # 单份失败不影响整批
                code = exc.code if isinstance(exc, AppError) else "QUEUE_ITEM_FAILED"
                dao.append_audit(
                    request_id,
                    "system",
                    "queue_item_rejected",
                    metadata={"error": code, "details": str(exc)},
                )
        for rejection in getattr(client, "rejections", []):
            dao.append_audit(
                rejection.get("details", {}).get("request_id", ""),
                "system",
                "queue_item_rejected",
                metadata={"error": rejection.get("code", ""), "details": rejection.get("message", "")},
            )
        client.rejections.clear()
        if items:
            newest = max(item["request_id"] for item in items)
            if newest > current:
                current = newest
        dao.set_cursor(CURSOR_NAME, current)
    return fresh


__all__ = ["CURSOR_NAME", "fetch_incremental"]
