from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from pharma_daily.models import SourceStatus


PROCESSING_KINDS = {"pdf_enrich", "ai_enrich"}
OPTIONAL_SEARCH_KIND = "ai_search"


@dataclass
class SourceAvailabilityError(RuntimeError):
    message: str
    quality: dict[str, Any]

    def __init__(self, message: str, quality: dict[str, Any]) -> None:
        super().__init__(message)
        self.message = message
        self.quality = quality


def assess_source_quality(
    statuses: Iterable[SourceStatus | dict[str, Any]],
    minimum_successful_sources: int = 1,
) -> dict[str, Any]:
    attempted: list[tuple[str, str, bool, int]] = []
    for status in statuses:
        kind = str(_value(status, "kind", ""))
        requests = int(_value(status, "requests", 0) or 0)
        ok = bool(_value(status, "ok", False))
        name = str(_value(status, "name", kind))
        if kind in PROCESSING_KINDS:
            continue
        if kind == OPTIONAL_SEARCH_KIND and requests <= 0:
            continue
        if kind != "fixture" and requests <= 0:
            continue
        attempted.append((name, kind, ok, requests))

    successful = [item for item in attempted if item[2]]
    failed = [item for item in attempted if not item[2]]
    minimum = max(1, int(minimum_successful_sources))

    if not attempted:
        status = "failed"
        reason = "没有可用的采集来源"
    elif len(successful) < minimum:
        status = "failed"
        reason = (
            f"采集来源成功数 {len(successful)} 低于发布门槛 {minimum}"
        )
    elif failed:
        status = "partial"
        reason = "部分采集来源失败，但已达到最低发布门槛"
    else:
        status = "ok"
        reason = "全部已启用采集来源成功"

    return {
        "status": status,
        "reason": reason,
        "attempted_sources": len(attempted),
        "successful_sources": len(successful),
        "failed_sources": len(failed),
        "minimum_successful_sources": minimum,
        "successful_names": [item[0] for item in successful],
        "failed_names": [item[0] for item in failed],
    }


def require_publish_quality(
    statuses: Iterable[SourceStatus | dict[str, Any]],
    minimum_successful_sources: int = 1,
) -> dict[str, Any]:
    quality = assess_source_quality(
        statuses,
        minimum_successful_sources=minimum_successful_sources,
    )
    if quality["status"] == "failed":
        failed = "、".join(quality.get("failed_names") or []) or "无成功来源"
        raise SourceAvailabilityError(
            f"本轮不发布：{quality['reason']}；失败来源：{failed}",
            quality,
        )
    return quality


def _value(status: SourceStatus | dict[str, Any], key: str, default: Any) -> Any:
    if isinstance(status, dict):
        return status.get(key, default)
    return getattr(status, key, default)
