"""Kahn 稳定拓扑求解：同层声明序、环、缺依赖、未知分析器。"""

from __future__ import annotations

import pytest

from remote_consult_dispatch.analysis_chain.registry import (
    DEFAULT_REGISTRY,
    AnalyzerSpec,
    Registry,
)
from remote_consult_dispatch.analysis_chain.sorter import solve, solve_with_default_registry
from remote_consult_dispatch.errors import (
    CHAIN_CYCLE,
    CHAIN_MISSING_DEP,
    CHAIN_UNKNOWN_ANALYZER,
    AppError,
)


def build_registry() -> Registry:
    registry = Registry()
    registry.register(AnalyzerSpec("a", provides="A", requires=()))
    registry.register(AnalyzerSpec("b", provides="B", requires="a"))
    registry.register(AnalyzerSpec("c", provides="C", requires=()))
    registry.register(AnalyzerSpec("d", provides="D", requires=("a", "b")))
    return registry


def test_kahn_is_stable_within_same_layer():
    registry = build_registry()
    assert solve(["c", "a", "b", "d"], registry) == ["c", "a", "b", "d"]


def test_kahn_orders_dependencies_before_dependents():
    registry = build_registry()
    result = solve(["d", "b", "a"], registry)
    assert result.index("a") < result.index("b") < result.index("d")


def test_cycle_raises_chain_cycle():
    registry = Registry()
    registry.register(AnalyzerSpec("a", requires="b"))
    registry.register(AnalyzerSpec("b", requires="a"))
    with pytest.raises(AppError) as exc:
        solve(["a", "b"], registry)
    assert exc.value.code == CHAIN_CYCLE
    assert set(exc.value.details["cycle"]) == {"a", "b"}


def test_missing_prerequisite_names_the_missing_analyzer():
    registry = build_registry()
    with pytest.raises(AppError) as exc:
        solve(["b"], registry)
    assert exc.value.code == CHAIN_MISSING_DEP
    assert exc.value.details["missing"] == "a"


def test_unknown_analyzer_with_registry_is_rejected():
    with pytest.raises(AppError) as exc:
        solve(["ghost"], build_registry())
    assert exc.value.code == CHAIN_UNKNOWN_ANALYZER


def test_default_registry_closure_then_solve():
    result = solve_with_default_registry(["element_extract"])
    assert result == ["tokenize", "pos", "ner", "coref", "element_extract"]


def test_without_registry_unknown_analyzers_append_to_end():
    assert solve(["pretrain", "pos", "tokenize"]) == ["tokenize", "pos", "pretrain"]


def test_registry_none_preserves_duplicate_declarations():
    assert solve(["pos", "tokenize", "pos"]) == ["tokenize", "pos", "pos"]
