"""分析链执行序黄金样本：与 sort_processors 语义逐位对照。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from remote_consult_dispatch.analysis_chain.sorter import (
    PIPELINE_NAMES,
    solve,
    sort_processors_like,
)

GOLDEN_PATH = Path(__file__).resolve().parent / "data" / "golden" / "chain_order.json"
GOLDEN = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
GROUPS = GOLDEN["groups"]


def test_golden_contains_at_least_eight_groups():
    assert len(GROUPS) >= 8


def test_golden_pipeline_names_match_implementation():
    assert tuple(GOLDEN["pipeline_names"]) == PIPELINE_NAMES


@pytest.mark.parametrize("group", GROUPS, ids=[g["name"] for g in GROUPS])
def test_solve_matches_golden_position_by_position(group):
    assert solve(group["ids"]) == group["expected"]


@pytest.mark.parametrize("group", GROUPS, ids=[g["name"] for g in GROUPS])
def test_sort_processors_like_matches_golden_position_by_position(group):
    items = [[name, idx] for idx, name in enumerate(group["ids"])]
    result = sort_processors_like(items, PIPELINE_NAMES)
    assert [item[0] for item in result] == group["expected"]


def test_unknown_item_appended_without_duplicating_known_ones():
    items = [["ner", "b"], ["tokenize", "a"], ["charlm", "c"], ["ner", "d"]]
    result = sort_processors_like(items, ["tokenize", "ner"])
    assert result == [["tokenize", "a"], ["ner", "b"], ["ner", "d"], ["charlm", "c"]]
