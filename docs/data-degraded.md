{
  "status": "DEGRADED_OFFLINE",
  "reason": "公开数据源不可达或未通过完整性校验",
  "failures": [
    {
      "name": "CBLUE 中文医疗语言 Understand Benchmark",
      "reason": "OFFLINE_MODE"
    },
    {
      "name": "Synthea 合成患者生成器",
      "reason": "OFFLINE_MODE"
    }
  ],
  "fallback": "tests/data/requests（30 份自造脱敏申请单）与 tests/data/golden（10 份标注基准）"
}
