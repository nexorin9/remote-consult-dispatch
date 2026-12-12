"""中文分析后端适配层。

优先 spaCy zh_core_web_sm；spaCy 未安装或模型不可加载时自动降级到 jieba，
并在 Document 上置 ``degraded_backend=True``。上层只依赖 Token / Document
中间结构，不直接耦合任何厂商分词器。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from .offsets import verify_offsets

SPACY_MODEL = "zh_core_web_sm"


@dataclass(frozen=True)
class Token:
    surface: str
    pos: str
    dep: str
    head: int
    start_char: int
    end_char: int
    entity: str = ""


@dataclass
class Document:
    text: str
    tokens: list[Token] = field(default_factory=list)
    backend: str = "spacy"
    degraded_backend: bool = False


class AnalyzerBackend(Protocol):
    name: str
    degraded: bool

    def tokenize(self, text: str) -> Document: ...


class SpacyBackend:
    """使用 spaCy 中文模型；仅在 import / load 成功时被实例化。"""

    name = "spacy"
    degraded = False

    def __init__(self, nlp) -> None:
        self._nlp = nlp

    def tokenize(self, text: str) -> Document:
        spacy_doc = self._nlp(text)
        tokens = [
            Token(
                surface=token.text,
                pos=token.pos_,
                dep=token.dep_,
                head=token.head.i,
                start_char=token.idx,
                end_char=token.idx + len(token.text),
                entity=token.ent_type_ or "",
            )
            for token in spacy_doc
        ]
        doc = Document(text=text, tokens=tokens, backend=self.name, degraded_backend=False)
        verify_offsets(text, tokens)
        return doc


def _load_spacy_backend() -> AnalyzerBackend | None:
    """尝试构造 spaCy 后端；任何不可用都返回 None，交给 jieba 兜底。"""
    try:
        import spacy  # type: ignore[import-not-found]

        nlp = spacy.load(SPACY_MODEL)
    except Exception:
        return None
    return SpacyBackend(nlp)


def tokenize(text: str, prefer_spacy: bool = True) -> Document:
    """分词并返回中间结构；spaCy 不可用时自动降级到 jieba。"""
    if prefer_spacy:
        backend = _load_spacy_backend()
        if backend is not None:
            return backend.tokenize(text)
    from .fallback import JiebaBackend

    doc = JiebaBackend().tokenize(text)
    verify_offsets(text, doc.tokens)
    return doc


__all__ = [
    "Token",
    "Document",
    "AnalyzerBackend",
    "SpacyBackend",
    "SPACY_MODEL",
    "tokenize",
]
