"""零指代识别。

源实现 stanza/pipeline/coref_processor.py:200 为零指代单独建节点，不并入
他人链。中文侧把外置词表中的「该患者 / 本患者 / 上述患者 / 患者本人」等
指代表达以及主语省略（空串）识别为零指代；它们各自独立成链。
"""

from __future__ import annotations

from ..rules_data import element_rules

BARE_PRONOUNS = frozenset({"其", "该", "此", "之", "彼"})


def is_zero_anaphora(text: str | None) -> bool:
    """判断一个 mention 表述是否为零指代 / 主语省略。"""
    if text is None:
        return False
    value = text.strip()
    if not value:
        return True
    if value in element_rules()["zero_anaphora_terms"]:
        return True
    return value in BARE_PRONOUNS


def scan_zero_anaphora(text: str) -> list[dict]:
    """在原文中定位零指代表达，返回带 rule_id/start/end 的命中列表。"""
    hits: list[dict] = []
    for term in element_rules()["zero_anaphora_terms"]:
        start = 0
        while True:
            idx = text.find(term, start)
            if idx < 0:
                break
            hits.append(
                {
                    "rule_id": "ZERO_ANAPHORA",
                    "start": idx,
                    "end": idx + len(term),
                    "term": term,
                }
            )
            start = idx + 1
    return sorted(hits, key=lambda hit: (hit["start"], hit["end"]))


__all__ = ["BARE_PRONOUNS", "is_zero_anaphora", "scan_zero_anaphora"]
