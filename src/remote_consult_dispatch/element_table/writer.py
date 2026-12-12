"""固定 9 列要素表写出。

移植 stanza/utils/conll.py:439 write_doc2conll 的形状：comment 头 + 每行固定
列，列间用制表符分隔。制表符/换行/反斜杠/空串在单元格内做可逆转义，
保证带脏字符的要素行也能逐字段回读。
"""

from __future__ import annotations

from typing import Any, Sequence

from .schema import COLUMNS, validate_row

ESCAPES = {"t": "\t", "n": "\n", "r": "\r", "_": "_", "\\": "\\"}
REVERSE_ESCAPES = {"\\": "\\\\", "\t": "\\t", "\n": "\\n", "\r": "\\r", "_": "\\_"}


def _encode_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    if text == "":
        return "_"
    out: list[str] = []
    for char in text:
        out.append(REVERSE_ESCAPES.get(char, char))
    return "".join(out)


def _comment_value(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("\r", " ").replace("\n", " ").replace("\t", " ")


def write_table(rows: Sequence[dict[str, Any]], title: str, version: str) -> str:
    """渲染要素表文本；先逐行校验，非法行不落盘。"""
    for row in rows:
        validate_row(row)

    lines = [
        f"# title = {_comment_value(title)}",
        f"# version = {_comment_value(version)}",
        f"# columns = {','.join(COLUMNS)}",
        f"# rows = {len(rows)}",
    ]
    for row in rows:
        cells = [_encode_cell(row[column]) for column in COLUMNS]
        lines.append("\t".join(cells))
    return "\n".join(lines) + "\n"


__all__ = ["write_table", "ESCAPES", "REVERSE_ESCAPES"]
