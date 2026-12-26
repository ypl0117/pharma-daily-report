from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pharma_daily.config import load_config
from pharma_daily.pipeline import run_pipeline
from pharma_daily.scheduler import run_daemon
from pharma_daily.site_history import restore_site_history
from pharma_daily.trigger import (
    GitHubTriggerError,
    report_is_published,
    trigger_workflow,
)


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

    restore_parser = subparsers.add_parser(
        "restore-history",
        help="从 Git 历史分支恢复已发布站点",
    )
    restore_parser.add_argument("--branch", default="gh-pages-history")
    restore_parser.add_argument("--remote", default="origin")
    restore_parser.add_argument("--output", default="output")
    restore_parser.add_argument("--repo", default=".")

    trigger_parser = subparsers.add_parser(
        "trigger-github",
        help="从外部定时器检查并触发 GitHub 日报工作流",
    )
    trigger_parser.add_argument(
        "--repository",
        default=os.environ.get("GITHUB_TRIGGER_REPOSITORY", ""),
    )
    trigger_parser.add_argument(
        "--token-env",
        default="GITHUB_TRIGGER_TOKEN",
    )
    trigger_parser.add_argument("--workflow", default="daily.yml")
    trigger_parser.add_argument("--ref", default="main")
    trigger_parser.add_argument("--date", default="")
    trigger_parser.add_argument(
        "--public-base-url",
        default=os.environ.get("PUBLIC_REPORT_BASE_URL", ""),
    )
    trigger_parser.add_argument(
        "--force",
        action="store_true",
        help="即使公网已有当天日报也再次触发",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list and not args_list[0].startswith("-") and args_list[0] not in {
        "run",
        "validate-config",
        "serve",
        "daemon",
        "restore-history",
        "trigger-github",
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

    if args.command == "restore-history":
        restored = restore_site_history(
            Path(args.output),
            branch=args.branch,
            remote=args.remote,
            repo_dir=Path(args.repo),
        )
        if restored:
            print(f"已从 {args.branch} 恢复历史站点")
        else:
            print(f"历史分支 {args.branch} 尚不存在，按首次发布继续")
        return 0

    if args.command == "trigger-github":
        report_date = args.date or datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
        if (
            args.public_base_url
            and not args.force
            and report_is_published(args.public_base_url, report_date)
        ):
            print(f"{report_date} 日报已发布，无需补触发")
            return 0
        if not args.repository:
            print(
                "缺少 GitHub 仓库：请设置 GITHUB_TRIGGER_REPOSITORY 或传入 --repository",
                file=sys.stderr,
            )
            return 2
        token = os.environ.get(args.token_env, "")
        if not token:
            print(f"缺少触发令牌环境变量：{args.token_env}", file=sys.stderr)
            return 2
        try:
            trigger_workflow(
                args.repository,
                token,
                workflow=args.workflow,
                ref=args.ref,
                report_date=report_date,
            )
        except GitHubTriggerError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(f"已触发 {args.repository} 的 {report_date} 日报工作流")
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
    print(f"发布质量：{result.quality_status}")
    print(f"通知：{result.notification}")
    if getattr(args, "strict", False) and (
        result.source_failures > 0 or result.event_count == 0
    ):
        return 2
    return 0
