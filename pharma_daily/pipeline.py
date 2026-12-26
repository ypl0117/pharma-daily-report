from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from pharma_daily.ai import AIProvider, build_ai_provider
from pharma_daily.analysis import build_report, evaluate_document
from pharma_daily.config import load_config, storage_paths
from pharma_daily.connectors import (
    CNInfoConnector,
    Connector,
    FixtureConnector,
    GoogleNewsConnector,
    HKEXConnector,
    PRNewswireConnector,
    SECConnector,
)
from pharma_daily.enrichment import enrich_pdf_documents
from pharma_daily.http import HttpClient
from pharma_daily.models import ConnectorResult, Document, SourceStatus
from pharma_daily.notify import send_notification
from pharma_daily.quality import require_publish_quality
from pharma_daily.rendering import ReportRenderer
from pharma_daily.timeutil import parse_report_date, report_window
from pharma_daily.validation import validate_report_data


@dataclass
class RunResult:
    report_date: str
    report_json: Path
    report_html: Path
    latest_html: Path
    index_html: Path
    raw_documents: Path
    event_count: int
    source_failures: int
    quality_status: str
    notification: str


def run_pipeline(
    *,
    report_date_value: str | None = None,
    config_path: str | Path | None = None,
    offline: bool = False,
    fixture_path: str | Path | None = None,
    skip_ai: bool = False,
    skip_notify: bool = False,
    refresh_cache: bool = False,
) -> RunResult:
    config = load_config(config_path)
    paths = storage_paths(config)
    report_timezone = config["report"]["timezone"]
    report_date = parse_report_date(report_date_value, report_timezone)
    window_start, window_end = report_window(
        report_date,
        report_timezone,
        config["report"]["cutoff_time"],
    )
    http_config = config.get("http", {})
    client = HttpClient(
        cache_dir=paths["cache"],
        user_agent=http_config.get(
            "user_agent",
            "pharma-daily-report/0.1 contact@example.com",
        ),
        timeout=int(http_config.get("timeout_seconds", 25)),
        retries=int(http_config.get("retries", 2)),
        backoff_seconds=float(http_config.get("backoff_seconds", 1.5)),
        rate_limit_seconds=float(http_config.get("rate_limit_seconds", 0.5)),
        force_refresh=refresh_cache,
    )

    connectors: list[Connector]
    if offline:
        selected_fixture = Path(fixture_path or "tests/fixtures/documents.json")
        connectors = [FixtureConnector(selected_fixture)]
    else:
        connectors = _build_connectors(config, client)

    documents: list[Document] = []
    source_status: list[SourceStatus] = []
    for connector in connectors:
        result = connector.fetch(window_start, window_end)
        _consume_result(result, documents, source_status)

    if not offline:
        source_status.append(
            enrich_pdf_documents(
                documents=documents,
                config=config,
                client=client,
            )
        )

    ai_provider = build_ai_provider(client, config)
    if not offline and not skip_ai and ai_provider.enabled:
        ai_result = ai_provider.discover(window_start, window_end)
        _consume_result(
            ConnectorResult(documents=ai_result.documents, status=ai_result.status),
            documents,
            source_status,
        )
        _enrich_documents(
            documents=documents,
            source_status=source_status,
            ai_provider=ai_provider,
            config=config,
        )
    else:
        source_status.append(
            SourceStatus(
                name=ai_provider.name,
                kind=ai_provider.kind,
                ok=True,
                notes=["未配置 API 或本次运行已跳过"],
            )
        )

    run_dir = paths["data"] / "runs" / report_date.isoformat()
    run_dir.mkdir(parents=True, exist_ok=True)
    raw_documents = run_dir / "documents.json"
    raw_documents.write_text(
        json.dumps(
            [document.to_dict() for document in documents],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    source_status_path = run_dir / "source-status.json"
    source_status_path.write_text(
        json.dumps(
            [status.to_dict() for status in source_status],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    quality = require_publish_quality(
        source_status,
        minimum_successful_sources=int(
            config.get("quality", {}).get("min_successful_sources", 1)
        ),
    )

    extra_notes: list[str] = []
    if offline:
        extra_notes.append("本次为离线回放，不代表实时公开信息。")
    report = build_report(
        report_date=report_date.isoformat(),
        window_start=window_start,
        window_end=window_end,
        documents=documents,
        source_status=source_status,
        config=config,
        extra_notes=extra_notes,
        quality=quality,
    )
    validation_errors = validate_report_data(report.to_dict())
    if validation_errors:
        raise ValueError("日报校验失败：" + "; ".join(validation_errors))

    source_status_path.write_text(
        json.dumps(
            [status.to_dict() for status in report.source_status],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    renderer = ReportRenderer(paths["output"], report_timezone)
    rendered = renderer.render_report(report)
    notification = "skipped"
    if not skip_notify:
        try:
            notification = send_notification(report, client)
        except Exception as exc:  # noqa: BLE001 - notification must not erase the report
            notification = f"failed: {exc}"

    return RunResult(
        report_date=report_date.isoformat(),
        report_json=rendered["report_json"],
        report_html=rendered["report_html"],
        latest_html=rendered["latest_html"],
        index_html=rendered["index_html"],
        raw_documents=raw_documents,
        event_count=len(report.events),
        source_failures=sum(1 for item in report.source_status if not item.ok),
        quality_status=str(report.quality.get("status", "unknown")),
        notification=notification,
    )


def _build_connectors(config: dict[str, Any], client: HttpClient) -> list[Connector]:
    sources = config.get("sources", {})
    http_config = config.get("http", {})
    connectors: list[Connector] = []
    if sources.get("hkex", {}).get("enabled", True):
        connectors.append(HKEXConnector(client, sources["hkex"]))
    if sources.get("cninfo", {}).get("enabled", True):
        connectors.append(CNInfoConnector(client, sources["cninfo"]))
    if sources.get("sec", {}).get("enabled", True):
        connectors.append(
            SECConnector(
                client,
                sources["sec"],
                http_config.get("sec_user_agent", "pharma-daily-report/0.1 contact@example.com"),
            )
        )
    if sources.get("pr_newswire", {}).get("enabled", True):
        connectors.append(
            PRNewswireConnector(
                client,
                sources["pr_newswire"],
                config["filters"],
            )
        )
    if sources.get("google_news", {}).get("enabled", False):
        connectors.append(
            GoogleNewsConnector(
                client,
                sources["google_news"],
                config["filters"],
            )
        )
    return connectors


def _consume_result(
    result: ConnectorResult,
    documents: list[Document],
    source_status: list[SourceStatus],
) -> None:
    documents.extend(result.documents)
    if result.status is not None:
        source_status.append(result.status)


def _enrich_documents(
    *,
    documents: list[Document],
    source_status: list[SourceStatus],
    ai_provider: AIProvider,
    config: dict[str, Any],
) -> None:
    pre_evaluated = [
        evaluate_document(document, config["filters"])
        for document in documents
        if document.source_kind != "ai_search"
    ]
    candidates = [result.document for result in pre_evaluated if result.relevant][:25]
    if not candidates:
        return
    enrich_map, enrich_status = ai_provider.enrich(candidates)
    if enrich_status.requests:
        source_status.append(enrich_status)
    for document in documents:
        hints = enrich_map.get(document.url)
        if not hints:
            continue
        hints = dict(hints)
        hints.pop("url", None)
        document.hints.update(hints)
