"""不可达降级：确定性分析 + 规则归类、逐行标「未经模型归类」、绝不自动提交。"""

from __future__ import annotations

import json

import httpx

from remote_consult_dispatch.config import Settings
from remote_consult_dispatch.element_table.schema import UNCLASSIFIED
from remote_consult_dispatch.errors import MODEL_SCHEMA_INVALID, MODEL_UNAVAILABLE
from remote_consult_dispatch.model_gateway import ModelGateway
from remote_consult_dispatch.rule_guard.forbidden import record_forbidden

TEXT = "患者男，68岁，因胸闷气促3天由基层转入。该患者近3天活动后胸闷加重。"


def _settings() -> Settings:
    return Settings(
        teleconsult_base_url="http://teleconsult.example",
        teleconsult_api_token="tp-token",
        model_base_url="http://model.example/v1",
        model_api_key="model-key",
        model_name="test-model",
        model_timeout=2.0,
    )


def _run(handler, hints=None) -> object:
    with ModelGateway(
        _settings(), transport=httpx.MockTransport(handler), sleep_fn=lambda _delay: None
    ) as gateway:
        return gateway.classify(TEXT, hints)


def _down(request: httpx.Request) -> httpx.Response:
    return httpx.Response(503, text="service unavailable")


def test_unreachable_degrades_with_unclassified_rows():
    result = _run(_down)
    assert result.degraded is True
    assert len(result.elements) > 0
    for row in result.elements:
        assert row["_meta"]["classification"] == UNCLASSIFIED
        assert row["status"] == "unconfirmed"


def test_degraded_keeps_deterministic_offsets():
    result = _run(_down)
    for row in result.elements:
        assert TEXT[row["start_char"] : row["end_char"]] == row["evidence_span"]


def test_degraded_metadata_carries_failure_and_retries():
    result = _run(_down)
    assert result.metadata["degraded"] is True
    assert result.metadata["failure_code"] == MODEL_UNAVAILABLE
    assert result.metadata["retries"] == 3
    assert result.partial_failures[0]["code"] == MODEL_UNAVAILABLE


def test_degraded_uses_hints_for_specialty_and_urgency():
    result = _run(
        _down,
        hints={"specialty_requested": "心内", "urgency_requested": "routine"},
    )
    assert result.specialty == "心血管内科"
    assert result.specialty_raw == "心内"
    assert result.urgency == "routine"


def test_degraded_merges_missing_docs_from_request():
    request = {
        "summary_text": TEXT,
        "received_at": "2026-11-10T08:00:00+08:00",
        "requester_name": "医师01",
        "requester_dept": "内科",
        "consent_signed": False,
        "attachments": [],
    }
    result = _run(_down, hints={"request": request, "request_id": "RC-20261110-000001"})
    codes = {doc["doc_code"] for doc in result.missing_docs}
    assert "informed_consent" in codes
    assert "attachment_病历摘要" in codes


def test_non_json_response_also_degrades():
    result = _run(lambda request: httpx.Response(200, text="not-json"))
    assert result.degraded is True
    assert result.partial_failures[0]["code"] == MODEL_SCHEMA_INVALID
    assert all(row["_meta"]["classification"] == UNCLASSIFIED for row in result.elements)


def test_gateway_never_exposes_submit_method():
    with ModelGateway(
        _settings(), transport=httpx.MockTransport(_down), sleep_fn=lambda _d: None
    ) as gateway:
        assert not hasattr(gateway, "submit")
        assert not hasattr(gateway, "dispatch")


def test_forbidden_hits_recorded_by_request_id():
    text = "患者胸闷建议手术"
    payload = {
        "elements": [
            {
                "element_code": "chief_complaint",
                "value": "建议手术",
                "evidence_span": "建议手术",
                "start_char": 4,
                "end_char": 8,
                "subject": "patient",
                "confidence": 0.9,
            }
        ],
        "urgency": "routine",
    }
    response = httpx.Response(
        200,
        json={"choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}]},
    )
    with ModelGateway(
        _settings(), transport=httpx.MockTransport(lambda request: response), sleep_fn=lambda _d: None
    ) as gateway:
        result = gateway.classify(text, hints={"request_id": "RC-20261110-000099"})
    assert result.degraded is False
    recorded = record_forbidden("RC-20261110-000099")
    assert recorded and recorded[0]["term"] == "建议手术"
