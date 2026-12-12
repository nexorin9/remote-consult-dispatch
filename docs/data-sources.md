# 数据来源与字段贴合度

> 本表由 `scripts/fetch_public_data.py` 生成或更新；替身数据只出现在 `tests/data/`。

| 来源 | URL | 规模 | 字段贴合度 | 许可证 | 本轮是否实连 |
|---|---|---|---|---|---|
| CBLUE 中文医疗语言 Understand Benchmark | https://github.com/CBLUEbenchmark/CBLUE/archive/refs/heads/main.zip | 多任务中文医疗 NLP 评测集 | 病情简介自由文本 / 医学实体与术语 | CC BY 4.0（以仓库声明为准） | 否 |
| Synthea 合成患者生成器 | https://github.com/synthetichealth/synthea/archive/refs/heads/master.zip | 可配置合成 FHIR/CSV 患者数据 | 结构化申请单字段与 FHIR ServiceRequest 形状 | Apache-2.0 | 否 |

## 降级说明

网络不可达时不阻塞主路径：使用 `tests/data/requests/` 下 30 份自造脱敏申请单继续，
标注基准位于 `tests/data/golden/`。公开数据集与合成生成器只作字段贴合度参照，
不代表本轮已接入真实院内数据。
