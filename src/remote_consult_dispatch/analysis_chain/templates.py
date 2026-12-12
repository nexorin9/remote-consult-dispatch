"""要素模板 -> 分析器组合映射。

模板可配置：默认取国家层面最低要素 + 省级扩展项，并随 source_org 记录版本。
未给版本时按机构命中专门模板，否则回退到默认模板。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable

from ..element_table.schema import ELEMENT_CODES
from ..errors import SCHEMA_INVALID, AppError
from .registry import DEFAULT_REGISTRY


@dataclass(frozen=True)
class Template:
    version: str
    org: str | None
    element_codes: tuple[str, ...]
    analyzer_ids: tuple[str, ...]

    def __init__(
        self,
        version: str,
        org: str | None,
        element_codes: Iterable[str],
        analyzer_ids: Iterable[str],
    ) -> None:
        object.__setattr__(self, "version", version)
        object.__setattr__(self, "org", org)
        object.__setattr__(self, "element_codes", tuple(element_codes))
        object.__setattr__(self, "analyzer_ids", tuple(analyzer_ids))


BASE_ANALYZERS: tuple[str, ...] = (
    "tokenize",
    "pos",
    "depparse",
    "ner",
    "coref",
    "element_extract",
)

BASE_TEMPLATE = Template(
    version="1.0",
    org=None,
    element_codes=ELEMENT_CODES,
    analyzer_ids=BASE_ANALYZERS,
)

ORG_TEMPLATES: dict[str, Template] = {
    "中心卫生院": Template(
        version="1.1",
        org="中心卫生院",
        element_codes=ELEMENT_CODES,
        analyzer_ids=BASE_ANALYZERS + ("specialty_normalize",),
    ),
}

VERSION_TEMPLATES: dict[str, Template] = {
    BASE_TEMPLATE.version: BASE_TEMPLATE,
    **{tpl.version: tpl for tpl in ORG_TEMPLATES.values()},
}


def get_template(org: str | None = None, version: str | None = None) -> Template:
    """按机构与版本取模板；只给机构时命中专门模板，否则回退默认。"""
    if version is not None:
        template = VERSION_TEMPLATES.get(version)
        if template is None:
            raise AppError(
                SCHEMA_INVALID,
                f"未知模板版本 {version}",
                {"version": version, "org": org},
            )
        return replace(template, org=org) if org and template.org != org else template
    if org and org in ORG_TEMPLATES:
        return ORG_TEMPLATES[org]
    return replace(BASE_TEMPLATE, org=org) if org else BASE_TEMPLATE


def analyzers_for(template: Template) -> list[str]:
    """返回模板声明分析器的依赖闭包（依赖在前）。"""
    return DEFAULT_REGISTRY.resolve(template.analyzer_ids)


__all__ = [
    "Template",
    "BASE_TEMPLATE",
    "ORG_TEMPLATES",
    "VERSION_TEMPLATES",
    "get_template",
    "analyzers_for",
]
