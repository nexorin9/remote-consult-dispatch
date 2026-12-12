"""提示词模板：从外置资源读取，职责边界写在提示层。"""

from __future__ import annotations

from typing import Any

from ..common import canonical_json
from ..rules_data import resource_path

DEFAULT_VERSION = "v1"


def build_prompt(text: str, version: str = DEFAULT_VERSION, hints: dict | None = None) -> str:
    """渲染分类提示词；版本缺失时回退到 v1。"""
    name = f"prompt_classify_{version}.txt"
    path = resource_path(name)
    if not path.exists() and version != DEFAULT_VERSION:
        path = resource_path(f"prompt_classify_{DEFAULT_VERSION}.txt")
    template = path.read_text(encoding="utf-8-sig")
    hint_text = canonical_json(hints) if hints else ""
    return template.replace("{{HINTS}}", hint_text).replace("{{TEXT}}", text or "")


__all__ = ["DEFAULT_VERSION", "build_prompt"]
