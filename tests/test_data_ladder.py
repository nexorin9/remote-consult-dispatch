"""数据阶梯验收：30 份申请单 + 10 份基准 + 断网降级说明（Task 13）。"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from remote_consult_dispatch.common import valid_request_id

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_sample_set_is_complete_and_deidentified(sample_requests, golden_files):
    assert len(sample_requests) == 30
    request_golden_files = [
        path for path in golden_files if "request_id" in json.loads(path.read_text(encoding="utf-8"))
    ]
    assert len(request_golden_files) == 10
    ids = [request["request_id"] for request in sample_requests]
    assert len(set(ids)) == 30
    assert all(valid_request_id(request_id) for request_id in ids)

    golden_ids = set()
    for path in request_golden_files:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert valid_request_id(data["request_id"])
        golden_ids.add(data["request_id"])
        assert data["elements"]
        for row in data["elements"]:
            assert set(row) >= {"element_code", "subject", "start_char", "end_char"}
    assert len(golden_ids) == 10

    corpus = "\n".join(request["summary_text"] for request in sample_requests)
    assert not re.search(r"\b\d{17}[\dXx]\b", corpus)
    assert "身份证号" not in corpus
    assert "住址" not in corpus


def test_fetch_public_data_offline_degrades_without_crash(tmp_path):
    script = PROJECT_ROOT / "scripts" / "fetch_public_data.py"
    original = (PROJECT_ROOT / "docs" / "data-degraded.md").read_text(encoding="utf-8") if (
        PROJECT_ROOT / "docs" / "data-degraded.md"
    ).exists() else None
    result = subprocess.run(
        [sys.executable, str(script), "--offline"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    payload = json.loads(result.stdout)
    assert result.returncode == 2
    assert payload["status"] == "DEGRADED_OFFLINE"
    assert payload["fallback"]
    assert (PROJECT_ROOT / "docs" / "data-sources.md").exists()
    assert (PROJECT_ROOT / "docs" / "data-degraded.md").exists()
    if original is not None:
        (PROJECT_ROOT / "docs" / "data-degraded.md").write_text(original, encoding="utf-8")
