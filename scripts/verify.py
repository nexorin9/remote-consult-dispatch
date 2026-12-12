#!/usr/bin/env python3
"""可重复验证流程：环境检查 → 测试 → 两条真实协议路径 → 统计口径。"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ("httpx", "jieba", "pytest", "PySide6")


def _ensure_dependencies() -> dict:
    missing = [name for name in REQUIRED if importlib.util.find_spec(name) is None]
    if missing:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *missing],
            check=True,
            cwd=ROOT,
        )
    return {"required": list(REQUIRED), "installed": missing, "spaCy": "可选；未安装时自动走 jieba 降级"}


def _run(cmd: list[str], env: dict) -> subprocess.CompletedProcess:
    print("$", " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)


def main() -> int:
    report = {"dependencies": _ensure_dependencies()}
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    env["QT_QPA_PLATFORM"] = "offscreen"
    env.update(
        {
            "TELECONSULT_BASE_URL": "http://127.0.0.1:18765",
            "TELECONSULT_API_TOKEN": "TEST_TOKEN_ONLY",
            "MODEL_BASE_URL": "http://127.0.0.1:18766/v1",
            "MODEL_API_KEY": "TEST_KEY_ONLY",
            "MODEL_NAME": "local-model",
            "MODEL_TIMEOUT": "5",
        }
    )
    servers: list[subprocess.Popen] = []
    try:
        for script in ("scripts/local_platform.py", "scripts/local_model.py"):
            proc = subprocess.Popen(
                [sys.executable, script],
                cwd=ROOT,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            servers.append(proc)
            line = proc.stdout.readline().strip()
            print(line, flush=True)
            if "READY" not in line:
                raise RuntimeError(f"协议替身未就绪：{script} -> {line}")

        tests = _run([sys.executable, "-m", "pytest", "--collect-only"], env)
        report["tests_collected"] = tests.stdout.strip().splitlines()[-1] if tests.stdout else ""
        tests = _run([sys.executable, "-m", "pytest"], env)
        report["tests_exit"] = tests.returncode
        if tests.returncode != 0:
            print(tests.stdout[-4000:])
            print(tests.stderr[-2000:])
            return tests.returncode

        rt = _run(
            [
                sys.executable, "-m", "remote_consult_dispatch", "roundtrip",
                "--db", "data/verify.sqlite3", "--out", "out/verify",
            ],
            env,
        )
        report["roundtrip_exit"] = rt.returncode
        report["roundtrip_output"] = rt.stdout.strip()
        if rt.returncode != 0:
            print(rt.stdout)
            print(rt.stderr[-2000:])
            return rt.returncode

        stats = _run(
            [sys.executable, "-m", "remote_consult_dispatch", "stats", "--threshold", "0.8"],
            env,
        )
        report["stats_exit"] = stats.returncode
        report["stats_output"] = stats.stdout.strip()
        if stats.returncode != 0:
            print(stats.stdout)
            print(stats.stderr[-2000:])
            return stats.returncode
    finally:
        for proc in servers:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
