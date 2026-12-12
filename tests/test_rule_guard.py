"""守门层集成：ICD-10 / 禁写词 / 法定要素三关协同。"""

from __future__ import annotations

import json

import httpx

from remote_consult_dispatch.config import Settings
from remote_consult_dispatch.errors import (
    GUARD_FORBIDDEN_TERM,
    GUARD_ICD10_STRUCTURE,
    GUARD_URGENCY_INVALID,
)
from remote_consult_dispatch.model_gateway import ModelGateway
from remote_consult_dispatch.rule_guard import (
    apply_forbidden,
    check_required,
    normalize_urgency,
    scan_forbidden,
    validate_icd10,
)


def test_public_guard_api_is_importable():
    for func in (
        validate_icd10,
        scan_forbidden,
        apply_forbidden,
        check_required,
        normalize_urgency,
    ):
        assert callable(func)


def test_three_guards_in_one_flow():
    icd = validate_icd10("I10000")
    assert icd["valid"] is True

    hits = scan_forbidden("建议手术治疗")
    assert hits
    assert hits[0]["code"] == GUARD_FORBIDDEN_TERM

    rows = [
        {
            "element_code": "chief_complaint",
            "value": "建议手术",
            "evidence_span": "建议手术",
            "start_char": 0,
            "end_char": 4,
            "subject": "patient",
            "coref_chain": "",
            "confidence": 0.9,
            "status": "unconfirmed",
        }
    ]
    apply_forbidden(rows, "建议手术治疗")
    assert rows[0]["status"] == "rejected"
    assert rows[0]["_meta"]["guard_reason"] == GUARD_FORBIDDEN_TERM

    docs = check_required({"summary_text": "", "consent_signed": False, "attachments": []})
    assert docs and all({"doc_code", "doc_label", "reason", "basis"} <= set(doc) for doc in docs)


def test_icd_error_code_is_position_aware():
    result = validate_icd10("i10000")
    assert result["errors"][0]["code"] == GUARD_ICD10_STRUCTURE
    assert result["errors"][0]["position"] == "第1位"


def test_urgency_guard_rejects_non_enum():
    try:
        normalize_urgency("急诊")
    except Exception as exc:
        assert exc.code == GUARD_URGENCY_INVALID
    else:
        raise AssertionError("越界类别未报错")


def test_gateway_merges_required_docs_into_model_output():
    settings = Settings(
        teleconsult_base_url="http://teleconsult.example",
        teleconsult_api_token="tp-token",
        model_base_url="http://model.example/v1",
        model_api_key="model-key",
        model_name="test-model",
        model_timeout=2.0,
    )
    text = "患者胸闷气促3天"
    payload = {
        "elements": [
            {
                "element_code": "chief_complaint",
                "value": "胸闷",
                "evidence_span": "胸闷",
                "start_char": 2,
                "end_char": 4,
                "subject": "patient",
                "confidence": 0.9,
            }
        ],
        "urgency": "urgent",
        "missing_docs": [],
    }
    response = httpx.Response(
        200,
        json={"choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}]},
    )
    request = {
        "summary_text": text,
        "received_at": "2026-11-10T08:00:00+08:00",
        "requester_name": "医师01",
        "requester_dept": "内科",
        "consent_signed": False,
        "attachments": [],
    }
    with ModelGateway(
        settings, transport=httpx.MockTransport(lambda r: response), sleep_fn=lambda _d: None
    ) as gateway:
        result = gateway.classify(text, hints={"request": request})

    assert result.degraded is False
    codes = {doc["doc_code"] for doc in result.missing_docs}
    assert "informed_consent" in codes
    assert "attachment_病历摘要" in codes
