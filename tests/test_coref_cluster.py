"""mention 聚簇：患者 / 家属 / 零指代独立成链。"""

from __future__ import annotations

from remote_consult_dispatch.coref_chain.chains import build_chains
from remote_consult_dispatch.zh_analyzer.backend import tokenize

TEXT = "患者胸闷，该患者加重，其母过敏，本人否认。"


def mention(surface: str, **extra):
    start = TEXT.find(surface)
    assert start >= 0
    return {"surface": surface, "start_char": start, "end_char": start + len(surface), **extra}


def test_build_chains_groups_patient_and_keeps_zero_and_family_separate():
    chains = build_chains(
        TEXT,
        mentions=[
            mention("患者", subject="patient"),
            mention("该患者", subject="patient"),
            mention("其母", subject="family"),
            mention("本人", subject="patient"),
        ],
        tokens=tokenize(TEXT, prefer_spacy=False),
    )
    assert len(chains) == 3
    patient_chains = [chain for chain in chains if chain.subject == "patient"]
    non_zero_patient = [chain for chain in patient_chains if not chain.mentions[0]["zero"]]
    assert len(non_zero_patient) == 1
    assert len(non_zero_patient[0].mentions) == 2
    family_chain = next(chain for chain in chains if chain.subject == "family")
    assert family_chain.mentions[0]["text"] == "其母"
    zero_chain = next(chain for chain in chains if chain.representative == "该患者")
    assert len(zero_chain.mentions) == 1
    assert zero_chain.mentions[0]["zero"] is True


def test_chain_edges_link_consecutive_mentions():
    chains = build_chains(
        TEXT,
        mentions=[mention("患者", subject="patient"), mention("本人", subject="patient")],
    )
    patient_chain = next(chain for chain in chains if chain.subject == "patient")
    assert patient_chain.edges == [(0, 1)]
    assert patient_chain.chain_id.startswith("C")


def test_build_chains_without_mentions_uses_rule_scan():
    chains = build_chains(TEXT)
    assert chains
    assert any(chain.subject == "family" for chain in chains)
    assert any(chain.mentions[0]["zero"] for chain in chains)


def test_zero_anaphora_never_merges_into_patient_chain():
    chains = build_chains(
        TEXT,
        mentions=[
            mention("患者", subject="patient"),
            mention("该患者", subject="patient"),
        ],
    )
    patient_chain = next(chain for chain in chains if chain.subject == "patient")
    assert all(not mention["zero"] for mention in patient_chain.mentions)
    assert sum(1 for chain in chains if chain.mentions[0]["zero"]) == 1


def test_family_members_form_distinct_chains():
    text = "其母过敏，其父高血压。"
    family = []
    for surface in ("其母", "其父"):
        start = text.find(surface)
        family.append({"surface": surface, "start_char": start, "end_char": start + 2, "subject": "family"})
    chains = build_chains(text, mentions=family)
    family_chains = [chain for chain in chains if chain.subject == "family"]
    assert len(family_chains) == 2
