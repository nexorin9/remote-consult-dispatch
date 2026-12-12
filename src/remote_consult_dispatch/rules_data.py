"""外置规则资源的只读访问与确定性线索抽取。

资源文件位于项目根 ``resources/``，不硬编码在业务代码里；
安装态找不到时回退到包内同名目录，便于打包发布。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_RESOURCES = Path(__file__).resolve().parent / "resources"


def resource_path(name: str) -> Path:
    external = PROJECT_ROOT / "resources" / name
    if external.exists():
        return external
    return PACKAGE_RESOURCES / name


@lru_cache(maxsize=32)
def load_json_resource(name: str) -> dict[str, Any]:
    path = resource_path(name)
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=32)
def load_text_resource(name: str) -> list[str]:
    path = resource_path(name)
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def element_rules() -> dict[str, Any]:
    return load_json_resource("element_rules.json")


def extract_candidates(text: str, max_per_code: int = 2) -> list[dict[str, Any]]:
    """从自由文本中抽出确定性要素候选，返回字符偏移与所属对象。"""
    rules = element_rules()
    found: list[dict[str, Any]] = []
    occupied: list[tuple[int, int]] = []
    for code, cues in rules["codes"].items():
        count = 0
        for cue in cues:
            start = 0
            while True:
                idx = text.find(cue, start)
                if idx < 0 or count >= max_per_code:
                    break
                end = idx + len(cue)
                if not any(idx < e and s < end for s, e in occupied):
                    occupied.append((idx, end))
                    found.append(
                        {
                            "element_code": code,
                            "value": cue,
                            "evidence_span": text[idx:end],
                            "start_char": idx,
                            "end_char": end,
                            "subject": infer_subject(text, idx, rules),
                            "source": "deterministic",
                        }
                    )
                    count += 1
                start = idx + 1
    return sorted(found, key=lambda row: (row["start_char"], row["element_code"]))


def infer_subject(text: str, start: int, rules: dict[str, Any] | None = None) -> str:
    """按线索词前窗口判定本人 / 家属；无法判定时返回 unknown，不猜。"""
    rules = rules or element_rules()
    window = text[max(0, start - 24) : start]
    family_hits = [term for term in rules["family_terms"] if term in window]
    patient_hits = [term for term in rules["patient_terms"] if term in window]
    if family_hits and not patient_hits:
        return "family"
    if patient_hits and not family_hits:
        return "patient"
    if family_hits and patient_hits:
        # 显式亲属词离得最近时优先，否则保持未知交人工裁决
        f_pos = max(window.rfind(term) for term in family_hits)
        p_pos = max(window.rfind(term) for term in patient_hits)
        if f_pos > p_pos:
            return "family"
        if p_pos > f_pos:
            return "patient"
    return "unknown"


def normalize_specialty(raw: str | None) -> tuple[str, str]:
    rules = element_rules()
    value = (raw or "").strip()
    if not value:
        return "待确认", "未提供原文科别"
    for key, normalized in rules["specialty_map"].items():
        if key in value:
            return normalized, f"原文写法「{value}」按机构科别对照表归一"
    return "待确认", f"原文写法「{value}」未命中对照表，需人工确认"


__all__ = [
    "PROJECT_ROOT",
    "resource_path",
    "load_json_resource",
    "load_text_resource",
    "element_rules",
    "extract_candidates",
    "infer_subject",
    "normalize_specialty",
]
