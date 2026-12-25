from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from pharma_daily.connectors.base import Connector, dedupe_documents
from pharma_daily.http import HttpClient, decode_body
from pharma_daily.models import ConnectorResult, Document, SourceStatus
from pharma_daily.text import clean_html, truncate


class SECConnector(Connector):
    name = "SEC EDGAR"
    kind = "sec"
    endpoint = "https://efts.sec.gov/LATEST/search-index"

    def __init__(self, client: HttpClient, source_config: dict, sec_user_agent: str) -> None:
        self.client = client
        self.config = source_config
        self.sec_user_agent = sec_user_agent

    def fetch(self, window_start: datetime, window_end: datetime) -> ConnectorResult:
        started = time.monotonic()
        all_documents: list[Document] = []
        errors: list[str] = []
        requests = 0
        end_date = window_end.date().isoformat()
        start_date = (window_end.date() - timedelta(days=1)).isoformat()

        for query in self.config.get("queries", []):
            requests += 1
            params: list[tuple[str, str]] = [
                ("q", query),
                ("startdt", start_date),
                ("enddt", end_date),
            ]
            for form in self.config.get("forms", ["8-K"]):
                params.append(("forms", form))
            url = f"{self.endpoint}?{urlencode(params)}"
            try:
                response = self.client.get(url, headers={"User-Agent": self.sec_user_agent})
                payload = json.loads(decode_body(response))
            except Exception as exc:  # noqa: BLE001 - keep other queries running
                errors.append(f"{query}: {exc}")
                continue

            for hit in payload.get("hits", {}).get("hits", []):
                source = hit.get("_source", {})
                raw_id = hit.get("_id", "")
                accession, _, filename = raw_id.partition(":")
                if accession and filename:
                    accession_compact = accession.replace("-", "")
                    filing_url = (
                        "https://www.sec.gov/Archives/edgar/data/"
                        f"{accession_compact}/{accession}/{filename}"
                    )
                else:
                    filing_url = f"https://www.sec.gov/edgar/search/#/q={query}"

                file_date = source.get("file_date") or start_date
                try:
                    published_at = datetime.fromisoformat(file_date).replace(tzinfo=timezone.utc)
                except (TypeError, ValueError):
                    published_at = None

                names = source.get("display_names") or []
                company = ", ".join(names) if isinstance(names, list) else str(names)
                forms = source.get("root_forms") or source.get("forms") or []
                form_label = ", ".join(forms) if isinstance(forms, list) else str(forms)
                highlights = hit.get("highlight", {}).get("doc_text") or []
                excerpt = truncate(clean_html(" ".join(highlights)), 360)
                title = f"{company or 'SEC filing'} - {form_label or 'filing'}"
                all_documents.append(
                    Document(
                        source_name=self.name,
                        source_kind=self.kind,
                        title=title,
                        url=filing_url,
                        published_at=published_at,
                        summary=excerpt,
                        body=excerpt,
                        language="en",
                        company=company,
                        raw_id=raw_id,
                        hints={"query": query, "time_precision": "date"},
                    )
                )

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
            notes=["SEC 全文检索只提供文件日期，精确披露时间以最终公告页为准"],
        )
        return ConnectorResult(documents=documents, status=status)
