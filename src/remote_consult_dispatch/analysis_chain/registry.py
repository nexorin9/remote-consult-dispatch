"""分析器注册表：声明每个分析器提供的能力与所需的前置分析器。

语义移植自 stanza 的 PROVIDES / REQUIRES 声明：一个分析器只有在它的前置
分析器全部登记后才可执行。这里额外提供递归闭包求解（resolve），供模板
装配阶段一次拿到完整执行集合。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from ..errors import (
    CHAIN_CYCLE,
    CHAIN_DUPLICATE_ANALYZER,
    CHAIN_UNKNOWN_ANALYZER,
    AppError,
)


def _as_tuple(values: Iterable[str] | str) -> tuple[str, ...]:
    if isinstance(values, str):
        return (values,)
    return tuple(values)


@dataclass(frozen=True)
class AnalyzerSpec:
    """一个分析器的静态声明。

    provides / requires 既可以是能力名也可以是分析器 id；本产品里两者同名，
    因此 resolve 直接按分析器 id 递归展开依赖。
    """

    analyzer_id: str
    provides: tuple[str, ...] = field(default_factory=tuple)
    requires: tuple[str, ...] = field(default_factory=tuple)
    default_batch_size: int = 1

    def __init__(
        self,
        analyzer_id: str,
        provides: Iterable[str] | str = (),
        requires: Iterable[str] | str = (),
        default_batch_size: int = 1,
    ) -> None:
        object.__setattr__(self, "analyzer_id", analyzer_id)
        object.__setattr__(self, "provides", _as_tuple(provides))
        object.__setattr__(self, "requires", _as_tuple(requires))
        object.__setattr__(self, "default_batch_size", int(default_batch_size))


class Registry:
    """分析器 id -> AnalyzerSpec 的不可重复登记表。"""

    def __init__(self) -> None:
        self._specs: dict[str, AnalyzerSpec] = {}

    def register(self, spec: AnalyzerSpec) -> AnalyzerSpec:
        if spec.analyzer_id in self._specs:
            raise AppError(
                CHAIN_DUPLICATE_ANALYZER,
                f"分析器 {spec.analyzer_id} 重复登记",
                {"analyzer_id": spec.analyzer_id},
            )
        self._specs[spec.analyzer_id] = spec
        return spec

    def get(self, analyzer_id: str) -> AnalyzerSpec:
        try:
            return self._specs[analyzer_id]
        except KeyError as exc:
            raise AppError(
                CHAIN_UNKNOWN_ANALYZER,
                f"未知分析器 {analyzer_id}",
                {"analyzer_id": analyzer_id},
            ) from exc

    def has(self, analyzer_id: str) -> bool:
        return analyzer_id in self._specs

    def ids(self) -> list[str]:
        return list(self._specs)

    def resolves_to(self, capability: str) -> list[str]:
        """按 provides 反查能提供某能力的分析器 id（登记顺序）。"""
        return [sid for sid, spec in self._specs.items() if capability in spec.provides]

    def resolve(self, ids: Iterable[str]) -> list[str]:
        """递归补齐依赖闭包，依赖在前，入口在后；同一分析器只保留一次。"""
        result: list[str] = []
        seen: set[str] = set()
        visiting: list[str] = []

        def visit(analyzer_id: str) -> None:
            if analyzer_id in seen:
                return
            if analyzer_id in visiting:
                cycle = visiting[visiting.index(analyzer_id) :] + [analyzer_id]
                raise AppError(
                    CHAIN_CYCLE,
                    "分析器依赖存在环：" + " -> ".join(cycle),
                    {"cycle": cycle},
                )
            spec = self.get(analyzer_id)
            visiting.append(analyzer_id)
            for dep in spec.requires:
                visit(dep)
            visiting.pop()
            seen.add(analyzer_id)
            result.append(analyzer_id)

        for analyzer_id in ids:
            visit(analyzer_id)
        return result


DEFAULT_REGISTRY = Registry()
for _spec in (
    AnalyzerSpec("tokenize", provides=("tokenize",), requires=()),
    AnalyzerSpec("pos", provides=("pos",), requires=("tokenize",)),
    AnalyzerSpec("depparse", provides=("depparse",), requires=("tokenize", "pos")),
    AnalyzerSpec("ner", provides=("ner",), requires=("tokenize",)),
    AnalyzerSpec("coref", provides=("coref",), requires=("tokenize", "pos", "ner")),
    AnalyzerSpec("element_extract", provides=("elements",), requires=("tokenize", "coref")),
    AnalyzerSpec("specialty_normalize", provides=("specialty",), requires=("tokenize",)),
):
    DEFAULT_REGISTRY.register(_spec)


__all__ = ["AnalyzerSpec", "Registry", "DEFAULT_REGISTRY"]
