#!/usr/bin/env python3
"""OpenAI-compatible 本地模型协议替身（仅测试数据层，供 verify.sh 使用）。

按外置线索词表返回结构化 JSON；不输出诊断或治疗建议，不推进业务状态。
真实模型端点未实连时用它验证协议、降级边界与端到端写回链路。
"""

from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from remote_consult_dispatch.rules_data import extract_candidates, normalize_specialty  # noqa: E402


def _make_handler():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            return

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            messages = payload.get("messages") or []
            prompt = ""
            for message in messages:
                if message.get("role") == "user":
                    prompt = str(message.get("content") or "")
                    break
            text = prompt.split("【病情简介原文】", 1)[-1].strip() if "【病情简介原文】" in prompt else ""
            hints = {}
            if "【附加提示】" in prompt:
                hint_part = prompt.split("【附加提示】", 1)[1].split("\n\n", 1)[0].strip()
                try:
                    hints = json.loads(hint_part)
                except ValueError:
                    hints = {}
            rows = []
            for candidate in extract_candidates(text, max_per_code=1)[:8]:
                rows.append(
                    {
                        "element_code": candidate["element_code"],
                        "value": candidate["value"],
                        "evidence_span": candidate["evidence_span"],
                        "start_char": candidate["start_char"],
                        "end_char": candidate["end_char"],
                        "subject": candidate["subject"],
                        "confidence": 0.86,
                    }
                )
            specialty, basis = normalize_specialty(hints.get("specialty_requested"))
            result = {
                "elements": rows,
                "specialty": "" if specialty == "待确认" else specialty,
                "specialty_raw": hints.get("specialty_requested", ""),
                "specialty_basis": basis,
                "urgency": hints.get("urgency_requested", "routine"),
                "missing_docs": [],
            }
            body = json.dumps(
                {
                    "id": "local-protocol-substitute",
                    "object": "chat.completion",
                    "model": payload.get("model", "local-model"),
                    "choices": [{"message": {"role": "assistant", "content": json.dumps(result, ensure_ascii=False)}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                },
                ensure_ascii=False,
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser(description="启动 OpenAI-compatible 本地模型协议替身")
    parser.add_argument("--port", type=int, default=18766)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), _make_handler())
    print(f"LOCAL_MODEL_READY http://127.0.0.1:{args.port}/v1", flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
