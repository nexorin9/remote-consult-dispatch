"""链冲突与互斥对象：同 mention 双链报 CHAIN_CONFLICT，亲属词优先并复核。"""

from __future__ import annotations

import pytest

from remote_consult_dispatch.coref_chain.chains import build_chains
from remote_consult_dispatch.errors import CHAIN_CONFLICT, AppError

TEXT = "其母有过敏史，患者本人否认。"


def mention(surface: str, start: int | None = None, **extra):
    start = TEXT.find(surface) if start is None else start
    return {"surface": surface, "start_char": start, "end_char": start + len(surface), **extra}


def test_same_mention_in_two_chains_raises_conflict():
    with pytest.raises(AppError) as exc:
        build_chains(
            TEXT,
            mentions=[
                mention("患者", subject="patient"),
                mention("患者", subject="family"),
            ],
        )
    assert exc.value.code == CHAIN_CONFLICT
    assert "start_char" in exc.value.details


def test_explicit_relative_wins_over_patient_label():
    chains = build_chains(TEXT, mentions=[mention("其母", subject="patient")])
    assert len(chains) == 1
    assert chains[0].subject == "family"
    assert chains[0].needs_review is True


def test_mixed_subjects_mark_relative_and_review():
    chains = build_chains(TEXT, mentions=[mention("其母", subjects=["patient", "family"])])
    assert chains[0].subject == "family"
    assert chains[0].needs_review is True


def test_overlapping_but_distinct_mentions_are_allowed():
    chains = build_chains(
        TEXT,
        mentions=[
            mention("患者", subject="patient"),
            mention("患者本人", subject="patient"),
        ],
    )
    assert len(chains) >= 1
    assert all(chain.subject == "patient" for chain in chains)


def test_mixed_cue_window_flags_review():
    chains = build_chains(TEXT, mentions=[mention("患者本人", subject="patient")])
    patient_chain = next(chain for chain in chains if chain.subject == "patient")
    assert patient_chain.needs_review is True
