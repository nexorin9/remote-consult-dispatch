"""CSV 导出：utf-8-sig、双行表头、错误列与脏数据容错。"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from remote_consult_dispatch.element_table.csv_export import export_csv
from remote_consult_dispatch.element_table.schema import COLUMNS

GOLDEN_PATH = Path(__file__).resolve().parent / "data" / "golden" / "element_roundtrip.json"
ROWS = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))["rows"]


def read_csv(path: Path) -> list[list[str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.reader(stream))


def test_export_uses_utf8_sig_and_two_header_rows(tmp_path):
    path = export_csv(ROWS, tmp_path / "elements.csv")
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    table = read_csv(path)
    assert table[0][-1] == "错误"
    assert table[1] == list(COLUMNS) + ["error"]
    assert len(table) == len(ROWS) + 2


def test_export_preserves_dirty_values_and_clean_error_column(tmp_path):
    path = export_csv(ROWS, tmp_path / "elements.csv")
    table = read_csv(path)
    assert table[3][1] == "检查\t检验"
    assert table[4][1] == "胸闷\n气促"
    assert table[5][1] == ""
    assert table[6][1] == "服用降压药（ＯＣ）"
    assert all(row[-1] == "" for row in table[2:])


def test_dirty_row_is_kept_with_error_message(tmp_path):
    broken = dict(ROWS[0], element_code="not_a_code")
    path = export_csv([ROWS[0], broken], tmp_path / "mixed.csv")
    table = read_csv(path)
    assert table[2][-1] == ""
    assert table[3][-1] != ""
    assert table[3][0] == "not_a_code"


def test_export_accepts_string_path(tmp_path):
    target = str(tmp_path / "as_string.csv")
    path = export_csv(ROWS[:1], target)
    assert isinstance(path, Path)
    assert path.exists()
