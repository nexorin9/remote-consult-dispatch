"""本地区域平台协议替身（仅测试数据层）。

严格实现 spec.md §2.1 / §2.4 / §2.5 三条路径的请求形状与返回形状，
用于验证真实 httpx 代码路径、Bearer 头与 Idempotency-Key，不是产品默认对接方式。
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

QUEUE_PATH = "/api/v1/consult-requests"


class LocalPlatformServer:
    def __init__(self, requests: list[dict] | None = None, port: int = 0):
        self.requests = list(requests or [])
        self.dispatches: list[dict] = []
        self.receipts: dict[str, dict] = {}
        self.headers_seen: list[dict] = []
        self.dispatch_failures = 0
        self.queue_failures = 0
        self._server = ThreadingHTTPServer(("127.0.0.1", port), _make_handler(self))
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base_url(self) -> str:
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"

    def fail_next_dispatches(self, count: int) -> None:
        self.dispatch_failures = count

    def fail_next_queue(self, count: int) -> None:
        self.queue_failures = count

    def set_receipt(self, request_id: str, receipt: dict) -> None:
        self.receipts[request_id] = receipt

    def shutdown(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2)


def _make_handler(state: LocalPlatformServer):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):  # 静默，避免污染测试输出
            return

        def _send(self, code: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            state.headers_seen.append(dict(self.headers))
            if parsed.path == QUEUE_PATH:
                if state.queue_failures > 0:
                    state.queue_failures -= 1
                    self._send(503, {"error": "PLATFORM_UNAVAILABLE"})
                    return
                query = parse_qs(parsed.query)
                items = [
                    r for r in state.requests
                    if r.get("status", "submitted") == query.get("status", ["submitted"])[0]
                    and r.get("received_at", "").startswith(query.get("received_date", [""])[0])
                ]
                page = int(query.get("page", ["1"])[0])
                size = int(query.get("page_size", [str(len(items) or 1)])[0])
                start = (page - 1) * size
                self._send(200, {"items": items[start : start + size], "total": len(items), "page": page})
                return
            if parsed.path.startswith(QUEUE_PATH + "/") and parsed.path.endswith("/receipt"):
                request_id = unquote(parsed.path.split("/")[-2])
                receipt = state.receipts.get(
                    request_id,
                    {
                        "receipt_no": f"RCV-{request_id[-6:]}",
                        "status": "dispatched",
                        "returned_reason_code": "",
                        "returned_reason_text": "",
                        "returned_at": "",
                    },
                )
                self._send(200, receipt)
                return
            self._send(404, {"error": "NOT_FOUND"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            state.headers_seen.append(dict(self.headers))
            if parsed.path.startswith(QUEUE_PATH + "/") and parsed.path.endswith("/dispatch"):
                if state.dispatch_failures > 0:
                    state.dispatch_failures -= 1
                    self._send(503, {"error": "PLATFORM_UNAVAILABLE"})
                    return
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
                request_id = unquote(parsed.path.split("/")[-2])
                state.dispatches.append(
                    {
                        "request_id": request_id,
                        "body": body,
                        "authorization": self.headers.get("Authorization", ""),
                        "idempotency_key": self.headers.get("Idempotency-Key", ""),
                    }
                )
                self._send(
                    200,
                    {
                        "receipt_no": f"RCV-{request_id[-6:]}",
                        "status": "dispatched",
                        "request_id": request_id,
                    },
                )
                return
            self._send(404, {"error": "NOT_FOUND"})

    return Handler


__all__ = ["LocalPlatformServer", "QUEUE_PATH"]
