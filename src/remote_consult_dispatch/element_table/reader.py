"""固定列要素表回读。

移植 stanza/utils/conll.py:358 conll2doc / :389 conll2multi_docs 的回读语义：
comment 行跳过，数据行按固定 9 列切分，并把写出时转义的制表符/换行还原。
"""

from __future__ import annotations

import re
from typing import Any

from ..errors import SCHEMA_INVALID, AppError
from .schema import COLUMNS, validate_row
from .writer import ESCAPES

DOC_ID_RE = re.compile(r"^\s*#\s*(?:doc_id|newdoc id)\s*=\s*(.*?)\s*$", re.IGNORECASE)


def _decode_cell(cell: str) -> str:
    if cell == "_":
        return ""
    out: list[str] = []
    index = 0
    while index < len(cell):
        if cell[index] == "\\" and index + 1 < len(cell):
            escaped = cell[index + 1]
            if escaped in ESCAPES:
                out.append(ESCAPES[escaped])
                index += 2
                continue
        out.append(cell[index])
        index += 1
    return "".join(out)


def read_table(text: str) -> list[dict[str, Any]]:
    """回读单张要素表，返回 9 列 dict 列表。"""
    rows: list[dict[str, Any]] = []
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.rstrip("\r\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != len(COLUMNS):
            raise AppError(
                SCHEMA_INVALID,
                f"第 {line_no} 行不是 {len(COLUMNS)} 列",
                {"line": line_no, "columns_found": len(fields), "columns_expected": len(COLUMNS)},
            )
        decoded = [_decode_cell(field) for field in fields]
        row: dict[str, Any] = {
            "element_code": decoded[0],
            "value": decoded[1],
            "evidence_span": decoded[2],
            "start_char": int(decoded[3]),
            "end_char": int(decoded[4]),
            "subject": decoded[5],
            "coref_chain": decoded[6],
            "confidence": float(decoded[7]),
            "status": decoded[8],
        }
        validate_row(row)
        rows.append(row)
    return rows


def read_multi(text: str) -> dict[str, list[dict[str, Any]]]:
    """按 ``# doc_id = ...`` 切分多张要素表，返回 doc_id -> 行列表。"""
    docs: dict[str, list[dict[str, Any]]] = {}
    current_id: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            key = current_id or "default"
            docs.setdefault(key, []).extend(read_table("\n".join(buffer)))

    for line in text.splitlines():
        match = DOC_ID_RE.match(line)
        if match:
            flush()
            current_id = match.group(1) or "default"
            buffer = []
        else:
            buffer.append(line)
    flush()
    return docs


__all__ = ["read_table", "read_multi", "DOC_ID_RE"]
