"""同指链：规则命中 -> 聚簇 -> 代表选取 -> 零指代独立节点。"""

from .chains import Chain, build_chains, choose_representative
from .rules import scan_rules
from .zero_anaphora import is_zero_anaphora, scan_zero_anaphora

__all__ = [
    "Chain",
    "build_chains",
    "choose_representative",
    "scan_rules",
    "is_zero_anaphora",
    "scan_zero_anaphora",
]
