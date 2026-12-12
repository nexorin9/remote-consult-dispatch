"""结构化输出校验：枚举越界 / 偏移越界 / span 不一致 / urgency 越界分别记错误码。

单行失败不污染其它行：坏行丢弃并记入 ``errors``，好行继续返回。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..element_table.schema import ELEMENT_CODES, SUBJECT_VALUES, make_row
from ..errors import (
    ELEMENT_CODE_INVALID,
    GUARD_URGENCY_INVALID,
    MODEL_SCHEMA_INVALID,
    OFFSET_MISMATCH,
    AppError,
)
from ..rule_guard.required_elements import normalize_urgency

_ROW_FIELDS = (
    "element_code",
    "value",
    "evidence_span",
    "start_char",
    "end_char",
)


@dataclass
class ValidationResult:
    elements: list[dict] = field(default_factory=list)
    specialty: str = ""
    specialty_raw: str = ""
    specialty_basis: str = ""
    urgency: str = ""
    missing_docs: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)


def _error(code: str, message: str, details: dict | None = None, row_index: int | None = None) -> dict:
    entry: dict[str, Any] = {
        "code": code,
        "message": message,
        "details": details or {},
    }
    if row_index is not None:
        entry["row_index"] = row_index
    return entry


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _validate_row(row: Any, source_text: str, index: int) -> tuple[dict | None, dict | None]:
    """返回 (合法要素行, 错误条目)，二者必有其一为 None。"""
    if not isinstance(row, dict):
        return None, _error(MODEL_SCHEMA_INVALID, "要素行必须是 JSON 对象", {"type": type(row).__name__}, index)

    missing = [name for name in _ROW_FIELDS if name not in row]
    if missing:
        return None, _error(MODEL_SCHEMA_INVALID, "要素行缺少必填字段", {"fields": missing}, index)

    if row["element_code"] not in ELEMENT_CODES:
        return None, _error(
            ELEMENT_CODE_INVALID,
            f"要素类目 {row['element_code']!r} 越界",
            {"value": row["element_code"], "allowed": list(ELEMENT_CODES)},
            index,
        )

    start, end = row["start_char"], row["end_char"]
    for name, value in (("start_char", start), ("end_char", end)):
        if isinstance(value, bool) or not isinstance(value, int):
            return None, _error(OFFSET_MISMATCH, f"{name} 必须是整数", {"field": name, "value": value}, index)
        if value < 0 or value > len(source_text):
            return None, _error(
                OFFSET_MISMATCH,
                f"{name} 越出原文范围",
                {"field": name, "value": value, "text_length": len(source_text)},
                index,
            )
    if end < start:
        return None, _error(
            OFFSET_MISMATCH,
            "end_char 不得小于 start_char",
            {"start_char": start, "end_char": end},
            index,
        )

    span = _text(row["evidence_span"])
    if span != source_text[start:end]:
        return None, _error(
            MODEL_SCHEMA_INVALID,
            "evidence_span 与原文字符切片不一致",
            {"evidence_span": span, "expected": source_text[start:end]},
            index,
        )

    subject = row.get("subject", "unknown")
    if subject not in SUBJECT_VALUES:
        return None, _error(
            MODEL_SCHEMA_INVALID,
            f"归属 {subject!r} 越界",
            {"value": subject, "allowed": list(SUBJECT_VALUES)},
            index,
        )

    confidence = row.get("confidence", 0.5)
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        return None, _error(MODEL_SCHEMA_INVALID, "confidence 必须是数字", {"value": confidence}, index)
    if not 0.0 <= float(confidence) <= 1.0:
        return None, _error(MODEL_SCHEMA_INVALID, "confidence 必须在 0-1 之间", {"value": confidence}, index)

    normalized = make_row(
        element_code=row["element_code"],
        value=_text(row["value"]),
        evidence_span=span,
        start_char=start,
        end_char=end,
        subject=subject,
        coref_chain=_text(row.get("coref_chain")),
        confidence=float(confidence),
        status="unconfirmed",
        source="model",
    )
    return normalized, None


def validate_payload(payload: Any, source_text: str) -> ValidationResult:
    """校验模型 JSON；坏行进入 ``errors``，不影响其它行。"""
    if not isinstance(payload, dict):
        raise AppError(
            MODEL_SCHEMA_INVALID,
            "模型响应必须是 JSON 对象",
            {"type": type(payload).__name__},
        )
    rows = payload.get("elements", [])
    if not isinstance(rows, list):
        raise AppError(MODEL_SCHEMA_INVALID, "elements 必须是数组", {"type": type(rows).__name__})

    result = ValidationResult(
        specialty=_text(payload.get("specialty")),
        specialty_raw=_text(payload.get("specialty_raw")),
        specialty_basis=_text(payload.get("specialty_basis")),
    )
    for index, row in enumerate(rows):
        normalized, error = _validate_row(row, source_text, index)
        if error is not None:
            result.errors.append(error)
        else:
            result.elements.append(normalized)

    try:
        result.urgency = normalize_urgency(payload.get("urgency"))
    except AppError as exc:
        result.urgency = ""
        result.errors.append(
            _error(exc.code, exc.message, exc.details)
        )

    raw_docs = payload.get("missing_docs", [])
    if not isinstance(raw_docs, list):
        raw_docs = []
        result.errors.append(_error(MODEL_SCHEMA_INVALID, "missing_docs 必须是数组"))
    for index, doc in enumerate(raw_docs):
        if not isinstance(doc, dict) or not all(
            isinstance(doc.get(key), str) for key in ("doc_code", "doc_label", "reason")
        ):
            result.errors.append(
                _error(MODEL_SCHEMA_INVALID, "缺件项必须含 doc_code/doc_label/reason", row_index=index)
            )
            continue
        result.missing_docs.append(
            {
                "doc_code": doc["doc_code"],
                "doc_label": doc["doc_label"],
                "reason": doc["reason"],
                "basis": _text(doc.get("basis")),
            }
        )

    return result


__all__ = ["ValidationResult", "validate_payload"]
