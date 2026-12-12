"""中文指代规则扫描：患者本人 / 家属亲属词。

词表来自共享的 rules_data.element_rules（外置可更新），最长匹配优先，
同一字符区间只保留一条命中，避免「患者」与「该患者」重复计数。
"""

from __future__ import annotations

from ..rules_data import element_rules


def scan_rules(text: str) -> list[dict]:
    """返回 ``rule_id / start / end`` 命中；附带 subject 与 term 供聚簇使用。"""
    rules = element_rules()
    entries: list[tuple[str, str, str]] = []
    for term in rules["patient_terms"]:
        entries.append((term, "PATIENT_SELF", "patient"))
    for term in rules["family_terms"]:
        entries.append((term, "FAMILY_RELATIVE", "family"))
    # 长词优先：先命中「该患者」再命中「患者」，二者不重复占同一区间。
    entries.sort(key=lambda entry: (-len(entry[0]), entry[1], entry[0]))

    hits: list[dict] = []
    occupied: list[tuple[int, int]] = []
    for term, rule_id, subject in entries:
        start = 0
        while True:
            idx = text.find(term, start)
            if idx < 0:
                break
            end = idx + len(term)
            if not any(idx < e and s < end for s, e in occupied):
                occupied.append((idx, end))
                hits.append(
                    {
                        "rule_id": rule_id,
                        "start": idx,
                        "end": end,
                        "subject": subject,
                        "term": term,
                    }
                )
            start = idx + 1
    return sorted(hits, key=lambda hit: (hit["start"], hit["end"], hit["rule_id"]))


__all__ = ["scan_rules"]
