"""分析链执行序求解。

移植 ``stanza/resources/common.py:225 sort_processors``：先按声明的规范顺序
取已知处理器，再把规范顺序之外的处理器原样追加到末尾。Registry 存在时在此
基础上做 Kahn 稳定拓扑排序：依赖必在前，同层保持声明顺序，环与缺依赖分别
给出独立错误码。
"""

from __future__ import annotations

from typing import Iterable, Sequence

from ..errors import CHAIN_CYCLE, CHAIN_MISSING_DEP, CHAIN_UNKNOWN_ANALYZER, AppError
from .registry import DEFAULT_REGISTRY, Registry

# 与 DEFAULT_REGISTRY 声明顺序一致；mwt/lemmatize 为 stanza 规范顺序中的
# 占位项，输入里出现时同样按此顺序落位。
PIPELINE_NAMES: tuple[str, ...] = (
    "tokenize",
    "mwt",
    "lemmatize",
    "pos",
    "depparse",
    "ner",
    "coref",
    "element_extract",
    "specialty_normalize",
)


def sort_processors_like(items: Sequence, order: Sequence[str]) -> list:
    """按 ``order`` 排列 items，未列入 order 的 item 追加到末尾。

    ``items`` 中每个元素须可用 ``item[0]`` 取到名字（stanza 里是
    ``(processor_name, models)`` 二元组）。同名的多个 item 保持原相对顺序。
    """
    ordered: list = []
    for name in order:
        for item in items:
            if item[0] == name:
                ordered.append(item)
    known = {item[0] for item in ordered}
    for item in items:
        if item[0] not in known:
            ordered.append(item)
    return ordered


def _solve_without_registry(analyzer_ids: Iterable[str]) -> list[str]:
    ids = list(analyzer_ids)
    ordered: list[str] = []
    for name in PIPELINE_NAMES:
        for analyzer_id in ids:
            if analyzer_id == name:
                ordered.append(analyzer_id)
    known = set(ordered)
    for analyzer_id in ids:
        if analyzer_id not in known:
            ordered.append(analyzer_id)
    return ordered


def _solve_with_registry(analyzer_ids: Iterable[str], registry: Registry) -> list[str]:
    ids = list(dict.fromkeys(analyzer_ids))
    id_set = set(ids)

    for analyzer_id in ids:
        if not registry.has(analyzer_id):
            raise AppError(
                CHAIN_UNKNOWN_ANALYZER,
                f"未知分析器 {analyzer_id}",
                {"analyzer_id": analyzer_id},
            )

    indegree: dict[str, int] = {analyzer_id: 0 for analyzer_id in ids}
    dependents: dict[str, list[str]] = {analyzer_id: [] for analyzer_id in ids}
    for analyzer_id in ids:
        for dep in registry.get(analyzer_id).requires:
            if dep not in id_set or not registry.has(dep):
                raise AppError(
                    CHAIN_MISSING_DEP,
                    f"分析器 {analyzer_id} 缺少前置分析器 {dep}",
                    {"analyzer_id": analyzer_id, "missing": dep},
                )
            indegree[analyzer_id] += 1
            dependents[dep].append(analyzer_id)

    result: list[str] = []
    processed: set[str] = set()
    layer = [analyzer_id for analyzer_id in ids if indegree[analyzer_id] == 0]
    while layer:
        for analyzer_id in layer:
            result.append(analyzer_id)
            processed.add(analyzer_id)
        for analyzer_id in layer:
            for dependent in dependents[analyzer_id]:
                indegree[dependent] -= 1
        next_layer: list[str] = []
        for analyzer_id in ids:
            if analyzer_id in processed or indegree[analyzer_id] != 0:
                continue
            next_layer.append(analyzer_id)
            indegree[analyzer_id] = -1  # 标记为已入队，避免同轮重复
        layer = next_layer

    if len(result) != len(ids):
        remaining = [analyzer_id for analyzer_id in ids if analyzer_id not in processed]
        raise AppError(
            CHAIN_CYCLE,
            "分析器依赖存在环：" + " -> ".join(remaining),
            {"cycle": remaining},
        )
    return result


def solve(analyzer_ids: Iterable[str], registry: Registry | None = None) -> list[str]:
    """求解执行序。

    ``registry=None`` 时退化为 sort_processors 的顺序语义（规范顺序优先、
    未知追加末尾）；给定 registry 时严格按 PROVIDES/REQUIRES 做稳定拓扑排序。
    """
    if registry is None:
        return _solve_without_registry(analyzer_ids)
    return _solve_with_registry(analyzer_ids, registry)


def solve_with_default_registry(analyzer_ids: Iterable[str]) -> list[str]:
    """先补依赖闭包，再按默认注册表求解。"""
    return solve(DEFAULT_REGISTRY.resolve(analyzer_ids), DEFAULT_REGISTRY)


__all__ = [
    "PIPELINE_NAMES",
    "sort_processors_like",
    "solve",
    "solve_with_default_registry",
]
