"""模板 -> 分析器组合映射与默认装配。"""

from __future__ import annotations

import pytest

from remote_consult_dispatch.analysis_chain.registry import DEFAULT_REGISTRY
from remote_consult_dispatch.analysis_chain.sorter import solve
from remote_consult_dispatch.analysis_chain.templates import (
    BASE_TEMPLATE,
    Template,
    analyzers_for,
    get_template,
)
from remote_consult_dispatch.element_table.schema import ELEMENT_CODES
from remote_consult_dispatch.errors import SCHEMA_INVALID, AppError


def test_default_template_covers_all_eight_element_codes():
    template = get_template()
    assert template.version == "1.0"
    assert template.org is None
    assert tuple(template.element_codes) == ELEMENT_CODES
    assert len(template.element_codes) == 8


def test_org_specific_template_adds_specialty_normalization():
    template = get_template(org="中心卫生院")
    assert template.version == "1.1"
    assert "specialty_normalize" in template.analyzer_ids


def test_unknown_org_falls_back_to_base_but_keeps_org():
    template = get_template(org="未知机构")
    assert template.version == BASE_TEMPLATE.version
    assert template.org == "未知机构"


def test_unknown_version_rejected():
    with pytest.raises(AppError) as exc:
        get_template(version="9.9")
    assert exc.value.code == SCHEMA_INVALID


def test_explicit_version_lookup():
    assert get_template(version="1.1").version == "1.1"


def test_analyzers_for_expands_dependencies_in_order():
    assert analyzers_for(BASE_TEMPLATE) == [
        "tokenize",
        "pos",
        "depparse",
        "ner",
        "coref",
        "element_extract",
    ]


def test_template_plan_is_executable_by_sorter():
    template = get_template(org="中心卫生院")
    plan = analyzers_for(template)
    result = solve(plan, DEFAULT_REGISTRY)
    assert set(result) == set(plan)
    assert len(result) == len(set(result))
    for analyzer_id in plan:
        for dep in DEFAULT_REGISTRY.get(analyzer_id).requires:
            assert result.index(dep) < result.index(analyzer_id)
    assert "specialty_normalize" in result


def test_template_is_immutable():
    template = Template("x", None, ["chief_complaint"], ["tokenize"])
    with pytest.raises((AttributeError, TypeError)):
        template.version = "y"
