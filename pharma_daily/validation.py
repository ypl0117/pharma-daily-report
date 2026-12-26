from __future__ import annotations

import re
from typing import Any

from pharma_daily.quality import assess_source_quality


def validate_report_data(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(data.get("report_date", ""))):
        errors.append("report_date 格式无效")
    for field in ("title", "summary", "scope"):
        if not str(data.get(field, "")).strip():
            errors.append(f"缺少 {field}")

    references = data.get("references") or []
    reference_urls = {
        str(item.get("url"))
        for item in references
        if isinstance(item, dict) and item.get("url")
    }
    events = data.get("events") or []
    for index, event in enumerate(events, start=1):
        prefix = f"events[{index}]"
        for field in ("category", "transaction", "status"):
            if not str(event.get(field, "")).strip():
                errors.append(f"{prefix} 缺少 {field}")
        evidence = event.get("evidence") or []
        if not evidence:
            errors.append(f"{prefix} 没有证据")
        for item in evidence:
            url = str(item.get("url", ""))
            if not url.startswith(("http://", "https://")):
                errors.append(f"{prefix} 证据 URL 无效：{url or '空'}")
            if url and url not in reference_urls:
                errors.append(f"{prefix} 证据未进入来源清单：{url}")

    source_status = data.get("source_status") or []
    for index, status in enumerate(source_status, start=1):
        if not status.get("name") or not status.get("kind"):
            errors.append(f"source_status[{index}] 缺少名称或类型")
        if not isinstance(status.get("ok"), bool):
            errors.append(f"source_status[{index}] 缺少布尔状态")
    quality = data.get("quality") or assess_source_quality(source_status)
    if quality.get("status") == "failed":
        errors.append(f"没有成功的采集来源：{quality.get('reason', '未知原因')}")
    return errors
