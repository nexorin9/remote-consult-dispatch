"""固定 9 列要素表 schema 与枚举。

列顺序被写出、回读、CSV 导出、表格界面共同依赖，禁止在别处另写一份。
``_meta`` 只承载附加元数据，不进入 9 列。
"""

from __future__ import annotations

from typing import Any

from ..errors import (
    ELEMENT_CODE_INVALID,
    OFFSET_MISMATCH,
    SCHEMA_INVALID,
    STATUS_INVALID,
    AppError,
)

COLUMNS: tuple[str, ...] = (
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

ELEMENT_CODES: tuple[str, ...] = (
    "chief_complaint",
    "history_present",
    "past_history",
    "medication",
    "allergy",
    "exam_result",
    "specialty_clue",
    "negative_finding",
)

ELEMENT_LABELS: dict[str, str] = {
    "chief_complaint": "主诉现症",
    "history_present": "病程演变",
    "past_history": "既往史",
    "medication": "在用药物",
    "allergy": "过敏史",
    "exam_result": "检查检验所见",
    "specialty_clue": "专科线索",
    "negative_finding": "阴性否定所见",
}

SUBJECT_VALUES: tuple[str, ...] = ("patient", "family", "unknown")
STATUS_VALUES: tuple[str, ...] = ("unconfirmed", "confirmed", "rejected")

UNCLASSIFIED = "未经模型归类"


def validate_row(row: Any) -> bool:
    """校验一行要素；非法时抛带错误码的 AppError，合法返回 True。"""
    if not isinstance(row, dict):
        raise AppError(SCHEMA_INVALID, "要素行必须是 dict", {"type": type(row).__name__})
    for column in COLUMNS:
        if column not in row:
            raise AppError(
                SCHEMA_INVALID,
                f"要素行缺少列 {column}",
                {"column": column},
            )
    if row["element_code"] not in ELEMENT_CODES:
        raise AppError(
            ELEMENT_CODE_INVALID,
            f"要素类目 {row['element_code']!r} 越界",
            {"element_code": row["element_code"], "allowed": list(ELEMENT_CODES)},
        )
    if row["subject"] not in SUBJECT_VALUES:
        raise AppError(
            SCHEMA_INVALID,
            f"归属 {row['subject']!r} 越界",
            {"subject": row["subject"], "allowed": list(SUBJECT_VALUES)},
        )
    if row["status"] not in STATUS_VALUES:
        raise AppError(
            STATUS_INVALID,
            f"确认状态 {row['status']!r} 越界",
            {"status": row["status"], "allowed": list(STATUS_VALUES)},
        )
    for column in ("start_char", "end_char"):
        value = row[column]
        if isinstance(value, bool) or not isinstance(value, int):
            raise AppError(OFFSET_MISMATCH, f"{column} 必须是整数", {"column": column, "value": value})
        if value < 0:
            raise AppError(OFFSET_MISMATCH, f"{column} 不得为负数", {"column": column, "value": value})
    if row["end_char"] < row["start_char"]:
        raise AppError(
            OFFSET_MISMATCH,
            "end_char 不得小于 start_char",
            {"start_char": row["start_char"], "end_char": row["end_char"]},
        )
    confidence = row["confidence"]
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise AppError(SCHEMA_INVALID, "confidence 必须是数字", {"confidence": confidence})
    if not 0.0 <= float(confidence) <= 1.0:
        raise AppError(SCHEMA_INVALID, "confidence 必须在 0-1 之间", {"confidence": confidence})
    return True


def make_row(
    element_code: str,
    value: str,
    evidence_span: str = "",
    start_char: int = 0,
    end_char: int = 0,
    subject: str = "unknown",
    coref_chain: str = "",
    confidence: float = 0.5,
    status: str = "unconfirmed",
    **meta: Any,
) -> dict[str, Any]:
    """构造一行合法要素；额外关键字放入 ``_meta``，不进入 9 列。"""
    row: dict[str, Any] = {
        "element_code": element_code,
        "value": value,
        "evidence_span": evidence_span,
        "start_char": start_char,
        "end_char": end_char,
        "subject": subject,
        "coref_chain": coref_chain,
        "confidence": confidence,
        "status": status,
    }
    if meta:
        row["_meta"] = dict(meta)
    return row


__all__ = [
    "COLUMNS",
    "ELEMENT_CODES",
    "ELEMENT_LABELS",
    "SUBJECT_VALUES",
    "STATUS_VALUES",
    "UNCLASSIFIED",
    "validate_row",
    "make_row",
]
