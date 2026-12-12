"""中文分析适配层：spaCy 优先、jieba 兜底，统一输出 Token / Document。"""

from .backend import (
    SPACY_MODEL,
    AnalyzerBackend,
    Document,
    SpacyBackend,
    Token,
    tokenize,
)
from .fallback import JiebaBackend, map_jieba_pos
from .offsets import align_offsets, verify_offsets

__all__ = [
    "Token",
    "Document",
    "AnalyzerBackend",
    "SpacyBackend",
    "SPACY_MODEL",
    "tokenize",
    "JiebaBackend",
    "map_jieba_pos",
    "align_offsets",
    "verify_offsets",
]
