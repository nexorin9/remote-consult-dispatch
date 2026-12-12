"""状态库数据访问对象。

约束：全项目只有本文件写 SQL；审计行只允许 INSERT（数据库触发器强制）。
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

from ..common import canonical_json, idempotency_key, utc_now_iso
from ..errors import IDEMPOTENCY_CONFLICT, AppError

ELEMENT_COLUMNS: tuple[str, ...] = (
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

_REQUEST_COLUMNS: tuple[str, ...] = (
    "request_id",
    "source_org",
    "patient_ref",
    "received_at",
    "requester_name",
    "requester_dept",
    "specialty_requested",
    "urgency_requested",
    "summary_text",
    "consent_signed",
)


def _loads(value: str, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _as_text(value: Any) -> str:
    return value if isinstance(value, str) else canonical_json(value)


class Dao:
    """持有单条 sqlite3 连接的数据访问入口。"""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """原子执行多步写入；外层已有事务时复用外层事务。"""
        outer = self.conn.in_transaction
        if not outer:
            self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self.conn
            if not outer:
                self.conn.commit()
        except BaseException:
            if not outer:
                self.conn.rollback()
            raise

    # ------------------------------------------------------------------ requests

    def upsert_request(
        self,
        request: dict,
        state: str = "submitted",
        degraded: bool = False,
    ) -> None:
        """入站幂等：同一 request_id 只落一次，重复入站不改变现有状态。"""
        now = utc_now_iso()
        self.conn.execute(
            """INSERT OR IGNORE INTO requests (
                request_id, source_org, patient_ref, received_at, requester_name,
                requester_dept, specialty_requested, urgency_requested, summary_text,
                attachments, consent_signed, state, degraded, payload, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                request.get("request_id", ""),
                request.get("source_org", ""),
                request.get("patient_ref", ""),
                request.get("received_at", ""),
                request.get("requester_name", ""),
                request.get("requester_dept", ""),
                request.get("specialty_requested", ""),
                request.get("urgency_requested", ""),
                request.get("summary_text", ""),
                canonical_json(request.get("attachments") or []),
                int(bool(request.get("consent_signed"))),
                state,
                int(bool(degraded)),
                canonical_json(request),
                now,
                now,
            ),
        )

    def _request_from_row(self, row: sqlite3.Row | None) -> dict | None:
        if row is None:
            return None
        data = dict(row)
        data["attachments"] = _loads(data.get("attachments"), [])
        data["consent_signed"] = bool(data.get("consent_signed"))
        data["degraded"] = bool(data.get("degraded"))
        data["payload"] = _loads(data.get("payload"), {})
        return data

    def get_request(self, request_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM requests WHERE request_id = ?", (request_id,)
        ).fetchone()
        return self._request_from_row(row)

    def list_requests(self, state: str | None = None, degraded: bool | None = None) -> list[dict]:
        clauses: list[str] = []
        params: list[Any] = []
        if state is not None:
            clauses.append("state = ?")
            params.append(state)
        if degraded is not None:
            clauses.append("degraded = ?")
            params.append(int(bool(degraded)))
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self.conn.execute(
            "SELECT * FROM requests" + where + " ORDER BY received_at, request_id", params
        ).fetchall()
        return [self._request_from_row(row) for row in rows]

    def set_request_state(
        self,
        request_id: str,
        state: str,
        degraded: bool | None = None,
        analysis_error: str | None = None,
    ) -> None:
        fields = ["state = ?", "updated_at = ?"]
        params: list[Any] = [state, utc_now_iso()]
        if degraded is not None:
            fields.append("degraded = ?")
            params.append(int(bool(degraded)))
        if analysis_error is not None:
            fields.append("analysis_error = ?")
            params.append(analysis_error)
        params.append(request_id)
        self.conn.execute(
            "UPDATE requests SET " + ", ".join(fields) + " WHERE request_id = ?", params
        )

    # ------------------------------------------------------------ element_drafts

    def replace_elements(self, request_id: str, rows: list[dict]) -> None:
        """整表替换草稿；所有写入在一个事务内完成。"""
        with self.transaction():
            self.conn.execute("DELETE FROM element_drafts WHERE request_id = ?", (request_id,))
            for index, row in enumerate(rows):
                self.conn.execute(
                    """INSERT INTO element_drafts (
                        row_order, request_id, element_code, value, evidence_span,
                        start_char, end_char, subject, coref_chain, confidence,
                        status, meta
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        index,
                        request_id,
                        row.get("element_code", ""),
                        row.get("value", ""),
                        row.get("evidence_span", ""),
                        int(row.get("start_char") or 0),
                        int(row.get("end_char") or 0),
                        row.get("subject", "unknown"),
                        row.get("coref_chain", ""),
                        float(row.get("confidence") or 0.0),
                        row.get("status", "unconfirmed"),
                        canonical_json(row.get("_meta") or {}),
                    ),
                )

    def list_elements(self, request_id: str, include_meta: bool = False) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM element_drafts WHERE request_id = ? ORDER BY row_order", (request_id,)
        ).fetchall()
        result: list[dict] = []
        for row in rows:
            item = {name: row[name] for name in ELEMENT_COLUMNS}
            item["confidence"] = float(item["confidence"])
            item["start_char"] = int(item["start_char"])
            item["end_char"] = int(item["end_char"])
            if include_meta:
                item["_meta"] = _loads(row["meta"], {})
            result.append(item)
        return result

    def update_element(self, request_id: str, selector: Any, changes: dict) -> int:
        """按行号（row_order）或列条件定位并局部更新，返回影响行数。

        selector 支持：int 行号；dict（如 {"start_char": 3, "end_char": 5}）；
        str 视为 element_code 并更新首行。
        """
        clauses: list[str] = []
        params: list[Any] = []
        if isinstance(selector, int):
            clauses.append("row_order = ?")
            params.append(selector)
        elif isinstance(selector, dict):
            if "row_order" in selector:
                clauses.append("row_order = ?")
                params.append(selector["row_order"])
            for key, value in selector.items():
                if key in ELEMENT_COLUMNS:
                    clauses.append(f"{key} = ?")
                    params.append(value)
        elif isinstance(selector, str):
            clauses.append("element_code = ?")
            params.append(selector)
        if not clauses or not changes:
            return 0
        updates: list[str] = []
        values: list[Any] = []
        for key, value in changes.items():
            if key in ELEMENT_COLUMNS:
                updates.append(f"{key} = ?")
                values.append(value)
            elif key == "_meta":
                updates.append("meta = ?")
                values.append(canonical_json(value))
        if not updates:
            return 0
        values.append(request_id)
        values.extend(params)
        cursor = self.conn.execute(
            "UPDATE element_drafts SET "
            + ", ".join(updates)
            + " WHERE request_id = ? AND "
            + " AND ".join(clauses),
            values,
        )
        return cursor.rowcount

    # --------------------------------------------------------------------- audit

    def append_audit(
        self,
        request_id: str,
        actor: str,
        action: str,
        at: str | None = None,
        element_summary: Any = None,
        metadata: Any = None,
        idempotency_key_value: str = "",
    ) -> int:
        cursor = self.conn.execute(
            """INSERT INTO audit
                (request_id, actor, action, at, element_summary, metadata, idempotency_key)
               VALUES (?,?,?,?,?,?,?)""",
            (
                request_id,
                actor,
                action,
                at or utc_now_iso(),
                _as_text(element_summary if element_summary is not None else []),
                _as_text(metadata if metadata is not None else {}),
                idempotency_key_value,
            ),
        )
        return int(cursor.lastrowid)

    def _audit_from_row(self, row: sqlite3.Row) -> dict:
        return {
            "id": row["id"],
            "request_id": row["request_id"],
            "actor": row["actor"],
            "action": row["action"],
            "at": row["at"],
            "element_summary": _loads(row["element_summary"], []),
            "metadata": _loads(row["metadata"], {}),
            "idempotency_key": row["idempotency_key"],
        }

    def list_audit(self, request_id: str | None = None) -> list[dict]:
        if request_id is None:
            rows = self.conn.execute("SELECT * FROM audit ORDER BY id").fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM audit WHERE request_id = ? ORDER BY id", (request_id,)
            ).fetchall()
        return [self._audit_from_row(row) for row in rows]

    def export_audit_rows(self) -> list[dict]:
        return self.list_audit()

    # ------------------------------------------------------------------ receipts

    def save_receipt(self, request_id: str, receipt: dict) -> None:
        self.conn.execute(
            """INSERT INTO receipts (
                request_id, receipt_no, status, returned_reason_code,
                returned_reason_text, returned_at, payload, saved_at
               ) VALUES (?,?,?,?,?,?,?,?)
               ON CONFLICT(request_id) DO UPDATE SET
                receipt_no = excluded.receipt_no,
                status = excluded.status,
                returned_reason_code = excluded.returned_reason_code,
                returned_reason_text = excluded.returned_reason_text,
                returned_at = excluded.returned_at,
                payload = excluded.payload,
                saved_at = excluded.saved_at""",
            (
                request_id,
                receipt.get("receipt_no", ""),
                receipt.get("status", ""),
                receipt.get("returned_reason_code", ""),
                receipt.get("returned_reason_text", ""),
                receipt.get("returned_at", ""),
                canonical_json(receipt),
                utc_now_iso(),
            ),
        )

    def get_receipt(self, request_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM receipts WHERE request_id = ?", (request_id,)
        ).fetchone()
        if row is None:
            return None
        result = _loads(row["payload"], {})
        if not isinstance(result, dict):
            result = {}
        result.setdefault("receipt_no", row["receipt_no"])
        result.setdefault("status", row["status"])
        return result

    # -------------------------------------------------------------- idempotency

    def claim_idempotency(self, request_id: str, key: str, body: dict) -> dict:
        """同键同 payload 返回既有记录；同 request_id 改 payload 报冲突。"""
        body_text = canonical_json(body)
        body_hash = idempotency_key(request_id, body)
        with self.transaction():
            existing = self.conn.execute(
                "SELECT * FROM idempotency WHERE key = ?", (key,)
            ).fetchone()
            if existing is not None:
                if existing["request_id"] != request_id or existing["body_hash"] != body_hash:
                    raise AppError(
                        IDEMPOTENCY_CONFLICT,
                        "幂等键与请求体/申请单不匹配",
                        {"request_id": request_id, "key": key},
                    )
                return {
                    "key": existing["key"],
                    "request_id": existing["request_id"],
                    "body_hash": existing["body_hash"],
                    "body": _loads(existing["body"], {}),
                    "created_at": existing["created_at"],
                    "existed": True,
                }
            other = self.conn.execute(
                "SELECT * FROM idempotency WHERE request_id = ?", (request_id,)
            ).fetchone()
            if other is not None:
                raise AppError(
                    IDEMPOTENCY_CONFLICT,
                    "同一 request_id 不允许不同 payload 的派单",
                    {"request_id": request_id, "key": key},
                )
            self.conn.execute(
                "INSERT INTO idempotency (key, request_id, body_hash, body, created_at) "
                "VALUES (?,?,?,?,?)",
                (key, request_id, body_hash, body_text, utc_now_iso()),
            )
        return {
            "key": key,
            "request_id": request_id,
            "body_hash": body_hash,
            "body": body,
            "created_at": utc_now_iso(),
            "existed": False,
        }

    def get_idempotency(self, key: str | None = None, request_id: str | None = None) -> dict | None:
        if key is not None:
            row = self.conn.execute(
                "SELECT * FROM idempotency WHERE key = ?", (key,)
            ).fetchone()
        elif request_id is not None:
            row = self.conn.execute(
                "SELECT * FROM idempotency WHERE request_id = ?", (request_id,)
            ).fetchone()
        else:
            return None
        if row is None:
            return None
        return {
            "key": row["key"],
            "request_id": row["request_id"],
            "body_hash": row["body_hash"],
            "body": _loads(row["body"], {}),
            "created_at": row["created_at"],
        }

    # ---------------------------------------------------------- cursor/templates

    def set_cursor(self, name: str, value: Any) -> None:
        self.conn.execute(
            """INSERT INTO cursors (name, value, updated_at) VALUES (?,?,?)
               ON CONFLICT(name) DO UPDATE SET
                value = excluded.value, updated_at = excluded.updated_at""",
            (name, str(value), utc_now_iso()),
        )

    def get_cursor(self, name: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM cursors WHERE name = ?", (name,)).fetchone()
        return default if row is None else row["value"]

    def save_conclusion(self, request_id: str, conclusion: dict) -> None:
        """把派单结论草稿挂在本机请求载荷上，供后续确认与写回复用。"""
        record = self.get_request(request_id)
        if record is None:
            return
        payload = dict(record.get("payload") or {})
        payload["_conclusion"] = conclusion
        self.conn.execute(
            "UPDATE requests SET payload = ?, updated_at = ? WHERE request_id = ?",
            (canonical_json(payload), utc_now_iso(), request_id),
        )

    def get_conclusion(self, request_id: str) -> dict:
        record = self.get_request(request_id)
        if record is None:
            return {}
        payload = record.get("payload") or {}
        conclusion = payload.get("_conclusion") if isinstance(payload, dict) else {}
        return conclusion if isinstance(conclusion, dict) else {}

    def save_template_version(self, scope: str, version: str) -> None:
        self.conn.execute(
            """INSERT INTO templates (scope, version, saved_at) VALUES (?,?,?)
               ON CONFLICT(scope) DO UPDATE SET
                version = excluded.version, saved_at = excluded.saved_at""",
            (scope, version, utc_now_iso()),
        )

    def get_template_version(self, scope: str, default: str = "") -> str:
        row = self.conn.execute(
            "SELECT version FROM templates WHERE scope = ?", (scope,)
        ).fetchone()
        return default if row is None else row["version"]

    # -------------------------------------------------------------- model_calls

    def save_model_call(self, request_id: str, metadata: dict) -> None:
        self.conn.execute(
            "INSERT INTO model_calls (request_id, metadata, created_at) VALUES (?,?,?)",
            (request_id, _as_text(metadata), utc_now_iso()),
        )

    def list_model_calls(self, request_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM model_calls WHERE request_id = ? ORDER BY id", (request_id,)
        ).fetchall()
        return [
            {
                "id": row["id"],
                "request_id": row["request_id"],
                "metadata": _loads(row["metadata"], {}),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    # ----------------------------------------------------------- return_reasons

    def index_return_reason(
        self,
        request_id: str,
        reason_code: str = "",
        reason_text: str = "",
        returned_at: str = "",
        receipt_no: str = "",
    ) -> bool:
        """退回原因索引按 (request_id, receipt_no, code, time) 去重，返回是否新增。"""
        if not reason_code and not reason_text:
            return False
        cursor = self.conn.execute(
            """INSERT OR IGNORE INTO return_reasons
                (request_id, receipt_no, reason_code, reason_text, returned_at, indexed_at)
               VALUES (?,?,?,?,?,?)""",
            (request_id, receipt_no, reason_code, reason_text, returned_at, utc_now_iso()),
        )
        return cursor.rowcount > 0

    def list_return_reasons(self, request_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM return_reasons WHERE request_id = ? ORDER BY id", (request_id,)
        ).fetchall()
        return [dict(row) for row in rows]


__all__ = ["ELEMENT_COLUMNS", "Dao"]
