"""REST 契约：真实 httpx + fake_platform，逐字段断言路径/query/Bearer/幂等键。"""

from __future__ import annotations

import json
from urllib.parse import parse_qs

import pytest

from remote_consult_dispatch.common import idempotency_key
from remote_consult_dispatch.errors import PLATFORM_4XX, REQUEST_ID_INVALID
from remote_consult_dispatch.teleconsult_client import TeleconsultClient, build_queue_url
from remote_consult_dispatch.teleconsult_client.contract import (
    DISPATCH_PATH_TEMPLATE,
    QUEUE_PATH,
    RECEIPT_PATH_TEMPLATE,
)

RID = "RC-20261110-000001"


def _client(seen, **kwargs):
    return TeleconsultClient(
        event_hooks={"request": [lambda request: seen.append(request)]},
        sleep_fn=lambda _delay: None,
        **kwargs,
    )


def test_build_queue_url_field_by_field():
    url = build_queue_url("http://teleconsult.example/", "2026-11-10", page=3, page_size=20)
    assert url == (
        "http://teleconsult.example/api/v1/consult-requests"
        "?status=submitted&received_date=2026-11-10&page=3&page_size=20"
    )


def test_queue_get_path_query_and_bearer(fake_platform, sample_request):
    fake_platform.requests = [sample_request, {**sample_request, "request_id": "RC-20261110-000002"}]
    seen = []
    with _client(seen) as client:
        items = client.fetch_queue("2026-11-10", page=1, page_size=2)

    assert [item["request_id"] for item in items] == [RID, "RC-20261110-000002"]
    assert len(seen) == 1
    request = seen[0]
    assert request.method == "GET"
    assert request.url.path == QUEUE_PATH
    query = parse_qs(request.url.query.decode("utf-8"))
    assert query == {
        "status": ["submitted"],
        "received_date": ["2026-11-10"],
        "page": ["1"],
        "page_size": ["2"],
    }
    assert request.headers["Authorization"] == "Bearer TEST_TOKEN_ONLY"
    assert request.headers["Accept"] == "application/json"
    assert "Idempotency-Key" not in request.headers
    assert fake_platform.headers_seen[0]["Authorization"] == "Bearer TEST_TOKEN_ONLY"


def test_dispatch_post_path_bearer_and_idempotency_key(fake_platform):
    body = {"request_id": RID, "specialty": "心血管内科", "urgency": "urgent"}
    seen = []
    with _client(seen) as client:
        result = client.dispatch(RID, body)

    assert result["status"] == "dispatched"
    assert len(seen) == 1
    request = seen[0]
    assert request.method == "POST"
    assert request.url.path == DISPATCH_PATH_TEMPLATE.format(request_id=RID)
    assert request.headers["Authorization"] == "Bearer TEST_TOKEN_ONLY"
    assert request.headers["Content-Type"].startswith("application/json")
    assert request.headers["Idempotency-Key"] == idempotency_key(RID, body)
    assert json.loads(request.content) == body
    assert len(fake_platform.dispatches) == 1
    stored = fake_platform.dispatches[0]
    assert stored["request_id"] == RID
    assert stored["authorization"] == "Bearer TEST_TOKEN_ONLY"
    assert stored["idempotency_key"] == request.headers["Idempotency-Key"]


def test_receipt_get_path_and_bearer(fake_platform):
    receipt = {
        "receipt_no": "RCV-000001",
        "status": "returned",
        "returned_reason_code": "MISSING_CONSENT",
        "returned_reason_text": "缺知情同意书",
        "returned_at": "2026-11-10T09:00:00+08:00",
    }
    fake_platform.set_receipt(RID, receipt)
    seen = []
    with _client(seen) as client:
        result = client.fetch_receipt(RID)

    assert result == receipt
    assert len(seen) == 1
    request = seen[0]
    assert request.method == "GET"
    assert request.url.path == RECEIPT_PATH_TEMPLATE.format(request_id=RID)
    assert request.url.query == b""
    assert request.headers["Authorization"] == "Bearer TEST_TOKEN_ONLY"
    assert "Idempotency-Key" not in request.headers


def test_same_payload_resend_uses_same_key(fake_platform):
    body = {"request_id": RID, "specialty": "心血管内科", "urgency": "routine"}
    seen = []
    with _client(seen) as client:
        client.dispatch(RID, dict(body))
        client.dispatch(RID, json.loads(json.dumps(body)))

    keys = [request.headers["Idempotency-Key"] for request in seen]
    assert len(keys) == 2
    assert keys[0] == keys[1] == idempotency_key(RID, body)
    assert [item["idempotency_key"] for item in fake_platform.dispatches] == keys


def test_5xx_backoff_retries_then_succeeds(fake_platform):
    fake_platform.fail_next_dispatches(2)
    delays = []
    seen = []
    with TeleconsultClient(
        event_hooks={"request": [lambda request: seen.append(request)]},
        sleep_fn=delays.append,
        base_delay=0.01,
    ) as client:
        result = client.dispatch(RID, {"request_id": RID})
        assert client.last_retries == 2

    assert result["status"] == "dispatched"
    assert len(seen) == 3
    assert all(request.method == "POST" for request in seen)
    assert delays == [0.01, 0.02]
    assert len(fake_platform.dispatches) == 1


def test_4xx_is_not_retried(fake_platform):
    seen = []
    with _client(seen) as client:
        with pytest.raises(Exception) as excinfo:
            client._send("GET", "/api/v1/not-found")
    assert excinfo.value.code == PLATFORM_4XX
    assert len(seen) == 1


def test_invalid_request_id_is_rejected_before_network(fake_platform):
    seen = []
    with _client(seen) as client:
        with pytest.raises(Exception) as excinfo:
            client.dispatch("NOT-A-REQUEST-ID", {})
    assert excinfo.value.code == REQUEST_ID_INVALID
    assert seen == []
