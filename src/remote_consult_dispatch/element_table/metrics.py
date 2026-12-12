"""预测要素行与人工基准的一致率统计。"""

from __future__ import annotations

from typing import Any, Sequence


def _match_key(row: dict[str, Any]):
    start = row.get("start_char")
    end = row.get("end_char")
    if isinstance(start, int) and isinstance(end, int):
        return (start, end)
    span = row.get("evidence_span")
    return ("span", span) if span else None


def compute_agreement(
    predicted: Sequence[dict[str, Any]],
    golden: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """按字符偏移配对，逐行比对类目与归属；未配对基准计入分歧。"""
    predicted_by_key: dict[Any, dict[str, Any]] = {}
    for row in predicted:
        key = _match_key(row)
        if key is not None:
            predicted_by_key.setdefault(key, row)

    total = len(golden)
    matched = category_hits = subject_hits = 0
    for reference in golden:
        candidate = predicted_by_key.get(_match_key(reference))
        if candidate is None:
            continue
        matched += 1
        if candidate.get("element_code") == reference.get("element_code"):
            category_hits += 1
        if candidate.get("subject") == reference.get("subject"):
            subject_hits += 1

    if total:
        category_agreement = category_hits / total
        subject_agreement = subject_hits / total
    else:
        category_agreement = 1.0 if not predicted else 0.0
        subject_agreement = category_agreement

    return {
        "category_agreement": category_agreement,
        "subject_agreement": subject_agreement,
        "counts": {
            "golden": total,
            "predicted": len(predicted),
            "matched": matched,
            "category_hits": category_hits,
            "subject_hits": subject_hits,
        },
    }


__all__ = ["compute_agreement"]
