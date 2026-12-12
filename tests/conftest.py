"""全局测试夹具。替身只在 tests/ 内，产品代码不感知。"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from support.local_platform import LocalPlatformServer

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "tests" / "data"


@pytest.fixture(scope="session")
def project_root() -> Path:
    return PROJECT_ROOT


@pytest.fixture
def sample_requests() -> list[dict]:
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((DATA_DIR / "requests").glob("*.json"))
    ]


@pytest.fixture
def sample_request(sample_requests) -> dict:
    return sample_requests[0]


@pytest.fixture
def golden_files() -> list[Path]:
    return sorted((DATA_DIR / "golden").glob("*.json"))


@pytest.fixture
def settings_env(monkeypatch):
    """显式把环境变量指向本地协议替身；产品代码没有 localhost 默认值。"""
    values = {
        "TELECONSULT_BASE_URL": "http://127.0.0.1:1",
        "TELECONSULT_API_TOKEN": "TEST_TOKEN_ONLY",
        "MODEL_BASE_URL": "http://127.0.0.1:1/v1",
        "MODEL_API_KEY": "TEST_KEY_ONLY",
        "MODEL_NAME": "test-model",
        "MODEL_TIMEOUT": "2",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    return values


@pytest.fixture
def fake_platform(settings_env):
    server = LocalPlatformServer()
    os.environ["TELECONSULT_BASE_URL"] = server.base_url
    yield server
    server.shutdown()
    os.environ["TELECONSULT_BASE_URL"] = settings_env["TELECONSULT_BASE_URL"]
