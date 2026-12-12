"""python -m remote_consult_dispatch 命令入口。

所有凭据从环境变量读取；本地协议替身只在 scripts/ 与 tests/ 中，
产品的默认行为不会指向 localhost 或示例域名。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import DELIVERY_FORM, PRODUCT_NAME_ZH, __version__
from .analysis_chain.registry import DEFAULT_REGISTRY
from .analysis_chain.sorter import solve
from .analysis_chain.templates import get_template
from .common import idempotency_key
from .config import load_settings
from .element_table.metrics import compute_agreement
from .errors import AppError
from .pipeline import analyze_request, confirm_all, dispatch_one, export_run_artifacts
from .store.dao import Dao
from .store.schema import connect, migrate
from .teleconsult_client.client import TeleconsultClient
from .teleconsult_client.dispatch import recover_pending_writeback


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _open_dao(path: str | Path) -> Dao:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(target)
    migrate(conn)
    return Dao(conn)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="remote-consult-dispatch",
        description=f"{PRODUCT_NAME_ZH} —— {DELIVERY_FORM}",
    )
    parser.add_argument("--version", action="store_true", help="打印版本与交付形态后退出")
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="拉取队列 → 要素表 → 人工确认 → 写回 → 回执回流")
    run.add_argument("--date", required=True, help="接收日期 yyyy-mm-dd")
    run.add_argument("--out", default="out", help="产物目录")
    run.add_argument("--db", default="data/dispatch.sqlite3", help="本机 SQLite 路径")
    run.add_argument("--confirm", action="store_true", help="显式人工确认后再写回")
    run.add_argument("--operator", default="operator", help="操作人标识")
    run.add_argument("--limit", type=int, default=0, help="0 表示不限份数")
    run.add_argument("--model", action="store_true", help="启用模型网关；未指定时走确定性基线并标记降级")

    rt = sub.add_parser("roundtrip", help="拉 1 份 → 派单 → 读回执，打印可核对回执")
    rt.add_argument("--date", default="2026-11-10")
    rt.add_argument("--request-id", default="")
    rt.add_argument("--out", default="out")
    rt.add_argument("--db", default="data/dispatch.sqlite3")
    rt.add_argument("--operator", default="operator")

    plan = sub.add_parser("plan", help="只读预览要素模板对应的分析器执行序")
    plan.add_argument("--template", default="")
    plan.add_argument("--org", default="")

    stats = sub.add_parser("stats", help="按人工基准计算要素类目与归属一致率")
    stats.add_argument("--golden", default="tests/data/golden")
    stats.add_argument("--requests", default="tests/data/requests")
    stats.add_argument("--threshold", type=float, default=0.8)

    resume = sub.add_parser("resume", help="重放 pending_writeback 申请单，沿用原幂等键")
    resume.add_argument("--db", default="data/dispatch.sqlite3")
    resume.add_argument("--operator", default="operator")

    sub.add_parser("selftest", help="运行轻量自检（无需网络）")
    sub.add_parser("ui", help="启动桌面主窗口（常驻托盘）")
    return parser


def _cmd_run(args: argparse.Namespace) -> int:
    settings = load_settings()
    dao = _open_dao(args.db)
    client = TeleconsultClient(settings)
    try:
        from .teleconsult_client.queue import fetch_incremental

        fresh = fetch_incremental(client, dao, args.date)
        pending = [r["request_id"] for r in dao.list_requests(state="pending_confirm")]
        request_ids = [r["request_id"] for r in fresh] + pending
        request_ids = list(dict.fromkeys(request_ids))
        if args.limit:
            request_ids = request_ids[: args.limit]
        processed: list[dict[str, Any]] = []
        for request_id in request_ids:
            record = dao.get_request(request_id)
            if record is None:
                continue
            outcome = analyze_request(
                record,
                dao=dao,
                settings=settings,
                use_model=args.model,
                actor=args.operator,
            )
            dispatched = False
            if args.confirm:
                confirm_all(request_id, dao, operator=args.operator)
                if not outcome.degraded and not outcome.error:
                    dispatch_one(request_id, dao, client, operator=args.operator)
                    dispatched = True
            processed.append({"request_id": request_id, **outcome.as_dict(), "dispatched": dispatched})
        dao.conn.commit()
        artifacts = export_run_artifacts(dao, args.out, request_ids)
        print(json.dumps({"processed": processed, "artifacts": artifacts}, ensure_ascii=False, indent=2))
        return 0
    finally:
        client.close()


def _cmd_roundtrip(args: argparse.Namespace) -> int:
    settings = load_settings()
    dao = _open_dao(args.db)
    client = TeleconsultClient(settings)
    try:
        items = client.fetch_queue(args.date)
        item = next((r for r in items if r["request_id"] == args.request_id), items[0] if items else None)
        if item is None:
            print(json.dumps({"error": "QUEUE_EMPTY", "message": "队列中没有可处理的申请单"}, ensure_ascii=False))
            return 2
        request_id = item["request_id"]
        outcome = analyze_request(item, dao=dao, settings=settings, use_model=True, actor=args.operator)
        if outcome.degraded or outcome.error:
            print(
                json.dumps(
                    {
                        "request_id": request_id,
                        "error": "DEGRADED_DISPATCH_BLOCKED",
                        "detail": outcome.error or outcome.metadata.get("failure_code", ""),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 3
        confirm_all(request_id, dao, operator=args.operator)
        result = dispatch_one(request_id, dao, client, operator=args.operator)
        receipt = result["receipt"]
        idem = dao.get_idempotency(request_id=request_id)
        key = idem["key"] if idem else ""
        dao.conn.commit()
        export_run_artifacts(dao, args.out, [request_id])
        print(
            json.dumps(
                {
                    "request_id": request_id,
                    "receipt_no": receipt.get("receipt_no", ""),
                    "status": receipt.get("status", ""),
                    "idempotency_key_prefix": key[:12],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    finally:
        client.close()


def _cmd_plan(args: argparse.Namespace) -> int:
    template = get_template(args.org or None, args.template or None)
    ordered = solve(template.analyzer_ids)
    steps = []
    for analyzer_id in ordered:
        spec = DEFAULT_REGISTRY.get(analyzer_id)
        steps.append(
            {
                "analyzer": analyzer_id,
                "provides": list(spec.provides),
                "requires": list(spec.requires),
                "batch": spec.default_batch_size,
                "estimate": "fast" if spec.default_batch_size >= 8 else "standard",
            }
        )
    print(
        json.dumps(
            {
                "template_version": template.version,
                "org": args.org or "默认机构",
                "element_codes": list(template.element_codes),
                "read_only": True,
                "steps": steps,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _cmd_stats(args: argparse.Namespace) -> int:
    golden_dir = Path(args.golden)
    requests_dir = Path(args.requests)
    all_rates: list[dict[str, Any]] = []
    for path in sorted(golden_dir.glob("*.json")):
        golden = json.loads(path.read_text(encoding="utf-8"))
        if "elements" not in golden:
            continue
        request_path = requests_dir / f"{golden['request_id']}.json"
        if not request_path.exists():
            continue
        request = json.loads(request_path.read_text(encoding="utf-8"))
        outcome = analyze_request(request, dao=None, settings=None, use_model=False)
        all_rates.append(compute_agreement(outcome.rows, golden["elements"]))

    if not all_rates:
        print(json.dumps({"error": "NO_GOLDEN", "golden_dir": str(golden_dir)}, ensure_ascii=False))
        return 2
    category = sum(item["category_agreement"] for item in all_rates) / len(all_rates)
    subject = sum(item["subject_agreement"] for item in all_rates) / len(all_rates)
    counts: dict[str, int] = {}
    for item in all_rates:
        for key, value in item["counts"].items():
            counts[key] = counts.get(key, 0) + int(value)
    result = {
        "samples": len(all_rates),
        "category_agreement": round(category, 4),
        "subject_agreement": round(subject, 4),
        "threshold": args.threshold,
        "passed": category >= args.threshold and subject >= args.threshold,
        "counts": counts,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


def _cmd_resume(args: argparse.Namespace) -> int:
    settings = load_settings()
    dao = _open_dao(args.db)
    client = TeleconsultClient(settings)
    try:
        pending = [r["request_id"] for r in dao.list_requests(state="pending_writeback")]
        recovered = []
        for request_id in pending:
            if recover_pending_writeback(client, dao, request_id, operator=args.operator):
                recovered.append(request_id)
        dao.conn.commit()
        print(json.dumps({"pending": pending, "recovered": recovered}, ensure_ascii=False, indent=2))
        return 0
    finally:
        client.close()


def _cmd_selftest(_args: argparse.Namespace) -> int:
    body = {"b": 2, "a": 1}
    key1 = idempotency_key("RC-20261110-000001", body)
    key2 = idempotency_key("RC-20261110-000001", {"a": 1, "b": 2})
    assert key1 == key2
    template = get_template()
    assert solve(template.analyzer_ids)
    print(json.dumps({"selftest": "OK", "version": __version__, "checks": 2}, ensure_ascii=False))
    return 0


def _cmd_ui(_args: argparse.Namespace) -> int:
    from .ui.app import build_app

    bundle = build_app()
    if not bundle.is_primary:
        print("桌面程序已在运行，窗口已提示。")
        return 0
    bundle.show()
    return bundle.app.exec()


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(f"{PRODUCT_NAME_ZH} v{__version__} · {DELIVERY_FORM}")
        return 0
    handlers = {
        "run": _cmd_run,
        "roundtrip": _cmd_roundtrip,
        "plan": _cmd_plan,
        "stats": _cmd_stats,
        "resume": _cmd_resume,
        "selftest": _cmd_selftest,
        "ui": _cmd_ui,
    }
    handler = handlers.get(args.command)
    if handler is None:
        parser.print_help()
        print(f"{PRODUCT_NAME_ZH} v{__version__} · {DELIVERY_FORM}")
        return 0
    try:
        return handler(args)
    except AppError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover - 入口
    sys.exit(main())
