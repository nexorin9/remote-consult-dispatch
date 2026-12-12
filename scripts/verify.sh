#!/usr/bin/env bash
# 可重复验证入口：pytest → roundtrip → stats。退出码 0 表示本机全链路通过。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python}"
exec "$PYTHON" "$ROOT/scripts/verify.py" "$ROOT"
