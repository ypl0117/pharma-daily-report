from __future__ import annotations

import json
import os

from pharma_daily.http import HttpClient, decode_body
from pharma_daily.models import Report
from pharma_daily.rendering import public_url_for


def send_notification(report: Report, client: HttpClient) -> str:
    url = os.environ.get("NOTIFY_WEBHOOK_URL", "").strip()
    if not url:
        return "not configured"
    report_url = public_url_for(report.report_date)
    text = f"{report.title} {report.report_date}\n{report.summary}"
    if report_url:
        text += f"\n查看日报：{report_url}"
    if os.environ.get("NOTIFY_FORMAT", "feishu").lower() == "feishu":
        payload = {"msg_type": "text", "content": {"text": text}}
    else:
        payload = {"text": text, "report_date": report.report_date, "url": report_url}
    response = client.post_json(url, payload=payload, use_cache=False)
    return f"HTTP {response.status}: {decode_body(response)[:200]}"
