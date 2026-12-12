"""审计元数据：哈希可复算、无原文、含重试与降级标记。"""

from __future__ import annotations

import json

import httpx

from remote_consult_dispatch.common import canonical_json, sha256_text
from remote_consult_dispatch.config import Settings
from remote_consult_dispatch.model_gateway import ModelGateway, build_metadata

TEXT = "患者李某某胸闷气促3天，属高度机密原文"


def _settings() -> Settings:
    return Settings(
        teleconsult_base_url="http://teleconsult.example",
        teleconsult_api_token="tp-token",
        model_base_url="http://model.example/v1",
        model_api_key="model-key",
        model_name="test-model",
        model_timeout=2.0,
    )


def test_build_metadata_hashes_use_canonical_json():
    request_payload = {"b": 2, "a": 1}
    response_payload = {"choices": [{"message": {"content": "{}"}}]}
    meta = build_metadata(
        model_name="test-model",
        prompt_version="v1",
        request_payload=request_payload,
        response_payload=response_payload,
        elapsed_ms=12.3456,
        token_usage={"total_tokens": 3},
        retries=2,
        degraded=False,
        endpoint="http://model.example/v1/chat/completions",
    )
    assert meta["request_hash"] == sha256_text(canonical_json(request_payload))
    assert meta["response_hash"] == sha256_text(canonical_json(response_payload))
    assert meta["model"] == "test-model"
    assert meta["prompt_version"] == "v1"
    assert meta["retries"] == 2
    assert meta["degraded"] is False
    assert meta["token_usage"] == {"total_tokens": 3}
    assert meta["elapsed_ms"] == 12.346


def test_build_metadata_explicit_hash_wins():
    meta = build_metadata(
        request_payload={"a": 1},
        request_hash="explicit-hash",
        response_hash="explicit-response",
    )
    assert meta["request_hash"] == "explicit-hash"
    assert meta["response_hash"] == "explicit-response"


def test_metadata_never_contains_raw_text():
    meta = build_metadata(
        request_payload={"text": TEXT},
        response_payload={"text": TEXT},
        endpoint="http://model.example/v1/chat/completions",
    )
    assert "text" not in meta
    assert TEXT not in canonical_json(meta)


def test_gateway_metadata_has_no_source_text_and_full_fields():
    payload = {
        "elements": [
            {
                "element_code": "chief_complaint",
                "value": "胸闷",
                "evidence_span": "胸闷",
                "start_char": 7,
                "end_char": 9,
                "subject": "patient",
                "confidence": 0.9,
            }
        ],
        "urgency": "urgent",
    }
    index = TEXT.index("胸闷")
    payload["elements"][0]["start_char"] = index
    payload["elements"][0]["end_char"] = index + 2

    response = httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 5, "total_tokens": 7},
        },
    )
    with ModelGateway(
        _settings(), transport=httpx.MockTransport(lambda request: response), sleep_fn=lambda _d: None
    ) as gateway:
        result = gateway.classify(TEXT)

    meta = result.metadata
    for key in (
        "model",
        "prompt_version",
        "request_hash",
        "response_hash",
        "elapsed_ms",
        "token_usage",
        "retries",
        "degraded",
        "endpoint",
        "timestamp",
    ):
        assert key in meta
    assert meta["token_usage"]["total_tokens"] == 7
    assert meta["endpoint"] == "http://model.example/v1/chat/completions"
    assert meta["degraded"] is False
    assert TEXT not in canonical_json(meta)
    assert result.elements[0]["evidence_span"] not in canonical_json(meta)


def test_degraded_metadata_still_has_no_raw_text():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    with ModelGateway(
        _settings(), transport=httpx.MockTransport(handler), sleep_fn=lambda _d: None
    ) as gateway:
        result = gateway.classify(TEXT)

    assert result.degraded is True
    assert result.metadata["degraded"] is True
    assert TEXT not in canonical_json(result.metadata)
