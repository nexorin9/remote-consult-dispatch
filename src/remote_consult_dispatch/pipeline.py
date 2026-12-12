"""主干编排：入站申请 → 要素表 → 人工确认 → 写回 → 回执回流。

本文件只做编排，不重新实现任何核心算法：
依赖分析链、中文分析、同指链、要素表、模型网关、守门层、状态机、
对接层、本机存储与审计链，均调用各自模块的公开接口。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .analysis.deterministic import analyze as deterministic_analyze
from .analysis_chain.templates import get_template
from .audit.chain import AuditChain
from .common import utc_now_iso, valid_request_id
from .element_table.schema import UNCLASSIFIED, validate_row
from .element_table.writer import write_table
from .errors import OFFSET_MISMATCH, REQUEST_ID_INVALID, STATE_CONFIRM_REQUIRED, AppError
from .model_gateway.gateway import ModelGateway
from .rule_guard.forbidden import apply_forbidden, record_forbidden, scan_forbidden
from .rule_guard.required_elements import check_required, normalize_urgency
from .rules_data import normalize_specialty
from .teleconsult_client.dispatch import build_body, send
from .dispatch_state.machine import StateMachine


@dataclass
class AnalysisOutcome:
    request_id: str
    rows: list[dict[str, Any]] = field(default_factory=list)
    conclusion: dict[str, Any] = field(default_factory=dict)
    missing_docs: list[dict[str, Any]] = field(default_factory=list)
    degraded: bool = False
    backend: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    table_text: str = ""
    error: dict[str, Any] = field(default_factory=dict)
    template_version: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "rows": len(self.rows),
            "specialty": self.conclusion.get("specialty", ""),
            "urgency": self.conclusion.get("urgency", ""),
            "missing_docs": len(self.missing_docs),
            "degraded": self.degraded,
            "backend": self.backend,
            "error": self.error,
            "template_version": self.template_version,
        }


def _hints(request: dict[str, Any]) -> dict[str, Any]:
    return {
        "request_id": request.get("request_id", ""),
        "specialty_requested": request.get("specialty_requested", ""),
        "urgency_requested": request.get("urgency_requested", ""),
        "source_org": request.get("source_org", ""),
    }


def _merge_deterministic(model_rows: list[dict], deterministic_rows: list[dict]) -> list[dict]:
    """模型行优先；未覆盖的确定性线索保留并标「未经模型归类」。

    同一偏移上类目或归属不同则保留两套并标 conflict，交人工裁决，不自动择一。
    """
    merged = [dict(row) for row in model_rows]
    model_keys = {(row.get("start_char"), row.get("end_char")) for row in merged}
    for row in deterministic_rows:
        key = (row.get("start_char"), row.get("end_char"))
        candidate = dict(row)
        meta = dict(candidate.get("_meta") or {})
        meta.setdefault("classification", UNCLASSIFIED)
        if key in model_keys:
            meta["conflict"] = True
            continue
        candidate["_meta"] = meta
        merged.append(candidate)
        model_keys.add(key)
    return merged


def _verify_rows(rows: list[dict], text: str) -> None:
    for row in rows:
        validate_row(row)
        start, end = row["start_char"], row["end_char"]
        if text[start:end] != row["evidence_span"]:
            raise AppError(
                OFFSET_MISMATCH,
                f"要素「{row['element_code']}」的偏移无法回切原文",
                {"start_char": start, "end_char": end, "evidence_span": row["evidence_span"]},
            )


def _advance_to_analyzing(dao, request_id: str) -> None:
    if dao is None:
        return
    record = dao.get_request(request_id)
    if record is None:
        return
    machine = StateMachine(dao=dao)
    current = record.get("state", "submitted")
    if current == "pending_confirm":
        return  # 重新分析不改回 analyzing，避免已确认行丢失
    if current == "analyzing":
        return
    if current not in {"submitted", "offline_queue", "analysis_failed"}:
        return
    if current == "offline_queue":
        machine.transition(request_id, "submitted")
    machine.transition(request_id, "analyzing")


def analyze_request(
    request: dict[str, Any],
    dao: Any = None,
    settings: Any = None,
    use_model: bool = False,
    transport: Any = None,
    prompt_version: str = "v1",
    actor: str = "system",
    sleep_fn: Any = None,
) -> AnalysisOutcome:
    """分析一份申请单；模型不可用时确定性产出并保留降级标记。"""
    request_id = request.get("request_id", "")
    if not valid_request_id(request_id):
        raise AppError(REQUEST_ID_INVALID, "request_id 缺失或格式不符，拒收", {"request_id": request_id})

    text = request.get("summary_text") or ""
    template = get_template(request.get("source_org"))
    outcome = AnalysisOutcome(
        request_id=request_id,
        template_version=template.version,
        backend="jieba",
    )

    if dao is not None and dao.get_request(request_id) is None:
        dao.upsert_request(request)
    _advance_to_analyzing(dao, request_id)

    payload = request.get("payload") if isinstance(request.get("payload"), dict) else {}
    parse_error = request.get("parse_error") or payload.get("parse_error")
    if parse_error:
        message = f"申请单解析失败：{parse_error}"
        if dao is not None:
            dao.set_request_state(request_id, "analysis_failed", analysis_error=message)
            AuditChain(dao).append(
                request_id, actor, "analysis_failed",
                metadata={"error": "REQUEST_SCHEMA_BROKEN"},
            )
            dao.conn.commit()
        outcome.error = {"code": "REQUEST_SCHEMA_BROKEN", "message": message}
        return outcome

    base = deterministic_analyze(text)
    outcome.backend = base.get("backend", "jieba")
    base_rows = base.get("rows", [])

    result = None
    if use_model and settings is not None:
        gateway = ModelGateway(
            settings,
            transport=transport,
            prompt_version=prompt_version,
            sleep_fn=sleep_fn,
        )
        try:
            result = gateway.classify(text, _hints(request))
        finally:
            gateway.close()

    if result is not None:
        outcome.rows = _merge_deterministic(result.elements, base_rows)
        outcome.degraded = bool(result.degraded)
        outcome.metadata = dict(result.metadata or {})
        conclusion = {
            "specialty": result.specialty or normalize_specialty(request.get("specialty_requested"))[0],
            "specialty_raw": result.specialty_raw or request.get("specialty_requested", ""),
            "specialty_basis": result.specialty_basis,
            "urgency": result.urgency or normalize_urgency(request.get("urgency_requested")),
            "submitter": request.get("requester_name", ""),
            "operator": actor,
        }
        outcome.missing_docs = list(result.missing_docs or [])
    else:
        specialty, basis = normalize_specialty(request.get("specialty_requested"))
        outcome.rows = [dict(row) for row in base_rows]
        for row in outcome.rows:
            meta = dict(row.get("_meta") or {})
            meta["classification"] = UNCLASSIFIED
            meta["source"] = "deterministic_without_model"
            row["_meta"] = meta
        outcome.degraded = True
        outcome.metadata = {
            "degraded": True,
            "failure_code": "MODEL_UNAVAILABLE",
            "source": "deterministic_without_model",
            "model_name": getattr(settings, "model_name", ""),
            "prompt_version": prompt_version,
            "elapsed_ms": 0.0,
            "retries": 0,
        }
        conclusion = {
            "specialty": specialty,
            "specialty_raw": request.get("specialty_requested", ""),
            "specialty_basis": basis,
            "urgency": normalize_urgency(request.get("urgency_requested")),
            "submitter": request.get("requester_name", ""),
            "operator": actor,
        }

    outcome.rows = apply_forbidden(outcome.rows, text)
    forbidden_hits = scan_forbidden(text)
    if forbidden_hits:
        record_forbidden(request_id, forbidden_hits)
    outcome.missing_docs = _merge_missing_docs(
        outcome.missing_docs,
        check_required(request, elements=outcome.rows),
    )
    conclusion["missing_docs"] = outcome.missing_docs
    outcome.conclusion = conclusion

    _verify_rows(outcome.rows, text)
    outcome.table_text = write_table(outcome.rows, request_id, "1.0")

    if dao is not None:
        with dao.transaction():
            dao.replace_elements(request_id, outcome.rows)
            record = dao.get_request(request_id)
            if record and record.get("state") == "analyzing":
                StateMachine(dao=dao).transition(request_id, "pending_confirm", actor=actor)
            dao.set_request_state(request_id, "pending_confirm", degraded=outcome.degraded)
            dao.save_template_version(request_id, template.version)
            dao.save_conclusion(request_id, conclusion)
            if outcome.metadata:
                dao.save_model_call(request_id, outcome.metadata)
            AuditChain(dao).append(
                request_id,
                actor,
                "analysis_completed",
                element_summary=outcome.rows,
                metadata={
                    "backend": outcome.backend,
                    "degraded": outcome.degraded,
                    "template_version": template.version,
                    "rows": len(outcome.rows),
                },
            )
        dao.conn.commit()
    return outcome


def _merge_missing_docs(primary: list[dict], extra: list[dict]) -> list[dict]:
    merged: list[dict] = []
    seen: set[str] = set()
    for doc in list(primary or []) + list(extra or []):
        code = doc.get("doc_code", "")
        if code in seen:
            continue
        seen.add(code)
        merged.append(doc)
    return merged


def confirm_all(request_id: str, dao: Any, operator: str = "operator") -> int:
    """CLI / 批处理中的显式人工确认动作；只确认未驳回行。"""
    if dao is None:
        return 0
    rows = dao.list_elements(request_id, include_meta=True)
    changed = 0
    for index, row in enumerate(rows):
        if row.get("status") != "unconfirmed":
            continue
        meta = dict(row.get("_meta") or {})
        meta["confirmed_by"] = operator
        meta["confirmed_at"] = utc_now_iso()
        changed += dao.update_element(
            request_id,
            index,
            {"status": "confirmed", "_meta": meta},
        )
    if changed:
        AuditChain(dao).append(
            request_id,
            operator,
            "elements_confirmed",
            element_summary=[row for row in rows if row.get("status") == "confirmed"],
            metadata={"confirmed": changed},
        )
        dao.conn.commit()
    return changed


def dispatch_one(
    request_id: str,
    dao: Any,
    client: Any,
    operator: str = "operator",
) -> dict[str, Any]:
    """用已确认草稿生成 body 并写回；未确认或降级态一律拒绝。"""
    if dao is None:
        raise AppError(STATE_CONFIRM_REQUIRED, "缺少本机存储，无法派单")
    request = dao.get_request(request_id)
    if request is None:
        raise AppError(REQUEST_ID_INVALID, "本机未找到该申请单", {"request_id": request_id})
    rows = dao.list_elements(request_id)
    if not rows or any(row.get("status") == "unconfirmed" for row in rows):
        raise AppError(STATE_CONFIRM_REQUIRED, "存在未确认要素，拒绝派单", {"request_id": request_id})
    conclusion = dao.get_conclusion(request_id)
    body = build_body(request, rows, conclusion, operator)
    receipt = send(client, dao, request, body, operator=operator)
    # 状态机与审计的内部事务已提交；此处把回执与幂等登记一并落盘，
    # 避免桌面进程退出后出现「平台已受理、本机查不到回执」的断点。
    dao.conn.commit()
    return {"body": body, "receipt": receipt, "idempotency_key": body.get("idempotency_key", "")}


def export_run_artifacts(
    dao: Any,
    out_dir: str | Path,
    request_ids: list[str],
) -> dict[str, str]:
    """导出固定 9 列 CSV 与回执 JSON，供受理岗核对与交接。"""
    from .element_table.csv_export import export_csv

    output = Path(out_dir)
    output.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    for request_id in request_ids:
        rows.extend(dao.list_elements(request_id))
    csv_path = export_csv(rows, output / "elements.csv")
    import json

    receipts = {}
    for request_id in request_ids:
        receipt = dao.get_receipt(request_id)
        if receipt is not None:
            receipts[request_id] = receipt
    receipt_path = output / "receipt.json"
    receipt_path.write_text(json.dumps(receipts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"elements_csv": str(csv_path), "receipt_json": str(receipt_path)}


__all__ = [
    "AnalysisOutcome",
    "analyze_request",
    "confirm_all",
    "dispatch_one",
    "export_run_artifacts",
]
