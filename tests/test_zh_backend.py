"""中文后端：jieba 自动降级、degraded_backend 标记、中间结构。"""

from __future__ import annotations

import builtins
from types import SimpleNamespace

from remote_consult_dispatch.zh_analyzer.backend import (
    Document,
    SpacyBackend,
    Token,
    tokenize,
)
from remote_consult_dispatch.zh_analyzer.fallback import JiebaBackend, map_jieba_pos
from remote_consult_dispatch.zh_analyzer.offsets import verify_offsets

TEXT = "患者男，68岁，因胸闷气促3天由基层转入。该患者近3天活动后胸闷加重。"


def test_forced_fallback_uses_jieba_and_marks_degraded():
    doc = tokenize(TEXT, prefer_spacy=False)
    assert isinstance(doc, Document)
    assert doc.backend == "jieba"
    assert doc.degraded_backend is True
    assert doc.text == TEXT
    assert doc.tokens
    assert all(isinstance(token, Token) for token in doc.tokens)


def test_fallback_tokens_have_all_required_fields_and_valid_offsets():
    doc = tokenize(TEXT, prefer_spacy=False)
    for token in doc.tokens:
        assert isinstance(token.surface, str)
        assert isinstance(token.pos, str)
        assert isinstance(token.dep, str)
        assert isinstance(token.head, int)
        assert isinstance(token.start_char, int)
        assert isinstance(token.end_char, int)
        assert isinstance(token.entity, str)
    assert verify_offsets(TEXT, doc.tokens)


def test_default_tokenize_works_without_spacy_installed(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "spacy" or name.startswith("spacy."):
            raise ImportError("spacy blocked for offline test")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    doc = tokenize(TEXT)
    assert doc.backend == "jieba"
    assert doc.degraded_backend is True
    assert verify_offsets(TEXT, doc.tokens)


def test_spacy_backend_maps_tokens_and_is_not_degraded():
    token = SimpleNamespace(
        text="患者",
        pos_="NOUN",
        dep_="nsubj",
        head=SimpleNamespace(i=0),
        idx=0,
        ent_type_="PERSON",
    )
    nlp = lambda _text: [token]
    doc = SpacyBackend(nlp).tokenize("患者")
    assert doc.backend == "spacy"
    assert doc.degraded_backend is False
    assert doc.tokens[0].surface == "患者"
    assert doc.tokens[0].pos == "NOUN"
    assert doc.tokens[0].dep == "nsubj"
    assert doc.tokens[0].head == 0
    assert doc.tokens[0].entity == "PERSON"
    assert (doc.tokens[0].start_char, doc.tokens[0].end_char) == (0, 2)


def test_jieba_pos_mapping():
    assert map_jieba_pos("nr") == "PROPN"
    assert map_jieba_pos("ns") == "PROPN"
    assert map_jieba_pos("n") == "NOUN"
    assert map_jieba_pos("v") == "VERB"
    assert map_jieba_pos("r") == "PRON"
    assert map_jieba_pos("m") == "NUM"
    assert map_jieba_pos("w") == "PUNCT"


def test_jieba_backend_satisfies_backend_protocol_shape():
    backend = JiebaBackend()
    assert backend.name == "jieba"
    assert backend.degraded is True
    assert callable(backend.tokenize)


def test_entity_marks_patient_terms():
    doc = tokenize("该患者近3天胸闷加重", prefer_spacy=False)
    overlapping = [token for token in doc.tokens if token.start_char < 3 and token.end_char > 0]
    assert overlapping
    assert all(token.entity == "PERSON" for token in overlapping)


def test_deterministic_analyze_marks_unclassified_and_degraded():
    from remote_consult_dispatch.analysis.deterministic import analyze
    from remote_consult_dispatch.element_table.schema import COLUMNS, UNCLASSIFIED, validate_row

    result = analyze(TEXT)
    assert result["backend"] == "jieba"
    assert result["degraded_backend"] is True
    assert result["rows"]
    for row in result["rows"]:
        assert tuple(column for column in COLUMNS if column not in row) == ()
        assert row["_meta"]["classification"] == UNCLASSIFIED
        assert row["status"] == "unconfirmed"
        assert validate_row(row) is True
