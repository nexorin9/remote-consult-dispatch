#!/usr/bin/env python3
"""本地区域平台协议替身（仅测试数据层，供 verify.sh 使用）。

不参与产品运行；产品默认路径来自 TELECONSULT_BASE_URL，未设置时启动报错。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from support.local_platform import LocalPlatformServer  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="启动本地区域平台协议替身")
    parser.add_argument("--port", type=int, default=18765)
    parser.add_argument("--date", default="2026-11-10")
    parser.add_argument("--limit", type=int, default=0, help="0 表示加载全部脱敏样例")
    args = parser.parse_args()

    requests = []
    for path in sorted((ROOT / "tests" / "data" / "requests").glob("*.json")):
        item = json.loads(path.read_text(encoding="utf-8"))
        if item.get("received_at", "").startswith(args.date):
            requests.append(item)
            if args.limit and len(requests) >= args.limit:
                break
    server = LocalPlatformServer(requests, port=args.port)
    print(f"LOCAL_PLATFORM_READY {server.base_url} requests={len(requests)}", flush=True)
    try:
        server._server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server._server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
