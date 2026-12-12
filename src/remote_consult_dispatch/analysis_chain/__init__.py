"""分析链：注册 -> 依赖闭包 -> 稳定拓扑排序 -> 模板装配。"""

from .registry import AnalyzerSpec, DEFAULT_REGISTRY, Registry
from .sorter import PIPELINE_NAMES, solve, solve_with_default_registry, sort_processors_like
from .templates import Template, analyzers_for, get_template

__all__ = [
    "AnalyzerSpec",
    "Registry",
    "DEFAULT_REGISTRY",
    "solve",
    "solve_with_default_registry",
    "sort_processors_like",
    "PIPELINE_NAMES",
    "Template",
    "get_template",
    "analyzers_for",
]
