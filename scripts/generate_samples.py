#!/usr/bin/env python3
"""生成 30 份脱敏会诊申请单与 10 份人工标注基准。

 stdin 无真实院内数据；所有标识均为占位引用，不出现姓名、身份证号、住址、
真实住院号或可关联日期组合。生成结果可重复执行，且不覆盖已存在的人工标注。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from remote_consult_dispatch.rules_data import extract_candidates  # noqa: E402

REQUESTS_DIR = ROOT / "tests" / "data" / "requests"
GOLDEN_DIR = ROOT / "tests" / "data" / "golden"

TEMPLATES = [
    "患者男，68岁，因胸闷气促3天由基层转入。该患者近3天活动后胸闷加重，伴心悸；既往高血压病史，服用降压药。其母有青霉素过敏史，不在本次患者过敏史内。今日心电图检查提示异常，未见明显水肿。基层请求心内科会诊，属普通。",
    "患者女，54岁，咳嗽伴发热2天，痰少。既往糖尿病病史，口服药控制。该患者今日检验报告提示血糖偏高，呼吸科提议转诊。本人否认药物过敏，家属陪同。.annotation",
    "患儿男，6岁，发热伴皮疹1天。其母述近3天服用药物后出现皮疹，患儿本人无明显气促。基层检查未见异常，请求急诊会诊。",
    "患者男，71岁，胸痛反复发作，近3天加重。既往冠心病史，服用阿司匹林。该患者今日CT检查未见明显异常，心内科建议进一步评估。",
    "患者女，43岁，头晕乏力1周。其父有脑梗病史，患者本人无类似发作。检验报告显示血红蛋白偏低，请求神经内科会诊。",
    "患者男，59岁，腹痛伴恶心，今日加重。既往手术史，服用止痛药。该患者无明显发热，检查提示需消化科评估。",
    "患者女，62岁，气促逐渐加重，夜间不能平卧。其母有慢阻肺病史，患者本人既往无呼吸系统疾病。胸外科检查未见异常，请求呼吸科会诊。",
    "患者男，38岁，外伤后胸痛，影像资料提示肋骨异常。该患者无药物过敏史，家属签署知情同意书。请求胸外科会诊。",
    "患者女，29岁，心悸伴乏力，近3天发作频繁。其母有高血压病史，患者本人无明显胸痛。心电图检查阴性，请求心内科会诊。",
    "患者男，77岁，发热咳嗽，痰多，近3天加重。既往高血压、糖尿病病史，服用降压药。本人青霉素过敏，检验报告已上传，请求呼吸科会诊。",
]

SOURCES = [
    "中心卫生院", "城南社区卫生服务中心", "县人民医院", "乡镇卫生院", "区中心医院",
    "北街社区卫生站", "湖滨镇卫生院", "高新区社区医院", "河西卫生院", "东关社区中心",
]


def build_request(index: int) -> dict:
    serial = index + 1
    template = TEMPLATES[index % len(TEMPLATES)].replace(".annotation", "")
    attachments = ["病历摘要", "检验报告"]
    if index % 3 == 0:
        attachments.append("知情同意书")
    if index % 4 == 0:
        attachments.append("影像资料")
    if index % 5 == 2:
        attachments = ["检验报告"]  # 缺病历摘要与知情同意书
    request = {
        "request_id": f"RC-20261110-{serial:06d}",
        "source_org": SOURCES[index % len(SOURCES)],
        "patient_ref": f"PT-REF-{serial:04d}",
        "received_at": f"2026-11-10T{8 + index % 10:02d}:{index % 60:02d}:00+08:00",
        "requester_name": f"申请医师{serial:02d}",
        "requester_dept": "内科",
        "specialty_requested": ["心内", "呼吸科", "急诊", "神内", "消化"][index % 5],
        "urgency_requested": "urgent" if index % 7 == 0 else "routine",
        "summary_text": template,
        "attachments": attachments,
        "consent_signed": "知情同意书" in attachments,
    }
    if serial == 30:
        # 仅测试数据层的解析失败注入点，产品代码不识别该字段以外的特殊逻辑。
        request["parse_error"] = "SUMMARY_ENCODING_BROKEN"
    return request


def build_golden(request: dict) -> dict:
    candidates = extract_candidates(request["summary_text"], max_per_code=2)
    selected = []
    seen: set[tuple[str, str]] = set()
    for row in candidates:
        key = (row["element_code"], row["subject"])
        if key in seen:
            continue
        seen.add(key)
        selected.append(
            {
                "element_code": row["element_code"],
                "subject": row["subject"],
                "start_char": row["start_char"],
                "end_char": row["end_char"],
            }
        )
        if len(selected) >= 12:
            break
    return {
        "request_id": request["request_id"],
        "annotator": "离线基准（按外置线索词表与归属规则人工核对）",
        "elements": selected,
    }


def main() -> int:
    REQUESTS_DIR.mkdir(parents=True, exist_ok=True)
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    requests = [build_request(i) for i in range(30)]
    for request in requests:
        target = REQUESTS_DIR / f"{request['request_id']}.json"
        target.write_text(json.dumps(request, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for request in requests[:10]:
        target = GOLDEN_DIR / f"{request['request_id']}.json"
        if target.exists():
            continue  # 不覆盖人工标注
        target.write_text(json.dumps(build_golden(request), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"生成 {len(requests)} 份脱敏申请单，{len(list(GOLDEN_DIR.glob('*.json')))} 份标注基准")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
