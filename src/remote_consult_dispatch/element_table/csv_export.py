"""要素表 CSV 导出：交接用，utf-8-sig + 双行表头 + 错误列。"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Sequence

from ..errors import AppError
from .schema import COLUMNS, ELEMENT_LABELS, validate_row

ERROR_COLUMN = "error"
HEADER_LABELS = [ELEMENT_LABELS.get(column, column) for column in COLUMNS] + ["错误"]


def export_csv(rows: Sequence[dict[str, Any]], path: str | Path) -> Path:
    """逐行导出；校验失败的行不丢弃，错误写进错误列。"""
    destination = Path(path)
    with destination.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(HEADER_LABELS)
        writer.writerow(list(COLUMNS) + [ERROR_COLUMN])
        for row in rows:
            try:
                validate_row(row)
                error = ""
            except AppError as exc:
                error = exc.message
            writer.writerow([row.get(column, "") for column in COLUMNS] + [error])
    return destination


__all__ = ["ERROR_COLUMN", "HEADER_LABELS", "export_csv"]
