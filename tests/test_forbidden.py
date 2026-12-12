"""外置禁写词表：扫描命中、逐行驳回、按 request_id 回看。"""

from __future__ import annotations

from remote_consult_dispatch.errors import GUARD_FORBIDDEN_TERM
from remote_consult_dispatch.rule_guard.forbidden import (
    apply_forbidden,
    record_forbidden,
    scan_forbidden,
)


def _row(value: str, span: str, start: int, end: int) -> dict:
    return {
        "element_code": "chief_complaint",
        "value": value,
        "evidence_span": span,
        "start_char": start,
        "end_char": end,
        "subject": "patient",
        "coref_chain": "",
        "confidence": 0.9,
        "status": "unconfirmed",
    }


def test_scan_forbidden_returns_term_offsets_and_code():
    text = "患者胸闷，建议手术"
    hits = scan_forbidden(text)
    assert hits
    hit = next(item for item in hits if item["term"] == "建议手术")
    assert hit["code"] == GUARD_FORBIDDEN_TERM
    assert text[hit["start"] : hit["end"]] == "建议手术"


def test_scan_forbidden_with_custom_terms_file(tmp_path):
    path = tmp_path / "terms.txt"
    path.write_text("# 注释\n测试禁语\n", encoding="utf-8")
    hits = scan_forbidden("这里有测试禁语。", terms_path=path)
    assert [hit["term"] for hit in hits] == ["测试禁语"]


def test_scan_forbidden_no_hit_on_clean_text():
    assert scan_forbidden("患者胸闷气促三天") == []


def test_apply_forbidden_rejects_only_hit_rows():
    text = "胸闷建议手术"
    rows = [_row("胸闷", "胸闷", 0, 2), _row("建议手术", "建议手术", 2, 6)]
    apply_forbidden(rows, text)
    assert rows[0]["status"] == "unconfirmed"
    assert rows[1]["status"] == "rejected"
    assert rows[1]["_meta"]["guard_reason"] == GUARD_FORBIDDEN_TERM
    assert "建议手术" in rows[1]["_meta"]["forbidden_terms"]


def test_apply_forbidden_keeps_existing_meta():
    rows = [_row("处方", "处方", 0, 2)]
    rows[0]["_meta"] = {"source": "model"}
    apply_forbidden(rows, "处方")
    assert rows[0]["_meta"]["source"] == "model"
    assert rows[0]["_meta"]["guard_reason"] == GUARD_FORBIDDEN_TERM


def test_record_forbidden_lookup_by_request_id():
    hits = scan_forbidden("建议手术")
    record_forbidden("RC-20261110-000007", hits)
    recorded = record_forbidden("RC-20261110-000007")
    assert recorded == hits
    assert record_forbidden("RC-20261110-000008") == []
    recorded.append({"term": "污染"})
    assert record_forbidden("RC-20261110-000007") == hits
