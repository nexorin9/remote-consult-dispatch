"""模型协议替身：按提示里的原文返回结构化 JSON，仅用于测试。"""

from __future__ import annotations

import json
from typing import Any

import httpx

from remote_consult_dispatch.rules_data import extract_candidates, normalize_specialty


def build_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        prompt = ""
        for message in payload.get("messages", []):
            if message.get("role") == "user":
                prompt = str(message.get("content") or "")
                break
        text = prompt.split("【病情简介原文】", 1)[-1].strip() if "【病情简介原文】" in prompt else ""
        hints: dict[str, Any] = {}
        if "【附加提示】" in prompt:
            raw = prompt.split("【附加提示】", 1)[1].split("\n\n", 1)[0].strip()
            try:
                hints = json.loads(raw)
            except ValueError:
                hints = {}
        rows = []
        for candidate in extract_candidates(text, max_per_code=1)[:8]:
            rows.append(
                {
                    "element_code": candidate["element_code"],
                    "value": candidate["value"],
                    "evidence_span": candidate["evidence_span"],
                    "start_char": candidate["start_char"],
                    "end_char": candidate["end_char"],
                    "subject": candidate["subject"],
                    "confidence": 0.88,
                }
            )
        specialty, basis = normalize_specialty(hints.get("specialty_requested"))
        content = {
            "elements": rows,
            "specialty": "" if specialty == "待确认" else specialty,
            "specialty_raw": hints.get("specialty_requested", ""),
            "specialty_basis": basis,
            "urgency": hints.get("urgency_requested", "routine"),
            "missing_docs": [],
        }
        return httpx.Response(
            200,
            json={
                "id": "test-stub",
                "model": payload.get("model", "test-model"),
                "choices": [{"message": {"role": "assistant", "content": json.dumps(content, ensure_ascii=False)}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            },
        )

    return httpx.MockTransport(handler)


__all__ = ["build_transport"]
