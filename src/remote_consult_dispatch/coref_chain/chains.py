"""mention 聚簇成同指链并选代表。

代表选取语义照搬 stanza/pipeline/coref_processor.py:119-194：最长 span 优先，
同长按专名（PROPN）计数多者优先，再同长按最早出现位置；无代表返回 ``"_"``。
零指代单独成节点，不并入他人链；同一 mention 被分入两条链报 CHAIN_CONFLICT。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

from ..errors import (
    CHAIN_CONFLICT,
    OFFSET_MISMATCH,
    SCHEMA_INVALID,
    AppError,
)
from ..rules_data import element_rules, infer_subject
from .rules import scan_rules
from .zero_anaphora import is_zero_anaphora


@dataclass
class Chain:
    chain_id: str
    representative: str
    mentions: list[dict[str, Any]] = field(default_factory=list)
    subject: str = "unknown"
    needs_review: bool = False
    edges: list[tuple[int, int]] = field(default_factory=list)


def _tok_attr(token: Any, name: str, default: Any = None) -> Any:
    if isinstance(token, dict):
        return token.get(name, default)
    return getattr(token, name, default)


def _poses_for_span(tokens: Sequence[Any] | None, start: int, end: int) -> list[str]:
    if not tokens:
        return []
    return [
        str(_tok_attr(token, "pos", ""))
        for token in tokens
        if isinstance(_tok_attr(token, "start_char"), int)
        and isinstance(_tok_attr(token, "end_char"), int)
        and _tok_attr(token, "start_char") < end
        and start < _tok_attr(token, "end_char")
    ]


def choose_representative(
    mentions: Sequence[dict[str, Any]],
    text: str,
    strategy: str | None = None,
) -> str:
    """按三级规则挑代表 mention 的表面串；无 mention 时返回 ``"_"``。"""
    if not mentions:
        return "_"

    scored: list[tuple[int, int, int, int, int, int]] = []
    for index, mention in enumerate(mentions):
        start = int(mention.get("start_char", mention.get("start", 0)))
        end = int(mention.get("end_char", mention.get("end", 0)))
        poses = mention.get("poses") or mention.get("pos") or []
        if isinstance(poses, str):
            poses = [poses]
        num_propn = sum(1 for pos in poses if pos == "PROPN")
        length = end - start
        scored.append((length, num_propn, -start, -index, start, end))

    if strategy == "earliest":
        chosen = max(scored, key=lambda row: (row[2], row[1], row[0]))
    elif strategy == "most_propn":
        chosen = max(scored, key=lambda row: (row[1], row[0], row[2]))
    else:
        # 默认三级：最长 span -> PROPN 计数 -> 最早位置；索引作最终稳定项。
        chosen = max(scored, key=lambda row: (row[0], row[1], row[2], row[3]))

    start, end = chosen[4], chosen[5]
    return text[start:end]


def _normalize_mention(
    item: Any,
    text: str,
    index: int,
    tokens: Sequence[Any] | None,
    hits_by_span: dict[tuple[int, int], dict],
) -> dict[str, Any]:
    subject: str | None = None
    zero: bool | None = None
    poses: Any = None
    needs_review = False

    if isinstance(item, dict):
        surface = item.get("text") or item.get("surface") or ""
        start = item.get("start_char", item.get("start"))
        end = item.get("end_char", item.get("end"))
        subject = item.get("subject")
        zero = item.get("zero")
        poses = item.get("poses") or item.get("pos")
        needs_review = bool(item.get("needs_review", False))
        subjects = item.get("subjects")
        if isinstance(subjects, (list, tuple)):
            if "family" in subjects:
                subject = "family"
                needs_review = True
            elif "patient" in subjects:
                subject = "patient"
    elif isinstance(item, (tuple, list)) and len(item) >= 2 and all(
        isinstance(value, int) for value in item[:2]
    ):
        start, end = item[0], item[1]
        surface = ""
    elif isinstance(item, str):
        surface = item
        start = text.find(item)
        end = start + len(item) if start >= 0 else None
    else:
        raise AppError(SCHEMA_INVALID, "mention 必须是 dict / (start, end) / str", {"index": index})

    if start is None or end is None:
        if surface:
            start = text.find(surface)
            end = start + len(surface) if start >= 0 else None
    if (
        not isinstance(start, int)
        or not isinstance(end, int)
        or start < 0
        or end > len(text)
        or end < start
    ):
        raise AppError(SCHEMA_INVALID, "mention 无法在原文中定位", {"index": index, "item": item})

    if not surface:
        surface = text[start:end]
    if surface != text[start:end]:
        raise AppError(
            OFFSET_MISMATCH,
            "mention 表面串与字符偏移不一致",
            {"index": index, "surface": surface, "actual": text[start:end]},
        )

    if poses is None:
        poses = _poses_for_span(tokens, start, end)
    elif isinstance(poses, str):
        poses = [poses]

    if zero is None:
        zero = is_zero_anaphora(surface)

    rules = element_rules()
    family_in_surface = [term for term in rules["family_terms"] if term in surface]
    if family_in_surface and subject == "patient":
        # 互斥对象：显式亲属词优先，并交人工复核。
        subject = "family"
        needs_review = True

    window = text[max(0, start - 16) : min(len(text), end + 16)]
    family_in_window = [term for term in rules["family_terms"] if term in window]
    patient_in_window = [term for term in rules["patient_terms"] if term in window]
    if family_in_window and patient_in_window:
        needs_review = True

    if subject is None:
        hit = hits_by_span.get((start, end))
        if hit is not None:
            subject = hit["subject"]
        elif zero:
            subject = "patient"
        else:
            subject = infer_subject(text, start, rules)
    if subject not in ("patient", "family", "unknown"):
        subject = "unknown"

    return {
        "text": surface,
        "surface": surface,
        "start_char": start,
        "end_char": end,
        "subject": subject,
        "poses": list(poses) if poses else [],
        "zero": bool(zero),
        "needs_review": needs_review,
        "index": index,
    }


def _cluster_key(mention: dict[str, Any]) -> tuple[str, str]:
    if mention["zero"]:
        return ("zero", str(mention["index"]))
    if mention["subject"] == "family":
        rules = element_rules()
        family_term = next(
            (term for term in rules["family_terms"] if term in mention["surface"]),
            "family",
        )
        return ("family", family_term)
    if mention["subject"] == "patient":
        return ("patient", "")
    return ("unknown", mention["surface"])


def build_chains(
    text: str,
    mentions: Iterable[Any] | None = None,
    tokens: Sequence[Any] | None = None,
    strategy: str | None = None,
) -> list[Chain]:
    """把 mention 聚成同指链。``mentions=None`` 时按规则扫描原文得到 mention。"""
    if tokens is not None and hasattr(tokens, "tokens"):
        tokens = tokens.tokens

    hits = scan_rules(text)
    hits_by_span = {(hit["start"], hit["end"]): hit for hit in hits}
    if mentions is None:
        mentions = hits

    normalized = [
        _normalize_mention(item, text, index, tokens, hits_by_span)
        for index, item in enumerate(mentions)
    ]

    clusters: list[dict[str, Any]] = []
    key_to_cluster: dict[tuple[str, str], dict[str, Any]] = {}
    for mention in normalized:
        key = _cluster_key(mention)
        cluster = key_to_cluster.get(key)
        if cluster is None:
            cluster = {"mentions": [], "key": key}
            key_to_cluster[key] = cluster
            clusters.append(cluster)
        cluster["mentions"].append(mention)

    span_to_clusters: dict[tuple[int, int], list[int]] = {}
    for cluster_index, cluster in enumerate(clusters):
        for mention in cluster["mentions"]:
            span = (mention["start_char"], mention["end_char"])
            span_to_clusters.setdefault(span, []).append(cluster_index)
    for span, cluster_indices in span_to_clusters.items():
        if len(set(cluster_indices)) > 1:
            raise AppError(
                CHAIN_CONFLICT,
                f"同一 mention ({span[0]}, {span[1]}) 被分入多条同指链",
                {"start_char": span[0], "end_char": span[1], "chains": sorted(set(cluster_indices))},
            )

    chains: list[Chain] = []
    for cluster_index, cluster in enumerate(clusters, start=1):
        cluster_mentions = cluster["mentions"]
        subjects = {mention["subject"] for mention in cluster_mentions}
        subject = next(iter(subjects)) if len(subjects) == 1 else "unknown"
        needs_review = any(mention["needs_review"] for mention in cluster_mentions) or len(subjects) > 1
        chains.append(
            Chain(
                chain_id=f"C{cluster_index}",
                representative=choose_representative(cluster_mentions, text, strategy),
                mentions=cluster_mentions,
                subject=subject,
                needs_review=needs_review,
                edges=[(i, i + 1) for i in range(len(cluster_mentions) - 1)],
            )
        )
    return chains


__all__ = ["Chain", "build_chains", "choose_representative"]
