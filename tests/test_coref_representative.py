"""代表 mention 选取：最长 span -> PROPN 计数 -> 最早位置。"""

from __future__ import annotations

from remote_consult_dispatch.coref_chain.chains import choose_representative


def mention(text: str, surface: str, poses=(), occurrence: int = 0):
    start = -1
    for _ in range(occurrence + 1):
        start = text.find(surface, start + 1)
    assert start >= 0
    return {"start_char": start, "end_char": start + len(surface), "poses": list(poses)}


def test_no_mention_returns_placeholder():
    assert choose_representative([], "患者胸闷") == "_"


def test_longest_span_wins():
    text = "患者胸闷，该患者加重。"
    mentions = [mention(text, "患者"), mention(text, "该患者")]
    assert choose_representative(mentions, text) == "该患者"


def test_propn_count_breaks_tie():
    text = "张三李四"
    mentions = [
        mention(text, "张三", poses=["PROPN"]),
        mention(text, "李四", poses=["NOUN"]),
    ]
    assert choose_representative(mentions, text) == "张三"


def test_earliest_position_breaks_final_tie():
    text = "甲乙丙丁"
    mentions = [
        mention(text, "丙丁", occurrence=0),
        mention(text, "甲乙", occurrence=0),
    ]
    assert choose_representative(mentions, text) == "甲乙"


def test_pos_field_also_counts_as_propn():
    text = "张三李四"
    mentions = [
        {"start_char": 0, "end_char": 2, "pos": "PROPN"},
        {"start_char": 2, "end_char": 4, "pos": "NOUN"},
    ]
    assert choose_representative(mentions, text) == "张三"


def test_alternative_strategies():
    text = "该患者胸闷，患者加重"
    mentions = [mention(text, "该患者", poses=["NOUN"]), mention(text, "患者", occurrence=1, poses=["PROPN"])]
    assert choose_representative(mentions, text, strategy="earliest") == "该患者"
    assert choose_representative(mentions, text, strategy="most_propn") == "患者"
