"""ICD-10 医保版 6 位结构守门（结构层，不新增诊断）。

结构口径来自 ``spec.md`` §7 / ``domain/dictionaries/医保编码规则_ICD与药品.md`` §1：
第 1 位 = 1 位大写字母；第 2-3 位 = 2 位数字；第 4 位 = 1 位数字；
第 5-6 位 = 2 位数字。字典外置可更新；字典未收录只标「待人工核对」，
不判为错误，也不据此新增任何诊断线索。
"""

from __future__ import annotations

from pathlib import Path

from ..errors import GUARD_ICD10_STRUCTURE
from ..rules_data import resource_path

REVIEW_LABEL = "待人工核对"

# (名称, 起始下标(含), 结束下标(不含), 判定函数, 期望描述)
_SEGMENTS = (
    ("第1位", 0, 1, lambda ch: "A" <= ch <= "Z", "1 位大写字母 A-Z"),
    ("第2-3位", 1, 3, lambda s: s.isdigit(), "2 位数字"),
    ("第4位", 3, 4, lambda ch: ch.isdigit(), "1 位数字"),
    ("第5-6位", 4, 6, lambda s: s.isdigit(), "2 位数字"),
)


def load_dictionary(path: str | Path | None = None) -> set[str]:
    """读取外置 ICD-10 字典；忽略空行与以 # 开头的注释行。"""
    target = Path(path) if path is not None else resource_path("icd10_dictionary.txt")
    result: set[str] = set()
    if not target.exists():
        return result
    for line in target.read_text(encoding="utf-8-sig").splitlines():
        value = line.strip()
        if value and not value.startswith("#"):
            result.add(value.upper())
    return result


def _error(position: str, expected: str, actual: str, index: int) -> dict:
    return {
        "code": GUARD_ICD10_STRUCTURE,
        "code_with_position": f"{GUARD_ICD10_STRUCTURE}_{position}",
        "position": position,
        "position_index": index,
        "expected": expected,
        "actual": actual,
        "message": f"{position}必须是{expected}，实际为{actual!r}",
    }


def validate_icd10(code: object, dictionary_path: str | Path | None = None) -> dict:
    """逐位校验 6 位 ICD-10 编码，返回可审计的结构化结果。

    返回值字段：
    - ``structure_valid`` / ``valid``：仅结构层是否通过（字典未收录不影响）；
    - ``in_dictionary``：结构通过且字典命中为 True，未命中为 False，结构失败为 None；
    - ``review_needed``：结构通过但字典未收录时为 True；
    - ``errors``：每个错误含 GUARD_ICD10_STRUCTURE 与位序信息。
    """
    raw = code if isinstance(code, str) else "" if code is None else str(code)
    # 结构校验必须严格区分大小写：第 1 位只允许原样的大写字母。
    normalized = raw.strip()
    errors: list[dict] = []

    if len(normalized) != 6:
        errors.append(
            _error("第1-6位", "共 6 位（1 位大写字母 + 5 位数字）", raw, 0)
        )
        return {
            "code": raw,
            "normalized": normalized,
            "structure_valid": False,
            "valid": False,
            "in_dictionary": None,
            "review_needed": False,
            "review_label": "",
            "errors": errors,
        }

    for label, start, end, predicate, expected in _SEGMENTS:
        segment = normalized[start:end]
        if not predicate(segment):
            errors.append(_error(label, expected, segment, start))

    structure_valid = not errors
    if not structure_valid:
        return {
            "code": raw,
            "normalized": normalized,
            "structure_valid": False,
            "valid": False,
            "in_dictionary": None,
            "review_needed": False,
            "review_label": "",
            "errors": errors,
        }

    in_dictionary = normalized.upper() in load_dictionary(dictionary_path)
    return {
        "code": raw,
        "normalized": normalized,
        "structure_valid": True,
        "valid": True,
        "in_dictionary": in_dictionary,
        "review_needed": not in_dictionary,
        "review_label": "" if in_dictionary else REVIEW_LABEL,
        "errors": [],
    }


__all__ = ["REVIEW_LABEL", "load_dictionary", "validate_icd10"]
