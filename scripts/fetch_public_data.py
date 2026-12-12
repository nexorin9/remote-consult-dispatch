#!/usr/bin/env python3
"""公开数据阶梯：脚本化下载 → 完整性校验 → 断网降级说明。

真实院内数据不可得；本脚本只处理可公开获取、无凭据的中文医疗 NLP 数据集与
Synthea 生成器。任何下载失败都写显式降级说明并返回非零退出码，不静默跳过。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "data" / "public"
DOCS = ROOT / "docs"

SOURCES = [
    {
        "name": "CBLUE 中文医疗语言 Understand Benchmark",
        "url": "https://github.com/CBLUEbenchmark/CBLUE/archive/refs/heads/main.zip",
        "license": "CC BY 4.0（以仓库声明为准）",
        "scale": "多任务中文医疗 NLP 评测集",
        "field_fit": "病情简介自由文本 / 医学实体与术语",
    },
    {
        "name": "Synthea 合成患者生成器",
        "url": "https://github.com/synthetichealth/synthea/archive/refs/heads/master.zip",
        "license": "Apache-2.0",
        "scale": "可配置合成 FHIR/CSV 患者数据",
        "field_fit": "结构化申请单字段与 FHIR ServiceRequest 形状",
    },
]


def _write_sources(records: list[dict]) -> None:
    lines = [
        "# 数据来源与字段贴合度",
        "",
        "> 本表由 `scripts/fetch_public_data.py` 生成或更新；替身数据只出现在 `tests/data/`。",
        "",
        "| 来源 | URL | 规模 | 字段贴合度 | 许可证 | 本轮是否实连 |",
        "|---|---|---|---|---|---|",
    ]
    for record in records:
        lines.append(
            f"| {record['name']} | {record['url']} | {record['scale']} | "
            f"{record['field_fit']} | {record['license']} | {'是' if record['connected'] else '否'} |"
        )
    lines.extend(
        [
            "",
            "## 降级说明",
            "",
            "网络不可达时不阻塞主路径：使用 `tests/data/requests/` 下 30 份自造脱敏申请单继续，",
            "标注基准位于 `tests/data/golden/`。公开数据集与合成生成器只作字段贴合度参照，",
            "不代表本轮已接入真实院内数据。",
            "",
        ]
    )
    (DOCS / "data-sources.md").write_text("\n".join(lines), encoding="utf-8")


def _integrity(path: Path) -> dict:
    size = path.stat().st_size
    if size == 0:
        raise ValueError(f"{path.name} 为空文件")
    if path.suffix == ".zip" and path.read_bytes()[:2] != b"PK":
        raise ValueError(f"{path.name} 不是合法 ZIP")
    return {"size": size, "ok": True}


def main() -> int:
    parser = argparse.ArgumentParser(description="下载公开中文医疗语言数据与合成生成器")
    parser.add_argument("--offline", action="store_true", help="显式模拟断网，验证降级路径")
    parser.add_argument("--timeout", type=float, default=20.0)
    args = parser.parse_args()

    TARGET.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []
    failures: list[dict] = []

    for source in SOURCES:
        filename = source["url"].rsplit("/", 1)[-1]
        target = TARGET / filename
        if args.offline:
            failures.append({"name": source["name"], "reason": "OFFLINE_MODE"})
            records.append({**source, "connected": False, "size": 0})
            continue
        try:
            request = urllib.request.Request(source["url"], headers={"User-Agent": "remote-consult-dispatch/0.1"})
            with urllib.request.urlopen(request, timeout=args.timeout) as response:
                target.write_bytes(response.read())
            integrity = _integrity(target)
            records.append({**source, "connected": True, "size": integrity["size"]})
        except Exception as exc:  # 断网、代理、校验失败统一进入降级
            failures.append({"name": source["name"], "reason": f"{type(exc).__name__}: {exc}"})
            records.append({**source, "connected": False, "size": 0})

    _write_sources(records)
    if failures:
        degraded = {
            "status": "DEGRADED_OFFLINE",
            "reason": "公开数据源不可达或未通过完整性校验",
            "failures": failures,
            "fallback": "tests/data/requests（30 份自造脱敏申请单）与 tests/data/golden（10 份标注基准）",
        }
        (DOCS / "data-degraded.md").write_text(
            json.dumps(degraded, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(degraded, ensure_ascii=False, indent=2))
        return 2

    print(json.dumps({"status": "OK", "sources": records}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
