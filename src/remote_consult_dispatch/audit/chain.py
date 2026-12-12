"""审计链：落库只增不改，导出与 PHI 自检。

要素摘要固定只保留 element_code / start_char / end_char / status，
绝不写入原文片段或要素值；审计元数据由调用方给出，可含模型调用元数据。
"""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

from ..common import canonical_json

SUMMARY_FIELDS: tuple[str, ...] = ("element_code", "start_char", "end_char", "status")

PHI_PATTERNS: dict[str, re.Pattern[str]] = {
    "姓名": re.compile(r"姓名|患者姓名|病人姓名"),
    "身份证": re.compile(r"身份证|身份证号|\b\d{17}[\dXx]\b"),
    "住址": re.compile(r"住址|家庭住址|居住地址|详细地址|家庭地址"),
}


def summarize(rows: Any) -> list[dict]:
    """把要素行压成脱敏摘要；非要素内容一律不进审计。"""
    if rows is None:
        return []
    if isinstance(rows, dict):
        rows = [rows]
    result: list[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        result.append(
            {
                "element_code": row.get("element_code", ""),
                "start_char": row.get("start_char", 0),
                "end_char": row.get("end_char", 0),
                "status": row.get("status", ""),
            }
        )
    return result


class AuditChain:
    """审计追加、查询、CSV 导出与可识别信息扫描。"""

    def __init__(self, dao):
        self.dao = dao

    def append(
        self,
        request_id: str,
        actor: str,
        action: str,
        element_summary: Any = None,
        metadata: Any = None,
        idempotency_key: str | None = None,
    ) -> int:
        meta = {} if metadata is None else metadata
        if not isinstance(meta, str):
            meta = canonical_json(meta)
        with self.dao.transaction():
            return self.dao.append_audit(
                request_id,
                actor,
                action,
                element_summary=summarize(element_summary),
                metadata=meta,
                idempotency_key_value=idempotency_key or "",
            )

    def query(self, request_id: str) -> list[dict]:
        return self.dao.list_audit(request_id)

    def export_csv(self, path: str | Path) -> Path:
        """全量审计导出；列表/字典列用 canonical_json 稳定序列化。"""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        fields = (
            "id",
            "request_id",
            "actor",
            "action",
            "at",
            "element_summary",
            "metadata",
            "idempotency_key",
        )
        with target.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(fields)
            for row in self.dao.export_audit_rows():
                writer.writerow(
                    [
                        row["id"],
                        row["request_id"],
                        row["actor"],
                        row["action"],
                        row["at"],
                        canonical_json(row["element_summary"]),
                        canonical_json(row["metadata"]),
                        row["idempotency_key"],
                    ]
                )
        return target

    def scan_phi(self) -> list[dict]:
        """扫描已落审计文本中的姓名/身份证/住址字样，返回命中明细。"""
        findings: list[dict] = []
        for row in self.dao.export_audit_rows():
            for field, value in row.items():
                text = value if isinstance(value, str) else canonical_json(value)
                for label, pattern in PHI_PATTERNS.items():
                    if pattern.search(text):
                        findings.append(
                            {
                                "id": row["id"],
                                "request_id": row["request_id"],
                                "field": field,
                                "keyword": label,
                            }
                        )
        return findings


__all__ = ["PHI_PATTERNS", "SUMMARY_FIELDS", "AuditChain", "summarize"]
