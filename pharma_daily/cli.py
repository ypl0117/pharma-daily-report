from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pharma_daily.config import load_config
from pharma_daily.pipeline import run_pipeline
from pharma_daily.scheduler import run_daemon


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pharma-daily",
        description="生成医药交易自动日报",
    )
    subparsers = parser.add_subparsers(dest="command")

    run_parser = subparsers.add_parser("run", help="采集并生成日报")
    run_parser.add_argument("--date", help="日报日期，格式 YYYY-MM-DD，默认当天")
    run_parser.add_argument("--config", help="配置文件路径")
    run_parser.add_argument("--offline", action="store_true", help="使用离线 fixture 回放")
    run_parser.add_argument("--fixture", help="离线 fixture JSON 路径")
    run_parser.add_argument("--skip-ai", action="store_true", help="禁用搜索式 AI")
    run_parser.add_argument("--skip-notify", action="store_true", help="不发送通知")
    run_parser.add_argument(
        "--refresh-cache",
        action="store_true",
        help="忽略已缓存响应并重新请求公开来源",
    )
    run_parser.add_argument(
        "--strict",
        action="store_true",
        help="有任何来源失败或 0 条入选时返回非零状态码",
    )

    validate_parser = subparsers.add_parser("validate-config", help="校验配置文件")
    validate_parser.add_argument("--config", help="配置文件路径")

    serve_parser = subparsers.add_parser("serve", help="本地查看 output 目录")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8080)
    serve_parser.add_argument("--directory", default="output")

    daemon_parser = subparsers.add_parser("daemon", help="在后台每天定时生成日报")
    daemon_parser.add_argument("--config", help="配置文件路径")
    daemon_parser.add_argument(
        "--run-now",
        action="store_true",
        help="启动时先立即生成一期，再进入每日定时",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list and not args_list[0].startswith("-") and args_list[0] not in {
        "run",
        "validate-config",
        "serve",
        "daemon",
    }:
        args_list.insert(0, "run")
    elif not args_list:
        args_list = ["run"]
    parser = build_parser()
    args = parser.parse_args(args_list)

    if args.command == "validate-config":
        config = load_config(args.config)
        required = ("report", "filters", "sources", "http")
        missing = [key for key in required if key not in config]
        if missing:
            print("配置缺少字段：" + ", ".join(missing), file=sys.stderr)
            return 1
        print("配置有效：" + str(args.config or "config/settings.json"))
        return 0

    if args.command == "serve":
        import http.server
        import socketserver

        directory = Path(args.directory).resolve()
        handler = lambda *handler_args, **handler_kwargs: http.server.SimpleHTTPRequestHandler(  # noqa: E731
            *handler_args,
            directory=str(directory),
            **handler_kwargs,
        )
        with socketserver.TCPServer((args.host, args.port), handler) as server:
            print(f"日报站点：http://{args.host}:{args.port}/latest.html")
            server.serve_forever()
        return 0

    if args.command == "daemon":
        try:
            run_daemon(
                config_path=args.config,
                run_immediately=args.run_now,
            )
        except KeyboardInterrupt:
            print("调度器已停止")
        return 0

    result = run_pipeline(
        report_date_value=getattr(args, "date", None),
        config_path=getattr(args, "config", None),
        offline=getattr(args, "offline", False),
        fixture_path=getattr(args, "fixture", None),
        skip_ai=getattr(args, "skip_ai", False),
        skip_notify=getattr(args, "skip_notify", False),
        refresh_cache=getattr(args, "refresh_cache", False),
    )
    print(f"日报日期：{result.report_date}")
    print(f"JSON：{result.report_json}")
    print(f"HTML：{result.report_html}")
    print(f"站点：{result.index_html}")
    print(f"入选交易：{result.event_count}")
    print(f"来源异常：{result.source_failures}")
    print(f"通知：{result.notification}")
    if getattr(args, "strict", False) and (
        result.source_failures > 0 or result.event_count == 0
    ):
        return 2
    return 0
