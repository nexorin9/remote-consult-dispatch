"""模型网关契约：OpenAI-compatible 请求 + 七类 MockTransport 场景。"""

from __future__ import annotations

import json

import httpx
import pytest

from remote_consult_dispatch.config import Settings
from remote_consult_dispatch.errors import (
    ELEMENT_CODE_INVALID,
    GUARD_FORBIDDEN_TERM,
    GUARD_URGENCY_INVALID,
    MODEL_4XX,
    MODEL_SCHEMA_INVALID,
    MODEL_TIMEOUT,
    MODEL_UNAVAILABLE,
    OFFSET_MISMATCH,
)
from remote_consult_dispatch.model_gateway import ModelGateway

TEXT = "患者胸闷气促3天"


def _settings() -> Settings:
    return Settings(
        teleconsult_base_url="http://teleconsult.example",
        teleconsult_api_token="tp-token",
        model_base_url="http://model.example/v1",
        model_api_key="model-key",
        model_name="test-model",
        model_timeout=2.0,
    )


def _ok(payload: dict) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
        },
    )


def _payload(*, elements=None, urgency="urgent") -> dict:
    return {
        "elements": elements
        if elements is not None
        else [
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
        "specialty": "心血管内科",
        "specialty_raw": "心内",
        "specialty_basis": "基层请求心内科会诊",
        "urgency": urgency,
        "missing_docs": [],
    }


def _run(handler, text: str = TEXT, hints: dict | None = None) -> object:
    with ModelGateway(
        _settings(), transport=httpx.MockTransport(handler), sleep_fn=lambda _delay: None
    ) as gateway:
        return gateway.classify(text, hints)


def test_openai_compatible_request_shape():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok(_payload())

    _run(handler)
    assert len(seen) == 1
    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == "http://model.example/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer model-key"
    body = json.loads(request.content)
    assert body["model"] == "test-model"
    assert isinstance(body["messages"], list) and body["messages"]
    assert body["response_format"]["type"] == "json_schema"
    schema = body["response_format"]["json_schema"]["schema"]
    codes = schema["properties"]["elements"]["items"]["properties"]["element_code"]["enum"]
    assert len(codes) == 8
    assert "chief_complaint" in codes and "diagnosis" not in codes


def test_normal_classification_returns_all_fields():
    result = _run(lambda request: _ok(_payload()))
    assert result.degraded is False
    assert len(result.elements) == 1
    assert result.elements[0]["element_code"] == "chief_complaint"
    assert result.elements[0]["status"] == "unconfirmed"
    assert result.specialty == "心血管内科"
    assert result.specialty_raw == "心内"
    assert result.urgency == "urgent"
    assert result.missing_docs == []
    assert result.partial_failures == []


def test_4xx_does_not_retry():
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(401, json={"error": "bad key"})

    result = _run(handler)
    assert len(calls) == 1
    assert result.degraded is True
    assert result.partial_failures[0]["code"] == MODEL_4XX
    assert result.partial_failures[0]["details"]["retries"] == 0
    assert result.metadata["retries"] == 0


def test_429_retries_three_times():
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(429, text="slow down")

    result = _run(handler)
    assert len(calls) == 4
    assert result.partial_failures[0]["code"] == MODEL_UNAVAILABLE
    assert result.partial_failures[0]["details"]["retries"] == 3
    assert result.metadata["retries"] == 3


def test_5xx_retries_three_times():
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(500, text="boom")

    result = _run(handler)
    assert len(calls) == 4
    assert result.partial_failures[0]["code"] == MODEL_UNAVAILABLE
    assert result.metadata["retries"] == 3


def test_timeout_retries_three_times():
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        raise httpx.ReadTimeout("timed out", request=request)

    result = _run(handler)
    assert len(calls) == 4
    assert result.partial_failures[0]["code"] == MODEL_TIMEOUT
    assert result.metadata["retries"] == 3


def test_non_json_response_is_schema_invalid():
    result = _run(lambda request: httpx.Response(200, text="<html>not json</html>"))
    assert result.degraded is True
    assert result.partial_failures[0]["code"] == MODEL_SCHEMA_INVALID


def test_element_code_out_of_range_is_partial_failure():
    bad = {
        "element_code": "diagnosis",
        "value": "胸闷",
        "evidence_span": "胸闷",
        "start_char": 2,
        "end_char": 4,
        "subject": "patient",
        "confidence": 0.9,
    }
    good = {
        "element_code": "chief_complaint",
        "value": "气促",
        "evidence_span": "气促",
        "start_char": 4,
        "end_char": 6,
        "subject": "patient",
        "confidence": 0.9,
    }
    result = _run(lambda request: _ok(_payload(elements=[bad, good])))
    assert result.degraded is False
    assert len(result.elements) == 1
    assert result.elements[0]["value"] == "气促"
    assert result.partial_failures[0]["code"] == ELEMENT_CODE_INVALID
    assert result.partial_failures[0]["details"]["row_index"] == 0


def test_urgency_out_of_range_has_independent_code():
    result = _run(lambda request: _ok(_payload(urgency="急诊")))
    assert result.degraded is False
    assert result.urgency == ""
    assert result.partial_failures[0]["code"] == GUARD_URGENCY_INVALID


def test_offset_out_of_range_has_independent_code():
    row = {
        "element_code": "chief_complaint",
        "value": "胸闷",
        "evidence_span": "胸闷",
        "start_char": 999,
        "end_char": 1001,
        "subject": "patient",
        "confidence": 0.9,
    }
    result = _run(lambda request: _ok(_payload(elements=[row])))
    assert result.partial_failures[0]["code"] == OFFSET_MISMATCH


def test_span_mismatch_has_independent_code():
    row = {
        "element_code": "chief_complaint",
        "value": "气促",
        "evidence_span": "气促",
        "start_char": 2,
        "end_char": 4,
        "subject": "patient",
        "confidence": 0.9,
    }
    result = _run(lambda request: _ok(_payload(elements=[row])))
    assert result.partial_failures[0]["code"] == MODEL_SCHEMA_INVALID
    assert "evidence_span" in result.partial_failures[0]["message"]


def test_forbidden_term_in_model_output_is_rejected():
    text = "患者胸闷建议手术"
    row = {
        "element_code": "chief_complaint",
        "value": "建议手术",
        "evidence_span": "建议手术",
        "start_char": 4,
        "end_char": 8,
        "subject": "patient",
        "confidence": 0.9,
    }
    result = _run(lambda request: _ok(_payload(elements=[row])), text=text)
    assert result.elements[0]["status"] == "rejected"
    assert result.elements[0]["_meta"]["guard_reason"] == GUARD_FORBIDDEN_TERM
    assert any(item["code"] == GUARD_FORBIDDEN_TERM for item in result.partial_failures)


def test_schema_rejects_non_object_payload():
    with pytest.raises(Exception):
        from remote_consult_dispatch.model_gateway.schema import validate_payload

        validate_payload([], TEXT)
