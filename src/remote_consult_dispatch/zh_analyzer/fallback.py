"""jieba 离线兜底后端。

spaCy 或中文模型不可用时自动走这里：用 jieba 取词与词性，构造一条左向
依存骨架（root -> dep -> punct），并把每个词的字符偏移对齐回原文。
"""

from __future__ import annotations

import unicodedata

import jieba.posseg

from ..rules_data import element_rules
from .backend import Document, Token
from .offsets import align_offsets

JIEBA_TO_UPOS = {
    "n": "NOUN",
    "v": "VERB",
    "a": "ADJ",
    "b": "ADJ",
    "r": "PRON",
    "m": "NUM",
    "q": "NUM",
    "d": "ADV",
    "p": "ADP",
    "c": "CONJ",
    "u": "PART",
    "w": "PUNCT",
    "x": "X",
}


def map_jieba_pos(flag: str) -> str:
    """把 jieba 细粒度词性映射为 Universal POS 风格标签。"""
    flag = (flag or "").lower()
    if flag.startswith("nr") or flag.startswith("ns") or flag.startswith("nt") or flag.startswith("nz"):
        return "PROPN"
    for prefix, upos in JIEBA_TO_UPOS.items():
        if flag.startswith(prefix):
            return upos
    return "X"


class JiebaBackend:
    """离线可跑的降级分析后端。"""

    name = "jieba"
    degraded = True

    def tokenize(self, text: str) -> Document:
        rules = element_rules()
        person_terms = set(rules["patient_terms"]) | set(rules["family_terms"])
        org_terms = set(rules["specialty_map"])

        pairs = [(word, flag) for word, flag in jieba.posseg.cut(text) if word]
        surfaces = [word for word, _ in pairs]
        spans = align_offsets(text, surfaces)

        def term_spans(terms: set[str]) -> list[tuple[int, int]]:
            found: list[tuple[int, int]] = []
            for term in terms:
                start = 0
                while True:
                    idx = text.find(term, start)
                    if idx < 0:
                        break
                    found.append((idx, idx + len(term)))
                    start = idx + 1
            return found

        person_spans = term_spans(person_terms)
        org_spans = term_spans(org_terms)

        tokens: list[Token] = []
        last_content: int | None = None
        for index, ((surface, flag), (start, end)) in enumerate(zip(pairs, spans)):
            pos = map_jieba_pos(flag)
            if pos == "X" and surface and unicodedata.category(surface[0]).startswith("P"):
                pos = "PUNCT"
            if pos == "PUNCT":
                dep = "punct"
                head = last_content if last_content is not None else 0
            elif last_content is None:
                dep = "root"
                head = 0
                last_content = index
            else:
                dep = "dep"
                head = last_content
                last_content = index
            if any(s < end and start < e for s, e in person_spans):
                entity = "PERSON"
            elif any(s < end and start < e for s, e in org_spans):
                entity = "ORG"
            else:
                entity = ""
            tokens.append(
                Token(
                    surface=surface,
                    pos=pos,
                    dep=dep,
                    head=head,
                    start_char=start,
                    end_char=end,
                    entity=entity,
                )
            )
        return Document(text=text, tokens=tokens, backend=self.name, degraded_backend=True)


def tokenize_with_jieba(text: str) -> Document:
    return JiebaBackend().tokenize(text)


__all__ = ["JiebaBackend", "map_jieba_pos", "tokenize_with_jieba"]
