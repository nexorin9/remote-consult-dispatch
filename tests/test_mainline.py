"""主干贯通验收：拉取 → 要素表 → 确认 → 写回 → 回执回流（Task 5）。"""

from __future__ import annotations

import json
import sqlite3

from remote_consult_dispatch.config import load_settings
from remote_consult_dispatch.element_table.schema import COLUMNS
from remote_consult_dispatch.pipeline import analyze_request, confirm_all, dispatch_one, export_run_artifacts
from remote_consult_dispatch.store.dao import Dao
from remote_consult_dispatch.store.schema import connect, migrate
from remote_consult_dispatch.teleconsult_client.client import TeleconsultClient
from remote_consult_dispatch.teleconsult_client.contract import DISPATCH_BODY_FIELDS
from support.model_stub import build_transport


def _dao(path) -> Dao:
    conn = connect(path)
    migrate(conn)
    return Dao(conn)


def test_mainline_end_to_end(tmp_path, fake_platform, sample_request, golden_files):
    dao = _dao(tmp_path / "mainline.sqlite3")
    settings = load_settings()
    transport = build_transport()
    request_id = sample_request["request_id"]

    outcome = analyze_request(
        sample_request,
        dao=dao,
        settings=settings,
        use_model=True,
        transport=transport,
        sleep_fn=lambda _: None,
    )
    assert outcome.rows
    assert outcome.degraded is False
    assert all(tuple(row[c] for c in COLUMNS) for row in outcome.rows)

    assert confirm_all(request_id, dao, operator="受理岗甲") > 0
    client = TeleconsultClient(settings)
    try:
        first = dispatch_one(request_id, dao, client, operator="受理岗甲")
        second = dispatch_one(request_id, dao, client, operator="受理岗甲")
    finally:
        client.close()

    assert set(first["body"]) == set(DISPATCH_BODY_FIELDS)
    assert first["receipt"]["receipt_no"] == second["receipt"]["receipt_no"]
    conn = sqlite3.connect(tmp_path / "mainline.sqlite3")
    assert conn.execute("SELECT COUNT(*) FROM receipts WHERE request_id=?", (request_id,)).fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM idempotency WHERE request_id=?", (request_id,)).fetchone()[0] == 1

    artifacts = export_run_artifacts(dao, tmp_path / "out", [request_id])
    csv_head = open(artifacts["elements_csv"], encoding="utf-8-sig").readline().strip().split(",")
    assert tuple(csv_head[:9]) == COLUMNS
    receipt = json.loads(open(artifacts["receipt_json"], encoding="utf-8").read())
    assert receipt[request_id]["status"] == "dispatched"
    assert golden_files  # 主路径产物与标注基准同时存在
