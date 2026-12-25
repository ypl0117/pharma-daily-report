from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from pharma_daily.connectors.base import Connector, dedupe_documents, in_window
from pharma_daily.http import HttpClient, decode_body
from pharma_daily.models import ConnectorResult, Document, SourceStatus
from pharma_daily.text import clean_html


class CNInfoConnector(Connector):
    name = "巨潮资讯"
    kind = "cninfo"
    endpoint = "https://www.cninfo.com.cn/new/hisAnnouncement/query"
    static_base = "https://static.cninfo.com.cn/"

    def __init__(self, client: HttpClient, source_config: dict) -> None:
        self.client = client
        self.config = source_config

    def _search(
        self,
        keyword: str,
        column: str,
        window_start: datetime,
        window_end: datetime,
    ) -> list[Document]:
        china = ZoneInfo("Asia/Shanghai")
        start_date = window_start.astimezone(china).strftime("%Y-%m-%d")
        end_date = window_end.astimezone(china).strftime("%Y-%m-%d")
        fields = {
            "pageNum": "1",
            "pageSize": str(self.config.get("page_size", 30)),
            "column": column,
            "tabName": "fulltext",
            "plate": "",
            "stock": "",
            "searchkey": keyword,
            "secDate": f"{start_date}~{end_date}",
            "category": "",
            "trade": "",
            "seDate": f"{start_date}~{end_date}",
            "sortName": "",
            "sortType": "",
            "isHLtitle": "true",
        }
        response = self.client.post_form(
            self.endpoint,
            fields=fields,
            headers={
                "Referer": "https://www.cninfo.com.cn/",
                "X-Requested-With": "XMLHttpRequest",
            },
        )
        payload = json.loads(decode_body(response))
        documents: list[Document] = []
        for record in payload.get("announcements") or []:
            raw_timestamp = record.get("announcementTime")
            if raw_timestamp is None:
                continue
            published_at = datetime.fromtimestamp(
                float(raw_timestamp) / 1000,
                tz=timezone.utc,
            )
            if not in_window(published_at, window_start, window_end):
                continue
            adjunct = record.get("adjunctUrl", "")
            url = adjunct if adjunct.startswith("http") else self.static_base + adjunct
            title = clean_html(record.get("announcementTitle") or record.get("shortTitle"))
            documents.append(
                Document(
                    source_name=self.name,
                    source_kind=self.kind,
                    title=title,
                    url=url,
                    published_at=published_at,
                    summary=clean_html(record.get("announcementContent", "")),
                    language="zh",
                    company=clean_html(record.get("secName", "")),
                    ticker=record.get("secCode", ""),
                    raw_id=str(record.get("announcementId", "")),
                    hints={"query": keyword, "column": column, "file_type": record.get("adjunctType", "")},
                )
            )
        return documents

    def fetch(self, window_start: datetime, window_end: datetime) -> ConnectorResult:
        started = time.monotonic()
        all_documents: list[Document] = []
        errors: list[str] = []
        requests = 0
        columns = self.config.get("columns", ["szse", "sse"])
        for keyword in self.config.get("keywords", []):
            for column in columns:
                requests += 1
                try:
                    all_documents.extend(
                        self._search(keyword, column, window_start, window_end)
                    )
                except Exception as exc:  # noqa: BLE001 - keep other queries running
                    errors.append(f"{column}/{keyword}: {exc}")

        documents = dedupe_documents(all_documents)
        status = SourceStatus(
            name=self.name,
            kind=self.kind,
            ok=requests > 0 and len(errors) < requests,
            fetched=len(documents),
            matched=len(documents),
            requests=requests,
            error="; ".join(errors)[:500],
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        return ConnectorResult(documents=documents, status=status)
