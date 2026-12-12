# 分析链排序语义溯源（对照 github_ref/stanza）

## 源实现

`github_ref/stanza/stanza/resources/common.py:225` 的 `sort_processors(processor_list)`：

1. 遍历 `PIPELINE_NAMES`，对每个官方处理器名，把 `processor_list` 中同名 item 按原顺序收入结果；
2. 再遍历 `processor_list`，把尚未收入结果的 item 追加到末尾（源码注释说明这是为了 pretrain / charlm 等非正式处理器）。

源码第 240 行在 `else` 分支写的是 `sorted_list.append(item)`，而循环变量是
`processor`；当遇到未匹配的 item 时，这里实际重复追加了已排序列表的最后一个元素，
属于源实现笔误。本产品 `sort_processors_like` 按源码注释表达的语义修正为追加
**未知 item 本身**，黄金样本据此断言。

## 本产品落法

- `sorter.sort_processors_like(items, order)`：纯 Python 直译上述两步语义，供黄金样本逐位对照。
- `sorter.solve(analyzer_ids, registry=None)`：`registry=None` 时退化为同一排序语义
  （规范顺序优先，未知分析器追加末尾，不尝试推断依赖）。
- `sorter.solve(analyzer_ids, registry)`：Registry 存在时按每个分析器的 `PROVIDES` /
  `REQUIRES` 建图，Kahn 分层稳定拓扑：依赖必在前；同层严格按调用方声明顺序；
  进入死环报 `CHAIN_CYCLE`；入口分析器或前置分析器缺失分别报
  `CHAIN_UNKNOWN_ANALYZER` / `CHAIN_MISSING_DEP`，不静默降级。
- `templates` 把「要素模板勾选」翻译成分析器 id 集合，再由 `Registry.resolve`
  递归补依赖闭包，最后交给 `solve` 求执行序；模板版本随 `source_org` 记录。

## 对照样例

```
items   = [("ner", 2), ("tokenize", 1), ("charlm", 9), ("pos", 3)]
order   = ["tokenize", "pos", "ner"]
结果    = [("tokenize", 1), ("pos", 3), ("ner", 2), ("charlm", 9)]
```

即：已知处理器按 `order` 排，未知 `charlm` 追加末尾且保持原相对顺序。
