"""代表选取黄金样本：语义逐条对照 coref_processor.py:135-194。"""

from __future__ import annotations

import pytest

from remote_consult_dispatch.coref_chain.chains import build_chains, choose_representative

REPRESENTATIVE_GOLDEN = [
    {
        "name": "only_mention",
        "text": "患者胸闷",
        "mentions": [{"start_char": 0, "end_char": 2, "poses": []}],
        "expected": "患者",
    },
    {
        "name": "longest_span",
        "text": "该患者近3天胸闷",
        "mentions": [
            {"start_char": 0, "end_char": 3, "poses": ["NOUN"]},
            {"start_char": 6, "end_char": 8, "poses": ["PROPN"]},
        ],
        "expected": "该患者",
    },
    {
        "name": "tie_by_propn",
        "text": "张三李四",
        "mentions": [
            {"start_char": 0, "end_char": 2, "poses": ["NOUN"]},
            {"start_char": 2, "end_char": 4, "poses": ["PROPN"]},
        ],
        "expected": "李四",
    },
    {
        "name": "tie_by_earliest",
        "text": "甲乙丙丁",
        "mentions": [
            {"start_char": 2, "end_char": 4, "poses": ["PROPN"]},
            {"start_char": 0, "end_char": 2, "poses": ["PROPN"]},
        ],
        "expected": "甲乙",
    },
    {
        "name": "no_mention",
        "text": "患者胸闷",
        "mentions": [],
        "expected": "_",
    },
]

CHAIN_GOLDEN = {
    "text": "患者胸闷，该患者加重，其母过敏。",
    "expected": [
        {"subject": "patient", "representative": "患者"},
        {"subject": "patient", "representative": "该患者"},
        {"subject": "family", "representative": "其母"},
    ],
}


@pytest.mark.parametrize("case", REPRESENTATIVE_GOLDEN, ids=[c["name"] for c in REPRESENTATIVE_GOLDEN])
def test_representative_golden(case):
    assert choose_representative(case["mentions"], case["text"]) == case["expected"]


def test_chain_golden_subjects_and_representatives():
    chains = build_chains(CHAIN_GOLDEN["text"])
    assert [
        {"subject": chain.subject, "representative": chain.representative}
        for chain in chains
    ] == CHAIN_GOLDEN["expected"]


def test_golden_zero_chain_is_single_mention():
    chains = build_chains(CHAIN_GOLDEN["text"])
    zero_chains = [chain for chain in chains if chain.mentions[0]["zero"]]
    assert len(zero_chains) == 1
    assert len(zero_chains[0].mentions) == 1
    assert zero_chains[0].representative == "该患者"
