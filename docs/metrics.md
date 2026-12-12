# 一致率统计口径

本文件是 `python -m remote_consult_dispatch stats` 的口径说明，数值由
`element_table/metrics.py::compute_agreement` 计算。

## 配对口径

预测行与人工基准按 `(start_char, end_char)` 字符偏移配对；偏移缺失时回退到
`evidence_span` 文本。同一偏移出现多行时只取预测侧第一行，避免重复命中抬高分数。

## 指标

- **要素类目一致率** = 配对成功且 `element_code` 相同的行数 / 人工基准行数
- **归属一致率** = 配对成功且 `subject` 相同的行数 / 人工基准行数
- 未配对的基准行计入分母但不计入分子；不删除、不外推、不按类目加权。

## 本轮口径

人工基准为 `tests/data/golden/` 下 10 份 JSON（按外置线索词表与归属规则人工核对），
输入为 `tests/data/requests/` 下对应脱敏申请单。发布门槛为两项一致率均 ≥ 0.8。

门槛只用于判断「要素归类准不准」，不代表已完成临床核对；所有产出仍是待确认草稿，
必须由受理岗逐条确认后才能写回平台。
