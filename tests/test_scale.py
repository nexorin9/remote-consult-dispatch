"""规模验收：30 份批量跑、一致率、失败隔离与幂等（Task 42）。"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from remote_consult_dispatch.config import load_settings
from remote_consult_dispatch.element_table.metrics import compute_agreement
from remote_consult_dispatch.pipeline import analyze_request, confirm_all, dispatch_one
from remote_consult_dispatch.store.dao import Dao
from remote_consult_dispatch.store.schema import connect, migrate
from remote_consult_dispatch.teleconsult_client.client import TeleconsultClient
from remote_consult_dispatch.teleconsult_client.queue import fetch_incremental
from support.model_stub import build_transport

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _dao(path) -> Dao:
    conn = connect(path)
    migrate(conn)
    return Dao(conn)


def test_scale_30_requests_with_failure_isolation_and_idempotency(
    tmp_path, fake_platform, sample_requests, golden_files
):
    fake_platform.requests = sample_requests
    dao = _dao(tmp_path / "scale.sqlite3")
    settings = load_settings()
    date = "2026-11-10"
    started = time.perf_counter()

    client = TeleconsultClient(settings)
    try:
        fresh = fetch_incremental(client, dao, date)
        assert len(fresh) == 30
        transport = build_transport()
        dispatched = 0
        failed = 0
        for request in fresh:
            record = dao.get_request(request["request_id"])
            outcome = analyze_request(
                record,
                dao=dao,
                settings=settings,
                use_model=True,
                transport=transport,
                sleep_fn=lambda _: None,
            )
            if outcome.error:
                failed += 1
                continue
            confirm_all(request["request_id"], dao, operator="规模验收")
            dispatch_one(request["request_id"], dao, client, operator="规模验收")
            dispatched += 1

        again = fetch_incremental(client, dao, date)
        assert again == []
    finally:
        client.close()

    assert dispatched == 29
    assert failed == 1
    assert len(dao.list_requests(state="analysis_failed")) == 1
    assert sum(len(dao.list_elements(r["request_id"])) > 0 for r in dao.list_requests()) == 29

    conn = sqlite3.connect(tmp_path / "scale.sqlite3")
    assert conn.execute("SELECT COUNT(*) FROM receipts").fetchone()[0] == 29
    assert conn.execute("SELECT COUNT(*) FROM idempotency").fetchone()[0] == 29

    rates = []
    for golden_path in golden_files:
        golden = json.loads(golden_path.read_text(encoding="utf-8"))
        if "request_id" not in golden:
            continue
        request_path = PROJECT_ROOT / "tests" / "data" / "requests" / f"{golden['request_id']}.json"
        if not request_path.exists():
            continue
        request = json.loads(request_path.read_text(encoding="utf-8"))
        outcome = analyze_request(request, dao=None, settings=None, use_model=False)
        rates.append(compute_agreement(outcome.rows, golden["elements"]))
    category = sum(item["category_agreement"] for item in rates) / len(rates)
    subject = sum(item["subject_agreement"] for item in rates) / len(rates)
    assert category >= 0.8
    assert subject >= 0.8
    print(f"scale: {dispatched} dispatched, {failed} failed, agreement={category:.3f}/{subject:.3f}, "
          f"elapsed={time.perf_counter() - started:.2f}s")
