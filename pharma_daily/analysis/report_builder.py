from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any

from pharma_daily.analysis.dedupe import cluster_events
from pharma_daily.analysis.rules import evaluate_document
from pharma_daily.models import (
    DealEvent,
    Document,
    Evidence,
    RejectedDocument,
    Report,
    SourceStatus,
)
from pharma_daily.quality import assess_source_quality
from pharma_daily.text import normalize_text
from pharma_daily.timeutil import display_window


def build_report(
    *,
    report_date: str,
    window_start: datetime,
    window_end: datetime,
    documents: list[Document],
    source_status: list[SourceStatus],
    config: dict[str, Any],
    extra_notes: list[str] | None = None,
    quality: dict[str, Any] | None = None,
) -> Report:
    filter_config = config["filters"]
    evaluated = [evaluate_document(document, filter_config) for document in documents]
    events = cluster_events(
        [result.event for result in evaluated if result.relevant and result.event is not None]
    )
    events = events[: int(config["report"].get("max_events", 40))]
    rejected = [
        result.rejected
        for result in evaluated
        if result.rejected is not None and result.score >= 0
    ][:50]

    for status in source_status:
        if status.kind == "fixture":
            status.matched = sum(1 for result in evaluated if result.relevant)
        elif status.kind in {"pdf_enrich", "ai_enrich"}:
            continue
        else:
            status.matched = sum(
                1
                for result in evaluated
                if result.relevant and result.document.source_kind == status.kind
            )

    references = _references(events)
    kpis = _build_kpis(events)
    summary = _build_summary(events, source_status, references)
    notes = list(extra_notes or [])
    failed_sources = [status.name for status in source_status if not status.ok]
    if failed_sources:
        notes.append("本期存在来源异常：" + "、".join(failed_sources) + "。异常不能视为当日无交易。")
    notes.append("自动日报覆盖公开披露，对无公告、无通稿的私募合作可能存在遗漏。")
    if not any(source.kind == "ai_search" and not source.notes for source in source_status):
        notes.append("未配置搜索式 AI 时，仅运行固定监管和 RSS 来源。")
    if quality is None:
        quality = assess_source_quality(
            source_status,
            int(config.get("quality", {}).get("min_successful_sources", 1)),
        )

    return Report(
        report_date=report_date,
        title=config["report"]["title"],
        window_start=window_start,
        window_end=window_end,
        generated_at=datetime.now(timezone.utc),
        scope=config["report"]["scope"],
        summary=summary,
        kpis=kpis,
        events=events,
        references=references,
        source_status=source_status,
        rejected=rejected,
        notes=notes,
        quality=quality,
    )


def _build_kpis(events: list[DealEvent]) -> list[dict[str, Any]]:
    counts = Counter(event.category for event in events)
    confirmed = sum(1 for event in events if event.status == "confirmed")
    return [
        {
            "value": len(events),
            "label": "窗口内交易总数",
            "detail": f"confirmed {confirmed} · reported {len(events) - confirmed}",
            "hot": bool(events),
        },
        {
            "value": counts["国内交易"],
            "label": "国内交易",
            "detail": _titles(events, "国内交易"),
            "hot": counts["国内交易"] > 0,
        },
        {
            "value": counts["国外交易"],
            "label": "国外交易",
            "detail": _titles(events, "国外交易"),
            "hot": counts["国外交易"] > 0,
        },
        {
            "value": counts["收并购"],
            "label": "收并购",
            "detail": _titles(events, "收并购"),
            "hot": counts["收并购"] > 0,
        },
        {
            "value": counts["融资"],
            "label": "融资",
            "detail": _titles(events, "融资"),
            "hot": counts["融资"] > 0,
        },
    ]


def _titles(events: list[DealEvent], category: str, limit: int = 3) -> str:
    titles = [event.transaction for event in events if event.category == category]
    if not titles:
        return "本期无入选记录"
    return " · ".join(title[:70] for title in titles[:limit])


def _build_summary(
    events: list[DealEvent],
    statuses: list[SourceStatus],
    references: list[Evidence],
) -> str:
    failed = sum(1 for status in statuses if not status.ok)
    collection_statuses = [
        status
        for status in statuses
        if status.kind not in {"pdf_enrich", "ai_enrich"}
        and (status.kind != "ai_search" or status.requests > 0)
    ]
    if not events:
        return (
            f"本期完成 {len(collection_statuses)} 个来源巡检，编入 0 条医药交易记录，"
            f"汇总来源 {len(references)} 条，来源异常 {failed} 个。"
            "未发现记录不等于公开市场完全没有交易，应结合来源异常和覆盖边界阅读。"
        )
    categories = Counter(event.category for event in events)
    category_text = "、".join(f"{name} {count} 条" for name, count in categories.items())
    confirmed = sum(1 for event in events if event.status == "confirmed")
    return (
        f"本期共编入 {len(events)} 条医药交易记录，其中 {category_text}；"
        f"confirmed {confirmed} 条、reported {len(events) - confirmed} 条。"
        f"已巡检 {len(collection_statuses)} 个来源，汇总证据 {len(references)} 条，来源异常 {failed} 个。"
    )


def _references(events: list[DealEvent]) -> list[Evidence]:
    references: list[Evidence] = []
    seen: set[str] = set()
    for event in events:
        for evidence in event.evidence:
            key = canonicalize_reference(evidence.url)
            if key in seen:
                continue
            seen.add(key)
            references.append(evidence)
    references.sort(key=lambda item: item.published_at or item._utc_epoch(), reverse=True)
    return references


def canonicalize_reference(url: str) -> str:
    return normalize_text(url).rstrip("/")
