"""分析器注册表：声明、重复登记、依赖闭包。"""

from __future__ import annotations

import pytest

from remote_consult_dispatch.analysis_chain.registry import (
    DEFAULT_REGISTRY,
    AnalyzerSpec,
    Registry,
)
from remote_consult_dispatch.errors import (
    CHAIN_CYCLE,
    CHAIN_DUPLICATE_ANALYZER,
    CHAIN_UNKNOWN_ANALYZER,
    AppError,
)


def test_spec_normalizes_strings_and_keeps_batch_size():
    spec = AnalyzerSpec("a", provides="A", requires=["b"], default_batch_size=50)
    assert spec.provides == ("A",)
    assert spec.requires == ("b",)
    assert spec.default_batch_size == 50


def test_register_and_lookup():
    registry = Registry()
    spec = AnalyzerSpec("a", provides="A")
    assert registry.register(spec) is spec
    assert registry.get("a") is spec
    assert registry.has("a")
    assert registry.ids() == ["a"]
    assert registry.resolves_to("A") == ["a"]


def test_duplicate_registration_rejected():
    registry = Registry()
    registry.register(AnalyzerSpec("a"))
    with pytest.raises(AppError) as exc:
        registry.register(AnalyzerSpec("a", provides="OTHER"))
    assert exc.value.code == CHAIN_DUPLICATE_ANALYZER
    assert exc.value.details["analyzer_id"] == "a"


def test_unknown_lookup_rejected():
    with pytest.raises(AppError) as exc:
        Registry().get("ghost")
    assert exc.value.code == CHAIN_UNKNOWN_ANALYZER


def test_resolve_returns_dependency_closure_once_and_in_order():
    registry = Registry()
    registry.register(AnalyzerSpec("tokenize"))
    registry.register(AnalyzerSpec("pos", requires="tokenize"))
    registry.register(AnalyzerSpec("coref", requires=("tokenize", "pos")))
    assert registry.resolve(["coref", "pos"]) == ["tokenize", "pos", "coref"]


def test_resolve_rejects_cycle():
    registry = Registry()
    registry.register(AnalyzerSpec("a", requires="b"))
    registry.register(AnalyzerSpec("b", requires="a"))
    with pytest.raises(AppError) as exc:
        registry.resolve(["a"])
    assert exc.value.code == CHAIN_CYCLE


def test_default_registry_covers_pipeline_analyzers():
    for analyzer_id in ("tokenize", "pos", "depparse", "ner", "coref", "element_extract"):
        assert DEFAULT_REGISTRY.has(analyzer_id)
    assert DEFAULT_REGISTRY.get("tokenize").default_batch_size == 1
