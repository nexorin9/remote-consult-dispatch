"""法定必填要素与附件守门。

依据 ``spec.md`` §7：国卫医发〔2018〕25号《远程医疗服务管理规范（试行）》
第三部分「远程会诊」——邀请至少含邀请事由、目的、时间安排、患者相关病历
摘要、拟邀请医师的专业和技术职务任职资格；知情同意书缺同样进缺件清单。
缺件不是拒绝受理，时限只作提示文案、不作硬判定。
"""

from __future__ import annotations

from typing import Any

from ..errors import GUARD_URGENCY_INVALID, AppError

LEGAL_BASIS = "国卫医发〔2018〕25号《远程医疗服务管理规范（试行）》第三部分「远程会诊」"
ATTACHMENT_BASIS = "spec.md §2.1 attachments[] 附件类型枚举"
URGENCY_BASIS = LEGAL_BASIS + "；省级细则时限口径（普通 24 小时安排 / 急会诊 6 小时完成，仅提示）"

REQUIRED_DOCS: tuple[tuple[str, str], ...] = (
    ("invitation_reason", "邀请事由"),
    ("purpose", "目的"),
    ("time_arrangement", "时间安排"),
    ("patient_summary", "患者相关病历摘要"),
    ("requester_qualification", "拟邀请医师的专业和技术职务任职资格"),
    ("informed_consent", "知情同意书"),
)

ATTACHMENT_TYPES: tuple[str, ...] = (
    "病历摘要",
    "检验报告",
    "检查报告",
    "影像资料",
    "病理图文资料",
    "知情同意书",
)

REQUIRED_ATTACHMENTS: tuple[str, ...] = ("病历摘要", "知情同意书")

URGENCY_VALUES: tuple[str, ...] = ("routine", "urgent")


def normalize_urgency(value: Any) -> str:
    """只接受 ``routine`` / ``urgent``；越界抛 GUARD_URGENCY_INVALID。"""
    result = value.strip() if isinstance(value, str) else value
    if result not in URGENCY_VALUES:
        raise AppError(
            GUARD_URGENCY_INVALID,
            f"会诊类别 {value!r} 越界，只接受 routine / urgent",
            {"value": value, "allowed": list(URGENCY_VALUES)},
        )
    return result


def time_limit_hint(value: Any) -> str:
    """时限只提示不硬判：返回官方类别对应的提示文案。"""
    try:
        urgency = normalize_urgency(value)
    except AppError:
        return "会诊类别未提供或越界，时限无法提示，请人工核对"
    return "普通会诊：原则上 24 小时内安排" if urgency == "routine" else "急会诊：6 小时内完成"


def _present(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _missing(doc_code: str, doc_label: str, reason: str, basis: str) -> dict:
    return {"doc_code": doc_code, "doc_label": doc_label, "reason": reason, "basis": basis}


def _satisfied(request: dict, elements: list[dict] | None) -> set[str]:
    """按请求字段 + 已抽取要素推断已具备的法定要素。"""
    summary = request.get("summary_text")
    satisfied: set[str] = set()
    if any(_present(request.get(key)) for key in ("reason", "invitation_reason")) or _present(summary):
        satisfied.add("invitation_reason")
    if (
        any(_present(request.get(key)) for key in ("purpose", "consult_purpose"))
        or _present(request.get("specialty_requested"))
        or _present(summary)
    ):
        satisfied.add("purpose")
    if any(_present(request.get(key)) for key in ("time_arrangement", "arranged_at", "received_at")):
        satisfied.add("time_arrangement")
    has_element = any(
        isinstance(row, dict) and (_present(row.get("value")) or _present(row.get("evidence_span")))
        for row in (elements or [])
    )
    if _present(summary) or has_element:
        satisfied.add("patient_summary")
    if _present(request.get("requester_qualification")) or (
        _present(request.get("requester_name")) and _present(request.get("requester_dept"))
    ):
        satisfied.add("requester_qualification")
    return satisfied


def check_required(
    request: dict,
    elements: list[dict] | None = None,
    attachments: list[str] | None = None,
) -> list[dict]:
    """返回缺件清单（不是拒绝受理）；每项含 doc_code/doc_label/reason/basis。"""
    request = request if isinstance(request, dict) else {}
    attached = attachments if attachments is not None else (request.get("attachments") or [])
    if not isinstance(attached, (list, tuple)):
        attached = []
    attached = [item for item in attached if isinstance(item, str)]

    satisfied = _satisfied(request, elements)
    missing: list[dict] = []
    for doc_code, doc_label in REQUIRED_DOCS:
        if doc_code == "informed_consent":
            if request.get("consent_signed") is True and "知情同意书" in attached:
                continue
            reason = (
                "知情同意书未签署"
                if request.get("consent_signed") is not True
                else "声明已签但附件中缺少知情同意书"
            )
            missing.append(_missing(doc_code, doc_label, reason, LEGAL_BASIS))
        elif doc_code not in satisfied:
            missing.append(
                _missing(doc_code, doc_label, f"受理单缺少{doc_label}，请补充后复核", LEGAL_BASIS)
            )

    for attachment in REQUIRED_ATTACHMENTS:
        if attachment not in attached:
            missing.append(
                _missing(
                    f"attachment_{attachment}",
                    attachment,
                    f"附件清单缺少「{attachment}」，列入缺件清单",
                    ATTACHMENT_BASIS,
                )
            )

    for attachment in attached:
        if attachment not in ATTACHMENT_TYPES:
            missing.append(
                _missing(
                    "attachment_type_invalid",
                    attachment,
                    f"附件类型「{attachment}」不在允许清单内，请人工核对",
                    ATTACHMENT_BASIS,
                )
            )

    return missing


__all__ = [
    "LEGAL_BASIS",
    "ATTACHMENT_BASIS",
    "URGENCY_BASIS",
    "REQUIRED_DOCS",
    "ATTACHMENT_TYPES",
    "REQUIRED_ATTACHMENTS",
    "URGENCY_VALUES",
    "normalize_urgency",
    "time_limit_hint",
    "check_required",
]
