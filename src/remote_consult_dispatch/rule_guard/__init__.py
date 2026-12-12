"""规则守门层：ICD-10 结构、禁写词表、法定必填要素。

全部为确定性规则，不依赖模型，也不产出诊断与治疗建议。
"""

from __future__ import annotations

from .forbidden import apply_forbidden, record_forbidden, scan_forbidden
from .icd10 import load_dictionary, validate_icd10
from .required_elements import (
    check_required,
    normalize_urgency,
    time_limit_hint,
)

__all__ = [
    "validate_icd10",
    "load_dictionary",
    "scan_forbidden",
    "apply_forbidden",
    "record_forbidden",
    "check_required",
    "normalize_urgency",
    "time_limit_hint",
]
