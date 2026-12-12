"""字符偏移对齐与错位检测。"""

from __future__ import annotations

import pytest

from remote_consult_dispatch.errors import OFFSET_MISMATCH, AppError
from remote_consult_dispatch.zh_analyzer.backend import Token
from remote_consult_dispatch.zh_analyzer.offsets import align_offsets, verify_offsets


def test_align_offsets_sequential_chinese():
    text = "患者男，68岁，因胸闷入院。"
    surfaces = ["患者", "男", "，", "68", "岁", "，", "因", "胸闷", "入院", "。"]
    assert align_offsets(text, surfaces) == [
        (0, 2), (2, 3), (3, 4), (4, 6), (6, 7), (7, 8),
        (8, 9), (9, 11), (11, 13), (13, 14),
    ]


def test_align_offsets_allows_whitespace_and_punctuation_gaps():
    text = "胸闷，  气促"
    assert align_offsets(text, ["胸闷", "气促"]) == [(0, 2), (5, 7)]


def test_align_offsets_rejects_missing_surface():
    with pytest.raises(AppError) as exc:
        align_offsets("胸闷气促", ["胸闷", "不存在"])
    assert exc.value.code == OFFSET_MISMATCH


def test_align_offsets_rejects_text_gap():
    with pytest.raises(AppError) as exc:
        align_offsets("胸闷三天后气促", ["胸闷", "气促"])
    assert exc.value.code == OFFSET_MISMATCH


def test_align_offsets_handles_empty_surface():
    assert align_offsets("胸闷", ["", "胸", "闷"]) == [(0, 0), (0, 1), (1, 2)]


def test_verify_offsets_accepts_tokens_and_dicts():
    text = "患者胸闷"
    tokens = [Token("患者", "NOUN", "root", 0, 0, 2), {"surface": "胸闷", "start_char": 2, "end_char": 4}]
    assert verify_offsets(text, tokens) is True


def test_verify_offsets_rejects_shifted_offset():
    with pytest.raises(AppError) as exc:
        verify_offsets("患者胸闷", [Token("胸闷", "NOUN", "dep", 0, 0, 2)])
    assert exc.value.code == OFFSET_MISMATCH


def test_verify_offsets_rejects_out_of_range():
    with pytest.raises(AppError) as exc:
        verify_offsets("患者", [Token("患者", "NOUN", "root", 0, 0, 3)])
    assert exc.value.code == OFFSET_MISMATCH


def test_verify_offsets_rejects_invalid_types():
    with pytest.raises(AppError) as exc:
        verify_offsets("患者", [Token("患者", "NOUN", "root", 0, -1, 2)])
    assert exc.value.code == OFFSET_MISMATCH
