from __future__ import annotations

import json
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from pharma_daily.connectors.base import Connector, dedupe_documents, in_window
from pharma_daily.http import HttpClient, decode_body
from pharma_daily.models import ConnectorResult, Document, SourceStatus
from pharma_daily.text import clean_html
from pharma_daily.timeutil import parse_hkex_datetime


class HKEXConnector(Connector):
    name = "香港交易所披露易"
    kind = "hkex"
    endpoint = "https://www1.hkexnews.hk/search/titleSearchServlet.do"

    def __init__(self, client: HttpClient, source_config: dict) -> None:
        self.client = client
        self.config = source_config

    def _search(
        self,
        term: str,
        language: str,
        window_start: datetime,
        window_end: datetime,
    ) -> list[Document]:
        hong_kong = ZoneInfo("Asia/Hong_Kong")
        start_date = window_start.astimezone(hong_kong).strftime("%Y%m%d")
        end_date = window_end.astimezone(hong_kong).strftime("%Y%m%d")
        params = {
            "sortDir": "0",
            "sortByOptions": "DateTime",
            "category": "0",
            "market": "SEHK",
            "stockId": "-1",
            "documentType": "-1",
            "fromDate": start_date,
            "toDate": end_date,
            "title": term,
            "searchType": "1",
            "t1code": "-2",
            "t2Gcode": "-2",
            "t2code": "-2",
            "rowRange": str(self.config.get("row_range", 100)),
            "lang": "zh" if language == "zh" else "en",
        }
        response = self.client.get(self.endpoint, params=params)
        payload = json.loads(decode_body(response))
        raw_result = payload.get("result") or "[]"
        records = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
        documents: list[Document] = []
        for record in records:
            published_at = parse_hkex_datetime(record.get("DATE_TIME", ""))
            if not in_window(published_at, window_start, window_end):
                continue
            file_link = record.get("FILE_LINK", "")
            url = file_link if file_link.startswith("http") else f"https://www1.hkexnews.hk{file_link}"
            documents.append(
                Document(
                    source_name=self.name,
                    source_kind=self.kind,
                    title=clean_html(record.get("TITLE", "")),
                    url=url,
                    published_at=published_at,
                    summary=clean_html(record.get("SHORT_TEXT") or record.get("LONG_TEXT") or ""),
                    language="zh" if language == "zh" else "en",
                    company=clean_html(record.get("STOCK_NAME", "")),
                    ticker=record.get("STOCK_CODE", ""),
                    raw_id=str(record.get("NEWS_ID", "")),
                    hints={
                        "query": term,
                        "file_type": record.get("FILE_TYPE", ""),
                        "file_info": record.get("FILE_INFO", ""),
                    },
                )
            )
        return documents

    def fetch(self, window_start: datetime, window_end: datetime) -> ConnectorResult:
        started = time.monotonic()
        all_documents: list[Document] = []
        errors: list[str] = []
        requests = 0
        for query in self.config.get("queries", []):
            requests += 1
            try:
                all_documents.extend(
                    self._search(
                        query["term"],
                        query.get("lang", "zh"),
                        window_start,
                        window_end,
                    )
                )
            except Exception as exc:  # noqa: BLE001 - keep other queries running
                errors.append(f"{query.get('term', '')}: {exc}")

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
