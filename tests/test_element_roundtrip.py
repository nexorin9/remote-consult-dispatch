"""固定列写出 -> 回读黄金样本：逐字段相等、多文档回读。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from remote_consult_dispatch.element_table.reader import read_multi, read_table
from remote_consult_dispatch.element_table.schema import COLUMNS
from remote_consult_dispatch.element_table.writer import write_table
from remote_consult_dispatch.errors import ELEMENT_CODE_INVALID, SCHEMA_INVALID, AppError

GOLDEN_PATH = Path(__file__).resolve().parent / "data" / "golden" / "element_roundtrip.json"
GOLDEN = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
ROWS = GOLDEN["rows"]


def test_golden_contains_dirty_characters():
    values = [row["value"] for row in ROWS]
    assert any("\t" in value for value in values)
    assert any("\n" in value for value in values)
    assert "" in values
    assert any("Ｏ" in value or "Ｃ" in value for value in values)
    assert any("\\" in value or "_" in value for value in values)


def test_write_table_emits_comment_header():
    text = write_table(ROWS, GOLDEN["title"], GOLDEN["version"])
    assert text.startswith("# title = ")
    assert "# version = 1.0.0" in text
    assert "# columns = " + ",".join(COLUMNS) in text
    assert "# rows = " + str(len(ROWS)) in text


def test_roundtrip_matches_golden_position_by_position():
    text = write_table(ROWS, GOLDEN["title"], GOLDEN["version"])
    got = read_table(text)
    assert len(got) == len(ROWS)
    for expected, actual in zip(ROWS, got):
        assert tuple(actual[column] for column in COLUMNS) == tuple(
            expected[column] for column in COLUMNS
        )


def test_roundtrip_preserves_tab_newline_empty_and_full_width():
    text = write_table(ROWS, GOLDEN["title"], GOLDEN["version"])
    got = read_table(text)
    assert got[1]["value"] == "检查\t检验"
    assert got[2]["value"] == "胸闷\n气促"
    assert got[3]["value"] == ""
    assert got[4]["value"] == "服用降压药（ＯＣ）"
    assert got[5]["value"] == "青霉素\\过敏_家庭"


def test_read_multi_splits_documents():
    first = write_table(ROWS[:2], "first", "1.0")
    second = write_table(ROWS[2:4], "second", "1.0")
    combined = "# doc_id = DOC-A\n" + first + "# doc_id = DOC-B\n" + second
    docs = read_multi(combined)
    assert list(docs) == ["DOC-A", "DOC-B"]
    assert len(docs["DOC-A"]) == 2
    assert len(docs["DOC-B"]) == 2


def test_write_table_rejects_invalid_row():
    broken = dict(ROWS[0], element_code="not_a_code")
    with pytest.raises(AppError) as exc:
        write_table([broken], "bad", "1.0")
    assert exc.value.code == ELEMENT_CODE_INVALID


def test_read_table_rejects_wrong_column_count():
    with pytest.raises(AppError) as exc:
        read_table("# comment\n只有\t两列\n")
    assert exc.value.code == SCHEMA_INVALID
