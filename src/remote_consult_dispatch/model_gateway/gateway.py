"""OpenAI-compatible 单一模型网关。

业务层只认本模块：``POST {MODEL_BASE_URL}/chat/completions``、
Bearer 鉴权、强制 json_schema 响应；失败一律降级为确定性分析 + 规则归类，
每行标「未经模型归类」，且降级态标记随结果上抛，绝不自动提交。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import httpx

from ..analysis.deterministic import analyze
from ..common import sha256_text
from ..element_table.schema import ELEMENT_CODES, UNCLASSIFIED
from ..errors import GUARD_FORBIDDEN_TERM, MODEL_SCHEMA_INVALID, AppError
from ..rule_guard.forbidden import apply_forbidden, record_forbidden, scan_forbidden
from ..rule_guard.required_elements import (
    check_required,
    normalize_urgency,
    time_limit_hint,
)
from ..rules_data import normalize_specialty
from .metadata import build_metadata
from .prompts import build_prompt
from .retry import with_retry
from .schema import ValidationResult, validate_payload

COMPLETIONS_PATH = "/chat/completions"

RESPONSE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "elements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "element_code": {"type": "string", "enum": list(ELEMENT_CODES)},
                    "value": {"type": "string"},
                    "evidence_span": {"type": "string"},
                    "start_char": {"type": "integer", "minimum": 0},
                    "end_char": {"type": "integer", "minimum": 0},
                    "subject": {"type": "string", "enum": ["patient", "family", "unknown"]},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                },
                "required": [
                    "element_code",
                    "value",
                    "evidence_span",
                    "start_char",
                    "end_char",
                ],
                "additionalProperties": False,
            },
        },
        "specialty": {"type": "string"},
        "specialty_raw": {"type": "string"},
        "specialty_basis": {"type": "string"},
        "urgency": {"type": "string", "enum": ["routine", "urgent"]},
        "missing_docs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "doc_code": {"type": "string"},
                    "doc_label": {"type": "string"},
                    "reason": {"type": "string"},
                    "basis": {"type": "string"},
                },
                "required": ["doc_code", "doc_label", "reason"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["elements", "urgency"],
    "additionalProperties": False,
}


@dataclass
class ClassificationResult:
    elements: list[dict] = field(default_factory=list)
    specialty: str = ""
    specialty_raw: str = ""
    specialty_basis: str = ""
    urgency: str = ""
    missing_docs: list[dict] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    degraded: bool = False
    partial_failures: list[dict] = field(default_factory=list)


def _failure(code: str, message: str, details: dict | None = None) -> dict:
    return {"code": code, "message": message, "details": details or {}}


def _merge_docs(*groups: list[dict]) -> list[dict]:
    merged: list[dict] = []
    seen: set[str] = set()
    for group in groups:
        for doc in group or []:
            code = doc.get("doc_code", "")
            if code and code in seen:
                continue
            if code:
                seen.add(code)
            merged.append(doc)
    return merged


class ModelGateway:
    """单一模型网关；transport 只用于测试替身，业务层不感知厂商 SDK。"""

    def __init__(
        self,
        settings: Any,
        transport: httpx.BaseTransport | None = None,
        prompt_version: str = "v1",
        sleep_fn: Callable[[float], None] | None = None,
    ):
        self.settings = settings
        self.prompt_version = prompt_version
        self.sleep_fn = sleep_fn
        self._client = httpx.Client(
            base_url=settings.model_base_url,
            timeout=settings.model_timeout,
            transport=transport,
            headers={
                "Authorization": f"Bearer {settings.model_api_key}",
                "Content-Type": "application/json",
            },
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "ModelGateway":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def _build_body(self, text: str, hints: dict | None) -> dict:
        prompt = build_prompt(text, self.prompt_version, hints)
        return {
            "model": self.settings.model_name,
            "messages": [
                {
                    "role": "system",
                    "content": "你是远程会诊受理结构化抽取助手。只输出 JSON，不得输出诊断结论或治疗建议。",
                },
                {"role": "user", "content": prompt},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "consult_classification",
                    "strict": True,
                    "schema": RESPONSE_JSON_SCHEMA,
                },
            },
            "temperature": 0,
        }

    def classify(self, text: str, hints: dict | None = None) -> ClassificationResult:
        """把自由文本跑成建议行；任何模型失败都走确定性降级。"""
        started = time.perf_counter()
        hints = hints if isinstance(hints, dict) else {}
        request = hints.get("request") if isinstance(hints.get("request"), dict) else None
        request_id = hints.get("request_id", "") if isinstance(hints.get("request_id"), str) else ""
        body = self._build_body(text, hints)

        calls = {"count": 0}

        def call() -> httpx.Response:
            calls["count"] += 1
            return self._client.post(COMPLETIONS_PATH, json=body)

        failure: dict | None = None
        response: httpx.Response | None = None
        response_payload: Any = None
        validation: ValidationResult | None = None

        try:
            response = with_retry(call, sleep_fn=self.sleep_fn)
        except AppError as exc:
            failure = _failure(exc.code, exc.message, exc.details)

        if failure is None and response is not None:
            try:
                response_payload = response.json()
            except ValueError:
                failure = _failure(
                    MODEL_SCHEMA_INVALID,
                    "模型响应不是合法 JSON",
                    {"text_length": len(response.text)},
                )
            else:
                content: Any = None
                if isinstance(response_payload, dict):
                    choices = response_payload.get("choices")
                    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
                        message = choices[0].get("message")
                        if isinstance(message, dict):
                            content = message.get("content")
                if isinstance(content, str):
                    try:
                        content = json.loads(content)
                    except ValueError:
                        failure = _failure(MODEL_SCHEMA_INVALID, "message.content 不是合法 JSON")
                        content = None
                if failure is None:
                    if not isinstance(content, dict):
                        failure = _failure(MODEL_SCHEMA_INVALID, "模型未返回 JSON 对象")
                    else:
                        try:
                            validation = validate_payload(content, text)
                        except AppError as exc:
                            failure = _failure(exc.code, exc.message, exc.details)

        partial_failures: list[dict] = []
        if failure is not None:
            return self._degraded(
                text,
                hints,
                request,
                body,
                response,
                response_payload,
                failure,
                calls["count"],
                started,
            )

        assert validation is not None
        for error in validation.errors:
            partial_failures.append(
                _failure(error["code"], error["message"], error["details"] | {"row_index": error.get("row_index")})
            )

        elements = validation.elements
        apply_forbidden(elements, text)
        rejected_terms: set[str] = set()
        for row in elements:
            if row.get("status") == "rejected":
                meta = row.get("_meta")
                if isinstance(meta, dict):
                    rejected_terms.update(meta.get("forbidden_terms", []))
        relevant_hits = [hit for hit in scan_forbidden(text) if hit["term"] in rejected_terms]
        if request_id and relevant_hits:
            record_forbidden(request_id, relevant_hits)
        for hit in relevant_hits:
            partial_failures.append(
                _failure(GUARD_FORBIDDEN_TERM, f"命中禁写词「{hit['term']}」", hit)
            )

        missing_docs = _merge_docs(
            validation.missing_docs,
            check_required(request, elements=elements) if request is not None else [],
        )

        specialty = validation.specialty
        if not specialty:
            specialty, basis = normalize_specialty(hints.get("specialty_requested"))
            specialty_basis = validation.specialty_basis or basis
        else:
            specialty_basis = validation.specialty_basis

        metadata = build_metadata(
            model_name=self.settings.model_name,
            prompt_version=self.prompt_version,
            request_payload=body,
            response_payload=response_payload,
            response_hash=sha256_text(response.text) if response is not None and response_payload is None else "",
            elapsed_ms=(time.perf_counter() - started) * 1000,
            token_usage=response_payload.get("usage", {}) if isinstance(response_payload, dict) else {},
            retries=max(0, calls["count"] - 1),
            degraded=False,
            endpoint=f"{self.settings.model_base_url}{COMPLETIONS_PATH}",
        )
        if hints.get("urgency_requested") is not None:
            metadata["urgency_hint"] = time_limit_hint(hints.get("urgency_requested"))

        return ClassificationResult(
            elements=elements,
            specialty=specialty,
            specialty_raw=validation.specialty_raw or _text(hints.get("specialty_requested")),
            specialty_basis=specialty_basis,
            urgency=validation.urgency,
            missing_docs=missing_docs,
            metadata=metadata,
            degraded=False,
            partial_failures=partial_failures,
        )

    def _degraded(
        self,
        text: str,
        hints: dict,
        request: dict | None,
        body: dict,
        response: httpx.Response | None,
        response_payload: Any,
        failure: dict,
        calls: int,
        started: float,
    ) -> ClassificationResult:
        """模型不可达 / 非 JSON / 结构整体失败：退回确定性分析 + 规则归类。"""
        rows = analyze(text)["rows"]
        for row in rows:
            meta = row.get("_meta")
            if not isinstance(meta, dict):
                meta = {}
                row["_meta"] = meta
            meta["classification"] = UNCLASSIFIED
            meta["source"] = "deterministic_fallback"

        specialty, basis = normalize_specialty(hints.get("specialty_requested"))
        urgency = ""
        try:
            urgency = normalize_urgency(hints.get("urgency_requested"))
        except AppError:
            pass

        metadata = build_metadata(
            model_name=self.settings.model_name,
            prompt_version=self.prompt_version,
            request_payload=body,
            response_payload=response_payload,
            response_hash=sha256_text(response.text) if response is not None and response_payload is None else "",
            elapsed_ms=(time.perf_counter() - started) * 1000,
            token_usage=response_payload.get("usage", {}) if isinstance(response_payload, dict) else {},
            retries=max(0, calls - 1),
            degraded=True,
            endpoint=f"{self.settings.model_base_url}{COMPLETIONS_PATH}",
        )
        metadata["failure_code"] = failure["code"]
        if hints.get("urgency_requested") is not None:
            metadata["urgency_hint"] = time_limit_hint(hints.get("urgency_requested"))

        return ClassificationResult(
            elements=rows,
            specialty=specialty,
            specialty_raw=_text(hints.get("specialty_requested")),
            specialty_basis=basis,
            urgency=urgency,
            missing_docs=check_required(request, elements=rows) if request is not None else [],
            metadata=metadata,
            degraded=True,
            partial_failures=[failure],
        )


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


__all__ = [
    "COMPLETIONS_PATH",
    "RESPONSE_JSON_SCHEMA",
    "ClassificationResult",
    "ModelGateway",
]
