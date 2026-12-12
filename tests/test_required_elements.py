"""五项法定要素、知情同意、附件类型与类别口径。"""

from __future__ import annotations

import pytest

from remote_consult_dispatch.errors import GUARD_URGENCY_INVALID, AppError
from remote_consult_dispatch.rule_guard.required_elements import (
    ATTACHMENT_TYPES,
    LEGAL_BASIS,
    REQUIRED_DOCS,
    check_required,
    normalize_urgency,
    time_limit_hint,
)


def _full_request() -> dict:
    return {
        "summary_text": "患者男，68岁，因胸闷气促3天转入",
        "received_at": "2026-11-10T08:00:00+08:00",
        "requester_name": "申请医师01",
        "requester_dept": "内科",
        "specialty_requested": "心内",
        "consent_signed": True,
        "attachments": ["病历摘要", "检验报告", "知情同意书", "影像资料"],
    }


def test_five_legal_elements_are_configured():
    codes = [code for code, _label in REQUIRED_DOCS]
    assert codes[:5] == [
        "invitation_reason",
        "purpose",
        "time_arrangement",
        "patient_summary",
        "requester_qualification",
    ]
    assert len(ATTACHMENT_TYPES) == 6


def test_full_request_has_no_missing_docs():
    assert check_required(_full_request()) == []


def test_missing_consent_and_required_attachments_are_listed():
    request = _full_request()
    request["consent_signed"] = False
    request["attachments"] = []
    codes = {doc["doc_code"] for doc in check_required(request)}
    assert "informed_consent" in codes
    assert "attachment_病历摘要" in codes
    assert "attachment_知情同意书" in codes


def test_unknown_attachment_type_is_flagged():
    request = _full_request()
    request["attachments"] = ["病历摘要", "未知附件", "知情同意书"]
    codes = {doc["doc_code"] for doc in check_required(request)}
    assert "attachment_type_invalid" in codes


def test_elements_can_satisfy_patient_summary():
    request = {
        "received_at": "2026-11-10T08:00:00+08:00",
        "requester_name": "医师01",
        "requester_dept": "内科",
        "specialty_requested": "心内",
        "consent_signed": True,
        "attachments": ["病历摘要", "知情同意书"],
    }
    elements = [{"element_code": "chief_complaint", "value": "胸闷", "evidence_span": "胸闷"}]
    codes = {doc["doc_code"] for doc in check_required(request, elements=elements)}
    assert "patient_summary" not in codes
    assert "invitation_reason" in codes


def test_every_missing_item_has_four_fields_and_basis():
    docs = check_required({})
    assert docs
    for doc in docs:
        assert {"doc_code", "doc_label", "reason", "basis"} <= set(doc)
        assert doc["basis"]


def test_legal_basis_is_the_official_document():
    assert "国卫医发〔2018〕25号" in LEGAL_BASIS


def test_normalize_urgency_accepts_only_two_values():
    assert normalize_urgency("routine") == "routine"
    assert normalize_urgency("urgent") == "urgent"
    for bad in ("急诊", "普通", "", None, "URGENT"):
        with pytest.raises(AppError) as exc:
            normalize_urgency(bad)
        assert exc.value.code == GUARD_URGENCY_INVALID


def test_time_limit_is_hint_only():
    assert "24 小时" in time_limit_hint("routine")
    assert "6 小时" in time_limit_hint("urgent")
    assert "提示" in time_limit_hint("急诊")
