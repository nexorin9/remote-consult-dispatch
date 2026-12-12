"""归属判定：患者本人 / 家属 / 未知，规则命中与窗口推断。"""

from __future__ import annotations

from remote_consult_dispatch.coref_chain.chains import build_chains
from remote_consult_dispatch.coref_chain.rules import scan_rules
from remote_consult_dispatch.coref_chain.zero_anaphora import is_zero_anaphora

TEXT = "该患者胸闷，其母有过敏史，本人否认药物过敏。"


def mention(surface: str, **extra):
    start = TEXT.find(surface)
    assert start >= 0
    return {"surface": surface, "start_char": start, "end_char": start + len(surface), **extra}


def test_scan_rules_returns_rule_id_and_offsets():
    hits = scan_rules(TEXT)
    assert hits
    assert all({"rule_id", "start", "end"} <= set(hit) for hit in hits)
    family = [hit for hit in hits if hit["rule_id"] == "FAMILY_RELATIVE"]
    assert [hit["term"] for hit in family] == ["其母"]


def test_scan_rules_prefers_longest_term():
    text = "该患者近3天加重"
    hits = scan_rules(text)
    assert [(hit["term"], hit["start"], hit["end"]) for hit in hits] == [("该患者", 0, 3)]


def test_subject_from_rule_hit():
    chains = build_chains(TEXT)
    family_chains = [chain for chain in chains if chain.subject == "family"]
    assert len(family_chains) == 1
    assert family_chains[0].mentions[0]["text"] == "其母"


def test_explicit_subject_is_respected_for_patient():
    chains = build_chains(TEXT, mentions=[mention("本人", subject="patient")])
    assert chains[0].subject == "patient"
    assert chains[0].mentions[0]["zero"] is False


def test_unknown_surface_stays_unknown():
    text = "胸闷加重三天"
    chains = build_chains(text, mentions=[{"surface": "胸闷", "start_char": 0, "end_char": 2}])
    assert chains[0].subject == "unknown"


def test_zero_anaphora_detection():
    assert is_zero_anaphora("该患者")
    assert is_zero_anaphora("上述患者")
    assert is_zero_anaphora("")
    assert is_zero_anaphora("其")
    assert not is_zero_anaphora("其母")
    assert not is_zero_anaphora("本人")
    assert not is_zero_anaphora(None)
