"""字符偏移对齐与校验。

语义对齐 stanza/utils/conll.py:268 add_char_offsets：tokens 必须能在原文上
顺序定位；本产品额外校验表面串与 ``text[start:end]`` 完全一致，错位即抛
OFFSET_MISMATCH，绝不静默给出错误偏移。
"""

from __future__ import annotations

from typing import Any, Iterable, Sequence

from ..errors import OFFSET_MISMATCH, AppError

# 中文文本的分词间隙通常是标点而非空白；两者都视为合法间隙。
GAP_CHARS = frozenset(" \t\r\n\u3000，。！？、；：（）《》「」『』【】—…,.!?;:()[]{}\"'`~")


def _surface(token: Any) -> str:
    if isinstance(token, dict):
        return token.get("surface", token.get("text", ""))
    return getattr(token, "surface", "")


def align_offsets(text: str, surfaces: Iterable[str]) -> list[tuple[int, int]]:
    """把有序表面串依次定位到原文，返回 ``(start, end)`` 列表。"""
    spans: list[tuple[int, int]] = []
    pos = 0
    for surface in surfaces:
        if surface is None or surface == "":
            spans.append((pos, pos))
            continue
        idx = text.find(surface, pos)
        if idx < 0:
            raise AppError(
                OFFSET_MISMATCH,
                f"无法在原文中顺序定位表面串 {surface!r}",
                {"surface": surface, "search_from": pos},
            )
        gap = text[pos:idx]
        if any(ch not in GAP_CHARS for ch in gap):
            raise AppError(
                OFFSET_MISMATCH,
                f"表面串 {surface!r} 之前存在非空白/标点间隙 {gap!r}",
                {"surface": surface, "gap": gap, "search_from": pos},
            )
        spans.append((idx, idx + len(surface)))
        pos = idx + len(surface)
    return spans


def verify_offsets(text: str, tokens: Sequence[Any]) -> bool:
    """校验每个 token 的偏移确实切出它的表面串；错位抛 OFFSET_MISMATCH。"""
    for index, token in enumerate(tokens):
        if isinstance(token, dict):
            start = token.get("start_char")
            end = token.get("end_char")
        else:
            start = getattr(token, "start_char", None)
            end = getattr(token, "end_char", None)
        surface = _surface(token)
        if (
            isinstance(start, bool)
            or isinstance(end, bool)
            or not isinstance(start, int)
            or not isinstance(end, int)
            or start < 0
            or end > len(text)
            or end < start
            or text[start:end] != surface
        ):
            raise AppError(
                OFFSET_MISMATCH,
                f"第 {index} 个 token 的偏移与表面串不匹配",
                {
                    "index": index,
                    "surface": surface,
                    "start_char": start,
                    "end_char": end,
                    "actual": text[start:end] if isinstance(start, int) and isinstance(end, int) else None,
                },
            )
    return True


__all__ = ["GAP_CHARS", "align_offsets", "verify_offsets"]
