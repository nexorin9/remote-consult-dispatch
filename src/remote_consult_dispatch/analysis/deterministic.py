"""确定性分析基线：不依赖模型，输出与要素行同构的候选。

线索来自共享的 ``rules_data.extract_candidates``；分词与字符偏移来自
zh_analyzer，spaCy 不可用时自动带 jieba 降级标记；同指链编号能挂上时挂上。
"""

from __future__ import annotations

from typing import Any

from ..element_table.schema import UNCLASSIFIED
from ..errors import AppError
from ..rules_data import extract_candidates
from ..zh_analyzer.backend import tokenize


def analyze(text: str) -> dict[str, Any]:
    """把自由文本跑成待确认要素候选行。"""
    doc = tokenize(text)
    rows: list[dict[str, Any]] = []
    for candidate in extract_candidates(text):
        start = candidate["start_char"]
        end = candidate["end_char"]
        subject = candidate["subject"]
        rows.append(
            {
                "element_code": candidate["element_code"],
                "value": candidate["value"],
                "evidence_span": text[start:end],
                "start_char": start,
                "end_char": end,
                "subject": subject,
                "coref_chain": "",
                "confidence": 0.7 if subject != "unknown" else 0.55,
                "status": "unconfirmed",
                "_meta": {
                    "classification": UNCLASSIFIED,
                    "source": "deterministic",
                },
            }
        )

    try:
        from ..coref_chain.chains import build_chains

        chains = build_chains(text, tokens=doc.tokens)
        chain_by_span: dict[tuple[int, int], str] = {}
        for chain in chains:
            for mention in chain.mentions:
                chain_by_span[(mention["start_char"], mention["end_char"])] = chain.chain_id
        for row in rows:
            chain_id = chain_by_span.get((row["start_char"], row["end_char"]))
            if chain_id:
                row["coref_chain"] = chain_id
    except (ImportError, AppError):
        # 同指链是增强信息；不可用时候选行本身仍完整可用。
        pass

    return {
        "rows": rows,
        "backend": doc.backend,
        "degraded_backend": doc.degraded_backend,
        "text": text,
    }


__all__ = ["analyze"]
