"""ICD-10 医保版 6 位结构逐位校验与外置字典。"""

from __future__ import annotations

from remote_consult_dispatch.errors import GUARD_ICD10_STRUCTURE
from remote_consult_dispatch.rule_guard.icd10 import REVIEW_LABEL, validate_icd10


def test_valid_structure_and_dictionary_hit():
    result = validate_icd10("I10000")
    assert result["structure_valid"] is True
    assert result["valid"] is True
    assert result["in_dictionary"] is True
    assert result["review_needed"] is False
    assert result["errors"] == []


def test_dictionary_miss_only_needs_review():
    result = validate_icd10("Z99999")
    assert result["valid"] is True
    assert result["in_dictionary"] is False
    assert result["review_needed"] is True
    assert result["review_label"] == REVIEW_LABEL
    assert result["errors"] == []


def test_first_position_must_be_uppercase_letter():
    result = validate_icd10("i10000")
    assert result["valid"] is False
    assert any(error["position"] == "第1位" for error in result["errors"])


def test_second_and_third_positions_must_be_digits():
    result = validate_icd10("IA0000")
    assert result["valid"] is False
    assert any(error["position"] == "第2-3位" for error in result["errors"])


def test_fourth_position_must_be_digit():
    result = validate_icd10("I10A00")
    assert result["valid"] is False
    assert any(error["position"] == "第4位" for error in result["errors"])


def test_fifth_and_sixth_positions_must_be_digits():
    result = validate_icd10("I1000A")
    assert result["valid"] is False
    assert any(error["position"] == "第5-6位" for error in result["errors"])


def test_wrong_length_reports_six_position_requirement():
    result = validate_icd10("I1000")
    assert result["valid"] is False
    assert result["errors"][0]["code"] == GUARD_ICD10_STRUCTURE
    assert "第1-6位" in result["errors"][0]["position"]


def test_error_code_carries_position_detail():
    result = validate_icd10("1A0000")
    error = result["errors"][0]
    assert error["code"] == GUARD_ICD10_STRUCTURE
    assert error["code_with_position"].endswith("第1位")
    assert "第1位" in error["message"]


def test_external_dictionary_path_is_updatable(tmp_path):
    dictionary = tmp_path / "icd10.txt"
    dictionary.write_text("# 注释\nA00000\n", encoding="utf-8")
    result = validate_icd10("A00000", dictionary_path=dictionary)
    assert result["in_dictionary"] is True
    assert validate_icd10("I10000", dictionary_path=dictionary)["in_dictionary"] is False


def test_non_string_input_does_not_raise():
    result = validate_icd10(None)
    assert result["valid"] is False
    assert result["errors"][0]["code"] == GUARD_ICD10_STRUCTURE
