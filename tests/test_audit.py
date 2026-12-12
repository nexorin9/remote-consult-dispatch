"""审计链：脱敏摘要、只增不改、CSV 导出与 PHI 扫描。"""

from __future__ import annotations

import csv

from remote_consult_dispatch.audit import AuditChain
from remote_consult_dispatch.audit.chain import summarize
from remote_consult_dispatch.store import Dao, connect, migrate

RID = "RC-20261110-000001"
ROW = {
    "element_code": "history_present",
    "value": "高血压病史十年",
    "evidence_span": "既往高血压病史",
    "start_char": 12,
    "end_char": 19,
    "subject": "patient",
    "coref_chain": "1",
    "confidence": 0.85,
    "status": "confirmed",
    "_meta": {"classification": "未经模型归类"},
}


def _setup(tmp_path, name="audit.db"):
    conn = connect(tmp_path / name)
    migrate(conn)
    dao = Dao(conn)
    return conn, dao, AuditChain(dao)


def test_summarize_only_keeps_four_fields():
    result = summarize([ROW])
    assert result == [
        {
            "element_code": "history_present",
            "start_char": 12,
            "end_char": 19,
            "status": "confirmed",
        }
    ]
    assert summarize(None) == []


def test_append_and_query(tmp_path):
    conn, dao, audit = _setup(tmp_path)
    try:
        audit_id = audit.append(
            RID,
            "operator01",
            "elements_confirmed",
            element_summary=[ROW],
            metadata={"model": "test-model", "retries": 0},
            idempotency_key="key-abc",
        )
        rows = audit.query(RID)
        assert len(rows) == 1
        assert rows[0]["id"] == audit_id
        assert rows[0]["request_id"] == RID
        assert rows[0]["actor"] == "operator01"
        assert rows[0]["action"] == "elements_confirmed"
        assert rows[0]["metadata"]["model"] == "test-model"
        assert rows[0]["idempotency_key"] == "key-abc"
        assert rows[0]["at"]
    finally:
        conn.close()


def test_export_csv_contains_header_and_no_raw_text(tmp_path):
    conn, dao, audit = _setup(tmp_path)
    try:
        audit.append(RID, "operator", "elements_confirmed", element_summary=[ROW])
        path = audit.export_csv(tmp_path / "audit.csv")
        raw = path.read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf")
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        assert len(rows) == 1
        assert rows[0]["request_id"] == RID
        assert rows[0]["action"] == "elements_confirmed"
        assert "高血压病史十年" not in path.read_text(encoding="utf-8-sig")
    finally:
        conn.close()


def test_scan_phi_detects_identifying_words(tmp_path):
    conn, dao, audit = _setup(tmp_path)
    try:
        audit.append(
            RID,
            "operator",
            "manual_note",
            metadata={"note": "患者姓名张三，身份证110101199001011234，住址北京市朝阳区"},
        )
        findings = audit.scan_phi()
        keywords = {item["keyword"] for item in findings}
        assert {"姓名", "身份证", "住址"} <= keywords
        assert all(item["request_id"] == RID for item in findings)
    finally:
        conn.close()


def test_clean_audit_has_no_phi(tmp_path):
    conn, dao, audit = _setup(tmp_path)
    try:
        audit.append(
            RID,
            "system",
            "state_transition",
            element_summary=[ROW],
            metadata={"from": "analyzing", "to": "pending_confirm"},
        )
        assert audit.scan_phi() == []
    finally:
        conn.close()


def test_audit_rows_survive_reconnect(tmp_path):
    path = tmp_path / "audit.db"
    conn, dao, audit = _setup(tmp_path)
    audit.append(RID, "operator", "elements_confirmed", element_summary=[ROW])
    conn.close()

    conn = connect(path)
    migrate(conn)
    try:
        assert len(AuditChain(Dao(conn)).query(RID)) == 1
    finally:
        conn.close()
