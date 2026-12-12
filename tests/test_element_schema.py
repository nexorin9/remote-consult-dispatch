"""9 列固定 schema 与枚举校验。"""

from __future__ import annotations

import pytest

from remote_consult_dispatch.element_table.schema import (
    COLUMNS,
    ELEMENT_CODES,
    STATUS_VALUES,
    SUBJECT_VALUES,
    make_row,
    validate_row,
)
from remote_consult_dispatch.errors import (
    ELEMENT_CODE_INVALID,
    OFFSET_MISMATCH,
    SCHEMA_INVALID,
    STATUS_INVALID,
    AppError,
)


def test_columns_are_fixed_and_ordered():
    assert COLUMNS == (
        "element_code",
        "value",
        "evidence_span",
        "start_char",
        "end_char",
        "subject",
        "coref_chain",
        "confidence",
        "status",
    )
    assert len(COLUMNS) == 9


def test_enums():
    assert len(ELEMENT_CODES) == 8
    assert "chief_complaint" in ELEMENT_CODES
    assert "negative_finding" in ELEMENT_CODES
    assert SUBJECT_VALUES == ("patient", "family", "unknown")
    assert STATUS_VALUES == ("unconfirmed", "confirmed", "rejected")


def test_valid_row_with_meta_passes():
    row = make_row("allergy", "青霉素", "青霉素", 0, 3, "patient", "C1", 0.9, "confirmed", classification="未经模型归类")
    assert validate_row(row) is True
    assert "_meta" not in COLUMNS


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda row: row.update(element_code="unknown_code"), ELEMENT_CODE_INVALID),
        (lambda row: row.update(subject="doctor"), SCHEMA_INVALID),
        (lambda row: row.update(status="done"), STATUS_INVALID),
        (lambda row: row.update(start_char=-1), OFFSET_MISMATCH),
        (lambda row: row.update(end_char=row["start_char"] - 1), OFFSET_MISMATCH),
        (lambda row: row.update(confidence=1.5), SCHEMA_INVALID),
    ],
)
def test_invalid_rows_raise_specific_codes(mutate, code):
    row = make_row("chief_complaint", "胸闷", "胸闷", 0, 2)
    mutate(row)
    with pytest.raises(AppError) as exc:
        validate_row(row)
    assert exc.value.code == code


def test_missing_column_rejected():
    row = make_row("chief_complaint", "胸闷")
    del row["status"]
    with pytest.raises(AppError) as exc:
        validate_row(row)
    assert exc.value.code == SCHEMA_INVALID
    assert exc.value.details["column"] == "status"


def test_non_dict_row_rejected():
    with pytest.raises(AppError) as exc:
        validate_row(["chief_complaint"])
    assert exc.value.code == SCHEMA_INVALID


def test_compute_agreement_perfect_match():
    from remote_consult_dispatch.element_table.metrics import compute_agreement

    golden = [make_row("chief_complaint", "胸闷", "胸闷", 0, 2, "patient")]
    predicted = [dict(golden[0], confidence=0.6)]
    result = compute_agreement(predicted, golden)
    assert result["category_agreement"] == 1.0
    assert result["subject_agreement"] == 1.0
    assert result["counts"]["matched"] == 1


def test_compute_agreement_counts_missing_as_disagreement():
    from remote_consult_dispatch.element_table.metrics import compute_agreement

    golden = [
        make_row("chief_complaint", "胸闷", "胸闷", 0, 2, "patient"),
        make_row("allergy", "青霉素", "青霉素", 5, 8, "family"),
    ]
    predicted = [make_row("chief_complaint", "胸闷", "胸闷", 0, 2, "unknown")]
    result = compute_agreement(predicted, golden)
    assert result["category_agreement"] == 0.5
    assert result["subject_agreement"] == 0.0
    assert result["counts"]["matched"] == 1
