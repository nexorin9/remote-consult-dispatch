"""禁写词表守门：拦截模型输出中的诊断结论与治疗建议。

词表外置在 ``resources/forbidden_terms.txt``，可更新；命中只把要素行
置为 rejected 交人工处理，不参与任何诊断与治疗决策。
"""

from __future__ import annotations

import copy
from pathlib import Path

from ..errors import GUARD_FORBIDDEN_TERM
from ..rules_data import resource_path

_FORBIDDEN_RECORDS: dict[str, list[dict]] = {}


def load_terms(terms_path: str | Path | None = None) -> list[str]:
    """读取外置禁写词表；忽略空行与以 # 开头的注释行。"""
    path = Path(terms_path) if terms_path is not None else resource_path("forbidden_terms.txt")
    if not path.exists():
        return []
    terms: list[str] = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        term = line.strip()
        if term and not term.startswith("#") and term not in terms:
            terms.append(term)
    return terms


def scan_forbidden(text: str, terms_path: str | Path | None = None) -> list[dict]:
    """扫描原文中的禁写词，返回 ``term/start/end/code`` 命中列表。"""
    if not isinstance(text, str) or not text:
        return []
    hits: list[dict] = []
    for term in load_terms(terms_path):
        start = 0
        while True:
            idx = text.find(term, start)
            if idx < 0:
                break
            hits.append(
                {
                    "term": term,
                    "start": idx,
                    "end": idx + len(term),
                    "code": GUARD_FORBIDDEN_TERM,
                }
            )
            start = idx + 1
    hits.sort(key=lambda hit: (hit["start"], hit["end"], hit["term"]))
    return hits


def _row_hit(hit: dict, row: dict) -> bool:
    start, end = hit["start"], hit["end"]
    row_start, row_end = row.get("start_char"), row.get("end_char")
    if (
        isinstance(row_start, int)
        and not isinstance(row_start, bool)
        and isinstance(row_end, int)
        and not isinstance(row_end, bool)
    ):
        if start < row_end and row_start < end:
            return True
    term = hit["term"]
    return term in (row.get("evidence_span") or "") or term in (row.get("value") or "")


def apply_forbidden(rows: list[dict], text: str) -> list[dict]:
    """把命中禁写词的要素行置 rejected 并写 ``_meta["guard_reason"]``。

    未命中的行原样保留；返回同一个 rows 列表，便于链式调用。
    """
    hits = scan_forbidden(text)
    for row in rows:
        if not isinstance(row, dict):
            continue
        matched = [hit["term"] for hit in hits if _row_hit(hit, row)]
        if not matched:
            continue
        row["status"] = "rejected"
        meta = row.get("_meta")
        if not isinstance(meta, dict):
            meta = {}
            row["_meta"] = meta
        meta["guard_reason"] = GUARD_FORBIDDEN_TERM
        meta["forbidden_terms"] = sorted(set(matched))
        meta["needs_review"] = True
    return rows


def record_forbidden(request_id: str, hits: list[dict] | None = None) -> list[dict]:
    """按 request_id 记录或回看禁写词命中（回看返回副本，避免外部改写）。"""
    if hits is not None:
        _FORBIDDEN_RECORDS[request_id] = copy.deepcopy(hits)
    return copy.deepcopy(_FORBIDDEN_RECORDS.get(request_id, []))


__all__ = [
    "GUARD_FORBIDDEN_TERM",
    "load_terms",
    "scan_forbidden",
    "apply_forbidden",
    "record_forbidden",
]
